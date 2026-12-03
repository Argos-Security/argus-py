"""FastAPI + Argos smoke test.

Run:  uvicorn app:app --port 18301
"""
import logging
import os
from fastapi import FastAPI, Request
from pydantic import BaseModel

from argos import create_client
from argos.middleware.fastapi import FastAPIMiddleware
from argos.middleware.base import MiddlewareConfig

logging.basicConfig(level=logging.INFO)

API_KEY = os.environ.get("ARGOS_API_KEY", "test-key")
BASE_URL = os.environ.get("ARGOS_BASE_URL", "http://127.0.0.1:19090")
ENV_ID = os.environ.get("ARGOS_ENVIRONMENT_ID", "11111111-1111-1111-1111-111111111111")

client = create_client(api_key=API_KEY, base_url=BASE_URL, environment_id=ENV_ID)
app = FastAPI()
app.add_middleware(FastAPIMiddleware, client=client, config=MiddlewareConfig(mode="sync"))


class TodoIn(BaseModel):
    text: str = ""


_todos = [
    {"id": 1, "text": "Learn Python", "completed": False},
    {"id": 2, "text": "Integrate Argos", "completed": True},
]
_next = [3]


@app.get("/")
async def root():
    return {"ok": True, "framework": "fastapi"}


@app.get("/api/todos")
async def list_todos():
    return _todos


@app.post("/api/todos")
async def create_todo(body: TodoIn):
    todo = {"id": _next[0], "text": body.text, "completed": False}
    _next[0] += 1
    _todos.append(todo)
    return todo
