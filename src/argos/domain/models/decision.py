"""Decision model with normalised verdict."""

from dataclasses import dataclass


class InvalidVerdictError(ValueError):
    """Raised when an invalid verdict is supplied."""


@dataclass
class Decision:
    """A security decision returned by the Argos engine."""

    VERDICT_ALLOW = "allow"
    VERDICT_BLOCK = "block"
    VERDICT_PENDING = "pending"
    _VALID = frozenset({"allow", "block", "pending"})

    verdict: str
    reason: str = ""

    def __post_init__(self) -> None:
        normalized = self.verdict.lower()
        if normalized not in self._VALID:
            raise InvalidVerdictError(
                f"Invalid verdict '{self.verdict}'. Must be one of: {self._VALID}"
            )
        object.__setattr__(self, "verdict", normalized)

    @property
    def is_allowed(self) -> bool:
        return self.verdict == "allow"

    @property
    def is_blocked(self) -> bool:
        return self.verdict == "block"

    @property
    def is_pending(self) -> bool:
        return self.verdict == "pending"

    def to_dict(self) -> dict:
        return {"verdict": self.verdict, "reason": self.reason}

    def __repr__(self) -> str:
        return f"Decision(verdict={self.verdict}, reason={self.reason})"
