#!/usr/bin/env python3
"""겜픽 레이더 - 정적 사이트 빌더.

data/deals.json(진행 중·예정)과 data/history.json(종료 기록)을 읽어
templates/ + static/ 로 dist/ 를 만든다. 외부 패키지 없이 표준 라이브러리만 쓴다.

사용법:
    python3 scripts/build.py [--dist dist]
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

import content_ko as content

BASE = Path(__file__).resolve().parent.parent
TEMPLATES = BASE / "templates"
STATIC = BASE / "static"
DATA = BASE / "data"
KST = timezone(timedelta(hours=9))

WEEKDAYS = ["월", "화", "수", "목", "금", "토", "일"]


# --------------------------------------------------------------------------- #
# basic helpers
# --------------------------------------------------------------------------- #
def load_json(path: Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def esc(value) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt.astimezone(KST)


def fmt_dt(value: str | None, year: bool = False) -> str:
    dt = parse_dt(value)
    if not dt:
        return "미확인"
    label = f"{dt.month}월 {dt.day}일 ({WEEKDAYS[dt.weekday()]}) {dt.hour:02d}:{dt.minute:02d}"
    if year:
        label = f"{dt.year}년 " + label
    return label


def fmt_date(value: str | None, year: bool = False) -> str:
    dt = parse_dt(value)
    if not dt:
        return "미확인"
    label = f"{dt.month}월 {dt.day}일 ({WEEKDAYS[dt.weekday()]})"
    return f"{dt.year}년 {label}" if year else label


def fmt_full(value: str | None) -> str:
    dt = parse_dt(value)
    if not dt:
        return "미확인"
    return f"{dt.year}년 {dt.month}월 {dt.day}일 {dt.hour:02d}:{dt.minute:02d} (KST)"


def won(value) -> str:
    if not isinstance(value, (int, float)) or value <= 0:
        return ""
    return f"₩{int(value):,}"


def clip(text: str, limit: int = 155) -> str:
    """검색 결과에 잘리지 않도록 문장 경계에서 자른다."""
    body = re.sub(r"\s+", " ", text or "").strip()
    if len(body) <= limit:
        return body
    cut = body[:limit]
    for mark in ("다. ", ". ", " ", ","):
        idx = cut.rfind(mark)
        if idx > limit * 0.6:
            return cut[: idx + len(mark)].strip()
    return cut.strip()


def remaining_text(end_value: str | None) -> str:
    end = parse_dt(end_value)
    if not end:
        return "기간 확인"
    now = datetime.now(KST)
    diff = int((end - now).total_seconds())
    if diff <= 0:
        return "종료됨"
    days, hours = diff // 86400, (diff % 86400) // 3600
    minutes = (diff % 3600) // 60
    if days:
        return f"{days}일 {hours}시간 남음"
    if hours:
        return f"{hours}시간 {minutes}분 남음"
    return f"{minutes}분 남음"


HOME_FAQ_ITEMS: list[tuple[str, str]] = [
    (
        "에픽게임즈 무료 게임은 언제 바뀌나요?",
        "에픽게임즈 스토어의 주간 무료 배포는 보통 금요일 오전 1시(KST)에 다음 게임으로 바뀝니다. "
        "이 사이트는 같은 시각을 기준으로 기간을 표시하고, 새 배포가 열리면 자동 갱신에서 목록에 반영합니다.",
    ),
    (
        "무료로 받은 게임은 계속 내 계정에 남나요?",
        "에픽게임즈의 기간 한정 무료 게임은 기간 안에 받으면 계정에 영구 소장됩니다. "
        "스팀의 무료 소장 프로모션도 공식 페이지에 기간 내에 받으면 무료 소장이라고 안내됩니다. "
        "무료 주말처럼 기간에만 플레이할 수 있는 형태는 소장이 아닙니다.",
    ),
    (
        "한국 계정으로도 받을 수 있나요?",
        "이 사이트는 처음부터 한국(KR) 기준으로 데이터를 요청합니다. 에픽게임즈는 country=KR, "
        "스팀은 cc=kr로 확인한 항목만 싣습니다. 스토어 정책이나 게임별 지역 제한에 따라 받을 수 없는 경우가 있으니 "
        "공식 페이지 안내를 확인하세요.",
    ),
    (
        "왜 스팀 무료 주말은 보이지 않나요?",
        "스팀 무료 주말은 100% 할인(무료 소장)과 별개로 운영되어 공식 검색 결과에 같은 방식으로 잡히지 않습니다. "
        "이 사이트는 확인 가능한 100% 할인 항목만 게시하고, 확인되지 않은 항목은 넣지 않습니다.",
    ),
    (
        "무료 배포 일정은 어디서 확인하나요?",
        "이 페이지의 무료 배포 일정 표와 각 게임 상세 페이지에서 시작·종료 시각을 한국시간(KST)으로 볼 수 있습니다. "
        "마감 캘린더(.ics)를 휴대폰 캘린더에 추가하면 하루 전에 알림을 받을 수 있습니다.",
    ),
    (
        "정보가 실제 스토어와 다르면 어떻게 하나요?",
        "모든 페이지에 데이터 출처와 확인 시각이 표시되어 있습니다. 목록과 실제 스토어 화면이 다르면 문의 페이지의 이메일로 알려 주세요. "
        "확인 후 바로 수정하고, 가격과 기간은 항상 공식 스토어 안내를 우선합니다.",
    ),
]

STORE_LABEL = {"epic": "에픽게임즈", "steam": "스팀"}
STORE_CLASS = {"epic": "is-epic", "steam": "is-steam"}
KIND_LABEL = {"game": "게임", "dlc": "DLC", "mystery": "미스터리 예고"}


def status_badge(deal: dict) -> str:
    if deal["status"] == "upcoming":
        return '<span class="badge is-upcoming">예정</span>'
    return '<span class="badge is-free">무료</span>'


def store_badge(deal: dict) -> str:
    cls = STORE_CLASS.get(deal["source"], "")
    return f'<span class="badge {cls}">{esc(STORE_LABEL.get(deal["source"], deal["store_name"]))}</span>'


def kind_badge(deal: dict) -> str:
    kind = deal.get("kind", "game")
    if kind == "dlc":
        return f'<span class="badge is-dlc">{KIND_LABEL["dlc"]}</span>'
    if kind == "mystery":
        return f'<span class="badge">{KIND_LABEL["mystery"]}</span>'
    return ""


def korean_label(deal: dict) -> str:
    kor = deal.get("korean_support")
    if not kor:
        return "미확인"
    parts = []
    if kor.get("interface"):
        parts.append("인터페이스")
    if kor.get("subtitle"):
        parts.append("자막")
    if kor.get("voice"):
        parts.append("음성")
    return ("한국어 " + "·".join(parts)) if parts else "지원 안 함"


def period_text(deal: dict) -> str:
    start, end = deal.get("start_kst"), deal.get("end_kst")
    if start:
        return f"{fmt_dt(start)} ~ {fmt_dt(end)}"
    return f"{fmt_dt(end)}까지"


def card_summary(deal: dict) -> str:
    text = deal.get("summary_ko")
    if not text:
        desc = (deal.get("official_description") or "").strip()
        if desc and desc.lower() != (deal.get("title_original") or "").lower():
            text = desc
        else:
            text = (
                "공식 스토어에서 확인한 무료 배포입니다. "
                f"{period_text(deal)} 사이에 받으면 계정에 남습니다."
            )
    return text


def search_haystack(deal: dict) -> str:
    parts = [
        deal.get("title", ""),
        deal.get("title_original", ""),
        deal.get("store_name", ""),
        STORE_LABEL.get(deal["source"], ""),
        KIND_LABEL.get(deal.get("kind", "game"), ""),
        " ".join(deal.get("tags_ko") or []),
        deal.get("publisher") or "",
        deal.get("developer") or "",
        deal.get("summary_ko") or "",
    ]
    return re.sub(r"\s+", " ", " ".join(p for p in parts if p)).strip()


# --------------------------------------------------------------------------- #
# fragments
# --------------------------------------------------------------------------- #
def deal_card(deal: dict, prefix: str) -> str:
    art_class = "is-epic" if deal["source"] == "epic" else "is-steam"
    initials = re.sub(r"[^A-Za-z가-힣0-9 ]", "", deal["title"]).strip()[:2].upper() or "GR"
    flag = (
        '<span class="art-flag is-upcoming">예정</span>'
        if deal["status"] == "upcoming"
        else '<span class="art-flag">무료</span>'
    )
    price = won(deal.get("price_krw"))
    price_html = f'<span>정가 <s class="was">{esc(price)}</s></span>' if price else "<span>정가 미정</span>"
    start_note = (
        f"시작 {fmt_dt(deal['start_kst'])} · {fmt_dt(deal.get('end_kst'))} 마감"
        if deal.get("start_kst")
        else f"{fmt_dt(deal.get('end_kst'))} 마감"
    )
    detail_url = f"{prefix}games/{deal['slug']}.html"
    if deal["status"] == "upcoming":
        countdown_html = (
            f'<span class="countdown">{esc(fmt_dt(deal.get("start_kst")))} 공개</span>'
        )
    else:
        countdown_html = (
            f'<span class="countdown" data-countdown data-end="{esc(deal.get("end_kst"))}" '
            f'data-end-label="{esc(fmt_dt(deal.get("end_kst")))}">{esc(remaining_text(deal.get("end_kst")))}</span>'
        )
    return f"""      <article class="deal-card" data-card data-store="{esc(deal['source'])}" data-status="{esc(deal['status'])}" data-search="{esc(search_haystack(deal))}">
        <div class="deal-art {art_class}" aria-hidden="true">
          <span class="art-flag{' is-upcoming' if deal['status'] == 'upcoming' else ''}">{'예정' if deal['status'] == 'upcoming' else '무료'}</span>
          <span class="art-mark">{esc(initials)}</span>
          <span class="art-store">{esc(STORE_LABEL.get(deal['source'], ''))}</span>
        </div>
        <div class="deal-body">
          <div class="badges">
            {store_badge(deal)}
            {kind_badge(deal)}
            {status_badge(deal)}
          </div>
          <h3><a href="{detail_url}">{esc(deal['title'])}</a></h3>
          <p class="deal-summary">{esc(card_summary(deal))[:180]}</p>
          <div class="deal-facts">
            {price_html}
            <span>{esc(start_note)}</span>
          </div>
          <div class="deal-foot">
            {countdown_html}
            <a class="btn btn-primary" href="{esc(deal['official_url'])}" target="_blank" rel="noopener nofollow">공식 페이지 ↗</a>
          </div>
        </div>
      </article>"""


def archive_rows(history: list[dict], deals: list[dict] | None = None) -> str:
    if not history:
        upcoming_rows = []
        for deal in (deals or [])[:6]:
            upcoming_rows.append(
                '      <div class="related-item">'
                f'<a href="games/{esc(deal["slug"])}.html">{esc(deal["title"])}</a>'
                f'<span>{esc(STORE_LABEL.get(deal["source"], ""))} · {esc(fmt_dt(deal.get("end_kst")))} 종료 예정</span>'
                "</div>"
            )
        waiting = (
            '<div class="related-list">\n' + "\n".join(upcoming_rows) + "\n    </div>"
            if upcoming_rows
            else ""
        )
        return (
            '<div class="empty-state"><strong>아직 종료된 배포 기록이 없습니다.</strong>'
            "2026년 12월 7일부터 공식 데이터를 확인하기 시작했습니다. 아래 배포가 끝나면 이 페이지에 자동으로 기록됩니다.</div>"
            + waiting
        )
    rows = []
    for deal in history:
        price = won(deal.get("price_krw")) or "—"
        rows.append(
            "        <tr>"
            f'<td><a href="{esc(deal["official_url"])}" target="_blank" rel="noopener nofollow">{esc(deal["title"])}</a></td>'
            f"<td>{esc(STORE_LABEL.get(deal['source'], deal.get('store_name', '')))}</td>"
            f'<td class="num">{esc(fmt_dt(deal.get("end_kst"), year=True))}</td>'
            f'<td class="num">{esc(price)}</td>'
            "</tr>"
        )
    return (
        '<table class="archive-table">\n'
        "      <thead><tr><th>게임</th><th>스토어</th><th>종료 시각 (KST)</th><th>당시 정가</th></tr></thead>\n"
        "      <tbody>\n" + "\n".join(rows) + "\n      </tbody>\n    </table>"
    )


def recent_archive(history: list[dict]) -> str:
    if not history:
        return (
            '<div class="empty-state"><strong>아직 종료된 배포 기록이 없습니다.</strong>'
            "2026년 12월 7일부터 수집을 시작했습니다. 현재 진행 중인 배포가 끝나면 지난 기록에 자동으로 남습니다.</div>"
        )
    items = []
    for deal in history[:5]:
        price = won(deal.get("price_krw"))
        items.append(
            '      <div class="related-item">'
            f'<a href="{esc(deal["official_url"])}" target="_blank" rel="noopener nofollow">{esc(deal["title"])}</a>'
            f'<span>{esc(STORE_LABEL.get(deal["source"], ""))} · {esc(fmt_dt(deal.get("end_kst")))} 종료'
            + (f" · {esc(price)}" if price else "")
            + "</span></div>"
        )
    return '<div class="related-list">\n' + "\n".join(items) + "\n    </div>"


def paras(items: list[str], indent: str = "        ") -> str:
    return "\n".join(f"{indent}<p>{esc(item)}</p>" for item in items)


def bullets(items: list[str], indent: str = "          ") -> str:
    return "\n".join(f"{indent}<li>{esc(item)}</li>" for item in items)


def faq_html(items: list[tuple[str, str]]) -> str:
    return "\n".join(
        f'          <details><summary>{esc(q)}</summary><p>{esc(a)}</p></details>'
        for q, a in items
    )


def schedule_rows(deal: dict, price: str) -> str:
    rows: list[tuple[str, str]] = []
    if deal.get("start_kst"):
        rows.append(("시작", fmt_dt(deal["start_kst"], year=True)))
    rows.append(("종료", fmt_dt(deal.get("end_kst"), year=True)))
    span = content.duration_text(deal.get("start_kst"), deal.get("end_kst"))
    if span:
        rows.append(("무료 기간", f"약 {span}"))
    if deal.get("status") == "active":
        rows.append(("남은 시간", content.remaining_text(deal.get("end_kst"))))
    rows.append(("정가", price or "미정"))
    rows.append(("플랫폼", " · ".join(deal.get("platforms") or ["PC"])))
    if deal.get("release_date"):
        rows.append(("출시", deal["release_date"]))
    if deal.get("korean_support") is not None:
        rows.append(("한국어", korean_label(deal)))
    return "\n".join(
        f'            <tr><th scope="row">{esc(k)}</th><td>{esc(v)}</td></tr>'
        for k, v in rows
    )


def detail_sources(deal: dict) -> str:
    rows = [
        ("데이터 출처", deal.get("source_name") or ("에픽게임즈 스토어" if deal["source"] == "epic" else "스팀 스토어")),
        ("마지막 확인", fmt_full(deal.get("verified_at"))),
        ("공식 페이지", f'<a href="{esc(deal["official_url"])}" target="_blank" rel="noopener nofollow">{esc(deal["official_label"])} ↗</a>'),
        ("게임 유형", KIND_LABEL.get(deal.get("kind", "game"), "게임")),
    ]
    if deal.get("publisher"):
        rows.append(("배급/퍼블리셔", deal["publisher"]))
    if deal.get("developer") and deal.get("developer") != deal.get("publisher"):
        rows.append(("개발사", deal["developer"]))
    return "\n".join(
        f'          <div><dt>{esc(k)}</dt><dd>{v if k == "공식 페이지" else esc(v)}</dd></div>'
        for k, v in rows
    )


def detail_facts(deal: dict) -> str:
    price = won(deal.get("price_krw"))
    rows = []
    if deal.get("start_kst"):
        rows.append(("시작", fmt_dt(deal["start_kst"], year=True)))
    rows.append(("종료", fmt_dt(deal.get("end_kst"), year=True)))
    rows.append(("정가", price or "미정"))
    rows.append(("플랫폼", " · ".join(deal.get("platforms") or ["PC"])))
    if deal.get("release_date"):
        rows.append(("출시", deal["release_date"]))
    if deal["source"] == "steam":
        rows.append(("한국어", korean_label(deal)))
    if deal.get("base_game"):
        rows.append(("본편 필요", deal["base_game"]["name"]))
    return "\n".join(
        f"          <div><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>" for k, v in rows
    )


def detail_badges(deal: dict) -> str:
    return " ".join(
        [store_badge(deal), kind_badge(deal), status_badge(deal)]
    )


def detail_jsonld(cfg: dict, deal: dict, canonical: str, sections: dict) -> dict:
    base = cfg["base_url"].rstrip("/")
    price = won(deal.get("price_krw"))
    anchor = "#upcoming" if deal["status"] == "upcoming" else "#active"
    graph: list[dict] = [
        {
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "홈", "item": base + "/"},
                {
                    "@type": "ListItem",
                    "position": 2,
                    "name": "예정된 무료 배포" if deal["status"] == "upcoming" else "지금 무료 게임",
                    "item": base + "/" + anchor,
                },
                {"@type": "ListItem", "position": 3, "name": deal["title"], "item": canonical},
            ],
        }
    ]

    offers = {
        "@type": "Offer",
        "price": "0",
        "priceCurrency": "KRW",
        "availability": "https://schema.org/InStock",
        "url": deal["official_url"],
    }
    if deal.get("start_kst"):
        offers["validFrom"] = deal["start_kst"]
    if deal.get("end_kst"):
        offers["priceValidUntil"] = deal["end_kst"]

    desc = clip(" ".join(sections["intro"][:1]) or card_summary(deal), 300)
    genres = content.detect_genres(deal)

    if deal.get("kind") == "dlc":
        node: dict = {
            "@type": "Product",
            "name": deal["title"],
            "description": desc,
            "url": canonical,
            "category": "게임 추가 콘텐츠(DLC)",
            "offers": offers,
        }
        if deal.get("publisher"):
            node["brand"] = {"@type": "Brand", "name": deal["publisher"]}
        if deal.get("base_game"):
            node["isPartOf"] = {
                "@type": "VideoGame",
                "name": deal["base_game"]["name"],
                "url": deal["base_game"]["url"],
            }
    elif deal.get("kind") == "mystery":
        node = {
            "@type": "WebPage",
            "name": deal["title"],
            "url": canonical,
            "description": desc,
            "inLanguage": "ko",
            "isPartOf": {"@type": "WebSite", "name": cfg["site_name"], "url": base + "/"},
        }
    else:
        node = {
            "@type": "VideoGame",
            "name": deal["title"],
            "url": canonical,
            "description": desc,
            "applicationCategory": "GameApplication",
            "operatingSystem": ", ".join(deal.get("platforms") or ["PC"]),
            "inLanguage": "ko",
            "offers": offers,
        }
        if genres:
            node["genre"] = genres
        if deal.get("publisher"):
            node["publisher"] = {"@type": "Organization", "name": deal["publisher"]}
        if deal.get("developer"):
            node["author"] = {"@type": "Organization", "name": deal["developer"]}
    graph.append(node)

    if sections.get("faq"):
        graph.append(
            {
                "@type": "FAQPage",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": q,
                        "acceptedAnswer": {"@type": "Answer", "text": a},
                    }
                    for q, a in sections["faq"]
                ],
            }
        )
    return {"@context": "https://schema.org", "@graph": graph}


# --------------------------------------------------------------------------- #
# page rendering
# --------------------------------------------------------------------------- #
def render(template: str, context: dict) -> str:
    text = (TEMPLATES / template).read_text(encoding="utf-8")
    for key, value in context.items():
        text = text.replace("{{" + key + "}}", str(value))
    leftover = sorted(set(re.findall(r"\{\{([A-Z_]+)\}\}", text)))
    if leftover:
        raise SystemExit(f"[error] {template}: 채우지 않은 자리표시자 {leftover}")
    return text


def page_context(base_ctx: dict, path: str) -> dict:
    depth = path.count("/")
    ctx = dict(base_ctx)
    ctx["PREFIX"] = "../" * depth
    ctx["NAV_HOME"] = ' class="is-active"' if path == "index.html" else ""
    ctx["NAV_ARCHIVE"] = ' class="is-active"' if path == "archive.html" else ""
    ctx["NAV_GUIDE"] = ' class="is-active"' if path == "guide.html" else ""
    ctx["NAV_ABOUT"] = ' class="is-active"' if path in ("about.html", "privacy.html", "contact.html") else ""
    ctx["NAV_UPCOMING"] = ""
    return ctx


def write_page(dist: Path, path: str, html_text: str) -> None:
    out = dist / path
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html_text, encoding="utf-8")


def jsonld_script(obj: dict) -> str:
    payload = json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")
    return f'<script type="application/ld+json">{payload}</script>'


# --------------------------------------------------------------------------- #
# calendar (.ics)
# --------------------------------------------------------------------------- #
def ics_escape(text: str) -> str:
    return (
        str(text)
        .replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def ics_fold(line: str) -> str:
    """RFC 5545: 75 octets per line, continuation lines start with a space."""
    encoded = line.encode("utf-8")
    if len(encoded) <= 75:
        return line
    parts, current = [], b""
    for char in line:
        piece = char.encode("utf-8")
        if len(current) + len(piece) > 74:
            parts.append(current)
            current = piece
        else:
            current += piece
    parts.append(current)
    return "\r\n ".join(p.decode("utf-8") for p in parts)


def ics_datetime(value: str | None) -> str | None:
    dt = parse_dt(value)
    if not dt:
        return None
    return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def event_ics(deal: dict, dtstamp: str) -> str:
    start = ics_datetime(deal.get("start_kst"))
    end = ics_datetime(deal.get("end_kst"))
    if not end:
        return ""
    if not start or start >= end:
        start = end
    price = won(deal.get("price_krw")) or "정가 미정"
    desc = "\n".join(
        [
            f"{deal['store_name']} 무료 배포 | 정가 {price} | 마감 {fmt_dt(deal.get('end_kst'), year=True)} (KST)",
            f"공식 페이지: {deal['official_url']}",
            f"출처: {deal.get('source_name', '')} / 겜픽 레이더",
        ]
    )
    lines = [
        "BEGIN:VEVENT",
        f"UID:{ics_escape(deal['id'])}@gamepick-radar",
        f"DTSTAMP:{dtstamp}",
        f"DTSTART:{start}",
        f"DTEND:{end}",
        f"SUMMARY:{ics_escape('[무료] ' + deal['title'] + ' (' + STORE_LABEL.get(deal['source'], '') + ')')}",
        f"DESCRIPTION:{ics_escape(desc)}",
        f"URL:{deal['official_url']}",
        "TRANSP:TRANSPARENT",
        "BEGIN:VALARM",
        "TRIGGER:-PT24H",
        "ACTION:DISPLAY",
        f"DESCRIPTION:{ics_escape(deal['title'] + ' 무료 배포 마감 하루 전')}",
        "END:VALARM",
        "END:VEVENT",
    ]
    return "\r\n".join(ics_fold(line) for line in lines)


def calendar_ics(deals: list[dict], dtstamp: str, name: str) -> str:
    head = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:-//GamePick Radar//{name}//KO",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{ics_escape(name)}",
        "X-WR-TIMEZONE:Asia/Seoul",
    ]
    body = [event_ics(d, dtstamp) for d in deals]
    return "\r\n".join(head + [b for b in body if b] + ["END:VCALENDAR", ""])



def build(dist: Path) -> None:
    cfg = load_json(BASE / "site.config.json", {})
    deals_doc = load_json(DATA / "deals.json", {"deals": [], "sources": [], "generated_at": None})
    history = load_json(DATA / "history.json", [])
    deals = deals_doc.get("deals", [])
    generated_at = deals_doc.get("generated_at")
    base_url = cfg["base_url"].rstrip("/")
    lastmod = (parse_dt(generated_at) or datetime.now(KST)).date().isoformat()

    # 슬러그 중복 방지
    seen: set[str] = set()
    for deal in deals:
        slug = deal.get("slug") or f"{deal['source']}-{deal['key']}"
        if slug in seen:
            slug = f"{slug}-{deal['id'].split(':')[-1]}"
        deal["slug"] = slug
        seen.add(slug)

    active = [d for d in deals if d["status"] == "active"]
    upcoming = [d for d in deals if d["status"] == "upcoming"]
    value_sum = sum(d.get("price_krw") or 0 for d in active)

    year = (parse_dt(generated_at) or datetime.now(KST)).year

    base_ctx = {
        "SITE_NAME": cfg["site_name"],
        "SITE_NAME_EN": cfg["site_name_en"],
        "LOCALE": cfg.get("locale", "ko_KR"),
        "GITHUB_REPO": cfg["github_repo"],
        "CONTACT_EMAIL": cfg["contact_email"],
        "YEAR": year,
        "GENERATED_AT": fmt_full(generated_at),
        "SCHEDULE": " · ".join(cfg.get("update_schedule_kst", [])),
        "ROBOTS": "index,follow,max-image-preview:large",
        "HEAD_EXTRA": "",
        "BODY_CLASS": "",
    }

    stale_names = [
        STORE_LABEL.get(s["name"], s["name"])
        for s in deals_doc.get("sources", [])
        if s.get("stale")
    ]
    stale_notice = ""
    if stale_names:
        stale_notice = (
            '<div class="wrap" style="padding-top:16px"><div class="notice">'
            + esc("·".join(stale_names))
            + " 데이터 확인이 일시적으로 지연되어, 마지막으로 정상 확인된 내용을 표시하고 있습니다. "
            "다음 자동 갱신에서 다시 확인합니다.</div></div>"
        )

    if dist.exists():
        shutil.rmtree(dist)
    dist.mkdir(parents=True)

    def schedule_table(items: list[dict]) -> str:
        if not items:
            return '<div class="empty-state"><strong>지금 잡혀 있는 무료 배포 일정이 없습니다.</strong>공식 데이터에 다음 배포가 공개되면 이 표에 자동으로 추가됩니다.</div>'
        rows = []
        for d in items:
            when = (
                f"진행 중 · {content.remaining_text(d.get('end_kst'))} 남음"
                if d["status"] == "active"
                else "예정"
            )
            rows.append(
                "        <tr>"
                f'<td><a href="games/{esc(d["slug"])}.html">{esc(d["title"])}</a></td>'
                f"<td>{esc(STORE_LABEL.get(d['source'], d.get('store_name', '')))}</td>"
                f'<td class="num">{esc(fmt_dt(d.get("start_kst")) if d.get("start_kst") else "—")}</td>'
                f'<td class="num">{esc(fmt_dt(d.get("end_kst")))}</td>'
                f"<td>{esc(when)}</td>"
                "</tr>"
            )
        return (
            '<table class="archive-table schedule-table">\n'
            "      <caption class=\"visually-hidden\">이번 무료 배포 일정 (한국시간)</caption>\n"
            "      <thead><tr><th>게임</th><th>스토어</th><th>시작 (KST)</th><th>종료 (KST)</th><th>상태</th></tr></thead>\n"
            "      <tbody>\n" + "\n".join(rows) + "\n      </tbody>\n    </table>"
        )

    # ---------------------------------------------------------------- home
    home_ctx = dict(base_ctx)
    home_ctx.update(
        {
            "TITLE": f"에픽·스팀 무료게임 총정리 — 지금 무료로 받는 게임과 무료 배포 일정 (KST) | {cfg['site_name']}",
            "DESCRIPTION": clip(
                "에픽게임즈·스팀 무료게임을 매일 09·15·21시 공식 데이터로 확인합니다. "
                "지금 무료로 받을 수 있는 게임, 다음 무료 배포 예정, 마감 시각(KST)과 받는 방법을 한눈에 정리했습니다.",
                158,
            ),
            "CANONICAL": base_url + "/",
            "OG_TYPE": "website",
            "STAT_ACTIVE": len(active),
            "STAT_UPCOMING": len(upcoming),
            "STAT_ALL": len(deals),
            "STAT_VALUE": f"{value_sum:,}",
            "ACTIVE_CARDS": "\n".join(deal_card(d, "") for d in active)
            or '<div class="empty-state"><strong>지금 진행 중인 무료 배포가 없습니다.</strong> 다음 갱신에서 다시 확인합니다. 예정된 배포를 미리 확인해 두세요.</div>',
            "UPCOMING_CARDS": "\n".join(deal_card(d, "") for d in upcoming)
            or '<div class="empty-state"><strong>예고된 다음 배포가 없습니다.</strong> 에픽게임즈는 보통 다음 주 무료 게임을 미리 공개합니다. 공개되면 이 목록에 표시됩니다.</div>',
            "RECENT_ARCHIVE": recent_archive(history),
            "ARCHIVE_COUNT": len(history),
            "STALE_NOTICE": stale_notice,
            "SCHEDULE_TABLE": schedule_table(active + upcoming),
            "HOME_FAQ": faq_html(HOME_FAQ_ITEMS),
            "JSONLD": jsonld_script(
                {
                    "@context": "https://schema.org",
                    "@graph": [
                        {
                            "@type": "WebSite",
                            "name": cfg["site_name"],
                            "alternateName": cfg["site_name_en"],
                            "url": base_url + "/",
                            "inLanguage": "ko",
                            "description": cfg["description"],
                            "potentialAction": {
                                "@type": "SearchAction",
                                "target": base_url + "/?q={search_term_string}",
                                "query-input": "required name=search_term_string",
                            },
                        },
                        {
                            "@type": "FAQPage",
                            "mainEntity": [
                                {
                                    "@type": "Question",
                                    "name": q,
                                    "acceptedAnswer": {"@type": "Answer", "text": a},
                                }
                                for q, a in HOME_FAQ_ITEMS
                            ],
                        },
                        {
                            "@type": "ItemList",
                            "name": "지금 무료로 받을 수 있는 게임",
                            "numberOfItems": len(deals),
                            "itemListElement": [
                                {
                                    "@type": "ListItem",
                                    "position": i + 1,
                                    "url": f"{base_url}/games/{d['slug']}.html",
                                    "name": d["title"],
                                }
                                for i, d in enumerate(active + upcoming)
                            ],
                        },
                    ],
                }
            ),
        }
    )
    context = page_context(home_ctx, "index.html")
    context["CONTENT"] = render("index.html", context)
    write_page(dist, "index.html", render("base.html", context))

    # ---------------------------------------------------------------- detail
    for deal in deals:
        canonical = f"{base_url}/games/{deal['slug']}.html"
        price = won(deal.get("price_krw"))
        store_short = content.store_label(deal, short=True)
        sections = content.build_sections(deal)
        end_value = deal.get("start_kst") if deal["status"] == "upcoming" else deal.get("end_kst")

        if deal["status"] == "upcoming":
            title = (
                f"{deal['title']} 무료 배포 예고 — {fmt_date(deal.get('start_kst'))} 공개 | {cfg['site_name']}"
            )
            status_label = "곧 무료"
            aside_note = (
                "아직 받을 수 없습니다. 시작 시각이 지나면 공식 페이지에서 받을 수 있습니다. "
                "시작 시각은 한국시간(KST) 기준입니다."
            )
            crumb_group = "예정된 무료 배포"
            anchor = "upcoming"
            price_phrase = f"정가 {price}." if price else "정가는 공개 시점에 확정됩니다."
            lead = (
                f"{store_short}에서 {fmt_dt(deal.get('start_kst'))}에 공개되는 무료 배포입니다. "
                f"공개 전에는 받을 수 없습니다. {price_phrase}"
            )
            description = clip(
                f"{deal['title']} 무료 배포 예고. {store_short}에서 {fmt_dt(deal.get('start_kst'))}부터 "
                f"{fmt_dt(deal.get('end_kst'))}까지 무료로 풀립니다. {price_phrase} "
                "무료 배포 일정과 받는 방법을 한국시간(KST) 기준으로 정리했습니다."
            )
        else:
            title = (
                f"{deal['title']} 무료 배포 — {fmt_date(deal.get('end_kst'))}까지 | {cfg['site_name']}"
            )
            status_label = "지금 무료"
            aside_note = (
                "기간 안에 공식 페이지에서 받으면 계정에 남습니다. 마감 시각은 한국시간(KST) 기준입니다."
            )
            crumb_group = "진행 중인 무료 배포"
            anchor = "active"
            price_phrase = f"정가 {price}." if price else "정가는 공개 시점에 확정됩니다."
            lead = (
                f"{store_short}에서 {fmt_dt(deal.get('end_kst'))}까지 무료로 받을 수 있습니다. "
                f"{price_phrase}"
            )
            description = clip(
                f"{deal['title']} 무료 배포. {store_short}에서 {fmt_dt(deal.get('end_kst'))}까지 0원에 받을 수 있습니다. "
                f"{price_phrase} 받는 방법과 주의사항, 한국시간(KST) 무료 배포 일정을 정리했습니다."
            )

        tags = ""
        if deal.get("tags_ko"):
            tags = '<ul class="tag-row" aria-label="게임 태그">' + "".join(
                f"<li>{esc(t)}</li>" for t in deal["tags_ko"]
            ) + "</ul>"

        related = [d for d in deals if d["id"] != deal["id"]][:3]
        related_html = (
            "\n".join(
                '      <div class="related-item">'
                f'<a href="../games/{d["slug"]}.html">{esc(d["title"])}</a>'
                f'<span>{esc(STORE_LABEL.get(d["source"], ""))} · '
                + (f'{esc(fmt_dt(d.get("end_kst")))} 마감' if d["status"] == "active" else f'{esc(fmt_dt(d.get("start_kst")))} 시작')
                + "</span></div>"
                for d in related
            )
            or '      <div class="related-item"><span>다른 무료 배포가 없습니다.</span><a href="../index.html">전체 목록 →</a></div>'
        )

        official_desc = deal.get("official_description") or "공식 스토어가 별도의 소개 문구를 제공하지 않았습니다."
        how_intro = (
            "아래 순서대로 진행하면 됩니다. 버튼을 누르면 공식 스토어 페이지가 새 창으로 열립니다. "
            "결제 정보를 새로 입력하는 단계는 없습니다."
            if deal["status"] == "active"
            else "시작 시각이 지나면 아래 순서대로 받을 수 있습니다. 시작 전에는 스토어에 무료 표시가 나타나지 않습니다."
        )
        head_extra = (
            f'<meta property="article:published_time" content="{esc(deal.get("start_kst") or deal.get("verified_at"))}">'
            f'<meta property="article:modified_time" content="{esc(deal.get("verified_at"))}">'
            '<meta name="twitter:label1" content="무료 종료">'
            f'<meta name="twitter:data1" content="{esc(fmt_dt(end_value))} (KST)">'
        )
        detail_ctx = dict(base_ctx)
        detail_ctx.update(
            {
                "TITLE": title,
                "H1": deal["title"],
                "DESCRIPTION": description,
                "CANONICAL": canonical,
                "OG_TYPE": "article",
                "HEAD_EXTRA": head_extra,
                "BADGES": detail_badges(deal),
                "LEAD": lead,
                "SUMMARY_PARAS": paras(sections["intro"]),
                "GENRE_PARAS": paras(sections["genres"]),
                "TAGS": tags,
                "PLAY_POINTS": bullets(sections["points"]),
                "AUDIENCE_PARAS": paras(sections["audience"]),
                "SCHEDULE_PARAS": paras(sections["schedule"]),
                "SCHEDULE_ROWS": schedule_rows(deal, price),
                "HOW_INTRO": how_intro,
                "STEPS": "\n".join(
                    f"          <li><strong>{esc(t)}</strong>{esc(b)}</li>"
                    for t, b in sections["steps"]
                ),
                "NOTES": "\n".join(f"        <p>· {esc(n)}</p>" for n in sections["cautions"]),
                "AFTER_PARAS": paras(sections["after"]),
                "FAQ_HTML": faq_html(sections["faq"]),
                "OFFICIAL_DESC": esc(official_desc),
                "OFFICIAL_DESC_SOURCE": f"출처: {esc(deal['official_label'])} 공식 페이지",
                "SOURCE_ROWS": detail_sources(deal),
                "STATUS_LABEL": status_label,
                "PRICE_HTML": f'<span class="free">무료</span>'
                + (f'<span class="was">{esc(price)}</span>' if price else ""),
                "END_ISO": esc(end_value),
                "END_LABEL": esc(fmt_dt(end_value)),
                "COUNTDOWN_TEXT": esc(
                    ("공개까지 " + remaining_text(deal.get("start_kst")))
                    if deal["status"] == "upcoming"
                    else remaining_text(deal.get("end_kst"))
                ),
                "COUNTDOWN_PREFIX": "공개까지 " if deal["status"] == "upcoming" else "",
                "OFFICIAL_URL": esc(deal["official_url"]),
                "ASIDE_NOTE": aside_note,
                "ICS_HREF": f"{deal['slug']}.ics",
                "FACT_ROWS": detail_facts(deal),
                "RELATED": related_html,
                "STATUS_ANCHOR": anchor,
                "BREADCRUMB_GROUP": crumb_group,
                "JSONLD": jsonld_script(detail_jsonld(cfg, deal, canonical, sections)),
            }
        )
        context = page_context(detail_ctx, f"games/{deal['slug']}.html")
        context["CONTENT"] = render("detail.html", context)
        write_page(dist, f"games/{deal['slug']}.html", render("base.html", context))

    # ---------------------------------------------------------------- archive
    archive_ctx = dict(base_ctx)
    archive_ctx.update(
        {
            "TITLE": f"지난 무료 배포 기록 — {cfg['site_name']}",
            "DESCRIPTION": "기간이 끝난 에픽게임즈·스팀 무료 배포 기록입니다. 게임명, 종료 시각(KST), 당시 정가를 확인할 수 있습니다.",
            "CANONICAL": f"{base_url}/archive.html",
            "OG_TYPE": "website",
            "ARCHIVE_TABLE": archive_rows(history, active + upcoming),
            "TRACKING_START": "2026년 12월 7일",
            "JSONLD": jsonld_script(
                {
                    "@context": "https://schema.org",
                    "@graph": [
                        {
                            "@type": "CollectionPage",
                            "name": "지난 무료 배포 기록",
                            "url": f"{base_url}/archive.html",
                            "inLanguage": "ko",
                        }
                    ],
                }
            ),
        }
    )
    context = page_context(archive_ctx, "archive.html")
    context["CONTENT"] = render("archive.html", context)
    write_page(dist, "archive.html", render("base.html", context))

    # ---------------------------------------------------------------- static pages
    current_links = "\n".join(
        f'          <li><a href="games/{d["slug"]}.html">{esc(d["title"])}</a> — '
        f'{esc(STORE_LABEL.get(d["source"], ""))}, '
        + (
            f'{esc(fmt_dt(d.get("end_kst")))}까지 무료'
            if d["status"] == "active"
            else f'{esc(fmt_dt(d.get("start_kst")))} 공개 예정'
        )
        + "</li>"
        for d in active + upcoming
    ) or "          <li>지금 진행 중인 무료 배포가 없습니다. 새 배포가 열리면 이 목록에 표시됩니다.</li>"

    guide_steps = [
        ("에픽게임즈 계정으로 로그인", "웹 브라우저나 에픽게임즈 런처에서 로그인합니다."),
        ("무료 게임 페이지에서 가격 확인", "게임 페이지의 가격이 0원인지 확인합니다."),
        ("‘받기’를 눌러 라이브러리에 추가", "0원 결제이므로 카드 정보를 새로 입력하지 않습니다."),
        ("런처 라이브러리에서 확인", "설치를 미뤄도 소장 상태는 유지됩니다."),
    ]
    guide_jsonld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "HowTo",
                "name": "에픽게임즈·스팀 무료 게임 받는 방법",
                "description": "에픽게임즈 스토어와 스팀 스토어에서 기간 한정 무료 게임을 받아 라이브러리에 남기는 절차입니다.",
                "url": f"{base_url}/guide.html",
                "inLanguage": "ko",
                "totalTime": "PT10M",
                "step": [
                    {
                        "@type": "HowToStep",
                        "position": i + 1,
                        "name": name,
                        "text": text,
                    }
                    for i, (name, text) in enumerate(guide_steps)
                ],
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "홈", "item": base_url + "/"},
                    {"@type": "ListItem", "position": 2, "name": "무료 게임 받는 방법", "item": f"{base_url}/guide.html"},
                ],
            },
        ],
    }

    static_pages = [
        (
            "guide.html",
            f"무료 게임 받는 방법 — 에픽게임즈·스팀 무료게임 받기 (2026)",
            "에픽게임즈와 스팀에서 무료 게임을 받는 방법을 단계별로 정리했습니다. 무료 소장과 무료 주말의 차이, DLC 주의점, 무료 배포 일정을 놓치지 않는 방법을 확인하세요.",
            "guide.html",
            None,
        ),
        (
            "about.html",
            f"사이트 소개 — {cfg['site_name']} 무료게임 트래커",
            "겜픽 레이더는 에픽게임즈·스팀 공식 데이터로 무료 게임 배포를 정리하는 트래커입니다. 검증 원칙, 데이터 출처, 갱신 주기를 안내합니다.",
            "about.html",
            "AboutPage",
        ),
        (
            "privacy.html",
            f"개인정보처리방침 — {cfg['site_name']}",
            "겜픽 레이더의 개인정보처리방침입니다. 처리하는 정보, 쿠키와 Google AdSense 제3자 광고, 보유 기간, 이용자의 권리를 안내합니다.",
            "privacy.html",
            "WebPage",
        ),
        (
            "contact.html",
            f"문의 · 정보 수정 요청 — {cfg['site_name']}",
            "겜픽 레이더 문의 페이지입니다. 게임 정보 오류, 종료된 배포, 광고·제휴 문의를 이메일과 GitHub로 받습니다.",
            "contact.html",
            "ContactPage",
        ),
    ]
    for path, title, description, template, schema_type in static_pages:
        page_ctx = dict(base_ctx)
        page_ctx["TITLE"] = title
        page_ctx["DESCRIPTION"] = clip(description, 158)
        page_ctx["CANONICAL"] = f"{base_url}/{path}"
        page_ctx["OG_TYPE"] = "website"
        if path == "guide.html":
            page_ctx["JSONLD"] = jsonld_script(guide_jsonld)
            page_ctx["CURRENT_LINKS"] = current_links
        else:
            page_ctx["JSONLD"] = jsonld_script(
                {
                    "@context": "https://schema.org",
                    "@type": schema_type,
                    "name": title,
                    "headline": title,
                    "url": f"{base_url}/{path}",
                    "inLanguage": "ko",
                    "datePublished": "2026-12-07",
                    "dateModified": lastmod,
                    "isPartOf": {"@type": "WebSite", "name": cfg["site_name"], "url": base_url + "/"},
                }
            )
            page_ctx["CURRENT_LINKS"] = ""
        context = page_context(page_ctx, path)
        context["CONTENT"] = render(template, context)
        write_page(dist, path, render("base.html", context))

    # ---------------------------------------------------------------- 404
    notfound_ctx = dict(base_ctx)
    notfound_ctx.update(
        {
            "TITLE": f"페이지를 찾을 수 없습니다 — {cfg['site_name']}",
            "DESCRIPTION": "요청한 페이지를 찾을 수 없습니다.",
            "CANONICAL": f"{base_url}/404.html",
            "OG_TYPE": "website",
            "ROBOTS": "noindex,follow",
            "JSONLD": "",
        }
    )
    context = page_context(notfound_ctx, "404.html")
    context["CONTENT"] = render("404.html", context)
    write_page(dist, "404.html", render("base.html", context))

    # ---------------------------------------------------------------- assets
    assets = dist / "assets"
    assets.mkdir()
    for item in STATIC.iterdir():
        if item.is_file():
            shutil.copy2(item, assets / item.name)
    (dist / ".nojekyll").write_text("", encoding="utf-8")

    # ---------------------------------------------------------------- calendar
    dtstamp = (parse_dt(generated_at) or datetime.now(KST)).astimezone(
        timezone.utc
    ).strftime("%Y%m%dT%H%M%SZ")
    (dist / "calendar.ics").write_text(
        calendar_ics(deals, dtstamp, "겜픽 레이더 무료 게임 마감"),
        encoding="utf-8",
        newline="",
    )
    for deal in deals:
        (dist / "games" / f"{deal['slug']}.ics").write_text(
            calendar_ics([deal], dtstamp, f"{deal['title']} 무료 배포"),
            encoding="utf-8",
            newline="",
        )

    # ---------------------------------------------------------------- sitemap, robots
    urls = [(base_url + "/", "1.0", "daily")]
    for deal in active + upcoming:
        urls.append((f"{base_url}/games/{deal['slug']}.html", "0.8", "daily"))
    urls += [
        (f"{base_url}/archive.html", "0.6", "daily"),
        (f"{base_url}/guide.html", "0.6", "monthly"),
        (f"{base_url}/about.html", "0.5", "monthly"),
        (f"{base_url}/privacy.html", "0.3", "yearly"),
        (f"{base_url}/contact.html", "0.3", "yearly"),
    ]
    sitemap = ['<?xml version="1.0" encoding="UTF-8"?>',
               '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for loc, priority, changefreq in urls:
        sitemap.append(
            f"  <url>\n    <loc>{html.escape(loc)}</loc>\n    <lastmod>{lastmod}</lastmod>\n"
            f"    <changefreq>{changefreq}</changefreq>\n    <priority>{priority}</priority>\n  </url>"
        )
    sitemap.append("</urlset>\n")
    (dist / "sitemap.xml").write_text("\n".join(sitemap), encoding="utf-8")

    robots = (
        "User-agent: *\n"
        "Allow: /\n"
        "\n"
        f"Sitemap: {base_url}/sitemap.xml\n"
    )
    (dist / "robots.txt").write_text(robots, encoding="utf-8")

    # GitHub Pages(브랜치 배포)는 저장소 루트 또는 /docs 만 고를 수 있어,
    # 같은 결과를 docs/ 에도 복사해 둔다. dist/ 가 원본 빌드 산출물이다.
    docs = BASE / "docs"
    if docs.exists():
        shutil.rmtree(docs)
    if dist.resolve() != docs.resolve():
        shutil.copytree(dist, docs)

    print(
        f"[build] pages: 1 home + {len(deals)} detail + 5 static + 404 | "
        f"sitemap {len(urls)} urls | dist, docs -> {dist}"
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dist", default=str(BASE / "dist"))
    args = parser.parse_args()
    build(Path(args.dist))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
