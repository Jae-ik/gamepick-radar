# 겜픽 레이더 (GamePick Radar)

에픽게임즈 스토어와 스팀 스토어의 **공식 데이터**를 하루 세 번 확인해, 지금 무료로 받을 수 있는 게임과 다음
무료 배포 예고를 한국시간(KST) 기준으로 정리하는 정적 사이트입니다.

- 사이트: https://jae-ik.github.io/gamepick-radar/
- 갱신: 매일 09:00 · 15:00 · 21:00 (KST), GitHub Actions
- 데이터: 에픽게임즈 무료 게임 프로모션 JSON(한국/한국어), 스팀 100% 할인 검색 + 앱 상세 정보(한국)

## 구조

```
.
├── .github/workflows/update.yml   # 수집 → 빌드 → 변경 시 자동 커밋
├── scripts/
│   ├── fetch_deals.py             # 공식 데이터 수집 (표준 라이브러리만 사용)
│   ├── content_ko.py              # 상세 페이지 한국어 본문 생성 (장르·일정·FAQ)
│   ├── build.py                   # data/ + templates/ → dist/ 정적 사이트 생성
│   └── check_site.py              # 링크·메타·JSON-LD·본문 길이 검사
├── templates/                     # 페이지 템플릿 ({{KEY}} 치환)
├── static/                        # CSS / JS / 파비콘
├── data/
│   ├── deals.json                 # 진행 중·예정 (자동 생성)
│   ├── history.json               # 종료된 배포 기록 (자동 누적)
│   └── overrides.json             # 검증된 보충 설명 (수동 편집)
├── dist/                          # 빌드 결과 (원본 산출물, calendar.ics 포함)
└── docs/                          # GitHub Pages 게시용 복사본 (main 브랜치 /docs)
```

## 로컬 실행

```bash
python3 scripts/fetch_deals.py   # 공식 데이터 수집
python3 scripts/build.py         # dist/ 생성
python3 scripts/check_site.py    # 링크·메타·JSON-LD·본문 길이 검사
python3 -m http.server 8787 --directory dist   # http://127.0.0.1:8787
```

외부 패키지가 필요 없습니다. Python 3.11 이상이면 동작합니다.

## 데이터 규칙

- 공식 URL이 확인된 항목만 게시합니다.
- 시작·종료 시각은 한국시간으로 변환해 표시하고, 종료 시각을 확인할 수 없는 항목은 제외합니다.
- 에픽게임즈 응답의 0% 프로모션만 무료로 판정합니다(할인율이 있는 항목은 제외).
- 스팀은 100% 할인(무료 소장)만 수집합니다. 무료 주말은 공식 검색으로 확인되지 않아 다루지 않습니다.
- 한 소스가 실패하면 마지막 정상 데이터를 유지하고 `stale` 로 표시합니다.
- 기간이 끝난 항목은 `data/history.json`으로 옮겨 아카이브로 남깁니다.
- 상세 페이지 본문은 `scripts/content_ko.py`가 공식 데이터만으로 만듭니다. 확인되지 않은 장르·지원 언어·기능은
  쓰지 않고, 장르 설명은 "장르 일반론"으로만 표기합니다. 손으로 쓴 보충 설명이 없는 새 게임도 본문 600자 이상이
  나오며, `check_site.py`가 본문 길이와 필수 메타태그·JSON-LD를 검사해 얇은 페이지가 배포되지 않게 막습니다.

## 배포

`build.py`는 `dist/`와 `docs/`에 같은 결과를 만듭니다. `docs/`를 `main` 브랜치에 커밋하고, GitHub Pages의 게시 폴더를 `/docs`로 설정하면 게시됩니다. (브랜치 배포는 `/` 또는 `/docs`만 선택할 수 있습니다.)
사이트 주소가 바뀌면 `site.config.json`의 `base_url`을 수정한 뒤 다시 빌드하세요.

## 고지

이 사이트는 에픽게임즈, 밸브(스팀), 각 게임 개발사·퍼블리셔와 제휴 관계가 없는 비공식 정보 사이트입니다.
게임명과 상표는 각 권리자의 소유이며, 가격과 기간은 공식 스토어 페이지가 최종 기준입니다.
