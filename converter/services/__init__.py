"""Business logic for the converter app.

Public helpers:

* :func:`convert_text`      — convert a string, applying DB overrides first.
* :func:`build_override_map`— build the override lookup from the database.
* :func:`transliterate`     — the pure engine (no database involved).
"""

from .conversion_service import build_override_map, convert_text
from .transliterator import transliterate

__all__ = ["convert_text", "build_override_map", "transliterate"]
