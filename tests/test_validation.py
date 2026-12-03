"""OpenAPI spec validator + metadata validator tests (pure, no I/O)."""

from __future__ import annotations

import json

import pytest
from conftest import StubSpecSource, load_spec

from argos import OpenApiSpec, OpenApiValidator, SpecValidationService
from argos.domain.validation import (
    ValidationError,
    validate_ip,
    validate_metadata,
    validate_rfc3339,
    validate_uuid,
)
from argos.domain.validation import openapi_validator as ov_module


def _spec() -> OpenApiSpec:
    parsed = OpenApiSpec.parse(load_spec())
    assert parsed is not None
    return parsed


def _validate(method, path, **kwargs):
    return OpenApiValidator.validate(_spec(), method, path, **kwargs)


class TestMetadataValidator:
    def test_valid(self):
        validate_metadata(
            {
                "externalID": "u1",
                "env_id": "11111111-1111-1111-1111-111111111111",
                "client_ip": "203.0.113.1",
                "timestamp": "2026-01-02T03:04:05Z",
                "sessionID": "s",
                "userAgent": "ua",
            }
        )

    def test_missing_external_id(self):
        with pytest.raises(ValidationError) as exc:
            validate_metadata({})
        assert exc.value.errors[0]["field"] == "externalID"

    def test_external_id_too_long(self):
        with pytest.raises(ValidationError):
            validate_metadata({"externalID": "x" * 513})

    def test_bad_uuid(self):
        with pytest.raises(ValidationError):
            validate_metadata({"externalID": "u", "env_id": "nope"})

    @pytest.mark.parametrize("ip", ["1.2.3.4", "::1", "2001:db8::1", ""])
    def test_good_ips(self, ip):
        assert validate_ip(ip)

    @pytest.mark.parametrize("ip", ["999.1.1.1", "1.2.3", "not-an-ip"])
    def test_bad_ips(self, ip):
        assert not validate_ip(ip)

    @pytest.mark.parametrize("ts", ["2026-01-02T03:04:05Z", "2026-01-02T03:04:05+02:00", ""])
    def test_good_timestamps(self, ts):
        assert validate_rfc3339(ts)

    @pytest.mark.parametrize("ts", ["2026-01-02", "yesterday", "2026-13-40T00:00:00Z"])
    def test_bad_timestamps(self, ts):
        assert not validate_rfc3339(ts)

    def test_uuid(self):
        assert validate_uuid("11111111-1111-1111-1111-111111111111")
        assert not validate_uuid("1111")


class TestSpecParsing:
    def test_empty_and_malformed(self):
        assert OpenApiSpec.parse(None) is None
        assert OpenApiSpec.parse("   ") is None
        assert OpenApiSpec.parse("{not json") is None
        assert OpenApiSpec.parse("[]") is None

    def test_template_matching(self):
        spec = _spec()
        compiled = next(p for p in spec.paths if p.template == "/api/todos/{id}")
        assert compiled.pattern.match("/api/todos/42").groupdict() == {"id": "42"}
        assert not compiled.pattern.match("/api/todos/42/x")

    def test_resolve_ref(self):
        assert _spec().resolve_ref("#/components/schemas/Todo")["type"] == "object"
        assert _spec().resolve_ref("#/missing") is None
        assert _spec().resolve_ref("http://nope") is None


class TestOpenApiValidator:
    def test_valid_get(self):
        result = _validate("GET", "/api/todos", query={"limit": "5"})
        assert result.valid and result.route_matched
        assert result.matched_path == "/api/todos"
        assert result.violations == []

    def test_unknown_route(self):
        result = _validate("GET", "/nope")
        assert not result.valid and not result.route_matched
        assert result.violations[0].type == "UNKNOWN_ROUTE"
        assert result.violations[0].severity == 80

    def test_method_not_allowed(self):
        result = _validate("DELETE", "/api/todos")
        assert not result.valid and result.route_matched
        assert result.violations[0].type == "UNKNOWN_ROUTE"
        assert "not allowed" in result.violations[0].message

    def test_missing_required_query_param(self):
        result = _validate("GET", "/api/todos")
        assert not result.valid
        assert result.violations[0].type == "MISSING_PARAM"
        assert result.violations[0].severity == 60

    def test_invalid_query_type_is_advisory(self):
        result = _validate("GET", "/api/todos", query={"limit": "abc"})
        # TYPE_MISMATCH is severity 30: reported, but below the 50 threshold.
        assert result.valid
        assert result.violations[0].type == "TYPE_MISMATCH"
        assert result.violations[0].severity == 30

    def test_invalid_path_param_type_is_advisory(self):
        result = _validate("GET", "/api/todos/abc")
        assert result.valid
        assert result.violations[0].type == "TYPE_MISMATCH"
        assert result.violations[0].severity == 30

    def test_body_missing_required_field(self):
        result = _validate("POST", "/api/todos", body='{"nope": 1}')
        assert not result.valid
        assert any(v.type == "INVALID_BODY" and v.severity == 50 for v in result.violations)

    def test_body_wrong_type_via_ref(self):
        result = _validate("POST", "/api/todos", body='{"text": 123456}')
        assert not result.valid
        assert any(v.type == "INVALID_BODY" for v in result.violations)

    def test_invalid_json_body(self):
        result = _validate("POST", "/api/todos", body="{not json")
        assert not result.valid
        assert result.violations[0].type == "INVALID_BODY"
        assert result.violations[0].severity == 50

    def test_dict_body_is_accepted(self):
        result = _validate("POST", "/api/todos", body={"text": "ok"})
        assert result.valid

    def test_no_json_schema_declared(self):
        spec = OpenApiSpec.parse(
            json.dumps(
                {
                    "paths": {
                        "/x": {
                            "post": {
                                "requestBody": {
                                    "content": {"text/plain": {"schema": {"type": "string"}}}
                                }
                            }
                        }
                    }
                }
            )
        )
        assert spec is not None
        result = OpenApiValidator.validate(spec, "POST", "/x", body="hi")
        assert result.valid  # no JSON/form content to validate

    def test_fallback_without_jsonschema(self, monkeypatch):
        monkeypatch.setattr(ov_module, "jsonschema", None)
        result = _validate("POST", "/api/todos", body='{"nope": 1}')
        assert not result.valid
        assert any(v.type == "INVALID_BODY" for v in result.violations)

    def test_fallback_type_checks(self, monkeypatch):
        monkeypatch.setattr(ov_module, "jsonschema", None)
        result = _validate("POST", "/api/todos", body='{"text": 5}')
        assert not result.valid
        assert any("must be a string" in v.message for v in result.violations)

    def test_to_dict_shape(self):
        d = _validate("GET", "/nope").to_dict()
        assert set(d) == {"valid", "route_matched", "violations"}
        assert set(d["violations"][0]) == {"type", "message", "severity"}


class TestSpecService:
    def test_initialize_loads(self):
        svc = SpecValidationService(StubSpecSource(load_spec()))
        svc.initialize()
        assert svc.is_loaded
        assert svc.path_count == 2

    def test_initialize_survives_empty_spec(self):
        svc = SpecValidationService(StubSpecSource(None))
        svc.initialize()
        assert not svc.is_loaded
        assert svc.validate("GET", "/x") is None

    def test_validate_without_spec_is_none(self):
        svc = SpecValidationService(StubSpecSource(None))
        assert svc.validate("GET", "/api/todos") is None

    def test_ttl_triggered_refresh_is_background(self):
        import time

        source = StubSpecSource(load_spec())
        svc = SpecValidationService(source, ttl=-1.0)
        svc.initialize()
        assert source.calls == 1
        # ttl=0 makes the spec immediately stale: validate must not block on
        # the fetch, it schedules it and returns the cached result.
        assert svc.validate("GET", "/api/todos", query={"limit": "1"}) is not None
        deadline = time.time() + 2
        while time.time() < deadline and source.calls < 2:
            time.sleep(0.01)
        assert source.calls >= 2
