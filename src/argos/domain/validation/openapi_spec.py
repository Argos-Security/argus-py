"""Parsed OpenAPI document — built once from the raw envelope, consumed
by the pure [[OpenApiValidator]]."""

import json
import re
from dataclasses import dataclass
from typing import Any, Optional


@dataclass
class CompiledPath:
    template: str
    pattern: re.Pattern
    operations: dict[str, dict]


class OpenApiSpec:
    """Parsed OpenAPI document."""

    def __init__(self, raw_doc: dict[str, Any], paths: list[CompiledPath]):
        self.raw = raw_doc
        self.paths = paths

    @classmethod
    def parse(cls, raw: Optional[str]) -> Optional["OpenApiSpec"]:
        """Parse the raw OpenAPI JSON. Returns None for empty/malformed."""
        if not raw or not raw.strip():
            return None
        try:
            doc = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return None
        if not isinstance(doc, dict):
            return None

        paths_obj = doc.get("paths", {})
        if not isinstance(paths_obj, dict):
            return cls(doc, [])

        compiled: list[CompiledPath] = []
        for template, item in paths_obj.items():
            if not isinstance(item, dict):
                continue
            ops = {k.lower(): v for k, v in item.items() if isinstance(v, dict)}
            compiled.append(
                CompiledPath(
                    template=template,
                    pattern=_template_to_regex(template),
                    operations=ops,
                )
            )
        return cls(doc, compiled)

    def resolve_ref(self, ref: str) -> Optional[dict]:
        """`#/components/schemas/X` → resolved dict, or None."""
        if not ref.startswith("#/"):
            return None
        parts = ref[2:].split("/")
        current: Any = self.raw
        for part in parts:
            if isinstance(current, dict):
                current = current.get(part)
            else:
                return None
        return current


def _template_to_regex(template: str) -> re.Pattern:
    pattern = re.sub(r"\{([^}]+)\}", r"(?P<\1>[^/]+)", template)
    return re.compile(f"^{pattern}$")
