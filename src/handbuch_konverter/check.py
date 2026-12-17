"""Qualitätsprüfung einer konvertierten Version: python -m handbuch_konverter.check <Ordner>"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from .sectioning import estimate_tokens

_LINK = re.compile(r"(?<!!)\[[^\]]*\]\(([^)#\s]+\.md)(?:#[^)]*)?\)")
_IMG = re.compile(r"!\[[^\]]*\]\(assets/([^)]+)\)")
_TABLE_SEP = re.compile(r"^\|\s*:?-{3,}", re.MULTILINE)


def check_version(version_dir: Path, max_tokens: int = 8000) -> dict:
    vdir = Path(version_dir)
    files = sorted(p for p in vdir.glob("*.md") if not p.name.endswith("_00_Index.md"))
    r = {"files": len(files), "largest_tokens": 0, "oversized": [], "tables": 0, "images": 0,
         "images_without_description": [], "broken_links": [], "missing_summaries": []}
    for f in files:
        text = f.read_text(encoding="utf-8")
        tokens = estimate_tokens(text)
        r["largest_tokens"] = max(r["largest_tokens"], tokens)
        if tokens > max_tokens:
            r["oversized"].append(f.name)
        r["tables"] += len(_TABLE_SEP.findall(text))
        if "(Zusammenfassung fehlt)" in text.split("\n---\n", 1)[0]:
            r["missing_summaries"].append(f.name)
        for target in _LINK.findall(text):
            if not (vdir / target).exists():
                r["broken_links"].append(f"{f.name} → {target}")
        lines = text.split("\n")
        for i, line in enumerate(lines):
            for name in _IMG.findall(line):
                r["images"] += 1
                following = "\n".join(lines[i + 1:i + 4])
                if "**Bildbeschreibung:**" not in following:
                    r["images_without_description"].append(f"{f.name}: {name}")
    return r


def main() -> None:
    if len(sys.argv) != 2:
        print("Aufruf: python -m handbuch_konverter.check <Versionsordner>")
        sys.exit(2)
    print(json.dumps(check_version(Path(sys.argv[1])), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
