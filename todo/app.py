import os
import sys
import atexit

from flask import Flask, render_template, request, redirect, url_for, jsonify
from flask_sqlalchemy import SQLAlchemy
from argos import create_client
from argos.middleware.flask import FlaskMiddleware
from argos.middleware.base import MiddlewareConfig

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///todos.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)


ARGOS_API_KEY = "argus_env_b814279536d6fe631e94105ec008adee"

argos_client = create_client(
    api_key=ARGOS_API_KEY,
    base_url="http://localhost:7656",
    auto_block_on_block=True,
    auto_block_ttl=3600.0,
)
atexit.register(argos_client.close)

FlaskMiddleware(app, argos_client, MiddlewareConfig(
    mode="sync",
    include_headers=True,
    exclude_paths=["/static"],
))


class Todo(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), nullable=False)
    complete = db.Column(db.Boolean, default=False)


@app.route('/')
def index():
    todos = Todo.query.all()
    return render_template('index.html', todos=todos)


@app.route('/add', methods=['POST'])
def add():
    title = request.form.get('title')
    if title:
        new_todo = Todo(title=title)
        db.session.add(new_todo)
        db.session.commit()
    return redirect(url_for('index'))


@app.route('/update/<int:todo_id>')
def update(todo_id):
    todo = Todo.query.get_or_404(todo_id)
    todo.complete = not todo.complete
    db.session.commit()
    return redirect(url_for('index'))


@app.route('/delete/<int:todo_id>')
def delete(todo_id):
    todo = Todo.query.get_or_404(todo_id)
    db.session.delete(todo)
    db.session.commit()
    return redirect(url_for('index'))


# ─── Argos admin endpoints ─────────────────────────────────────────────────

@app.route('/api/argos/spec-status', methods=['GET'])
def spec_status():
    sv = argos_client.spec_validator
    return jsonify({
        'loaded':      sv.cached_spec is not None,
        'last_fetch':  sv.last_fetch,
        'ttl_seconds': sv.ttl,
        'path_count':  len((sv.cached_spec or {}).get('paths', {})),
    })


@app.route('/api/argos/validate', methods=['POST'])
def spec_validate():
    body = request.get_json(silent=True) or {}
    result = argos_client.spec_validator.validate(
        method=body.get('method', 'GET'),
        path=body.get('path', '/'),
        headers={},
        query={},
        body=body.get('body'),
    )
    return jsonify(result or {'skipped': True, 'reason': 'spec not loaded'})


if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)
