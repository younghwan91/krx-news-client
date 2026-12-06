# ROADMAP

[AUDIT_MASTER.md](AUDIT_MASTER.md) 결함의 처리 상태와 남은 일, 그리고 코드에 근거한 구조 확장 방향을 적은 문서다.
구조는 [ARCHITECTURE.md](ARCHITECTURE.md), 파일별 소견은 [docs/code_reviews/](docs/code_reviews/README.md) 를 본다.

- 기준: `main` `4c14f24` (2026-12-07). 감사 문서는 #43 이 처음 넣었고, #46 이 6절(M4–M6, 그 밖 Low)을 더한 판을 따른다.
- 끝난 것: 아래 1절과 같다. Critical·High·Medium 은 모두 고쳤고, 남은 것은 Low 와 `watch` 증분 폴링(P4)이다.
- 진행 중인 PR: #50 이 CI 에 mypy 잡과 pre-commit 을 넣는다.
- 이 레포가 하지 않는 일은 CLAUDE.md "설계 결정" 을 따른다. 서버·스케줄러·저장 계층을 다시 넣지 않고, 토스 WTS 수급·호가·순위도 넣지 않는다. 이 로드맵도 그 범위 안에서만 움직인다.

## 1. 끝난 것

| 감사 ID | 요지 | 이슈 | 고친 PR |
|---|---|---|---|
| C1 | Windows `tzdata` 의존성과 Windows import 스모크 CI | — | #44 |
| H1·H2 | 한 번 부르는 DART·뉴스 조회가 오류를 빈 목록으로 돌려준다 | — | #44 |
| M4 | `watch` 가 DART 오류 한 번에 뉴스 폴링까지 멈춘다 | [#52](https://github.com/younghwan91/krx-news-client/issues/52) | #65 |
| M5 | 문자열 하나를 `tickers` 로 주면 글자 단위로 쪼개진다 | [#53](https://github.com/younghwan91/krx-news-client/issues/53) | #66 |
| S1 | `--csv` 수식 주입(CSV injection) | [#54](https://github.com/younghwan91/krx-news-client/issues/54) | #67 |
| M2 | 비JSON 응답·깨진 zip 이 엉뚱한 예외가 된다 | [#55](https://github.com/younghwan91/krx-news-client/issues/55) | #68 |
| M1 | `quarter_ranges` 가 역순 기간이면 0건을 돌려준다 | [#56](https://github.com/younghwan91/krx-news-client/issues/56) | #69 |
| M3 | `doctor` 가 첫 키만 검사한다 | [#57](https://github.com/younghwan91/krx-news-client/issues/57) | #70 |
| P1 | `limit` 을 채운 뒤에도 마지막 페이지까지 받는다 | [#58](https://github.com/younghwan91/krx-news-client/issues/58) | #71 (P4 는 남음, 2절) |
| M6 | 전 종목 경로에서 `rcept_no` 중복을 걷어내지 않는다 | [#60](https://github.com/younghwan91/krx-news-client/issues/60) | #72 |
| P2·P3 | `corpCode.xml`·원문 파싱이 이벤트 루프를 막는다. 압축 해제 상한이 없다 | [#59](https://github.com/younghwan91/krx-news-client/issues/59) | #73 |
| L1–L3, 6절 Low | 소문자 코드, `now()` 로 채운 시각, `watch` 첫 화면, 네이버 1,099건, `null` 필드, `disclosure_row` KST 날짜 | [#61](https://github.com/younghwan91/krx-news-client/issues/61) | #74 |
| 4절 일부 | 네이버의 쓰지 않는 모듈 로거 | — | #47 |

엣지 케이스 테스트는 #45, 타입 힌트·docstring 은 #47 에서 들어왔다.

## 2. 남은 일

이슈는 아직 없다. 필요해지면 묶음 단위로 만든다.

| 묶음 | 감사 ID | 요지 | 위치 |
|---|---|---|---|
| 비용 | P4 | `watch` 가 폴링마다 오늘 공시를 처음부터 다시 받는다. #71 의 실제 요청 확인(2026-12-07)에서 같은 날 안의 순서가 접수번호 순이 아니라고 나왔다. 그래서 "한 페이지가 모두 본 접수번호면 멈춤" 은 새 공시를 놓칠 수 있어 넣지 않았다 | `cli.py` `watch_once`, `queries.py` |
| 입력 경계 | L4 | CLI 가 `DART_API_KEY` 만 보고 키 유무를 판단한다. `_2`·`_3` 만 있으면 이름 해석과 `watch` 공시가 꺼진다 | `cli.py` `_codes`, `_cmd_watch` |
| 입력 경계 | L5 | 토스 대시보드 파서가 형식 변경을 `strict=True` 에서도 `[]` 로 삼킨다. 토스가 막혀 있어 지금은 영향이 없다 | `scrapers/toss.py` `scrape_news` |
| 입력 경계 | 6절 | 모델이 시간대 없는(naive) datetime 을 받는다. 9시간 밀림(86cc785)과 같은 종류다 | `models/schemas.py` `published_at` |
| 입력 경계 | 6절 | `Deduplicator` 에 `max_size` 보다 큰 묶음이 오면, 같은 항목을 폴링 때마다 새것으로 낸다 | `dedup.py` `filter_new` |
| 입력 경계 | 6절 | MCP `limit`·`max_chars` 에 상한이 없다 | `mcp_server.py` |
| 동시성 | 6절 | 키 회전 커서(`_key_cursor`)를 인스턴스가 공유한다. `gather` 로 동시에 쓰면 한도 초과로 오판할 수 있다 | `scrapers/dart.py` `_next_key` |
| 성능 | P5–P8 | 회사별 조회를 하나씩 기다린다. 회사 목록 첫 로드가 겹칠 수 있다. MCP 가 호출마다 클라이언트를 새로 연다. `_suggest` 가 색인을 다시 만든다. 네이버 `sim` 정렬에는 조기 종료가 없다 | `queries.py`, `companies.py`, `mcp_server.py`, `scrapers/naver.py` |
| 보안·CI 위생 | S2–S4 | `.gitignore` 가 `.env.*` 를 막지 않는다. `ci.yml` 에 `permissions` 가 없다(#50 이 `contents: read` 를 더한다). `publish.yml` 은 태그·버전 일치를 검사하지 않고, 배포 전 테스트가 없으며, 액션 ref 가 움직인다. `hashlib.md5` 에 `usedforsecurity=False` 가 없다(FIPS) | `.gitignore`, `.github/workflows/`, `scrapers/base.py` |
| 데드 코드 | 4절 | 중복 구현을 한 곳으로 모은다: `_since_to_datetime`, `parse_pub_date`=`parse_rss_date`, `_TAG_RE`. `mcp_types` import 는 `mcp.types` 로 바꾼다. scripts 의 `SERIES` 와 `--with numpy` 도 정리한다 | `scrapers/toss.py`, `scrapers/naver.py`, `scrapers/yonhap.py`, `mcp_server.py`, `scripts/` |
| 점검 | 6절 | `doctor` 가 mcp 2.x 인지까지는 보지 않는다 | `doctor.py` |

### 2.1 순서

1. **조용한 오답부터**: naive datetime 거부, `Deduplicator` 큰 묶음. 결과가 백테스트·실매매 입력이라 먼저 한다(CLAUDE.md "공통 데이터 로직").
2. **기능이 꺼지는 경계**: L4, MCP 상한, 키 회전 커서.
3. **보안·CI 위생**: S2–S4. 공개 레포라 `.env.*` 와 `publish.yml` 검증이 앞선다.
4. **비용**: P4, 그다음 P5–P8. P4 는 3.3 의 다른 멈춤 규칙이 먼저 있어야 한다.
5. **정리**: 데드 코드, `doctor` mcp 버전. 3.1 과 함께 하면 한 번에 끝난다.

## 3. 구조 확장 방향

새 기능보다 지금 구조의 이음매를 단단히 하는 쪽이다. 하나하나가 남은 결함 몇 개를 한 번에 없애거나, 이미 고친 결함이 다시 생기지 않게 한다.

### 3.1 종목코드·시간·텍스트 유틸을 중립 모듈로

- 지금 상태:
  - `queries.py` 와 `companies.py` 는 `normalize_stock_code` 하나 때문에 차단된 `scrapers/toss.py` 를 import 한다(ARCHITECTURE 4절).
  - 같은 함수가 여러 곳에 있다:
    - `_since_to_datetime`: `toss.py`, `naver.py`
    - `parse_pub_date`·`parse_rss_date`: `naver.py`, `yonhap.py`
    - `_TAG_RE`: `toss.py`, `naver.py`
- 방향:
  - 종목코드 규칙(`normalize_stock_code`·`looks_like_code`·`check_ticker`·`extract_tickers`)은 의존 없는 `tickers.py` 하나에 모은다. 시간 변환은 `models/schemas.py` 의 `KST` 곁에 둔다.
  - 공개 이름은 기존 모듈에서 다시 내보내 호환을 지킨다.
- 효과:
  - #66(문자열 `tickers`)과 #74(소문자 코드)가 여러 곳에 나눠 넣은 정규화가 한 곳으로 모인다.
  - naive datetime 거부(2절)도 같은 자리에 둔다.

### 3.2 예외에 공통 기반 클래스

- 지금 상태: 소스마다 예외의 기반이 다르다.
  - `DartAPIError`·`DartQuotaExceededError` 는 `Exception`
  - `NaverAPIError` 는 `RuntimeError`
  - `YonhapFeedError`·`TossResponseError` 는 `ValueError`

  그래서 CLI 종료 코드, MCP `expected_errors`, `watch` 의 DART 오류 목록(#65)이 각자 예외 튜플과 except 순서에 기댄다. H2 의 "외부 오류가 인자 오류(2)로 끝난다" 가 바로 이 문제였다.
- 방향:
  - `KrxNewsError` 를 두고 그 아래에 `SourceError`(외부 서비스 → 종료 코드 1)를 둔다. 기존 기반도 함께 상속해 `except ValueError` 를 쓰는 사용자 코드는 그대로 돈다.
  - CLI·MCP·`watch` 는 `SourceError` 하나만 잡는다.
- 효과: 새 소스나 새 오류(#68 의 비JSON 응답 같은)가 생겨도 분기가 자동으로 맞는다.

### 3.3 `watch` 의 증분 멈춤 규칙

- 지금 상태:
  - #71 이 `scrape_disclosures(stop_when=...)` 를 넣었다. `recent_disclosures` 는 `limit` 번째 공시의 접수일보다 이른 날짜가 나오면 멈춘다.
  - `watch` 는 오늘치를 `limit` 없이 받으므로 이 규칙을 탈 수 없다.
- 방향:
  - 같은 날 안의 순서를 믿지 않는 규칙이어야 한다. 예를 들어 지난 바퀴의 `total_count` 와 페이지 수를 기억해 두고, 늘어난 만큼만 앞 페이지에서 받는다.
  - 다른 길로는 `rcept_no` 앞 8자리(접수일)와 그날 본 접수번호 집합으로 끝을 판단하는 방식이 있다.
  - 어느 쪽이든 실제 요청으로 확인한 뒤에 바꾼다. 확인은 키 한도를 먹으므로 사용자 확인 뒤에 한다.
- 효과: P4. `watch` 의 DART 부분이 바퀴마다 1–2호출이 된다.

### 3.4 스크레이퍼 수명

- 지금 상태: `easy` 는 호출마다 스크레이퍼를 열고 닫는다. MCP 도 도구 호출마다 `dart_factory()` 로 새로 연다.
- 방향: MCP 는 `build_server` 안에서 `DartScraper` 하나를 지연 생성해 재사용한다(P7). 키 회전 커서는 그때 `asyncio.Lock` 으로 감싸거나 호출마다 따로 둔다(2절 동시성).
- `easy` 의 호출마다 열고 닫는 방식은 단순함이 장점이라 그대로 둔다.
- 이벤트 루프를 막던 파싱은 #73 이 `asyncio.to_thread` 로 옮겼다. 그래서 오래 사는 MCP 서버에서 클라이언트를 재사용할 때 걸림이 없다.

### 3.5 출력 계층 한 곳에

- 지금 상태: 바꾸는 곳이 흩어져 있다.
  - 평면 dict: `disclosure_row`(`queries.py`)
  - CSV: `_write_csv`. #67 이 수식 이스케이프를 넣었다.
  - DataFrame: `to_dataframe`(`frame.py`)
  - JSON Lines: `watch --json`(#48)
- 방향: 넷을 한 모듈에 모은다. 그 모듈이 한꺼번에 지킨다:
  - CSV 이스케이프
  - KST 날짜 변환(#74)
  - 열 순서
- 효과: 다음 출력 형식이 이미 고친 규칙을 빠뜨리지 않는다.

### 3.6 품질 게이트 래칫

- #50 이 mypy 잡과 pre-commit 을 넣는다.
- 첫 CI 에서 나온 2건은 `pyproject.toml` `[tool.mypy]` 의 모듈별 오류 코드 예외로 기준선을 잡았다. `cli` 의 `var-annotated` 는 #47 이 머지돼 지울 수 있을 가능성이 크다.
- 예외를 다 지운 뒤 `check_untyped_defs`, 그다음 `disallow_untyped_defs` 순으로 올린다.
