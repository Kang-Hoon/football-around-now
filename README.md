# football-around-now
지금 당신 주변의 축구, **F**ootball **A**round **N**ow (FAN)

내 위치에서 가까운 오늘의 축구 경기를 찾아 주는 웹페이지예요. 오늘 근처에 경기가 없으면, 앞으로 경기가 남아 있는 경기장 중 가장 가까운 곳의 다음 경기를 알려 줘요.

- 사이트: https://kang-hoon.github.io/football-around-now/ (GitHub Pages 설정 후)
- 위치: 브라우저 GPS, 도시 선택, 지도 클릭
- 날짜·반경(30~200 km) 선택, 2주치 근처 경기 목록, 리그별 현황

## 다루는 리그

| 리그 | 데이터 출처 | 비고 |
|---|---|---|
| J1·J2·J3 | [J리그 데이터사이트](https://data.j-league.or.jp/SFMS01/) | 2026/27 추춘제 |
| JFL (일본 4부) | [JFL 공식](https://www.jfl.or.jp/) | 날짜 미정 경기는 예정일 첫날로 표시 |
| K리그1·K리그2 | [K리그 공식](https://www.kleague.com/) | 13개월 앞까지 조회 |
| 프리미어리그·챔피언십·리그 원·리그 투 | ESPN scoreboard API | 200일 앞까지 하루 단위 조회, 현지 시간 + 한국 시간 표시 |
| 스코틀랜드 프리미어십 | ESPN scoreboard API | 스플릿 이후 일정은 발표되면 자동 반영 |
| 컴리 프리미어 (웨일스 1부) | [웨일스축구협회](https://faw.cymru/cymru-leagues/cymru-premier/fixtures-and-results/) | 경기장은 홈팀 홈구장 기준 |
| 분데스리가·2. 분데스리가·3. 리가 | [OpenLigaDB](https://www.openligadb.de/) | 경기장은 홈팀 홈구장 기준 |
| 리그 1·리그 2 | ESPN scoreboard API | |
| 리그 3 (프랑스 3부, 2026/27 신설) | [FFF 공식 일정표 PDF](https://s3.eu-west-3.amazonaws.com/ligue1.image/cms/Calendrier_LIGUE_3_2026_2027_3f0f0527a5.pdf) → `data/ligue3_2026.json` | 라운드 예정일만 있음. FFF 사이트가 자동 접속을 막아서 새 일정이 나오면 손으로 갱신 |
| 라리가·라리가 2 | ESPN scoreboard API | 카나리아 제도 경기장은 `Atlantic/Canary` 시간대 |
| 프리메라 페데라시온 (스페인 3부, 2개 그룹) | [RFEF 공식 일정표 PDF](https://rfef.es/sites/default/files/2026-06/Primera_Federacion_Grupo_I.pdf) → `data/rfef_2026.json` | 라운드 예정일(일요일)만 있음. 킥오프 시간은 매주 따로 발표돼서 손으로 갱신 |
| 세리에 A·세리에 B | ESPN scoreboard API | |
| 세리에 C (이탈리아 3부, 3개 그룹) | [TuttoMercatoWeb](https://www.tuttomercatoweb.com/calendario_classifica/serie_c/2026-2027) | 킥오프 시간 포함, 매일 자동 갱신. 경기장은 홈팀 홈구장 기준 |
| 에레디비시·에이르스테 디비시 (네덜란드 1~2부) | ESPN scoreboard API | |
| 벨기에 프로 리그 (1부) | ESPN scoreboard API | |
| 챌린저 프로 리그 (벨기에 2부) | [proleague.be](https://www.proleague.be/cpl-kalender) 페이지 데이터 | 공식 사이트가 이번 라운드만 공개 → 매일 그 주 경기를 받아 쌓음 |
| 쉬페르 리그 (튀르키예 1부) | ESPN scoreboard API | |
| 1. 리그 (튀르키예 2부) | [TFF 주차별 일정](https://www.tff.org/Default.aspx?pageID=142) | 전 라운드 날짜, 킥오프 시간은 확정된 라운드만 |
| 리가 MX·리가 데 엑스판시온 MX (멕시코 1~2부) | ESPN scoreboard API | 경기장별 시간대(티후아나·몬테레이·칸쿤 등). 다음 시즌 일정은 발표되면 자동 반영 |
| MLS·USL 챔피언십·USL 리그 원 (미국·캐나다) | ESPN scoreboard API | 경기장별 시간대. 경기장 미정 경기는 홈구장 기준. 일정 미발표 리그는 시즌 종료 경기장으로 표시 |
| NCAA 디비전 I 남자·여자 (미국 대학) | ESPN scoreboard API | 570여 개 학교 홈구장. 좌표는 대부분 [GeoNames 도시 데이터(all-the-cities)](https://www.npmjs.com/package/all-the-cities) 기준 학교 소재 도시 (`venues.json`의 `approx: true`) |
| AFC 챔피언스리그 엘리트·투 | ESPN scoreboard API | 경기장별 현지 시간대(`venues.json`의 `tz`) 사용. 새 경기장은 `teams.json`의 `afc_venue`에 추가 |
| 중국 슈퍼리그·갑급리그 | 위키백과 (연고지) | 시즌 종료, 홈구장만 표시 |
| K3·K4, 일본 지역리그(5부) | — | 공개 일정 데이터 없음 |

## 구조

```
site/                 GitHub Pages로 배포되는 정적 사이트
  index.html          페이지 (외부 라이브러리 없음)
  fixtures.json       경기 일정 (매일 자동 갱신)
  land.json           지도용 해안선 (동아시아·유럽, Natural Earth 1:50m, world-atlas)
data/
  venues.json         경기장 이름·도시·좌표
  teams.json          팀 약칭 → 한국어 이름, 기본 홈구장
  offseason.json      시즌 종료 리그의 클럽과 홈구장
  ligue3_2026.json    프랑스 리그 3 일정 (공식 PDF에서 추출)
  rfef_2026.json      스페인 프리메라 페데라시온 일정 (공식 PDF에서 추출)
scripts/
  update_fixtures.py  일정 수집 스크립트 (파이썬 표준 라이브러리만 사용)
.github/workflows/
  update-and-deploy.yml  매일 05:17 KST 일정 갱신 + Pages 배포
```

## 직접 실행

```bash
python3 scripts/update_fixtures.py     # site/fixtures.json 갱신
python3 -m http.server -d site 8000    # http://localhost:8000
```

수집 중 한 출처가 실패하면 그 리그는 이전 데이터를 유지하고, `fixtures.json`의 `warnings`에 기록해요. 처음 보는 경기장 약칭이 나오면 홈팀 홈구장으로 대신 표시하고 경고를 남기니, `data/venues.json`에 추가해 주세요.

## GitHub Pages 켜기

저장소 **Settings → Pages → Build and deployment → Source**를 **GitHub Actions**로 바꾸면 돼요. 그다음 Actions 탭에서 `Update fixtures and deploy`를 한 번 실행하세요.

## 참고

- 경기장 좌표는 대부분 위키백과 기준이고, 일부는 근사치예요.
- 시간은 현지 시간(한국·일본 UTC+9)이에요.
- 리그별 현황표의 설명 문구는 `site/index.html`의 `renderStatus()`에 직접 적혀 있어서, 시즌이 바뀌면 손으로 고쳐야 해요.
