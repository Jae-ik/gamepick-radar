#!/usr/bin/env python3
"""겜픽 레이더 - 상세 페이지 한국어 본문 생성기.

data/deals.json 의 공식 데이터만으로 상세 페이지 본문을 만든다. 손으로 쓴 보충 설명
(overrides.json)이 없는 새 게임도 최소 400~600자 이상의 실용 본문이 나오도록,
아래 순서로 문단을 조립한다.

1) 무엇을 얼마에 언제까지 받는지 (사실)
2) 장르·분위기 설명 (장르 일반론임을 명시)
3) 누구에게 맞는지
4) 플레이 포인트
5) 한국시간(KST) 기준 일정 요약
6) 받는 방법 (스토어·유형별 절차)
7) 받기 전 확인할 점
8) 받은 뒤에 어떻게 되는지
9) 자주 묻는 질문 (FAQ, 구조화 데이터와 같은 내용)

원칙: 공식 응답에 없는 사실(장르, 지원 언어, 기능, 난이도)은 만들어 넣지 않는다.
장르 설명은 "장르 일반론"으로만 쓰고, 게임별 사실은 공식 데이터에서만 가져온다.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
WEEKDAYS = ["월", "화", "수", "목", "금", "토", "일"]

STORE_LABEL = {"epic": "에픽게임즈 스토어", "steam": "스팀 스토어"}
STORE_SHORT = {"epic": "에픽게임즈", "steam": "스팀"}

# --------------------------------------------------------------------------- #
# 기본 포맷 helpers
# --------------------------------------------------------------------------- #
def parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(KST)


def fmt_dt(value: str | None, year: bool = False) -> str:
    dt = parse_dt(value)
    if not dt:
        return "미확인"
    label = f"{dt.month}월 {dt.day}일 ({WEEKDAYS[dt.weekday()]}) {dt.hour:02d}:{dt.minute:02d}"
    return f"{dt.year}년 {label}" if year else label


def fmt_date(value: str | None, year: bool = False) -> str:
    dt = parse_dt(value)
    if not dt:
        return "미확인"
    label = f"{dt.month}월 {dt.day}일 ({WEEKDAYS[dt.weekday()]})"
    return f"{dt.year}년 {label}" if year else label


def fmt_time(value: str | None) -> str:
    dt = parse_dt(value)
    return f"{dt.hour:02d}:{dt.minute:02d}" if dt else "미확인"


def price_text(deal: dict) -> str | None:
    value = deal.get("price_krw")
    if isinstance(value, (int, float)) and value > 0:
        return f"{int(value):,}원"
    return None


def duration_text(start: str | None, end: str | None) -> str | None:
    a, b = parse_dt(start), parse_dt(end)
    if not a or not b or b <= a:
        return None
    total = int((b - a).total_seconds())
    days, hours = total // 86400, (total % 86400) // 3600
    if days and hours:
        return f"{days}일 {hours}시간"
    if days:
        return f"{days}일"
    minutes = (total % 3600) // 60
    return f"{hours}시간 {minutes}분" if hours or minutes else "1시간 미만"


def remaining_text(end: str | None) -> str:
    end_dt = parse_dt(end)
    if not end_dt:
        return "기간 확인"
    diff = int((end_dt - datetime.now(KST)).total_seconds())
    if diff <= 0:
        return "종료됨"
    days, hours = diff // 86400, (diff % 86400) // 3600
    minutes = (diff % 3600) // 60
    if days:
        return f"{days}일 {hours}시간"
    if hours:
        return f"{hours}시간 {minutes}분"
    return f"{minutes}분"


# --------------------------------------------------------------------------- #
# 한국어 조사 · 문장 helpers
# --------------------------------------------------------------------------- #
_DIGIT_FINAL = {"0": True, "1": True, "2": False, "3": True, "4": False,
                "5": False, "6": True, "7": True, "8": True, "9": False}


def _has_final_consonant(word: str) -> bool:
    """마지막 글자에 받침이 있는지 (한글·숫자만 판별, 영문은 관례상 받침 없음으로 본다)."""
    text = word.strip().strip("》」’'\"").strip()
    text = re.sub(r"[)\]}]+$", "", text)
    if not text:
        return False
    ch = text[-1]
    if "가" <= ch <= "힣":
        return (ord(ch) - 0xAC00) % 28 != 0
    if ch.isdigit():
        return _DIGIT_FINAL.get(ch, False)
    if ch.isalpha():
        return False
    return False


def josa(word: str, with_final: str, without_final: str) -> str:
    """받침 유무에 맞는 조사를 고른다. 예: josa(title, '은', '는')."""
    return with_final if _has_final_consonant(word) else without_final


def has_hangul(text: str | None) -> bool:
    if not text:
        return False
    return len(re.findall(r"[가-힣]", text)) >= 4


def clean(text: str | None) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def sentences(text: str | None, limit: int = 2) -> str:
    """한국어 소개 문구에서 앞쪽 문장 몇 개만 가져온다."""
    body = clean(text)
    if not body:
        return ""
    parts = re.split(r"(?<=[.!?。])\s+", body)
    picked = " ".join(parts[:limit]).strip()
    return picked


# --------------------------------------------------------------------------- #
# 장르
# --------------------------------------------------------------------------- #
GENRE_ORDER = [
    "RPG", "액션", "어드벤처", "퍼즐", "추리", "전략", "시뮬레이션",
    "캐주얼", "인디", "호러", "슈터", "플랫포머", "레이싱", "스포츠", "로그라이크",
]

GENRE_LIB: dict[str, dict] = {
    "RPG": {
        "mood": "캐릭터를 키우고 장비와 스킬을 고르며 성장시키는 장르입니다. 이야기를 따라가며 플레이 시간을 길게 잡는 쪽에 맞습니다.",
        "points": [
            "성장과 장비 선택이 중심이라, 처음 몇 시간은 시스템을 익히는 데 쓰는 편이 좋습니다.",
            "한국어 자막 지원 여부가 이야기 이해도를 크게 가르므로 스토어 표기를 먼저 확인하세요.",
        ],
        "audience": "긴 호흡으로 캐릭터를 키우는 재미를 좋아한다면 잘 맞습니다.",
    },
    "액션": {
        "mood": "순간 판단과 손맛으로 진행하는 장르입니다. 짧은 구간을 반복하며 요령을 익히는 흐름이 잘 맞습니다.",
        "points": [
            "전투 템포가 빠른 작품이 많아, 한 판이 짧게 끝나 짬날 때 즐기기 좋습니다.",
            "난이도 조절과 체크포인트 편의 기능은 스토어 페이지 표기를 확인하면 판단에 도움이 됩니다.",
        ],
        "audience": "빠른 전투와 긴장감 있는 진행을 좋아한다면 후회가 적습니다.",
    },
    "어드벤처": {
        "mood": "이야기와 장소를 따라가며 탐색과 퍼즐을 섞는 장르입니다. 대사와 분위기를 읽는 재미가 큽니다.",
        "points": [
            "대화와 선택이 많은 편이라 한국어 자막 지원 여부가 만족도를 크게 가릅니다.",
            "장면을 나눠 조금씩 진행해도 흐름을 놓치지 않는 구성이 많습니다.",
        ],
        "audience": "차분하게 이야기와 분위기를 따라가는 쪽을 좋아한다면 잘 맞습니다.",
    },
    "퍼즐": {
        "mood": "정해진 규칙 안에서 답을 찾는 장르입니다. 막혔을 때 잠깐 쉬었다 돌아오면 풀리는 경험이 잦습니다.",
        "points": [
            "한 문제가 길게 늘어지지 않아 이동 시간이나 짧은 휴식에 끼워 넣기 좋습니다.",
            "힌트나 건너뛰기 기능이 있는지는 스토어 소개에서 확인해 두면 답답함을 줄일 수 있습니다.",
        ],
        "audience": "머리 쓰는 퍼즐을 짧게짧게 즐기는 편이라면 알맞습니다.",
    },
    "추리": {
        "mood": "단서를 모아 결론을 세우는 장르입니다. 기록을 남기며 진행하면 훨씬 수월합니다.",
        "points": [
            "등장인물과 단서가 많아 메모를 곁에 두고 하는 편이 편합니다.",
            "스포일러가 많은 장르라 공략 영상은 막혔을 때만 보는 편이 좋습니다.",
        ],
        "audience": "직접 단서를 엮어 답을 맞히는 재미를 원한다면 추천합니다.",
    },
    "전략": {
        "mood": "자원과 동선을 관리하며 판을 설계하는 장르입니다. 한 판에 생각할 것이 많은 대신 성취감이 큽니다.",
        "points": [
            "튜토리얼과 난이도 옵션이 잘 갖춰졌는지가 초반 적응을 좌우합니다.",
            "한 판이 길어질 수 있어 저장이 언제 되는지 확인해 두면 좋습니다.",
        ],
        "audience": "계획을 세우고 최적의 답을 찾는 과정을 즐긴다면 잘 맞습니다.",
    },
    "시뮬레이션": {
        "mood": "운영·건설·경영처럼 숫자를 키워 가는 장르입니다. 목표 없이 오래 즐기는 쪽에 어울립니다.",
        "points": [
            "정답이 정해지지 않은 경우가 많아 자기만의 속도로 진행하면 됩니다.",
            "처음에는 시스템 설명을 읽는 데 시간을 쓰는 편이 오래 즐기는 데 도움이 됩니다.",
        ],
        "audience": "느긋하게 결과를 쌓아 가는 과정을 좋아한다면 추천합니다.",
    },
    "캐주얼": {
        "mood": "규칙이 단순하고 짧게 즐길 수 있는 장르입니다. 부담 없이 시작하기 좋습니다.",
        "points": [
            "조작이 단순한 대신 반복 플레이에서 점수를 올리는 재미가 있습니다.",
            "휴대폰이나 노트북처럼 가벼운 환경에서도 돌아가는지 스토어 요구 사양을 확인하세요.",
        ],
        "audience": "짧은 시간에 가볍게 즐길 거리를 찾는다면 알맞습니다.",
    },
    "인디": {
        "mood": "규모는 작아도 개성이 뚜렷한 작품이 많은 분류입니다. 상업 대작과 다른 시도를 만날 수 있습니다.",
        "points": [
            "완성도와 분량이 작품마다 달라, 공식 소개와 플레이 시간 표기를 함께 보는 편이 좋습니다.",
            "제작진이 적은 만큼 버그 수정이 빠른 경우도 있고 늦는 경우도 있습니다.",
        ],
        "audience": "대작보다 독특한 시도와 분위기를 찾는다면 눈여겨볼 만합니다.",
    },
    "호러": {
        "mood": "긴장과 분위기가 중심인 장르입니다. 어두운 화면과 갑작스러운 연출을 견디는 편이어야 즐겁습니다.",
        "points": [
            "점프 스케어가 많은지, 추격전이 있는지에 따라 난이도 체감이 크게 달라집니다.",
            "밝기를 조절할 수 있는지 확인해 두면 눈의 피로를 줄일 수 있습니다.",
        ],
        "audience": "긴장감 있는 분위기를 즐긴다면 잘 맞고, 반대라면 피하는 편이 좋습니다.",
    },
    "슈터": {
        "mood": "조준과 위치 선정이 핵심인 장르입니다. 마우스·키보드와 패드의 체감 차이가 큰 편입니다.",
        "points": [
            "에임 감도 설정이 있는지 먼저 확인하면 초반 적응이 빠릅니다.",
            "싱글 플레이 비중이 큰지, 멀티가 중심인지에 따라 즐기는 방식이 달라집니다.",
        ],
        "audience": "정확한 조작과 빠른 판단을 즐긴다면 어울립니다.",
    },
    "플랫포머": {
        "mood": "점프와 이동으로 길을 찾는 장르입니다. 구간을 외우며 기록을 줄이는 재미가 있습니다.",
        "points": [
            "조작 난이도가 높은 작품이 많아, 패드 지원 여부를 확인하면 편합니다.",
            "구간이 짧게 나뉘어 있어 실패해도 다시 시작하기 부담이 적습니다.",
        ],
        "audience": "손으로 익히는 조작 재미를 좋아한다면 추천합니다.",
    },
    "레이싱": {
        "mood": "속도와 코스 공략이 중심인 장르입니다. 차량 세팅에 따라 체감이 크게 달라집니다.",
        "points": [
            "패드나 휠 지원 여부가 즐기는 방식에 큰 영향을 줍니다.",
            "코스를 외우는 재미가 커서 반복 플레이에 적합합니다.",
        ],
        "audience": "속도감과 기록 단축을 즐긴다면 잘 맞습니다.",
    },
    "스포츠": {
        "mood": "실제 종목의 규칙을 옮긴 장르입니다. 규칙을 아는 사람이 훨씬 빨리 적응합니다.",
        "points": [
            "시즌·커리어 모드가 있는지에 따라 즐기는 기간이 달라집니다.",
            "라이선스 유무로 팀·선수 구성이 달라지므로 공식 소개를 확인하세요.",
        ],
        "audience": "해당 종목을 평소 즐겨 본다면 접근이 쉽습니다.",
    },
    "로그라이크": {
        "mood": "매 판 구성이 달라지는 장르입니다. 반복 플레이에서 변수에 적응하는 재미가 있습니다.",
        "points": [
            "한 판이 실패로 끝나도 다음 판에 쓸 자원이 남는 구조가 많습니다.",
            "처음 몇 판은 지는 것이 정상이라, 조합을 익히는 과정을 즐기는 편이 좋습니다.",
        ],
        "audience": "같은 게임을 여러 번 반복하며 요령을 쌓는 쪽이라면 잘 맞습니다.",
    },
}

GENRE_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("로그라이크", ("로그라이크", "로그라이트", "roguelike", "roguelite", "rogue-like")),
    ("퍼즐", ("퍼즐", "puzzle", "두뇌")),
    ("추리", ("추리", "미스터리", "수사", "detective", "mystery", "investigation")),
    ("RPG", ("rpg", "롤플레잉", "역할수행")),
    ("호러", ("호러", "공포", "horror", "survival horror")),
    ("어드벤처", ("어드벤처", "adventure", "어드벤처 게임")),
    ("전략", ("전략", "strategy", "타워 디펜스", "tactics", "전술")),
    ("시뮬레이션", ("시뮬레이션", "simulation", "경영", "건설", "타이쿤", "운영")),
    ("슈터", ("슈터", "shooter", "fps", "사격")),
    ("플랫포머", ("플랫포머", "platformer", "점프")),
    ("레이싱", ("레이싱", "racing", "드라이빙", "주행")),
    ("스포츠", ("스포츠", "sports", "축구", "야구", "농구")),
    ("액션", ("액션", "action", "핵앤슬래시", "hack and slash", "전투")),
    ("캐주얼", ("캐주얼", "casual", "힐링", "방치형")),
    ("인디", ("인디", "indie")),
]

STEAM_GENRE_MAP = {
    "Action": "액션", "Adventure": "어드벤처", "Casual": "캐주얼", "Indie": "인디",
    "Massively Multiplayer": None, "Racing": "레이싱", "RPG": "RPG",
    "Simulation": "시뮬레이션", "Sports": "스포츠", "Strategy": "전략",
    "Free to Play": None, "Early Access": None,
}

CATEGORY_KO = {
    "Single-player": "싱글 플레이",
    "싱글 플레이어": "싱글 플레이",
    "Multi-player": "멀티 플레이",
    "멀티 플레이어": "멀티 플레이",
    "Co-op": "협동 플레이",
    "협동": "협동 플레이",
    "Online Co-op": "온라인 협동",
    "온라인 협동": "온라인 협동",
    "Local Co-op": "로컬 협동",
    "로컬 협동": "로컬 협동",
    "Steam Achievements": "도전 과제",
    "Steam 도전 과제": "도전 과제",
    "Steam Cloud": "클라우드 저장",
    "Steam 클라우드": "클라우드 저장",
    "Full controller support": "컨트롤러 완벽 지원",
    "컨트롤러 완벽 지원": "컨트롤러 완벽 지원",
    "Partial Controller Support": "컨트롤러 부분 지원",
    "컨트롤러 부분 지원": "컨트롤러 부분 지원",
    "Remote Play on TV": "TV 리모트 플레이",
    "Remote Play Together": "리모트 플레이 함께하기",
}


def detect_genres(deal: dict) -> list[str]:
    if deal.get("kind") == "mystery":
        return []
    found: set[str] = set()
    for genre in deal.get("genres") or []:
        mapped = STEAM_GENRE_MAP.get(genre)
        if mapped:
            found.add(mapped)
    haystack = " ".join(
        [
            clean(deal.get("summary_ko")),
            clean(deal.get("who_for_ko")),
            " ".join(deal.get("tags_ko") or []),
            clean(deal.get("official_description")),
            " ".join(deal.get("genres") or []),
        ]
    ).lower()
    for genre, words in GENRE_KEYWORDS:
        if any(word.lower() in haystack for word in words):
            found.add(genre)
    return [g for g in GENRE_ORDER if g in found][:3]


def feature_notes(deal: dict) -> list[str]:
    """스팀 공식 appdetails가 알려 준 기능(싱글 플레이 등)만 한국어로 옮긴다."""
    notes = []
    for name in deal.get("categories") or []:
        label = CATEGORY_KO.get(name)
        if label and label not in notes:
            notes.append(label)
    return notes[:4]


# --------------------------------------------------------------------------- #
# 문단 조립
# --------------------------------------------------------------------------- #
def kind_label(deal: dict) -> str:
    return {"dlc": "추가 콘텐츠(DLC)", "mystery": "미스터리 무료 배포"}.get(
        deal.get("kind", "game"), "게임"
    )


def store_label(deal: dict, short: bool = False) -> str:
    table = STORE_SHORT if short else STORE_LABEL
    return table.get(deal.get("source", ""), deal.get("store_name") or "공식 스토어")


def item_title(deal: dict) -> str:
    return f"《{deal['title']}》"


def period_phrase(deal: dict) -> str:
    start, end = deal.get("start_kst"), deal.get("end_kst")
    if start:
        return f"{fmt_dt(start)}부터 {fmt_dt(end)}까지"
    return f"{fmt_dt(end)}까지"


def intro(deal: dict) -> list[str]:
    """1) 무엇을 얼마에 언제까지 받는지."""
    title = item_title(deal)
    store = store_label(deal)
    paragraphs: list[str] = []
    price = price_text(deal)

    if deal.get("kind") == "mystery":
        paragraphs.append(
            f"{title}, {store}에서 {period_phrase(deal)} 진행되는 "
            "미스터리 무료 배포입니다. 공개 전까지는 게임명과 정가, 장르가 모두 비공개로 남아 있습니다."
        )
        paragraphs.append(
            "에픽게임즈는 이런 방식으로 다음 무료 배포를 예고하고, 공개 시각이 되면 실제 게임 정보로 "
            "바꿔 표시합니다. 이 페이지도 같은 시점에 실제 작품 정보로 다시 만들어집니다. "
            "지금 확인할 수 있는 사실은 배포 기간과 스토어 링크뿐입니다."
        )
        return paragraphs

    if deal.get("status") == "upcoming":
        tail = f" 정가는 {price}입니다." if price else " 정가는 공개 시점에 확정됩니다."
        paragraphs.append(
            f"{title}, {store}에서 {period_phrase(deal)} 무료로 풀리는 "
            f"{kind_label(deal)}입니다. 아직 받을 수는 없고, 시작 시각이 지나야 스토어에 무료 표시가 나타납니다.{tail}"
        )
    else:
        tail = f" 정가 {price}짜리를 0원에 받는 기간 한정 배포입니다." if price else ""
        paragraphs.append(
            f"{title}, {store}에서 {period_phrase(deal)} 무료로 받을 수 있는 "
            f"{kind_label(deal)}입니다.{tail} 기간 안에 라이브러리에 넣어 두면 이후에도 계정에 남습니다."
        )

    makers = []
    if deal.get("developer"):
        makers.append(f"개발은 {deal['developer']}")
    if deal.get("publisher") and deal.get("publisher") != deal.get("developer"):
        makers.append(f"배급은 {deal['publisher']}")
    elif deal.get("publisher") and not deal.get("developer"):
        makers.append(f"퍼블리셔는 {deal['publisher']}")
    if makers:
        paragraphs.append("공식 스토어 표기 기준으로 " + ", ".join(makers) + "입니다.")

    summary = clean(deal.get("summary_ko"))
    if summary:
        paragraphs.append(summary)
    elif has_hangul(deal.get("official_description")):
        paragraphs.append(sentences(deal["official_description"], 2))
    elif clean(deal.get("official_description")):
        paragraphs.append(
            "공식 스토어 소개는 영어로 제공되어 원문 그대로 아래 ‘공식 소개’에 실었습니다. "
            "게임의 분위기와 조작 방식은 스토어 페이지의 스크린샷과 태그를 함께 보면 판단에 도움이 됩니다."
        )
    return paragraphs


def genre_paragraphs(deal: dict) -> list[str]:
    if deal.get("kind") == "mystery":
        return []
    genres = detect_genres(deal)
    if not genres:
        return [
            "공식 스토어 응답에 장르 표기가 없어, 이 사이트는 장르를 추정해 적지 않습니다. "
            "분위기와 특징은 아래 ‘공식 소개’의 원문과 스토어 태그에서 직접 확인하실 수 있습니다."
        ]
    paragraphs = [
        f"공식 스토어 표기와 소개 문구를 기준으로 보면 {', '.join(genres)} 성격이 두드러지는 작품입니다. "
        + " ".join(GENRE_LIB[g]["mood"] for g in genres[:2])
    ]
    features = feature_notes(deal)
    if features:
        paragraphs.append(
            "스팀 스토어가 공개한 기능 표기에는 " + ", ".join(features) + josa(features[-1], "이", "가") + " 포함되어 있습니다. "
            "함께 즐길 사람이 있는지, 컨트롤러로 할 생각인지에 따라 챙길 부분이 달라집니다."
        )
    return paragraphs


def play_points(deal: dict) -> list[str]:
    if deal.get("kind") == "mystery":
        return [
            "공개 전에는 어떤 게임인지 알 수 없으므로, 지금은 배포 시작 시각을 캘린더에 넣어 두는 것이 가장 확실한 준비입니다.",
            "에픽게임즈 계정 로그인 상태를 미리 확인해 두면 공개 직후 한 번에 받을 수 있습니다.",
            "공개되면 이 페이지와 목록이 실제 작품 정보로 바뀌므로, 시작 시각 이후에 다시 확인하세요.",
        ]
    genres = detect_genres(deal)
    points: list[str] = []
    for genre in genres[:2]:
        points.extend(GENRE_LIB[genre]["points"])
    if deal.get("kind") == "dlc":
        points.insert(
            0,
            "본편이 있어야 쓸 수 있는 추가 콘텐츠입니다. 지금 본편을 가지고 있지 않다면 먼저 본편 보유 여부를 확인하세요.",
        )
    if not points:
        points = [
            "공식 소개 문구와 스토어 태그를 먼저 읽고, 원하는 분위기인지 확인하는 편이 좋습니다.",
            "플레이 시간과 지원 언어는 스토어 페이지에 표기된 값을 기준으로 판단하세요.",
        ]
    return points[:4]


def audience(deal: dict) -> list[str]:
    if deal.get("kind") == "mystery":
        return [
            "에픽게임즈 무료 배포를 매주 챙기는 분께 유용합니다. 어떤 게임이 나올지 모르는 상태에서 "
            "일단 받아 두고 나중에 확인하는 방식이기 때문에, 평소 장르를 가리지 않는다면 부담이 없습니다.",
        ]
    paragraphs = []
    if deal.get("who_for_ko"):
        paragraphs.append(clean(deal["who_for_ko"]))
    genres = detect_genres(deal)
    if genres:
        base = " ".join(GENRE_LIB[g]["audience"] for g in genres[:2])
        if deal.get("kind") == "dlc":
            base += " 다만 본편을 이미 가지고 있는 경우에만 쓸모가 있습니다."
        paragraphs.append(base)
    if not paragraphs:
        paragraphs.append(
            "장르 정보가 공개되지 않아 대상을 단정하기 어렵습니다. 공식 소개를 읽고 취향에 맞는지 확인한 뒤, "
            "맞다면 기간 안에 받아 두는 편이 좋습니다."
        )
    price = price_text(deal)
    if price and deal.get("status") != "upcoming":
        paragraphs.append(
            f"정가 {price}{josa(price, '을', '를')} 아끼는 셈이므로, 평소 관심 있던 장르라면 지금 받아 두는 쪽이 이득입니다."
        )
    return paragraphs


def schedule(deal: dict) -> list[str]:
    paragraphs: list[str] = []
    start, end = deal.get("start_kst"), deal.get("end_kst")
    span = duration_text(start, end)
    if start:
        paragraphs.append(
            f"무료 기간은 {fmt_dt(start, year=True)}부터 {fmt_dt(end, year=True)}까지"
            + (f"로, 약 {span}입니다." if span else "입니다.")
        )
    else:
        paragraphs.append(
            f"종료 시각은 {fmt_dt(end, year=True)}입니다. 스팀 스토어 페이지에 표시된 무료 소장 종료 시각을 "
            "한국시간으로 옮긴 값입니다."
        )
    if deal.get("status") == "upcoming":
        paragraphs.append(
            f"아직 시작 전입니다. {fmt_dt(start)} 이후 공식 페이지를 열면 무료로 받을 수 있고, "
            "시작 시각 직후에는 스토어 화면 반영에 잠깐 시차가 생길 수 있습니다."
        )
    else:
        paragraphs.append(
            f"지금부터 마감까지 약 {remaining_text(end)} 남았습니다. 마감 뒤에는 정가로 돌아가고, "
            "이미 받은 사람의 라이브러리에서는 그대로 유지됩니다."
        )

    end_dt = parse_dt(end)
    start_dt = parse_dt(start)
    if end_dt and end_dt.weekday() == 4 and end_dt.hour == 1:
        paragraphs.append(
            "에픽게임즈의 주간 무료 게임은 보통 금요일 오전 1시(KST)에 다음 작품으로 교체됩니다. "
            "이번 배포도 그 주기에 맞춰 종료 시각이 잡혀 있어, 목요일 밤까지 받아 두면 안전합니다."
        )
    if start_dt and end_dt and (end_dt - start_dt).days >= 6:
        paragraphs.append(
            "기간이 일주일가량이라 주말에 몰아서 받아도 늦지 않습니다. 다만 마감 당일은 접속이 몰릴 수 있으니 "
            "미리 받아 두는 편이 마음이 편합니다."
        )
    paragraphs.append("모든 시각은 한국시간(KST) 기준이며, 스토어가 UTC로 표시하는 값을 변환한 것입니다.")
    return paragraphs


def steps(deal: dict) -> list[tuple[str, str]]:
    store = deal.get("source")
    if deal.get("kind") == "mystery":
        return [
            ("에픽게임즈 계정으로 로그인", "웹 브라우저나 에픽게임즈 런처에서 미리 로그인해 둡니다. 공개 직후에는 접속이 몰릴 수 있습니다."),
            ("공개 시각 확인", f"{fmt_dt(deal.get('start_kst'))} 이후 공식 무료 게임 페이지를 엽니다. 이 페이지도 그때 실제 작품 정보로 바뀝니다."),
            ("0원 확인 후 받기", "게임이 공개되면 가격이 0원으로 표시됩니다. ‘받기’를 누르면 결제 정보 입력 없이 라이브러리에 들어갑니다."),
            ("라이브러리 확인", "에픽게임즈 런처의 라이브러리에서 받은 항목을 확인합니다. 설치하지 않아도 소장은 유지됩니다."),
        ]
    if store == "epic":
        steps = [
            ("에픽게임즈 계정으로 로그인", "웹 브라우저나 에픽게임즈 런처에서 로그인합니다. 계정이 없으면 먼저 만듭니다. 받은 항목은 이 계정에 남습니다."),
            ("공식 스토어 페이지 열기", "아래 ‘공식 페이지에서 받기’ 버튼으로 게임 페이지를 엽니다. 로그인 상태라면 바로 가격이 보입니다."),
            ("0원 확인 후 받기", "가격이 0원으로 표시되면 ‘받기’를 누릅니다. 0원 결제이므로 카드 정보를 새로 입력하는 화면은 나오지 않습니다."),
            ("라이브러리에서 확인", "에픽게임즈 런처의 라이브러리에 항목이 생깁니다. 설치를 미뤄도 소장 상태는 유지됩니다."),
        ]
        if deal.get("status") == "upcoming":
            steps = [
                ("에픽게임즈 계정으로 로그인", "지금 로그인해 두면 시작 시각에 바로 받을 수 있습니다."),
                ("시작 시각 기다리기", f"{fmt_dt(deal.get('start_kst'))}이 지나야 무료 표시가 나타납니다. 그 전에는 정가로 표시됩니다."),
                ("무료 표시 확인 후 받기", "시작 뒤 공식 페이지에서 가격이 0원인지 확인하고 ‘받기’를 누릅니다."),
                ("라이브러리에서 확인", "받은 항목은 에픽게임즈 런처 라이브러리에 남습니다."),
            ]
        return steps

    steps = [
        ("스팀 계정으로 로그인", "스팀 클라이언트나 웹 스토어에서 로그인합니다. 받은 항목은 이 계정에 남습니다."),
        ("무료 소장 기간 확인", "게임 페이지의 ‘무료 소장’ 안내와 종료 시각을 확인합니다. 무료 주말(기간 내 플레이만 가능)과는 다른 형태입니다."),
        ("라이브러리에 추가", "가격이 무료로 표시되면 ‘라이브러리에 추가’ 또는 ‘설치’를 누릅니다. 설치까지 하지 않아도 소장은 유지됩니다."),
        ("라이브러리에서 확인", "스팀 라이브러리에서 받은 항목을 확인합니다. 이후 다시 설치해 플레이할 수 있습니다."),
    ]
    if deal.get("kind") == "dlc":
        steps = [
            ("본편 보유 확인", f"이 항목은 《{(deal.get('base_game') or {}).get('name', '본편')}》의 추가 콘텐츠입니다. 본편을 가지고 있는지 먼저 확인합니다."),
            ("스팀 계정으로 로그인", "본편을 보유한 계정으로 로그인해야 라이브러리에서 함께 관리됩니다."),
            ("무료 소장 기간 확인", "DLC 페이지에 표시된 무료 종료 시각을 확인합니다. 기간이 지나면 정가로 돌아갑니다."),
            ("라이브러리에 추가", "가격이 무료로 표시되면 ‘라이브러리에 추가’를 누릅니다. 본편을 설치하면 콘텐츠가 함께 적용됩니다."),
        ]
    return steps


def cautions(deal: dict) -> list[str]:
    notes: list[str] = []
    if deal.get("note_ko"):
        notes.append(clean(deal["note_ko"]))
    end = deal.get("end_kst")
    if deal.get("status") == "upcoming":
        notes.append(f"아직 받을 수 없습니다. {fmt_dt(deal.get('start_kst'))} 이후에 공식 페이지에서 받을 수 있습니다.")
    else:
        notes.append(f"마감은 {fmt_dt(end, year=True)}입니다. 이 시각이 지나면 정가로 돌아가고, 그 뒤에는 무료로 받을 수 없습니다.")

    if deal.get("base_game"):
        notes.append(
            f"본편 《{deal['base_game']['name']}》 없이는 사용할 수 없는 추가 콘텐츠입니다. "
            "본편 없이 받아 두는 것은 가능하지만, 실제로 쓰려면 본편이 필요합니다."
        )
    if deal.get("source") == "epic":
        if not any("영구 소장" in n for n in notes):
            notes.append("에픽게임즈의 기간 한정 무료 게임은 기간 안에 받으면 계정에 영구 소장됩니다.")
        notes.append("무료 게임을 받는 데 결제 정보는 필요하지 않습니다.")
        notes.append("무료 게임은 보통 계정당 1회 제공됩니다. 한국 계정 기준으로 확인한 항목이며, 스토어의 지역 제한이나 계정 상태에 따라 받을 수 없는 경우가 있습니다.")
    else:
        notes.append("스팀의 무료 소장 프로모션은 기간 안에 라이브러리에 추가하면 계정에 남습니다. 무료 주말은 소장이 아니라 기간 내 플레이만 가능한 형태입니다.")
        notes.append("무료 소장으로 받은 게임에는 스팀 트레이딩 카드가 지급되지 않는 경우가 있습니다. 스팀 공식 페이지에도 이 조건이 안내됩니다.")
    if deal.get("source") == "steam" and deal.get("korean_support") is not None:
        kor = deal["korean_support"]
        parts = [name for key, name in (("interface", "인터페이스"), ("subtitle", "자막"), ("voice", "음성")) if kor.get(key)]
        notes.append(
            ("공식 스토어 표기 기준 한국어 지원: " + "·".join(parts) + ".") if parts else "공식 스토어 표기 기준 한국어를 지원하지 않습니다."
        )
    notes.append("가격과 기간은 공식 스토어 화면이 최종 기준입니다. 이 페이지의 값과 다르면 스토어 안내를 따르세요.")
    return notes


def after_claim(deal: dict) -> list[str]:
    if deal.get("kind") == "mystery":
        return [
            "공개된 뒤 이 페이지는 실제 게임 정보로 다시 만들어집니다. 그때 정가·한국어 지원·장르가 함께 표시됩니다.",
            "받지 못한 채 기간이 지나면 다음 무료 배포로 넘어가므로, 알림을 걸어 두는 편이 좋습니다.",
        ]
    paragraphs = [
        "받은 항목은 해당 스토어 계정의 라이브러리에 남습니다. 설치를 미뤄도 소장 상태는 유지되고, 나중에 다시 내려받아 플레이할 수 있습니다.",
        "게임을 지웠다가 다시 설치해도 라이브러리에 있는 한 다시 구매할 필요는 없습니다.",
    ]
    if deal.get("kind") == "dlc":
        paragraphs.append("DLC는 본편을 설치한 상태에서 함께 내려받게 됩니다. 본편을 지우면 DLC도 같이 정리될 수 있으니 보관 여부를 확인하세요.")
    else:
        paragraphs.append("계정을 바꾸면 라이브러리도 함께 따라가지 않으므로, 받을 때 사용한 계정을 기억해 두세요.")
    return paragraphs


def faq(deal: dict) -> list[tuple[str, str]]:
    title = deal["title"]
    store = store_label(deal, short=True)
    end, start = deal.get("end_kst"), deal.get("start_kst")
    price = price_text(deal)
    items: list[tuple[str, str]] = []

    if deal.get("kind") == "mystery":
        items.append((
            f"{title} 무료 배포, 언제 시작하나요?",
            f"{fmt_dt(start, year=True)}에 시작해 {fmt_dt(end, year=True)}까지 진행됩니다. 공개 전에는 게임명과 정가가 모두 비공개입니다.",
        ))
        items.append((
            "지금 받아 둘 수 있나요?",
            "아직 받을 수 없습니다. 공개 시각이 지나야 스토어에 무료 표시가 나타나고, 그때 이 페이지도 실제 게임 정보로 바뀝니다.",
        ))
        items.append((
            "어떤 게임인지 미리 알 수 있나요?",
            "공식 데이터에도 게임명이 비공개로 들어 있어, 확인되지 않은 추측은 싣지 않습니다. 공개 시각 이후에 정확한 정보를 확인할 수 있습니다.",
        ))
        items.append((
            "받아 두면 계정에 남나요?",
            "에픽게임즈의 기간 한정 무료 게임은 기간 안에 받으면 계정에 영구 소장됩니다. 공개 뒤 기간 안에 받아 두면 됩니다.",
        ))
        items.append((
            f"{store} 계정이 없어도 되나요?",
            "받으려면 계정이 필요합니다. 공개 전에 미리 만들어 로그인해 두면 시작 시각에 바로 받을 수 있습니다.",
        ))
        return items

    if deal.get("status") == "upcoming":
        items.append((
            f"{title} 무료 배포는 언제부터 시작하나요?",
            f"{fmt_dt(start, year=True)}부터 {fmt_dt(end, year=True)}까지 무료입니다. 시작 전에는 정가로 표시됩니다.",
        ))
        items.append((
            "지금 미리 받아 둘 수 있나요?",
            "아직 받을 수 없습니다. 시작 시각이 지나야 스토어에 무료 표시가 나타나고, 그때 ‘받기’를 누르면 됩니다.",
        ))
    else:
        items.append((
            f"{title} 무료 배포는 언제까지인가요?",
            f"{fmt_dt(end, year=True)}까지 무료입니다. 마감까지 약 {remaining_text(end)} 남았고, 이후에는 정가로 돌아갑니다.",
        ))
        items.append((
            f"{title} 무료 배포는 어디에서 받나요?",
            f"{store}의 공식 게임 페이지에서 받습니다. 이 페이지의 ‘공식 페이지에서 받기’ 버튼으로 바로 이동할 수 있습니다.",
        ))

    if price:
        items.append((
            "정가는 얼마인가요?",
            f"공식 스토어 표기 정가는 {price}입니다. 무료 기간에 받으면 이 금액을 내지 않습니다.",
        ))
    items.append((
        "받은 게임은 계속 내 계정에 남나요?",
        "기간 한정 무료 소장 형태라면 기간 안에 받은 뒤 계정에 계속 남습니다. 무료 주말처럼 기간 내 플레이만 가능한 형태와는 다릅니다.",
    ))
    if deal.get("source") == "epic":
        items.append((
            "받을 때 결제 정보를 입력해야 하나요?",
            "0원으로 표시된 무료 게임은 결제 정보를 새로 입력하지 않고 받을 수 있습니다. 유료 항목이 섞여 있지 않은지 가격이 0원인지 확인하세요.",
        ))
    if deal.get("kind") == "dlc":
        items.append((
            "본편이 없어도 받을 수 있나요?",
            "라이브러리에 추가하는 것 자체는 가능하지만, 실제로 사용하려면 본편이 필요합니다. 본편 보유 여부를 먼저 확인하세요.",
        ))
    if deal.get("source") == "steam":
        kor = deal.get("korean_support")
        if kor:
            parts = [name for key, name in (("interface", "인터페이스"), ("subtitle", "자막"), ("voice", "음성")) if kor.get(key)]
            answer = ("공식 스토어 표기 기준으로 한국어 " + "·".join(parts) + josa(parts[-1], "을", "를") + " 지원합니다.") if parts else "공식 스토어 표기 기준으로 한국어를 지원하지 않습니다."
        else:
            answer = "공식 스토어 응답에 한국어 지원 정보가 없어 확인되지 않았습니다. 스토어 언어 표기를 직접 확인하세요."
        items.append(("한국어로 즐길 수 있나요?", answer))
    return items[:6]


def build_sections(deal: dict) -> dict:
    return {
        "intro": intro(deal),
        "genres": genre_paragraphs(deal),
        "audience": audience(deal),
        "points": play_points(deal),
        "schedule": schedule(deal),
        "steps": steps(deal),
        "cautions": cautions(deal),
        "after": after_claim(deal),
        "faq": faq(deal),
    }


def text_length(deal: dict) -> int:
    """본문 길이 점검용: 생성되는 한국어 문단의 글자 수 합계."""
    data = build_sections(deal)
    chunks: list[str] = []
    for key in ("intro", "genres", "audience", "points", "schedule", "cautions", "after"):
        chunks.extend(data[key])
    chunks.extend(f"{t} {b}" for t, b in data["steps"])
    chunks.extend(f"{q} {a}" for q, a in data["faq"])
    return sum(len(c) for c in chunks)
