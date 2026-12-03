"""Framework middleware tests: Flask, FastAPI, Starlette, Django."""

from __future__ import annotations

import json

import pytest
from conftest import InMemoryTransport, make_client

from argos.middleware.base import MiddlewareConfig, _query_to_dict
from argos.ports.outbound.transport import TransportResponse


def _blocking_client():
    t = InMemoryTransport(
        {
            "/api/v1/ingest": TransportResponse(
                403, json.dumps({"signal": "BLOCK", "reason": "malicious"})
            )
        }
    )
    return make_client(t, auto_block_on_block=False), t


def _allowing_client():
    t = InMemoryTransport(
        {"/api/v1/ingest": TransportResponse(200, json.dumps({"id": "e1", "signal": "ALLOW"}))}
    )
    return make_client(t), t


class TestQueryNormalization:
    def test_string_and_dict(self):
        assert _query_to_dict("a=1&b=two") == {"a": "1", "b": "two"}
        assert _query_to_dict({"a": 1}) == {"a": "1"}
        assert _query_to_dict(None) == {}
        assert _query_to_dict("") == {}


class TestFlaskMiddleware:
    def _app(self, client):
        from flask import Flask, jsonify

        from argos.middleware.flask import FlaskMiddleware

        app = Flask(__name__)
        FlaskMiddleware(app, client, MiddlewareConfig(mode="sync"))

        @app.get("/ok")
        def ok():
            return jsonify({"ok": True})

        @app.post("/api/todos")
        def create():
            return jsonify({"created": True})

        @app.get("/health")
        def health():
            return jsonify({"healthy": True})

        return app

    def test_allows_clean_request_and_ingests(self):
        client, transport = _allowing_client()
        resp = self._app(client).test_client().get("/ok")
        assert resp.status_code == 200
        assert transport.calls_to("/api/v1/ingest") == 1

    def test_blocks_malicious_request(self):
        client, _ = _blocking_client()
        resp = (
            self._app(client)
            .test_client()
            .post("/api/todos", json={"text": "<script>alert(1)</script>"})
        )
        assert resp.status_code == 403
        assert resp.headers["X-Argos-Verdict"].lower() == "block"

    def test_excluded_path_is_not_ingested(self):
        client, transport = _allowing_client()
        resp = self._app(client).test_client().get("/health")
        assert resp.status_code == 200
        assert transport.sent == []
        assert "X-Argos-Verdict" not in resp.headers


class TestFastAPIMiddleware:
    def _app(self, client):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        from argos.middleware.base import MiddlewareConfig
        from argos.middleware.fastapi import FastAPIMiddleware

        app = FastAPI()
        app.add_middleware(
            FastAPIMiddleware,
            client=client,
            config=MiddlewareConfig(mode="sync", exclude_paths=["/health"]),
        )

        @app.get("/ok")
        async def ok():
            return {"ok": True}

        @app.post("/api/todos")
        async def create(payload: dict):
            return payload

        @app.get("/health")
        async def health():
            return {"healthy": True}

        return TestClient(app, client=("127.0.0.1", 50000))

    def test_allows_and_sets_header(self):
        client, transport = _allowing_client()
        resp = self._app(client).get("/ok")
        assert resp.status_code == 200
        assert resp.headers["x-argos-verdict"] == "allow"
        assert transport.calls_to("/api/v1/ingest") == 1

    def test_body_survives_middleware_and_blocks(self):
        client, _ = _blocking_client()
        resp = self._app(client).post("/api/todos", json={"text": "x"})
        assert resp.status_code == 403
        assert json.loads(resp.text)["reason"] == "malicious"

    def test_excluded_path(self):
        client, transport = _allowing_client()
        assert self._app(client).get("/health").status_code == 200
        assert transport.sent == []


class TestStarletteMiddleware:
    def _app(self, client):
        from starlette.applications import Starlette
        from starlette.middleware import Middleware
        from starlette.responses import JSONResponse
        from starlette.routing import Route
        from starlette.testclient import TestClient

        from argos.middleware.base import MiddlewareConfig
        from argos.middleware.starlette import StarletteMiddleware

        async def ok(request):
            return JSONResponse({"ok": True})

        async def create(request):
            body = await request.json()
            return JSONResponse(body)

        app = Starlette(
            routes=[Route("/ok", ok), Route("/api/todos", create, methods=["POST"])],
            middleware=[
                Middleware(
                    StarletteMiddleware,
                    client=client,
                    config=MiddlewareConfig(mode="sync", exclude_paths=["/health"]),
                )
            ],
        )
        return TestClient(app, client=("127.0.0.1", 50000))

    def test_allows(self):
        client, _ = _allowing_client()
        resp = self._app(client).get("/ok")
        assert resp.status_code == 200
        assert resp.headers["x-argos-verdict"] == "allow"

    def test_blocks(self):
        client, _ = _blocking_client()
        resp = self._app(client).post("/api/todos", json={"text": "x"})
        assert resp.status_code == 403
        assert resp.headers["x-argos-verdict"].lower() == "block"


class TestDjangoMiddleware:
    @pytest.fixture(autouse=True)
    def _settings(self):
        from django.conf import settings

        if not settings.configured:
            settings.configure(
                DEBUG=True,
                SECRET_KEY="test",
                ALLOWED_HOSTS=["*"],
                ARGOS_API_KEY="test",
                ARGOS_MODE="sync",
                ARGOS_EXCLUDE_PATHS=["/health"],
            )
        yield

    def _middleware(self, client):
        from django.http import HttpResponse

        from argos.middleware.django import DjangoMiddleware

        mw = DjangoMiddleware(lambda request: HttpResponse("ok"))
        mw._client = client
        return mw

    def test_sync_block(self):
        from django.test import RequestFactory

        client, _ = _blocking_client()
        mw = self._middleware(client)
        request = RequestFactory().post(
            "/api/todos", data=json.dumps({"text": "x"}), content_type="application/json"
        )
        request.argos_decision = None
        response = mw(request)
        assert response.status_code == 403
        assert response["X-Argos-Verdict"].lower() == "block"

    def test_sync_allow(self):
        from django.test import RequestFactory

        client, transport = _allowing_client()
        mw = self._middleware(client)
        request = RequestFactory().get("/ok")
        response = mw(request)
        assert response.status_code == 200
        assert response["X-Argos-Verdict"] == "allow"
        assert transport.calls_to("/api/v1/ingest") == 1

    def test_excluded_path(self):
        from django.test import RequestFactory

        client, transport = _allowing_client()
        mw = self._middleware(client)
        response = mw(RequestFactory().get("/health"))
        assert response.status_code == 200
        assert transport.sent == []
