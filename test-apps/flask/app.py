"""Flask + Argos smoke test.

Run:  python app.py
"""
import os
from flask import Flask, jsonify, request

from argos import create_client
from argos.middleware.flask import FlaskMiddleware
from argos.middleware.base import MiddlewareConfig

API_KEY = os.environ.get("ARGOS_API_KEY", "argus_env_f52569707c0778c53a85203022e59a95")
PORT = int(os.environ.get("PORT", "18302"))

client = create_client(api_key=API_KEY)
app = Flask(__name__)
FlaskMiddleware(app, client, MiddlewareConfig(mode="sync"))

_todos = [
    {"id": 1, "text": "Learn Python", "completed": False},
    {"id": 2, "text": "Integrate Argos", "completed": True},
]
_next = [3]


@app.get("/")
def root():
    return jsonify({"ok": True, "framework": "flask"})


@app.get("/api/todos")
def list_todos():
    return jsonify(_todos)


@app.post("/api/todos")
def create_todo():
    body = request.get_json(silent=True) or {}
    todo = {"id": _next[0], "text": body.get("text", ""), "completed": False}
    _next[0] += 1
    _todos.append(todo)
    return jsonify(todo)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=PORT, debug=False)
