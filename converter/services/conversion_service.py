"""Thin service layer between the views and the pure transliteration engine.

Keeping this here means views never import the engine directly and never build
the override map themselves — they just call :func:`convert_text`.
"""

from typing import Dict, Tuple

from .transliterator import hira_to_kata, kata_to_hira, transliterate


def build_override_map() -> Dict[str, Tuple[str, str]]:
    """Return ``{lowercased_source: (hiragana, katakana)}`` from the DB.

    Only active overrides are included. Because :class:`PhraseOverride` is
    ordered by descending priority, iterating in reverse lets higher-priority
    rows overwrite lower-priority ones with the same source text. If an
    override supplies only one script, the other is derived automatically.
    """
    # Imported here to avoid a circular import at module load time.
    from ..models import PhraseOverride

    overrides: Dict[str, Tuple[str, str]] = {}
    for ov in PhraseOverride.objects.filter(is_active=True).order_by("priority"):
        hira = ov.hiragana_override or kata_to_hira(ov.katakana_override)
        kata = ov.katakana_override or hira_to_kata(ov.hiragana_override)
        overrides[ov.source_text.strip().lower()] = (hira, kata)
    return overrides


def convert_text(text: str) -> Dict[str, str]:
    """Convert ``text``, applying database overrides first.

    Returns the same dict shape as :func:`transliterate`
    (``hiragana`` / ``katakana`` / ``source_type``).
    """
    return transliterate(text, overrides=build_override_map())
