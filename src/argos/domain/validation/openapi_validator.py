"""Pure OpenAPI validator. No I/O, no caching — takes a parsed spec
and a request, returns a [[SdkValidationResult]]."""

import contextlib
import json
import urllib.parse
from typing import Any, Optional

from .openapi_spec import CompiledPath, OpenApiSpec
from .result import SdkValidationResult, SdkValidationViolation

try:
    import jsonschema
except ImportError:
    jsonschema = None


class OpenApiValidator:
    """Pure validator over an [[OpenApiSpec]]."""

    @staticmethod
    def validate(
        spec: OpenApiSpec,
        method: str,
        path: str,
        headers: Optional[dict[str, str]] = None,
        query: Optional[dict[str, str]] = None,
        body: Optional[Any] = None,
    ) -> SdkValidationResult:
        normalized = method.lower()
        headers = headers or {}
        query = query or {}

        matched: Optional[tuple[CompiledPath, dict[str, str]]] = None
        for cp in spec.paths:
            m = cp.pattern.match(path)
            if m:
                matched = (cp, m.groupdict())
                break

        if matched is None:
            return SdkValidationResult(
                valid=False,
                route_matched=False,
                violations=[
                    SdkValidationViolation("UNKNOWN_ROUTE", None, "No route matched in spec", 80)
                ],
            )

        cp, path_params = matched
        operation = cp.operations.get(normalized)
        if operation is None:
            return SdkValidationResult(
                valid=False,
                route_matched=True,
                matched_path=cp.template,
                violations=[
                    SdkValidationViolation(
                        "UNKNOWN_ROUTE",
                        None,
                        f"Method {method.upper()} not allowed for path {cp.template}",
                        80,
                    )
                ],
            )

        violations: list[SdkValidationViolation] = []
        violations.extend(_validate_query_params(operation, query))
        violations.extend(_validate_path_params(operation, path_params))
        violations.extend(_validate_body(spec, operation, body))

        return SdkValidationResult(
            valid=not any(v for v in violations if v.severity >= 50),
            route_matched=True,
            matched_path=cp.template,
            violations=violations,
        )


def _validate_query_params(operation: dict, query: dict[str, str]) -> list[SdkValidationViolation]:
    out: list[SdkValidationViolation] = []
    for param in operation.get("parameters", []):
        if param.get("in") != "query":
            continue
        name = param.get("name")
        required = param.get("required", False)
        schema = param.get("schema", {})
        if required and (name not in query or query[name] == ""):
            out.append(
                SdkValidationViolation(
                    "MISSING_PARAM", name, f"Query parameter '{name}' is required", 60
                )
            )
        if name in query and schema.get("type") == "integer" and not str(query[name]).isdigit():
            out.append(
                SdkValidationViolation(
                    "TYPE_MISMATCH",
                    name,
                    f"Query parameter '{name}' must be an integer",
                    30,
                )
            )
    return out


def _validate_path_params(
    operation: dict, path_params: dict[str, str]
) -> list[SdkValidationViolation]:
    out: list[SdkValidationViolation] = []
    for param in operation.get("parameters", []):
        if param.get("in") != "path":
            continue
        name = param.get("name")
        if name not in path_params:
            continue
        if (
            param.get("schema", {}).get("type") == "integer"
            and not str(path_params[name]).isdigit()
        ):
            out.append(
                SdkValidationViolation(
                    "TYPE_MISMATCH",
                    name,
                    f"Path parameter '{name}' must be an integer, got: {path_params[name]}",
                    30,
                )
            )
    return out


def _validate_body(spec: OpenApiSpec, operation: dict, body: Any) -> list[SdkValidationViolation]:
    out: list[SdkValidationViolation] = []
    request_body = operation.get("requestBody")
    if not request_body:
        return out

    content = request_body.get("content", {})
    json_content = content.get("application/json", {})
    form_content = content.get("application/x-www-form-urlencoded", {})
    if not json_content and not form_content:
        return out

    parsed: Any = {}
    if json_content and body is not None:
        try:
            parsed = json.loads(body) if isinstance(body, str) else body
        except json.JSONDecodeError as e:
            return [SdkValidationViolation("INVALID_BODY", None, f"Invalid JSON body: {e}", 50)]
    elif form_content and body:
        with contextlib.suppress(Exception):
            parsed = dict(urllib.parse.parse_qsl(body)) if isinstance(body, str) else (body or {})

    schema = json_content.get("schema") or form_content.get("schema")
    if not schema:
        return [
            SdkValidationViolation("INVALID_BODY", None, "No schema defined for request body", 50)
        ]

    resolved = _resolve_schema(spec, schema)
    if jsonschema:
        try:
            v = jsonschema.Draft7Validator(resolved)
            for err in v.iter_errors(parsed):
                out.append(
                    SdkValidationViolation(
                        "INVALID_BODY",
                        ".".join(str(p) for p in err.path),
                        err.message,
                        50,
                    )
                )
        except Exception as e:
            out.append(
                SdkValidationViolation("TYPE_MISMATCH", None, f"Body validation error: {e}", 30)
            )
    else:
        out.extend(_validate_required_fields(resolved, parsed if isinstance(parsed, dict) else {}))

    return out


def _validate_required_fields(schema: dict, data: dict) -> list[SdkValidationViolation]:
    out: list[SdkValidationViolation] = []
    for field in schema.get("required", []):
        if field not in data or data[field] is None:
            out.append(
                SdkValidationViolation(
                    "INVALID_BODY", field, f"'{field}' is a required property", 50
                )
            )
    for field, value in data.items():
        fs = schema.get("properties", {}).get(field)
        if not fs:
            continue
        t = fs.get("type")
        checks = (
            ("string", str, "a string"),
            ("integer", int, "an integer"),
            ("boolean", bool, "a boolean"),
        )
        for type_name, py_type, label in checks:
            if t == type_name and not isinstance(value, py_type):
                out.append(
                    SdkValidationViolation(
                        "INVALID_BODY",
                        field,
                        f"'{field}' must be {label}",
                        50,
                    )
                )
        mx = fs.get("maxLength")
        if mx and isinstance(value, str) and len(value) > mx:
            out.append(
                SdkValidationViolation(
                    "INVALID_BODY",
                    field,
                    f"'{field}' must not exceed {mx} characters",
                    50,
                )
            )
    return out


def _resolve_schema(spec: OpenApiSpec, schema: dict) -> dict:
    if not schema:
        return {}
    resolved = dict(schema)
    if "$ref" in resolved:
        ref = spec.resolve_ref(resolved["$ref"])
        if isinstance(ref, dict):
            resolved = _resolve_schema(spec, ref)
    if "properties" in resolved:
        resolved["properties"] = {
            k: _resolve_schema(spec, v) for k, v in resolved["properties"].items()
        }
    if "items" in resolved:
        resolved["items"] = _resolve_schema(spec, resolved["items"])
    return resolved
