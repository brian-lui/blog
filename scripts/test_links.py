#!/usr/bin/env python3
"""Check that every local link and asset reference in the site's HTML resolves.

Run from the repository root with:  python -m unittest scripts/test_links.py
"""

from __future__ import annotations

import subprocess
import unittest
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parents[1]
LINK_ATTRS = {"href", "src"}


def site_files() -> set[str]:
    """Paths the live site serves: tracked files plus new, non-ignored ones.

    Uses git's spelling of each path, because GitHub Pages is case-sensitive
    even when the local filesystem (Windows) is not.
    """
    out = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        encoding="utf-8",
    ).stdout
    return {p for p in out.split("\0") if p and (ROOT / p).exists()}


class LinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[int, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for name, value in attrs:
            if name in LINK_ATTRS and value:
                self.links.append((self.getpos()[0], value.strip()))

    handle_startendtag = handle_starttag


def resolve(page: str, ref: str) -> str | None:
    """Site-relative path that `ref` on `page` points to, or None if not local."""
    parts = urlsplit(ref)
    if parts.scheme or parts.netloc:
        return None
    path = unquote(parts.path)
    if not path:
        return None  # same-page fragment or query string

    base = PurePosixPath() if path.startswith("/") else PurePosixPath(page).parent
    segments: list[str] = []
    for segment in (base / path.lstrip("/")).parts:
        if segment == "..":
            if not segments:
                return f"<outside the site: {ref}>"
            segments.pop()
        elif segment != ".":
            segments.append(segment)

    target = "/".join(segments)
    if not target or path.endswith("/"):
        target = f"{target}/index.html".lstrip("/")
    return target


def broken_links() -> list[str]:
    files = site_files()
    broken = []
    for page in sorted(f for f in files if f.lower().endswith(".html")):
        parser = LinkParser()
        parser.feed((ROOT / page).read_text(encoding="utf-8", errors="replace"))
        for line, ref in parser.links:
            target = resolve(page, ref)
            if target is not None and target not in files:
                broken.append(f"{page}:{line}: {ref!r} -> {target} (missing)")
    return broken


class LocalLinksTest(unittest.TestCase):
    def test_local_links_resolve(self) -> None:
        broken = broken_links()
        self.assertEqual(
            [], broken, f"{len(broken)} broken local link(s):\n" + "\n".join(broken)
        )


if __name__ == "__main__":
    unittest.main()
