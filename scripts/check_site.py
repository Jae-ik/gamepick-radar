#!/usr/bin/env python3
"""빌드 결과 검사.

1) 내부 링크·사이트맵이 실제 파일을 가리키는지
2) 모든 페이지에 필수 메타태그(제목·설명·캐노니컬·검색엔진 확인·OG)가 있는지
3) JSON-LD가 문법에 맞고 페이지 종류에 맞는 스키마를 담고 있는지
4) 게임 상세 페이지 본문이 충분히 긴지(얇은 콘텐츠 방지)
를 확인한다. 실패하면 0이 아닌 코드로 끝나 GitHub Actions가 멈춘다.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DIST = BASE / "dist"

SKIP_PREFIXES = ("http://", "https://", "mailto:", "tel:", "#", "data:", "javascript:")
GOOGLE_VERIFICATION = "X1gwCTF0TgnDDnQj1u7EXN8dOGTLFvJS7SaFJPbRnx8"

MIN_DETAIL_CHARS = 500      # 이보다 짧으면 실패
TARGET_DETAIL_CHARS = 600   # 이보다 짧으면 경고
MAX_TITLE_CHARS = 80


def text_of(fragment: str) -> str:
    body = re.sub(r"<script.*?</script>", " ", fragment, flags=re.S)
    body = re.sub(r"<style.*?</style>", " ", body, flags=re.S)
    body = re.sub(r"<[^>]+>", " ", body)
    body = re.sub(r"&[a-zA-Z#0-9]+;", " ", body)
    return re.sub(r"\s+", " ", body).strip()


def main() -> int:
    if not DIST.exists():
        print("[check] dist/가 없습니다. 먼저 build.py를 실행하세요.")
        return 1

    errors: list[str] = []
    warnings: list[str] = []

    missing: list[tuple[str, str]] = []
    html_files = sorted(DIST.rglob("*.html"))
    for page in html_files:
        text = page.read_text(encoding="utf-8")
        rel = str(page.relative_to(DIST))

        for attr in re.findall(r'(?:href|src)="([^"]+)"', text):
            if attr.startswith(SKIP_PREFIXES):
                continue
            target = (page.parent / attr.split("#")[0].split("?")[0]).resolve()
            if not target.exists():
                missing.append((rel, attr))

        # ---- 필수 메타태그
        title = re.search(r"<title>(.*?)</title>", text)
        if not title or not title.group(1).strip():
            errors.append(f"[meta] {rel}: <title> 없음")
        elif len(title.group(1)) > MAX_TITLE_CHARS:
            warnings.append(f"[meta] {rel}: 제목 {len(title.group(1))}자 (권장 {MAX_TITLE_CHARS}자 이하)")

        desc = re.search(r'<meta name="description" content="([^"]*)"', text)
        if not desc or (rel != "404.html" and len(desc.group(1)) < 50):
            errors.append(f"[meta] {rel}: description이 없거나 너무 짧음")

        for needle, label in (
            ('<link rel="canonical" href="https://', "canonical"),
            ('<meta name="robots" content="', "robots"),
            ('<meta property="og:title"', "og:title"),
            ('<meta property="og:description"', "og:description"),
            ('<meta property="og:url"', "og:url"),
        ):
            if needle not in text:
                errors.append(f"[meta] {rel}: {label} 없음")

        if rel != "404.html" and GOOGLE_VERIFICATION not in text:
            errors.append(f"[meta] {rel}: 구글 서치콘솔 확인 메타태그 누락")

        # ---- JSON-LD
        blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', text, re.S)
        types: set[str] = set()
        for block in blocks:
            try:
                data = json.loads(block.replace("<\\/", "</"))
            except json.JSONDecodeError as exc:
                errors.append(f"[jsonld] {rel}: 파싱 실패 - {exc}")
                continue
            nodes = data.get("@graph") if isinstance(data, dict) and "@graph" in data else [data]
            for node in nodes if isinstance(nodes, list) else [nodes]:
                if isinstance(node, dict) and node.get("@type"):
                    types.add(node["@type"])

        if rel.startswith("games/") and rel.endswith(".html"):
            for required in ("BreadcrumbList", "FAQPage"):
                if required not in types:
                    errors.append(f"[jsonld] {rel}: {required} 없음")
            if not types & {"VideoGame", "Product", "WebPage"}:
                errors.append(f"[jsonld] {rel}: 게임 스키마(VideoGame/Product/WebPage) 없음")

            main_part = re.search(r'<main id="main">(.*?)</main>', text, re.S)
            body = text_of(main_part.group(1) if main_part else "")
            if len(body) < MIN_DETAIL_CHARS:
                errors.append(f"[content] {rel}: 본문 {len(body)}자 (최소 {MIN_DETAIL_CHARS}자)")
            elif len(body) < TARGET_DETAIL_CHARS:
                warnings.append(f"[content] {rel}: 본문 {len(body)}자 (권장 {TARGET_DETAIL_CHARS}자 이상)")
        elif rel == "index.html":
            if not {"WebSite", "FAQPage"} <= types:
                errors.append(f"[jsonld] {rel}: WebSite/FAQPage 스키마 없음")
        elif rel == "guide.html":
            if "HowTo" not in types:
                errors.append(f"[jsonld] {rel}: HowTo 스키마 없음")

    # ---- 중복 제목
    titles: dict[str, list[str]] = {}
    for page in html_files:
        found = re.search(r"<title>(.*?)</title>", page.read_text(encoding="utf-8"))
        if found:
            titles.setdefault(found.group(1).strip(), []).append(str(page.relative_to(DIST)))
    for title, pages in titles.items():
        if len(pages) > 1:
            errors.append(f"[meta] 제목 중복: {pages} — {title}")

    # ---- 사이트맵
    sitemap = DIST / "sitemap.xml"
    cfg = json.loads((BASE / "site.config.json").read_text(encoding="utf-8"))
    base = cfg.get("base_url", "").rstrip("/")
    if sitemap.exists():
        for loc in re.findall(r"<loc>([^<]+)</loc>", sitemap.read_text(encoding="utf-8")):
            path = loc[len(base):] if base and loc.startswith(base) else re.sub(r"^https?://[^/]+", "", loc)
            rel = "index.html" if path in ("", "/") else path.lstrip("/")
            if not (DIST / rel).exists():
                errors.append(f"[sitemap] 파일 없음: {loc}")
    else:
        errors.append("[sitemap] sitemap.xml 없음")

    for page, attr in missing:
        errors.append(f"[link] {page} -> {attr}")

    for message in warnings:
        print(message)
    for message in errors:
        print(message)

    if errors:
        print(f"[check] 실패: 오류 {len(errors)}건, 경고 {len(warnings)}건")
        return 1

    print(f"[check] OK: HTML {len(html_files)}개, 내부 링크·메타·JSON-LD·본문 길이 이상 없음")
    return 0


if __name__ == "__main__":
    sys.exit(main())
