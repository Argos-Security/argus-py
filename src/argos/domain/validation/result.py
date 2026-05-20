"""Spec validation result types."""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class SdkValidationViolation:
    type:     str
    field:    Optional[str]
    message:  str
    severity: int

    def to_dict(self) -> dict:
        d = {"type": self.type, "message": self.message, "severity": self.severity}
        if self.field is not None:
            d["field"] = self.field
        return d


@dataclass
class SdkValidationResult:
    valid:         bool
    route_matched: bool
    matched_path:  Optional[str] = None
    violations:    list[SdkValidationViolation] = field(default_factory=list)

    def to_dict(self) -> dict:
        d = {
            "valid":         self.valid,
            "route_matched": self.route_matched,
            "violations":    [v.to_dict() for v in self.violations],
        }
        if self.matched_path is not None:
            d["matched_path"] = self.matched_path
        return d
