#!/usr/bin/env python3
"""빌드 결과 검사: 내부 링크·사이트맵이 실제 파일을 가리키는지 확인한다."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DIST = BASE / "dist"

SKIP_PREFIXES = ("http://", "https://", "mailto:", "tel:", "#", "data:", "javascript:")


def main() -> int:
    if not DIST.exists():
        print("[check] dist/가 없습니다. 먼저 build.py를 실행하세요.")
        return 1

    missing: list[tuple[str, str]] = []
    html_files = sorted(DIST.rglob("*.html"))
    for page in html_files:
        text = page.read_text(encoding="utf-8")
        for attr in re.findall(r'(?:href|src)="([^"]+)"', text):
            if attr.startswith(SKIP_PREFIXES):
                continue
            target = (page.parent / attr.split("#")[0].split("?")[0]).resolve()
            if not target.exists():
                missing.append((str(page.relative_to(DIST)), attr))

    sitemap_errors = []
    sitemap = DIST / "sitemap.xml"
    cfg = json.loads((BASE / "site.config.json").read_text(encoding="utf-8"))
    base = cfg.get("base_url", "").rstrip("/")
    if sitemap.exists():
        for loc in re.findall(r"<loc>([^<]+)</loc>", sitemap.read_text(encoding="utf-8")):
            path = loc[len(base):] if base and loc.startswith(base) else re.sub(r"^https?://[^/]+", "", loc)
            rel = "index.html" if path in ("", "/") else path.lstrip("/")
            if not (DIST / rel).exists():
                sitemap_errors.append(loc)

    if missing or sitemap_errors:
        for page, attr in missing:
            print(f"[missing] {page} -> {attr}")
        for loc in sitemap_errors:
            print(f"[sitemap] 파일 없음: {loc}")
        return 1

    print(f"[check] OK: HTML {len(html_files)}개, 내부 링크·사이트맵 이상 없음")
    return 0


if __name__ == "__main__":
    sys.exit(main())
