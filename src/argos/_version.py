"""Single source of truth for the SDK version.

`pyproject.toml` reads this file via Hatch, and every outgoing request
advertises it in the ``User-Agent`` header. Keep it in sync with
``CHANGELOG.md``.
"""

__version__ = "1.4.0"
