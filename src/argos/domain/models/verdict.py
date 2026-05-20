"""Normalized verdict constants."""


class Verdict:
    ALLOW   = "ALLOW"
    BLOCK   = "BLOCK"
    PENDING = "PENDING"
    FLAG    = "FLAG"

    @staticmethod
    def is_block(raw: object) -> bool:
        return bool(raw) and str(raw).upper() == "BLOCK"
