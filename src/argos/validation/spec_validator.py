import json
import logging
import re
import time
import urllib.request
import urllib.parse
from typing import Any, Dict, List, Optional

try:
    import jsonschema
except ImportError:
    jsonschema = None

logger = logging.getLogger("argos.spec_validator")


class SpecValidator:
    def __init__(self, base_url: str, api_key: str):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.cached_spec: Optional[Dict[str, Any]] = None
        self.last_fetch: float = 0.0
        self.ttl: float = 3600.0

    def initialize(self) -> None:
        try:
            self._fetch_and_load()
        except Exception as e:
            logger.warning(
                f"[Argos-SDK] Spec validator will retry/initialize on demand: {e}"
            )

    def _fetch_and_load(self) -> None:
        url = f"{self.base_url}/api/v1/spec"
        req = urllib.request.Request(
            url,
            headers={
                "X-API-Key": self.api_key,
                "Content-Type": "application/json",
            },
            method="GET",
        )

        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                if response.status != 200:
                    raise Exception(f"status code {response.status}")
                res_bytes = response.read()
                data = json.loads(res_bytes.decode("utf-8"))
        except Exception as e:
            raise Exception(f"failed to fetch spec from gateway: {e}")

        spec_data = data.get("spec")
        if not spec_data:
            raise Exception("fetched empty openapi spec")

        if isinstance(spec_data, str):
            self.cached_spec = json.loads(spec_data)
        else:
            self.cached_spec = spec_data

        self.last_fetch = time.time()
        paths_count = len(self.cached_spec.get("paths", {}))
        logger.info(
            f"[Argos-SDK] OpenAPI spec fetched and loaded successfully ({paths_count} paths)"
        )

    def _ensure_fresh(self) -> None:
        need_refresh = not self.cached_spec or (time.time() - self.last_fetch > self.ttl)
        if need_refresh:
            try:
                self._fetch_and_load()
            except Exception as e:
                logger.warning(f"[Argos-SDK] Background spec refresh failed: {e}")
                self.last_fetch = time.time() - self.ttl + 300.0

    def _resolve_ref(self, ref: str) -> Optional[Dict[str, Any]]:
        if not ref.startswith("#/"):
            return None

        parts = ref[2:].split("/")
        current = self.cached_spec
        for part in parts:
            if isinstance(current, dict):
                current = current.get(part)
            else:
                return None
        return current

    def _resolve_schema(self, schema: Dict[str, Any]) -> Dict[str, Any]:
        if not schema:
            return {}

        resolved = dict(schema)

        if "$ref" in resolved:
            ref_val = resolved["$ref"]
            ref_schema = self._resolve_ref(ref_val)
            if ref_schema:
                resolved = self._resolve_schema(ref_schema)

        if "properties" in resolved:
            resolved["properties"] = {
                k: self._resolve_schema(v) for k, v in resolved["properties"].items()
            }

        if "items" in resolved:
            resolved["items"] = self._resolve_schema(resolved["items"])

        return resolved

    def _openapi_path_to_regex(self, path: str) -> re.Pattern:
        pattern = re.sub(r"\{([^}]+)\}", r"(?P<\1>[^/]+)", path)
        return re.compile(f"^{pattern}$")

    def _match_path(self, path: str) -> Optional[tuple]:
        paths = self.cached_spec.get("paths", {})

        for pattern in paths.keys():
            regex = self._openapi_path_to_regex(pattern)
            match = regex.match(path)
            if match:
                return (pattern, match.groupdict())

        return None

    def _validate_required_fields(self, schema: Dict[str, Any], data: Dict[str, Any]) -> List[Dict[str, Any]]:
        violations = []
        required = schema.get("required", [])
        properties = schema.get("properties", {})

        for field in required:
            if field not in data or data[field] is None:
                violations.append({
                    "type": "INVALID_BODY",
                    "field": field,
                    "message": f"'{field}' is a required property",
                    "severity": 50,
                })

        for field, value in data.items():
            if field in properties:
                field_schema = properties[field]
                field_type = field_schema.get("type")

                if field_type == "string" and not isinstance(value, str):
                    violations.append({
                        "type": "INVALID_BODY",
                        "field": field,
                        "message": f"'{field}' must be a string",
                        "severity": 50,
                    })
                elif field_type == "integer" and not isinstance(value, int):
                    violations.append({
                        "type": "INVALID_BODY",
                        "field": field,
                        "message": f"'{field}' must be an integer",
                        "severity": 50,
                    })
                elif field_type == "boolean" and not isinstance(value, bool):
                    violations.append({
                        "type": "INVALID_BODY",
                        "field": field,
                        "message": f"'{field}' must be a boolean",
                        "severity": 50,
                    })

                max_length = field_schema.get("maxLength")
                if max_length and isinstance(value, str) and len(value) > max_length:
                    violations.append({
                        "type": "INVALID_BODY",
                        "field": field,
                        "message": f"'{field}' must not exceed {max_length} characters",
                        "severity": 50,
                    })

        return violations

    def _validate_query_params(self, operation: Dict[str, Any], query: Dict[str, str]) -> List[Dict[str, Any]]:
        violations = []
        params = operation.get("parameters", [])

        for param in params:
            if param.get("in") != "query":
                continue

            param_name = param.get("name")
            required = param.get("required", False)
            schema = param.get("schema", {})

            if required and (param_name not in query or query[param_name] == ""):
                violations.append({
                    "type": "MISSING_PARAM",
                    "field": param_name,
                    "message": f"Query parameter '{param_name}' is required",
                    "severity": 60,
                })

            if param_name in query:
                value = query[param_name]
                param_type = schema.get("type", "string")

                if param_type == "integer":
                    if not value.isdigit():
                        violations.append({
                            "type": "INVALID_PARAM",
                            "field": param_name,
                            "message": f"Query parameter '{param_name}' must be an integer",
                            "severity": 60,
                        })

        return violations

    def validate(
        self,
        method: str,
        path: str,
        headers: Dict[str, str],
        query: Dict[str, str],
        body: Optional[Any] = None,
    ) -> Optional[Dict[str, Any]]:
        self._ensure_fresh()
        if not self.cached_spec:
            return None

        result = {
            "valid": True,
            "route_matched": False,
            "violations": [],
        }

        normalized_method = method.lower()

        match = self._match_path(path)
        if not match:
            result["valid"] = False
            result["route_matched"] = False
            result["violations"].append(
                {
                    "type": "UNKNOWN_ROUTE",
                    "message": "No route matched in spec",
                    "severity": 80,
                }
            )
            return result

        matched_pattern, path_params = match
        path_item = self.cached_spec["paths"][matched_pattern]

        result["route_matched"] = True
        result["matched_path"] = matched_pattern

        operation = path_item.get(normalized_method)
        if not operation:
            result["valid"] = False
            result["violations"].append(
                {
                    "type": "UNKNOWN_ROUTE",
                    "message": f"Method {method.upper()} not allowed for path {matched_pattern}",
                    "severity": 80,
                }
            )
            return result

        result["violations"].extend(self._validate_query_params(operation, query))

        params = operation.get("parameters", [])
        for param in params:
            if param.get("in") != "path":
                continue
            param_name = param.get("name")
            schema = param.get("schema", {})
            param_type = schema.get("type", "string")

            if param_name in path_params:
                value = path_params[param_name]
                if param_type == "integer" and not value.isdigit():
                    result["valid"] = False
                    result["violations"].append({
                        "type": "INVALID_PATH_PARAM",
                        "field": param_name,
                        "message": f"Path parameter '{param_name}' must be an integer, got: {value}",
                        "severity": 60,
                    })

        request_body = operation.get("requestBody")
        if request_body is not None:
            content = request_body.get("content", {})
            json_content = content.get("application/json", {})
            form_content = content.get("application/x-www-form-urlencoded", {})

            if json_content or form_content:
                parsed_body = {}

                if json_content:
                    if body:
                        try:
                            parsed_body = json.loads(body) if isinstance(body, str) else body
                        except json.JSONDecodeError as e:
                            result["valid"] = False
                            result["violations"].append({
                                "type": "TYPE_MISMATCH",
                                "message": f"Invalid JSON body: {e}",
                                "severity": 30,
                            })
                            return result
                elif form_content and body:
                    try:
                        parsed_body = dict(urllib.parse.parse_qsl(body)) if isinstance(body, str) else (body or {})
                    except Exception:
                        pass

                schema = json_content.get("schema") or form_content.get("schema")
                if schema:
                    resolved_schema = self._resolve_schema(schema)

                    if jsonschema:
                        try:
                            validator = jsonschema.Draft7Validator(resolved_schema)
                            errors = list(validator.iter_errors(parsed_body))

                            if errors:
                                result["valid"] = False
                                for error in errors:
                                    field_path = ".".join(str(p) for p in error.path)
                                    result["violations"].append({
                                        "type": "INVALID_BODY",
                                        "field": field_path,
                                        "message": error.message,
                                        "severity": 50,
                                    })
                        except Exception as e:
                            result["valid"] = False
                            result["violations"].append({
                                "type": "TYPE_MISMATCH",
                                "message": f"Body validation error: {e}",
                                "severity": 30,
                            })
                    else:
                        violations = self._validate_required_fields(resolved_schema, parsed_body)
                        if violations:
                            result["valid"] = False
                            result["violations"].extend(violations)
                else:
                    result["valid"] = False
                    result["violations"].append({
                        "type": "INVALID_BODY",
                        "message": "No schema defined for request body",
                        "severity": 50,
                    })

        return result