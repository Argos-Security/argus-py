import json
import logging
import re
import time
import urllib.request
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
        self.ttl: float = 3600.0  # 1 hour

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
                # Postpone next refresh by 5 minutes
                self.last_fetch = time.time() - self.ttl + 300.0

    def _openapi_path_to_regex(self, path: str) -> re.Pattern:
        # Convert {id} to ([^/]+)
        pattern = re.sub(r"\{([^}]+)\}", r"([^/]+)", path)
        return re.compile(f"^{pattern}$")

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
        paths = self.cached_spec.get("paths", {})

        matched_pattern = None
        path_item = None

        # Route matching
        for pattern in paths.keys():
            regex = self._openapi_path_to_regex(pattern)
            if regex.match(path):
                matched_pattern = pattern
                path_item = paths[pattern]
                break

        if not matched_pattern or not path_item:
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

        # Body validation
        if body and "requestBody" in operation:
            content = operation["requestBody"].get("content", {})
            json_content = content.get("application/json", {})
            schema = json_content.get("schema")

            if schema and jsonschema:
                try:
                    parsed_body = (
                        json.loads(body) if isinstance(body, str) else body
                    )
                    validator = jsonschema.Draft7Validator(schema)
                    errors = sorted(validator.iter_errors(parsed_body), key=lambda e: e.path)

                    if errors:
                        result["valid"] = False
                        for error in errors:
                            field_path = ".".join(str(p) for p in error.path)
                            result["violations"].append(
                                {
                                    "type": "INVALID_BODY",
                                    "field": field_path,
                                    "message": error.message,
                                    "severity": 50,
                                }
                            )
                except Exception as e:
                    result["valid"] = False
                    result["violations"].append(
                        {
                            "type": "TYPE_MISMATCH",
                            "message": f"Body validation error: {e}",
                            "severity": 30,
                        }
                    )
            elif schema and not jsonschema:
                logger.warning(
                    "[Argos-SDK] jsonschema package is missing. Schema validation skipped."
                )

        return result
