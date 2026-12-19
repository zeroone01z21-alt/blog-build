"""Which blog languages are kept out of search engines.

Single source: ``params.noindexLanguages`` in hugo.toml (the templates read the
same key). Gates and tools import this instead of re-deciding, so the pages,
the sitemaps, the RSS check and IndexNow cannot disagree about a language.

Parsed with a regex on purpose: CI and the local machine do not share a Python
with ``tomllib`` (3.11+), and one list literal is all that is needed.
"""
from __future__ import annotations

import re
from pathlib import Path

HUGO_TOML = Path(__file__).resolve().parent.parent / "hugo.toml"
ALL_LANGUAGES = ("en", "ar")


def noindex_languages(path: Path = HUGO_TOML) -> tuple[str, ...]:
    text = path.read_text(encoding="utf-8")
    match = re.search(r"^\s*noindexLanguages\s*=\s*\[([^\]]*)\]", text, re.M)
    if not match:
        return ()
    found = re.findall(r"""['"]([a-z]{2})['"]""", match.group(1))
    return tuple(lang for lang in ALL_LANGUAGES if lang in found)


def indexed_languages(path: Path = HUGO_TOML) -> tuple[str, ...]:
    """Languages that keep a sitemap, RSS parity and IndexNow pings."""
    blocked = noindex_languages(path)
    return tuple(lang for lang in ALL_LANGUAGES if lang not in blocked)


def direct_articles(path: Path = HUGO_TOML) -> tuple[str, ...]:
    """Slugs served ALSO at https://zero2one.sa/ar/<slug>/ and indexed there.

    Source: ``params.directArticles`` in hugo.toml. Explicit list on purpose:
    a date cut-off would silently promote any newer article (the SEO lead
    chose exactly three on 2026-12-19).
    """
    text = path.read_text(encoding="utf-8")
    match = re.search(r"^\s*directArticles\s*=\s*\[([^\]]*)\]", text, re.M)
    if not match:
        return ()
    found = re.findall(r"""['"]([a-z0-9][a-z0-9-]*)['"]""", match.group(1))
    return tuple(dict.fromkeys(found))


if __name__ == "__main__":
    # `python3 tools/indexing_policy.py direct-paths` -> one site path per line
    import sys

    if sys.argv[1:] == ["direct-paths"]:
        for slug in direct_articles():
            print(f"ar/{slug}")
        raise SystemExit(0)
    raise SystemExit("usage: indexing_policy.py direct-paths")
