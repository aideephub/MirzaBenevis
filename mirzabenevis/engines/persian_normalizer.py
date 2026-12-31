# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Optional, conservative deterministic Persian ZWNJ & orthography normalizer (OFF by default).

Only operates on already space-separated prefixes/suffixes so standalone words like
«تنها», «انتها», «بها», «می» are NEVER split.
"""

from __future__ import annotations

import re

_ZWNJ = "\u200c"

# Only join when separated by an actual space (never split inside a single word like «تنها»)
_RE_MI_PREFIX = re.compile(r"(^|[\s«(])(می|نمی)\s+(?=[\u0600-\u06FF])")
_RE_PLURAL_HA = re.compile(r"([\u0600-\u06FF])\s+(ها|های|هایی|هایش|هایم|هایت|هایمان|هایتان|هایشان)(?=$|[\s،.؟!؛:»)])")
_RE_SILENT_HE_SUFFIX = re.compile(r"(ه)\s+(ای|ام|اش|اند|ایم|اید)(?=$|[\s،.؟!؛:»)])")
_RE_TAR_SUFFIX = re.compile(r"([\u0600-\u06FF])\s+(تر|ترین)(?=$|[\s،.؟!؛:»)])")
_RE_SPACE_BEFORE_PUNCT = re.compile(r"\s+([،.؟!؛:])")
_RE_MULTI_SPACE = re.compile(r"[ \t]{2,}")


def normalize_persian_zwnj(text: str) -> str:
    """Conservatively normalize Arabic yeh/kaf, space-separated Persian ZWNJ affixes, and punctuation spacing."""
    if not text or not text.strip():
        return text

    out = text.replace("ي", "ی").replace("ك", "ک").replace("ة", "ه")
    out = _RE_MI_PREFIX.sub(r"\1\2" + _ZWNJ, out)
    out = _RE_PLURAL_HA.sub(r"\1" + _ZWNJ + r"\2", out)
    out = _RE_SILENT_HE_SUFFIX.sub(r"\1" + _ZWNJ + r"\2", out)
    out = _RE_TAR_SUFFIX.sub(r"\1" + _ZWNJ + r"\2", out)
    out = _RE_SPACE_BEFORE_PUNCT.sub(r"\1", out)
    out = _RE_MULTI_SPACE.sub(" ", out)
    return out.strip()
