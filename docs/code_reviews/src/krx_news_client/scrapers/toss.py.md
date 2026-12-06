# src/krx_news_client/scrapers/toss.py

기준 커밋: ed3ccab

## 1. 역할

토스증권 WTS 의 **비공식 내부 API**(`wts-info-api.tossinvest.com`)에서 뉴스를 받아 `NewsArticle` 로 정규화하는 모듈이다. 세 가지 경로를 제공한다.

- 대시보드 3개 피드 스냅샷(`TossScraper.scrape_news`, `toss.py:177-202`)
- 기사 하나의 상세 본문(`fetch_article_detail_raw`·`fetch_article_detail`, `toss.py:238-300`)
- 종목별 뉴스 히스토리 백필(`company_news_page`·`scrape_company_news`, `toss.py:302-397`)

그리고 토스 응답 해석용 순수 함수(`build_article_url`·`news_id_from_url`·`normalize_stock_code`·`extract_body_text`)와 예외 두 개(`TossResponseError`·`TossBlockedError`)를 둔다.

**설계 제약(결함이 아니다).** 2026-10-30 무렵부터 토스는 브라우저 세션 쿠키 없는 요청을 `400 {"error":{"code":"invalid-client-state"}}` 로 거절한다(`toss.py:71-73`, `toss.py:84-91`, README.md:189). 이 모듈은 그 응답을 `TossBlockedError` 로 바꿔 올리고 재시도·우회하지 않는다(`toss.py:74`, `toss.py:168-175`). 따라서 현재 실제 네트워크에서는 모든 요청 경로가 `TossBlockedError` 로 끝나며, 아래의 파싱·페이징 동작은 "토스가 다시 열리면 쓰이는" 코드다. 또 "조용한 0건보다 예외"가 프로젝트 방침이다(CLAUDE.md:21-22).

### 이 모듈을 import 하는 곳

| 호출부 | 가져오는 것 | 쓰임 |
|---|---|---|
| `src/krx_news_client/__init__.py:36-42` | `TossBlockedError`, `TossResponseError`, `TossScraper`, `news_id_from_url`, `normalize_stock_code` | 공개 API 재수출(`__init__.py:63-69`) |
| `src/krx_news_client/queries.py:15` | `normalize_stock_code` | `stock_code()` 가 `A005930`→`005930` 정규화에 쓴다(`queries.py:39`) |
| `src/krx_news_client/companies.py:23` | `normalize_stock_code` | `looks_like_code`(`companies.py:42`)·`check_ticker`(`companies.py:53`) |
| `src/krx_news_client/models/schemas.py:20` | (주석 참조만) | `_now_kst` 의 9시간 밀림 설명이 이 모듈 상단 주석을 가리킨다 |
| `tests/test_scrapers.py:10`, `tests/test_toss_endpoints.py:9-15`, `tests/test_news_sources.py:26-28,43` | 클래스·헬퍼 | 테스트 |

`easy.py`·`cli.py`·`doctor.py`·`mcp_server.py` 는 `TossScraper` 를 쓰지 않는다(각 파일 import 목록: `easy.py:19-24`, `cli.py:28-43`, `doctor.py:21-24`, `mcp_server.py:23-30`). 토스 차단 뒤 쉬운 입구는 연합뉴스·네이버로 옮겨졌다.

### 이 모듈이 import 하는 것

- 표준 라이브러리: `json`(`toss.py:3`), `logging`(`toss.py:4`), `re`(`toss.py:5`), `urllib.parse`(`toss.py:6`), `date`·`datetime`(`toss.py:7`), `Any`(`toss.py:8`)
- `httpx`(`toss.py:10`): `httpx.Response`·`httpx.HTTPStatusError` 타입 확인용
- `krx_news_client.models.schemas` 의 `KST`·`NewsArticle`·`NewsCategory`·`NewsSource`(`toss.py:12`)
- `krx_news_client.scrapers.base.BaseScraper`(`toss.py:13`) — HTTP 클라이언트·스로틀·재시도·`_make_article`

## 2. 모듈 상수

| 이름 | 위치 | 값 | 의미 |
|---|---|---|---|
| `API_BASE` | `toss.py:23` | `https://wts-info-api.tossinvest.com` | 모든 엔드포인트의 호스트 |
| `DASHBOARD_NEWS_URL` | `toss.py:24` | `{API_BASE}/api/v1/dashboard/wts/news` | 대시보드 피드(POST) |
| `NEWS_DETAIL_URL` | `toss.py:28` | `{API_BASE}/api/v2/news/{news_id}` | 기사 상세(GET). 없는 기사 200 `{"result": null}`, 형식 틀린 ID 400(`toss.py:25-27`) |
| `COMPANY_NEWS_URL` | `toss.py:40` | `{API_BASE}/api/v2/news/companies/{code}` | 종목별 뉴스(GET). 6자리 코드만 받고 다른 형식은 빈 목록(`toss.py:29-31`). `lastPage` 불신, 페이지 내·페이지 간 정렬 부정확(`toss.py:33-39`) |
| `MAX_COMPANY_NEWS_PAGE_SIZE` | `toss.py:48` | `100` | `size` 상한. 101 이상은 토스가 조용히 빈 body, 0 은 400(`toss.py:42-43`) |
| `MAX_COMPANY_NEWS_OFFSET` | `toss.py:49` | `10_000` | `number * size` 상한. 넘으면 400 `bad-request.pagination-limit`(`toss.py:44-47`) |
| `PAGINATION_LIMIT_CODE` | `toss.py:50` | `"bad-request.pagination-limit"` | 오프셋 한계 400 의 `error.code` |
| `FEED_TYPES` | `toss.py:53-57` | `ALL_HIGHLIGHT→MARKET`, `HOT→BREAKING`, `SOARING_STOCK→STOCK` | 대시보드 피드 종류 → `NewsCategory` |
| `_BODY_BLOCK_TYPES` | `toss.py:59` | `("summary", "sub_headline", "text")` | 본문으로 잇는 상세 블록 종류 |
| `_STOCK_CODE_RE` | `toss.py:60` | `^[0-9A-Z]{6}$` | 종목별 뉴스용 코드 검증 |
| `BLOCKED_ERROR_CODE` | `toss.py:73` | `"invalid-client-state"` | 세션 차단 400 의 `error.code`(2026-11-26 실측, `toss.py:71-72`) |
| `BLOCKED_HELP` | `toss.py:75-80` | 영문 안내문 | `TossBlockedError` 메시지. 대체 소스(`YonhapScraper`·`NaverNewsScraper.from_env()`)를 안내한다 |
| `_TAG_RE` | `toss.py:107` | `<[^>]+>` | 상세 블록의 HTML 태그 제거 |

모듈 상단 주석(`toss.py:17-21`)은 토스 `createdAt` 이 오프셋 없는 KST 벽시계라는 사실과 2026-09-13 의 9시간 밀림 사고를 기록한다. `_parse_date`(`toss.py:462-478`)가 그 대책이다.

## 3. 공개 인터페이스

| 이름 | 종류 | 시그니처 | 반환 | 예외 | 비고 |
|---|---|---|---|---|---|
| `TossResponseError` | 예외 클래스 | `TossResponseError(ValueError)` (`toss.py:63`) | — | — | 응답 모양 이상. `ValueError` 하위라 `except ValueError` 에도 잡힌다 |
| `TossBlockedError` | 예외 클래스 | `TossBlockedError(response: httpx.Response \| None = None)` (`toss.py:83-95`) | — | — | `TossResponseError` 하위. `.response` 에 원 응답, 메시지는 `BLOCKED_HELP` |
| `build_article_url` | 함수 | `(news_id: str) -> str` (`toss.py:110`) | `https://tossinvest.com/news?contentType=news&contentParams=%7B%22id%22%3A...%7D` | `json.dumps` 가 못 다루는 타입이면 `TypeError` | `NewsArticle.url` 이자 `id` 해시 입력 |
| `news_id_from_url` | 함수 | `(url: str) -> str \| None` (`toss.py:120`) | newsId 또는 None | 없음(파싱 오류는 None) | `build_article_url` 의 역 |
| `normalize_stock_code` | 함수 | `(code: str) -> str` (`toss.py:129`) | 7자리 `A…` 면 접두어 뗀 6자리, 아니면 strip 한 원문 | 없음 | 해외 코드(`AMX…`, `NAS…`)는 보존 |
| `extract_body_text` | 함수 | `(blocks: list[dict] \| None) -> str` (`toss.py:151`) | 본문 블록을 태그 없이 `\n` 으로 이은 문자열 | 블록이 dict 가 아니면 `AttributeError` | |
| `TossScraper` | 클래스 | `TossScraper()` (`BaseScraper.__init__`, base.py:71-74) | — | — | `async with` 지원(base.py:76-80) |
| `TossScraper.source` | 클래스 속성 | `NewsSource.TOSS` (`toss.py:162`) | | | `id` 접두어 `toss:` |
| `TossScraper.base_url` | 클래스 속성 | `API_BASE` (`toss.py:163`) | | | `BaseScraper` 가 쓰지 않는다(모든 URL 이 절대 경로) |
| `TossScraper.min_delay`/`max_delay` | 클래스 속성 | `0.5` / `1.5` 초 (`toss.py:164-165`) | | | 요청 간 무작위 지연(base.py:111-116). 테스트는 0 으로 덮는다 |
| `TossScraper.default_headers` | 클래스 속성 | `{"Referer": "https://tossinvest.com/"}` (`toss.py:166`) | | | User-Agent 는 base 의 브라우저 UA 무작위(base.py:99) |
| `TossScraper.timeout` | 상속 속성 | `15.0` 초 (base.py:66) | | | |
| `TossScraper.max_retries` | 상속 속성 | `3` (base.py:67) | | | 429·5xx·네트워크 오류만 재시도 |
| `scrape_news` | async 메서드 | `(*, strict: bool = False) -> list[NewsArticle]` (`toss.py:177`) | 3 피드 기사 이어 붙인 목록(피드 순서, 중복 제거 없음) | `TossBlockedError`(항상), `strict=True` 면 첫 실패 그대로 | |
| `fetch_article_detail_raw` | async 메서드 | `(news_id_or_url: str) -> dict \| None` (`toss.py:238`) | `result.kr` dict, 없으면 None | `TossBlockedError`, 400·404 외 `httpx.HTTPStatusError`, `httpx.RequestError`, 비 JSON 이면 `json.JSONDecodeError` | |
| `fetch_article_detail` | async 메서드 | `(news_id_or_url: str) -> NewsArticle \| None` (`toss.py:268`) | 본문·요약·감성·원문 URL 을 채운 `NewsArticle` | raw 와 같음 + `pydantic.ValidationError` 가능 | `category` 는 항상 `MARKET` |
| `company_news_page` | async 메서드 | `(code: str, number: int = 1, size: int = 100) -> tuple[list[dict], bool]` (`toss.py:302-304`) | `(body 원본 dict 목록, lastPage)` | `ValueError`(코드·페이지 인자), `TossResponseError`(body 없음), `TossBlockedError`, `httpx.HTTPStatusError` | 요청 전 검증 |
| `scrape_company_news` | async 메서드 | `(code: str, *, since: date \| datetime \| None = None, max_pages: int = 10, page_size: int = 100) -> list[NewsArticle]` (`toss.py:332-339`) | 최신순, `news_id` 중복 제거 | `ValueError`, `TossResponseError`, `TossBlockedError`, `httpx.HTTPStatusError`(1페이지 400 등) | 오프셋 한계에서 경고 후 멈춤 |
| `close`·`get_client`·`fetch`·`fetch_post` | 상속 | base.py:82-122 | | | |

## 4. 데이터 흐름

### 4.1 공통 HTTP 경로

모든 요청은 `BaseScraper.fetch`(GET, base.py:118-119) 또는 `fetch_post`(POST, base.py:121-122) → `TossScraper._request`(`toss.py:168-175`) → `BaseScraper._request`(base.py:124-156) 순으로 간다.

1. `get_client()`(base.py:82-102): 현재 이벤트 루프에 묶인 `httpx.AsyncClient` 를 만들거나 재사용한다. `timeout=15.0`, `follow_redirects=True`, 헤더는 `{"User-Agent": <USER_AGENTS 무작위>, "Referer": "https://tossinvest.com/"}`(base.py:96-100, `toss.py:166`). 루프가 바뀌면 새 클라이언트(base.py:93-94).
2. `_throttle()`(base.py:111-116): 직전 요청 이후 `uniform(0.5, 1.5)` 초가 안 지났으면 기다린다. 인스턴스 단위이며 동시 `gather` 호출에는 직렬화되지 않는다.
3. 최대 3회 시도(base.py:128). `raise_for_status()`(base.py:131) 후 `HTTPStatusError` 는 `scrub_exception`(base.py:136, redact.py:56-69)으로 메시지의 `crtfc_key` 만 가린다(토스 URL 에는 키가 없어 영향 없음). 429·5xx 만 재시도(base.py:56-58, 138): 429 는 10초·20초, 5xx 는 2초·4초 대기(base.py:140). 400·404 등 4xx 는 즉시 올린다. `httpx.RequestError` 도 2초·4초 뒤 재시도(base.py:146-154).
4. `TossScraper._request` 가 `HTTPStatusError` 를 잡아 `_is_blocked(e.response)`(`toss.py:98-104`)면 `TossBlockedError(e.response) from e` 로 바꾼다(`toss.py:173-174`). 아니면 원 예외를 그대로 올린다(`toss.py:175`). 400 은 재시도 대상이 아니라 차단 응답은 **요청 1회**로 끝난다(`tests/test_news_sources.py:203`).

```mermaid
sequenceDiagram
    participant C as 호출자
    participant T as TossScraper
    participant B as BaseScraper._request
    participant S as wts-info-api.tossinvest.com
    C->>T: scrape_news / fetch_article_detail / scrape_company_news
    T->>B: fetch / fetch_post (via TossScraper._request)
    B->>B: get_client, _throttle(0.5~1.5s)
    B->>S: GET/POST (UA 무작위, Referer)
    alt 2xx
        S-->>B: JSON
        B-->>T: Response
    else 429/5xx (최대 3회)
        S-->>B: 오류
        B->>B: sleep 후 재시도
    else 400 invalid-client-state
        S-->>B: 400
        B-->>T: HTTPStatusError
        T-->>C: TossBlockedError (재시도 없음)
    else 그 밖의 4xx
        B-->>T: HTTPStatusError
        T-->>C: HTTPStatusError (경로별 처리)
    end
```

### 4.2 `scrape_news` — 대시보드 스냅샷

입력: `strict` 플래그만. 출력: `list[NewsArticle]`.

1. `FEED_TYPES` 를 정의 순서대로 돈다(`toss.py:193`): `ALL_HIGHLIGHT`(MARKET) → `HOT`(BREAKING) → `SOARING_STOCK`(STOCK).
2. `_fetch_feed(feed_type, category)`(`toss.py:204-216`): `POST DASHBOARD_NEWS_URL`, JSON body `{"type": feed_type}`(`toss.py:207-209`). 쿼리 파라미터·인증 없음.
3. `resp.json()`(`toss.py:210`) → `payload.get("result", {}).get("news", [])`(`toss.py:211`).
4. 항목마다 `_parse_item(item, category)`(`toss.py:215`), None 이면 버린다.
5. 피드 결과를 `articles` 에 이어 붙인다(`toss.py:195`). 피드 간 중복 제거·정렬은 하지 않는다.
6. 예외 처리: `TossBlockedError` 는 무조건 올린다(`toss.py:196-197`). 그 밖의 `Exception` 은 `strict` 면 올리고(`toss.py:199-200`), 아니면 `logger.exception` 후 다음 피드로(`toss.py:201`).

필드 매핑(`_parse_item`, `toss.py:218-236`):

| 원본 키(`result.news[]`) | `NewsArticle` 필드 | 변환 |
|---|---|---|
| `newsId` | `news_id` | 그대로(`toss.py:233`). 비어 있으면 항목 버림(`toss.py:221-222`) |
| `newsId` | `url` | `build_article_url(newsId)`(`toss.py:226`) |
| (url) | `id` | `"toss:" + md5(url)[:12]`(base.py:51-53, 178) |
| `title` | `title` | 그대로. 비어 있으면 항목 버림(`toss.py:221-222`) |
| (피드) | `category` | `FEED_TYPES[feed_type]`(`toss.py:227`) |
| `contentText` | `content` | `item.get("contentText", "")` — 키가 없을 때만 `""`(`toss.py:228`) |
| `summary` | `summary` | `item.get("summary", "")`(`toss.py:229`) |
| `relatedStocks[].stockCode` | `tickers` | `_extract_tickers`: 빈 코드 건너뛰고 `normalize_stock_code`(`toss.py:453-460`) |
| `source`(문자열) | `author` | `item.get("source", "")`(`toss.py:231`) |
| `createdAt` | `published_at` | `_parse_date`: naive 면 `tzinfo=KST`, 오프셋 있으면 존중(`toss.py:462-478`). None 이면 `_make_article` 이 `datetime.now(tz=KST)` 로 채운다(base.py:187) |
| `newsType` | `news_type` | `or ""`(`toss.py:234`) |
| `nation` | `nation` | `or ""`(`toss.py:235`) |
| — | `source` | `NewsSource.TOSS`(`toss.py:162`, base.py:179) |
| — | `collected_at` | `_now_kst()` 기본값(schemas.py:65) |
| — | `sentiment`, `original_url` | 기본값 `""` |

### 4.3 `fetch_article_detail_raw` / `fetch_article_detail` — 기사 상세

입력: newsId 또는 토스 기사 URL.

1. `"://"` 가 들어 있으면 URL 로 보고 `news_id_from_url` 로 newsId 를 꺼내고, 아니면 입력을 newsId 로 쓴다(`toss.py:254`, 같은 계산이 `toss.py:281` 에 한 번 더 있다).
2. newsId 가 비면 None(`toss.py:255-256`).
3. `GET NEWS_DETAIL_URL.format(news_id=…)`(`toss.py:258`). newsId 는 URL 인코딩 없이 경로에 끼워진다.
4. `HTTPStatusError` 중 400·404 는 None(`toss.py:259-261`), 나머지는 올린다(`toss.py:262`). 차단 400 은 이미 `TossBlockedError`(HTTPStatusError 가 아님)로 바뀌어 이 `except` 를 지나친다 — 그래서 차단이 None 으로 뭉개지지 않는다(`tests/test_news_sources.py:211-215`).
5. `resp.json()` → dict 이면 `result` → dict 이면 `kr`(`toss.py:263-265`). `kr` 이 비어 있지 않은 dict 일 때만 반환, 아니면 None(`toss.py:266`).

`fetch_article_detail`(`toss.py:268-300`)은 raw 결과를 받아:

- newsId 없음·detail 없음·`title` 없음이면 None(`toss.py:283-284`).
- `source` 는 `detail.get("source") or {}`(`toss.py:286`).

| 원본 키(`result.kr`) | `NewsArticle` 필드 | 변환 |
|---|---|---|
| `title` | `title` | `detail["title"]`(`toss.py:288`) |
| (요청한 newsId) | `url` | `build_article_url(news_id)`(`toss.py:289`). 응답 `id` 가 아니라 **요청 ID** 로 만든다 — dedup 키 안정(`toss.py:279-280`) |
| (url) | `id` | `toss:` + md5 |
| — | `category` | 고정 `NewsCategory.MARKET`(`toss.py:290`) |
| `content[]`(블록) | `content` | `extract_body_text`: `type ∈ {summary, sub_headline, text}` 블록의 `content` 에서 태그 제거·strip, 빈 것 빼고 `\n` 결합(`toss.py:151-158`) |
| `summarySentences[]` | `summary` | `"\n".join(... or [])`(`toss.py:292`) |
| `stockCodes[]` | `tickers` | 빈 값 제외, `normalize_stock_code`(`toss.py:293`) |
| `source.name` | `author` | dict 면 `.get("name", "")`, dict 가 아니면 `str(source)`(`toss.py:294`) |
| `createdAt` | `published_at` | `_parse_date`(`toss.py:295`), None 이면 base 가 현재 시각(base.py:187) |
| (요청한 newsId) | `news_id` | `toss.py:296` |
| `newsType` | `news_type` | `or ""`(`toss.py:297`) |
| `sentiment` | `sentiment` | `or ""`(`toss.py:298`) |
| `linkUrl` | `original_url` | `or ""`(`toss.py:299`) |
| — | `nation` | 설정하지 않음(`""`) |

### 4.4 `company_news_page` / `scrape_company_news` — 종목별 뉴스 백필

`company_news_page(code, number, size)`(`toss.py:302-330`):

1. `_validate_code(code)`: `normalize_stock_code` 후 `^[0-9A-Z]{6}$` 아니면 `ValueError`(`toss.py:399-406`).
2. `_validate_page(number, size)`: `number < 1`, `size ∉ [1,100]`, `number*size > 10_000` 이면 `ValueError`(`toss.py:408-421`). 요청 전에 막는다.
3. `GET COMPANY_NEWS_URL.format(code=…)`, params `{"number": number, "size": size}`(`toss.py:321-324`).
4. `payload["result"]["body"]` 가 list 가 아니면 `TossResponseError`(`toss.py:325-329`).
5. `(body, bool(result.get("lastPage")))` 반환(`toss.py:330`). `lastPage` 는 믿지 말라는 값이지만 그대로 전한다.

`scrape_company_news(code, since, max_pages, page_size)`(`toss.py:332-397`):

1. 코드 검증(`toss.py:358`), `page_size` 검증(1페이지 기준, `toss.py:359`), `since` 정규화(`toss.py:360`): `date` → 그날 00:00 KST, naive `datetime` → KST 부착, aware 는 그대로(`toss.py:423-429`).
2. `last_allowed_page = 10_000 // page_size`(`toss.py:362`).
3. `page = 1..max_pages`(`toss.py:364`):
   - `page > last_allowed_page` 면 경고 로그("hit pagination cap") 후 중단(`toss.py:365-371`).
   - `company_news_page(stock_code, page, page_size)`(`toss.py:373`). `HTTPStatusError` 가 `page > 1` 이고 `pagination-limit` 이면 경고 후 중단(`toss.py:374-382`), 아니면 올린다(`toss.py:383`). `TossBlockedError`·`TossResponseError` 는 `HTTPStatusError` 가 아니라 그대로 올라간다.
   - `body` 가 비면 중단(`toss.py:384-385`). **유일하게 믿는 끝 신호다.**
   - 항목마다 `_parse_company_item`(`toss.py:386-390`).
   - `since` 가 없거나 `published_at >= since_at` 이면 `by_id.setdefault(news_id, article)` — 먼저 본 것을 유지(`toss.py:391-394`).
   - `since` 가 있고 파싱된 항목이 있고 그 **최댓값**이 `since_at` 보다 이전이면 중단(`toss.py:395-396`). 페이지 간 시각이 겹치므로 페이지 전체가 오래됐을 때만 멈춘다(`toss.py:37-39`).
4. `published_at` 내림차순 정렬해 반환(`toss.py:397`). 같은 시각은 삽입 순서 유지(안정 정렬).

```mermaid
flowchart TD
    A[scrape_company_news] --> B[_validate_code / _validate_page / _since_to_datetime]
    B --> C{page <= max_pages}
    C -- 아니오 --> Z[published_at 내림차순 반환]
    C -- 예 --> D{page > 10000 // page_size}
    D -- 예 --> W1[경고: pagination cap] --> Z
    D -- 아니오 --> E[company_news_page GET]
    E -- HTTPStatusError page>1 & pagination-limit --> W2[경고] --> Z
    E -- 그 밖의 예외 --> X[호출자에게 올림]
    E --> F{body 비었나}
    F -- 예 --> Z
    F -- 아니오 --> G[_parse_company_item, since 필터, news_id setdefault]
    G --> H{since 있고 페이지 최댓값 < since}
    H -- 예 --> Z
    H -- 아니오 --> C
```

필드 매핑(`_parse_company_item`, `toss.py:431-451`):

| 원본 키(`result.body[]`) | `NewsArticle` 필드 | 변환 |
|---|---|---|
| `id` | `news_id`, `url` | `build_article_url(id)`(`toss.py:440`), 없으면 항목 버림(`toss.py:435-436`) |
| `title` | `title` | 없으면 버림 |
| `createdAt` | `published_at` | `_parse_date`, None 이면 **버림**(`toss.py:434-436`) — 대시보드·상세와 다르다 |
| — | `category` | 고정 `STOCK`(`toss.py:441`) |
| `contentText` | `content` | `or ""`(`toss.py:442`) |
| `summary` | `summary` | `or ""`(`toss.py:443`) |
| `stockCodes[]` | `tickers` | null 이면 `[]`, 빈 값 제외, `normalize_stock_code`(`toss.py:445`). 조회 종목을 억지로 붙이지 않는다(`toss.py:444`) |
| `source.name` | `author` | dict 면 `.get("name", "")`, 아니면 `str(source)`(`toss.py:437`, `446`) |
| `newsType` | `news_type` | `or ""`(`toss.py:449`) |
| — | `nation` | 고정 `"KR"`(`toss.py:450`) |

### 4.5 시간대

- 토스 `createdAt` 은 오프셋 없는 KST 벽시계이므로 naive 면 `KST`(`ZoneInfo("Asia/Seoul")`, schemas.py:9)를 붙인다(`toss.py:476-477`). `+00:00` 처럼 오프셋이 있으면 바꾸지 않는다(`toss.py:478`) — 이 경우 `published_at` 의 tz 가 KST 가 아닐 수 있다(비교·정렬은 aware 끼리라 안전).
- `since` 는 항상 aware 로 바뀌어(`toss.py:423-429`) `published_at`(항상 aware 또는 None→항목 버림)과 비교된다.

## 5. 함수·클래스별 상세

### `TossResponseError` (`toss.py:63-68`)
`ValueError` 하위 빈 클래스. 비공식 API 형식 변경을 조용한 결측 대신 예외로 올리려는 용도(`toss.py:66-67`). 직접 올리는 곳은 `company_news_page` 한 곳(`toss.py:329`)뿐이다. `_fetch_feed`·`fetch_article_detail_raw` 의 형식 이상은 이 예외를 쓰지 않는다(7장 T3).

### `TossBlockedError` (`toss.py:83-95`)
`TossResponseError` 하위. `__init__(response=None)` 이 `self.response` 를 저장하고 메시지를 `BLOCKED_HELP` 로 고정한다(`toss.py:93-95`). 올리는 곳은 `TossScraper._request` 한 곳(`toss.py:174`). 문서상 재시도하지 않고 lenient 경로에서도 삼키지 않는다(`toss.py:87-90`).

### `_is_blocked(response)` (`toss.py:98-104`)
- 상태 코드가 400 이 아니면 False(`toss.py:99-100`).
- `response.json().get("error") or {}` 의 `code` 가 `"invalid-client-state"` 인지(`toss.py:102`).
- 본문이 JSON 이 아니면(`json.JSONDecodeError` ⊂ `ValueError`) 또는 최상위가 dict 가 아니거나 `error` 가 dict 가 아닌 truthy 값이면(`AttributeError`) False(`toss.py:103-104`).
- 부작용 없음.

### `build_article_url(news_id)` (`toss.py:110-117`)
`{"id": news_id}` 를 공백 없는 JSON(`separators=(",", ":")`, `ensure_ascii=False`)으로 만들고(`toss.py:111-113`) `contentType=news&contentParams=<JSON>` 로 urlencode(`toss.py:114-116`)해 `https://tossinvest.com/news?…` 를 돌려준다(`toss.py:117`). 결정적이므로 같은 newsId 는 같은 URL·같은 `NewsArticle.id` 가 된다. 문자열이 아닌 값도 JSON 이 되면 받아들인다(int 는 `{"id":123}`).

### `news_id_from_url(url)` (`toss.py:120-126`)
`str(url)` 을 `urlparse` → `parse_qs` → `contentParams` 첫 값 → `json.loads` → `["id"]` → `str()`(`toss.py:123-124`). `KeyError`(파라미터·키 없음), `IndexError`, `ValueError`(JSON 오류), `TypeError`(JSON 이 dict 아님 등)는 None(`toss.py:125-126`). 가장자리: `{"id": null}` 이면 `"None"` 문자열을 돌려준다(7장 T9). 토스가 아닌 URL 이면 None.

### `normalize_stock_code(code)` (`toss.py:129-138`)
`str(code or "").strip()`(`toss.py:135`). 길이 7 이고 `A` 로 시작할 때만 첫 글자를 뗀다(`toss.py:136-137`). 그 밖에는 strip 한 값 그대로(`toss.py:138`). None·빈 값 → `""`. 소문자 `a005930` 은 벗기지 않는다. 해외 코드(10자리 `AMX…`)는 보존(`tests/test_toss_endpoints.py:66-67`). 예외 없음.

### `_is_pagination_limit(response)` (`toss.py:141-148`)
`_is_blocked` 와 같은 구조로 `error.code == "bad-request.pagination-limit"` 인지 본다. 400 이 아니면 False, 파싱 실패 False.

### `extract_body_text(blocks)` (`toss.py:151-158`)
`blocks or []` 를 돌며 `type ∈ _BODY_BLOCK_TYPES` 인 블록의 `content or ""` 에서 `<…>` 를 지우고 strip(`toss.py:153-157`). 빈 문자열은 빼고 `\n` 결합(`toss.py:158`). `image` 등 다른 블록은 버린다. HTML 엔티티(`&amp;` 등)는 풀지 않는다(7장 T10). 블록이 dict 가 아니면 `AttributeError`.

### `class TossScraper(BaseScraper)` (`toss.py:161-166`)
클래스 속성은 3장 표 참고. `__init__` 을 따로 두지 않는다(base.py:71-74 사용).

### `TossScraper._request(method, url, **kwargs)` (`toss.py:168-175`)
`super()._request` 를 부르고 `httpx.HTTPStatusError` 만 가로챈다. 차단이면 `TossBlockedError(e.response) from e`, 아니면 그대로 재발생. `RequestError` 등은 손대지 않는다. 모든 공개 요청 경로가 이 메서드를 지난다.

### `TossScraper.scrape_news(*, strict=False)` (`toss.py:177-202`)
4.2 참고. 반환 목록은 피드 순서(ALL_HIGHLIGHT → HOT → SOARING_STOCK)이며 정렬·중복 제거가 없다. 모든 피드가 (차단 외 이유로) 실패하고 `strict=False` 면 `[]` 를 돌려준다 — 로그는 남는다(`toss.py:201`, `tests/test_toss_endpoints.py:105-109`).

### `TossScraper._fetch_feed(feed_type, category)` (`toss.py:204-216`)
POST 한 번, 파싱. `payload.get("result", {})` 는 `result` 키가 **없을** 때만 `{}` 다 — `result: null` 이면 `None.get` 으로 `AttributeError`(`toss.py:211`). `news` 키가 없으면 조용히 `[]`. payload 가 list 면 `AttributeError`. 항목이 dict 가 아니면 `_parse_item` 에서 `AttributeError`. 어느 예외든 피드 전체가 실패한다.

### `TossScraper._parse_item(item, category)` (`toss.py:218-236`)
`newsId`·`title` 중 하나라도 falsy 면 None(`toss.py:219-222`). 나머지는 4.2 매핑. `createdAt` 이 없거나 해석 불가면 `published_at=None` 이 넘어가 base 가 현재 시각으로 채운다(base.py:187; 7장 T2). `contentText`·`summary`·`source` 키가 있고 값이 `null` 이면 None 이 `str` 필드로 들어가 `pydantic.ValidationError`(7장 T1).

### `TossScraper.fetch_article_detail_raw(news_id_or_url)` (`toss.py:238-266`)
4.3 참고. 반환은 응답 dict 의 **같은 객체**(복사 아님). 입력이 str 이 아니면 `"://" in …` 에서 `TypeError`. 토스가 아닌 URL 을 주면 요청 없이 None(“없는 기사”와 구분되지 않는다). 200 이지만 JSON 이 아니면 `json.JSONDecodeError` 가 올라간다.

### `TossScraper.fetch_article_detail(news_id_or_url)` (`toss.py:268-300`)
4.3 참고. `summarySentences` 에 문자열이 아닌 원소가 있으면 `"\n".join` 이 `TypeError`. `source` 가 dict 이고 `name: null` 이면 `author=None` → `ValidationError`(7장 T1).

### `TossScraper.company_news_page(code, number=1, size=100)` (`toss.py:302-330`)
4.4 참고. 검증 실패는 요청을 보내지 않는다(`tests/test_toss_endpoints.py:405-410`). `lastPage` 가 없으면 False.

### `TossScraper.scrape_company_news(code, *, since=None, max_pages=10, page_size=100)` (`toss.py:332-397`)
4.4 참고. 가장자리:
- `max_pages <= 0` 이면 루프가 돌지 않아 요청 없이 `[]`(7장 T7).
- `page_size` 가 100 을 나누지 않아도 `last_allowed_page = 10000 // page_size` 와 `_validate_page` 의 `number * size > 10000` 이 같은 경계를 쓴다(예: 3 → 3333 페이지, 3333×3 = 9999).
- 모든 항목이 파싱 불가인 페이지는 `parsed` 가 비어 `since` 중단 조건을 건너뛰고 다음 페이지로 간다(`toss.py:395`).
- `since` 필터에 걸린 기사도 중단 판정(`max(...)`)에는 들어간다 — 의도대로다.
- 1페이지의 `pagination-limit` 400 은 올린다(`toss.py:377` 의 `page > 1`).

### `TossScraper._validate_code(code)` (`toss.py:399-406`)
`normalize_stock_code` 후 `_STOCK_CODE_RE.match`. 실패 시 원 입력을 담은 `ValueError`. 정규식이 첫 글자 숫자를 요구하지 않아 `SIMPAC` 같은 6자 영문도 통과한다(7장 T4).

### `TossScraper._validate_page(number, size)` (`toss.py:408-421`)
세 조건을 순서대로 검사해 첫 위반에서 `ValueError`. 메시지에 토스의 실제 반응(빈 페이지·400)을 적는다.

### `TossScraper._since_to_datetime(since)` (`toss.py:423-429`)
None → None. `datetime` 이 아니면(`date`) 그날 00:00 KST. naive `datetime` → KST 부착(벽시계 유지), aware → 그대로. `date`·`datetime` 이 아닌 값(문자열)은 `.year` 에서 `AttributeError`. `naver.py:264-269` 에 같은 함수가 중복돼 있다.

### `TossScraper._parse_company_item(item)` (`toss.py:431-451`)
4.4 참고. `id`·`title`·해석 가능한 `createdAt` 셋이 모두 있어야 한다.

### `TossScraper._extract_tickers(item)` (`toss.py:453-460`)
`relatedStocks or []` 의 각 원소에서 `stockCode` 를 꺼내 비어 있지 않으면 정규화해 추가. 원소가 dict 가 아니면 `AttributeError`. 순서 보존, 중복 제거 없음.

### `TossScraper._parse_date(text)` (`toss.py:462-478`)
falsy → None. `datetime.fromisoformat`(Python 3.11+ 라 `Z`·소수점 초 허용) 실패(`ValueError`) → None. naive → KST, aware → 그대로. 문자열이 아닌 값(예: epoch 정수)은 `TypeError` 가 잡히지 않고 올라간다(7장 T6).

## 6. 오류·예외 모델

| 경로 | 언제 | 호출자가 보는 것 |
|---|---|---|
| 세션 차단 400 `invalid-client-state` | 모든 요청(현재 토스 상태) | `TossBlockedError`(`.response` 원 응답, 메시지 `BLOCKED_HELP`). `scrape_news(strict=False)` 에서도 올라간다(`toss.py:196-197`). 재시도 없음 |
| 그 밖의 4xx | 비재시도 | `scrape_news`: strict 면 `HTTPStatusError`, 아니면 로그 후 해당 피드 생략. 상세: 400·404 → None, 나머지 `HTTPStatusError`. 종목별: page>1 의 `pagination-limit` 은 경고 후 중단, 그 외 `HTTPStatusError` |
| 429·5xx | base 재시도 3회 후 | `HTTPStatusError`(상세 경로에서도 None 으로 바뀌지 않음, `tests/test_toss_endpoints.py:381-387`) |
| 네트워크 오류 | base 재시도 3회 후 | `httpx.RequestError` 하위(예: `ConnectError`, `ReadTimeout`) |
| 응답 형식 이상 | 종목별 `result.body` 가 list 아님 | `TossResponseError`(`toss.py:328-329`) |
| 응답 형식 이상 | 대시보드 `result: null`·list payload | `AttributeError`(strict) 또는 로그 후 생략. `news` 키 없음은 조용한 `[]` |
| 응답 형식 이상 | 상세 `result: null`·`kr` 없음 | None("없는 기사"와 같음) |
| 200 비 JSON | 모든 경로 | `json.JSONDecodeError`(`ValueError` 하위) |
| 잘못된 인자 | 코드·페이지·크기 | 요청 전 `ValueError` |
| 필드 값 null | 대시보드 `contentText`/`summary`/`source`, 상세·종목별 `source.name` | `pydantic.ValidationError`(`ValueError` 하위) |

`TossBlockedError`·`TossResponseError`·`ValidationError`·`JSONDecodeError` 가 모두 `ValueError` 하위라 `except ValueError` 한 줄이 인자 오류와 차단·형식 오류를 함께 잡는다는 점에 주의한다.

## 7. 리뷰 소견

### T1 — Medium — null 필드가 `ValidationError` 를 일으켜 피드 전체를 잃는다
- 위치: `toss.py:228`, `toss.py:229`, `toss.py:231`(대시보드), `toss.py:294`(상세), `toss.py:446`(종목별)
- 문제: `item.get("contentText", "")` 는 키가 **없을 때만** 기본값을 쓴다. 키가 있고 값이 `null` 이면 None 이 `NewsArticle.content: str`(schemas.py:57)로 들어가 pydantic v2 가 거부한다. `source.get("name", "")` 도 `{"name": null}` 이면 None 이다.
- 실패 시나리오: 대시보드 `HOT` 피드 30건 중 한 건이 `"contentText": null` → `_fetch_feed` 의 리스트 내포(`toss.py:212-216`)가 `ValidationError` 로 중단 → `strict=False` 면 로그 한 줄 뒤 그 피드 30건이 모두 빠지고, `strict=True` 면 호출 전체가 실패한다. 같은 파일의 종목별 경로는 이미 `or ""` 로 방어한다(`toss.py:442-443`).
- 수정:
  ```python
  # before
  content=item.get("contentText", ""),
  summary=item.get("summary", ""),
  author=item.get("source", ""),
  # after
  content=item.get("contentText") or "",
  summary=item.get("summary") or "",
  author=item.get("source") or "",
  # 상세·종목별
  author=(source.get("name") or "") if isinstance(source, dict) else str(source),
  ```
- 확신도: 코드 경로는 CONFIRMED(pydantic v2 `str` 은 None 을 거부한다). 토스가 실제로 null 을 보내는지는 PLAUSIBLE(차단 중이라 실측 불가).

### T2 — Medium — `createdAt` 이 없거나 형식이 바뀌면 수집 시각이 발행 시각으로 조용히 들어간다
- 위치: `toss.py:232`, `toss.py:295` → base.py:187
- 문제: `_parse_date` 가 None 을 돌려주면 `_make_article` 이 `published_at or datetime.now(tz=KST)` 로 채운다. 종목별 경로는 같은 상황에서 항목을 버린다(`toss.py:434-436`). 결과는 백테스트·실매매 입력이라 시각이 틀리면 안 된다는 방침(CLAUDE.md:19-20)과 어긋난다.
- 실패 시나리오: 토스가 `createdAt` 을 `"2026.09.05 18:10"` 이나 epoch 문자열로 바꾸면 대시보드 기사 전부가 경고 없이 "지금" 시각을 갖는다. 소비자는 몇 시간~며칠 늦은 기사를 방금 나온 기사로 본다.
- 수정(종목별 경로와 맞춘다):
  ```python
  # before (_parse_item)
  if not news_id or not title:
      return None
  # after
  published_at = self._parse_date(item.get("createdAt"))
  if not news_id or not title or published_at is None:
      return None
  ```
  상세 경로는 None 대신 `TossResponseError` 를 올리는 편이 방침에 맞다.
- 확신도: CONFIRMED.

### T3 — Low — 대시보드 응답 형식 이상이 `TossResponseError` 가 아니거나 조용한 0건이 된다
- 위치: `toss.py:210-211`
- 문제: `payload.get("result", {}).get("news", [])` 는 (a) `result: null` 이나 list payload 에서 `AttributeError`, (b) `news` 키가 사라지면 조용히 `[]`. 종목별 경로(`toss.py:325-329`)는 같은 상황에서 `TossResponseError` 를 올린다.
- 실패 시나리오: 토스가 `result.news` 를 `result.items` 로 바꾸면 `scrape_news(strict=True)` 조차 예외 없이 `[]` 를 돌려준다.
- 수정:
  ```python
  result = payload.get("result") if isinstance(payload, dict) else None
  items = result.get("news") if isinstance(result, dict) else None
  if not isinstance(items, list):
      raise TossResponseError(f"unexpected Toss dashboard payload for {feed_type}")
  ```
- 확신도: CONFIRMED.

### T4 — Low — 코드 검증 정규식이 첫 글자 영문을 통과시켜 조용한 0건이 남는다
- 위치: `toss.py:60`, `toss.py:402`
- 문제: `^[0-9A-Z]{6}$` 는 `SIMPAC`·`ABCDEF` 를 받는다. 같은 라이브러리의 `companies.looks_like_code` 는 첫 글자 숫자를 요구한다(companies.py:41-43), 연합뉴스 티커 정규식도 같다(yonhap.py:48).
- 실패 시나리오: `scrape_company_news("SIMPAC")`(회사명을 코드 자리에 넣음) → 검증 통과 → 토스는 이런 코드에 오류 없이 빈 목록을 준다(`toss.py:30-31`) → `[]`. `test_rejects_codes_toss_silently_answers_empty` 가 막으려던 바로 그 유형이다.
- 수정:
  ```python
  # before
  _STOCK_CODE_RE = re.compile(r"^[0-9A-Z]{6}$")
  # after
  _STOCK_CODE_RE = re.compile(r"^[0-9][0-9A-Z]{5}$")
  ```
- 확신도: 라이브러리 쪽은 CONFIRMED, 토스의 빈 응답은 주석의 실측 기록에 근거한 PLAUSIBLE.

### T5 — Low — `scrape_news` 가 피드 간 중복을 남긴다
- 위치: `toss.py:192-202`
- 문제: 같은 `newsId` 가 `ALL_HIGHLIGHT` 와 `HOT` 에 함께 있으면 `id` 가 같은 `NewsArticle` 두 개(카테고리만 다름)가 한 번의 호출 결과에 들어간다. `YonhapScraper.scrape_news` 는 같은 상황을 `id` 로 걸러낸다(yonhap.py:116-117). docstring(`toss.py:180-182`)은 폴링 간 중복만 언급한다.
- 실패 시나리오: 소비자가 결과를 `id` PK 테이블에 일괄 INSERT 하면 한 배치 안에서 충돌한다.
- 수정: `seen: set[str]` 로 `article.id` 를 걸러 처음 본 카테고리를 유지하거나, docstring 에 "피드 간 중복 가능"을 적는다.
- 확신도: PLAUSIBLE(피드가 실제로 겹치는지는 차단 때문에 확인 불가).

### T6 — Low — `_parse_date` 가 문자열이 아닌 값에서 `TypeError` 를 올린다
- 위치: `toss.py:472-475`
- 문제: `datetime.fromisoformat(1726563012000)` 은 `TypeError` 인데 `except ValueError` 만 잡는다.
- 실패 시나리오: `createdAt` 이 epoch 밀리초 정수로 오면 대시보드는 피드 전체, 종목별은 호출 전체가 `TypeError` 로 실패한다.
- 수정: `except (TypeError, ValueError): return None`.
- 확신도: PLAUSIBLE(현재 실측 형식은 문자열).

### T7 — Low — `max_pages < 1` 이 요청 없이 `[]` 를 돌려준다
- 위치: `toss.py:364`
- 문제: `range(1, max_pages + 1)` 이 비어 있으면 아무것도 하지 않고 빈 목록. 다른 인자(`page_size`·코드)는 `ValueError` 로 막는 방침과 어긋난다.
- 수정: `if max_pages < 1: raise ValueError(f"max_pages must be >= 1 (got {max_pages})")`.
- 확신도: CONFIRMED.

### T8 — Nit — 상세 URL 에 newsId 를 인코딩 없이 넣는다
- 위치: `toss.py:258`
- 문제: `news_id` 에 `/`·`?`·`#` 가 있으면 경로·쿼리가 바뀐다. 사용자가 주는 문자열이 그대로 들어가는 경로다.
- 실패 시나리오: `fetch_article_detail_raw("abc?x=1")` → `/api/v2/news/abc` 에 쿼리 `x=1` 로 요청.
- 수정: `NEWS_DETAIL_URL.format(news_id=urllib.parse.quote(news_id, safe=""))`.
- 확신도: PLAUSIBLE(실제 토스 newsId 는 `언론사_숫자` 꼴이라 문제가 되지 않는다).

### T9 — Nit — `news_id_from_url` 이 `{"id": null}` 에서 `"None"` 을 돌려준다
- 위치: `toss.py:124`
- 문제: `str(None)` → `"None"` → `/api/v2/news/None` 요청.
- 수정: `value = json.loads(...)["id"]; return str(value) if value not in (None, "") else None`.
- 확신도: CONFIRMED.

### T10 — Nit — `extract_body_text` 가 HTML 엔티티를 풀지 않는다
- 위치: `toss.py:154`
- 문제: 태그만 지우고 `html.unescape` 를 하지 않는다. 네이버 `clean_text`(naver.py:72-74)는 한다.
- 실패 시나리오: 블록 `content` 가 `"S&amp;P 500 &lt;하락&gt;"` 이면 본문에 엔티티가 그대로 남는다.
- 수정: `html.unescape(_TAG_RE.sub("", block.get("content") or "")).strip()`.
- 확신도: PLAUSIBLE(토스 블록에 엔티티가 오는지는 미확인).

### T11 — Nit — 중복 코드
- `fetch_article_detail` 이 newsId 를 직접 한 번(`toss.py:281`), raw 안에서 또 한 번(`toss.py:254`) 해석한다. raw 가 해석된 ID 를 받는 내부 함수로 나누면 한 번이면 된다.
- `_since_to_datetime` 이 `naver.py:264-269` 와 같다. 공통 모듈로 옮길 만하다.

### 확인했고 문제없는 것
- 차단 응답이 lenient·상세 경로에서 None/빈 목록으로 뭉개지지 않는다: `TossBlockedError` 는 `HTTPStatusError` 가 아니라 `toss.py:259` 와 `toss.py:374` 의 `except` 를 지나치고, `scrape_news` 는 `Exception` 보다 먼저 잡아 다시 올린다(`toss.py:196-198`).
- 차단 400 은 재시도하지 않는다(base.py:56-58 이 400 을 비재시도로 분류).
- 오프셋 한계 계산이 `_validate_page` 와 `scrape_company_news` 에서 같은 경계를 쓴다(`toss.py:362`, `toss.py:417`).
- naive `createdAt` → KST 부착, aware 는 보존(`toss.py:476-478`). `since` 도 항상 aware 로 맞춰 aware/naive 비교 `TypeError` 가 생기지 않는다.
- `fetch_article_detail` 의 URL·id 를 응답 `id` 가 아닌 요청 ID 로 만들어 dedup 키가 안정적이다(`toss.py:279-280`, `289`).
- `normalize_stock_code` 가 해외 코드를 망가뜨리지 않는다(`toss.py:136`).
- 종목별 시장 전체 기사에 조회 종목을 억지로 붙이지 않는다(`toss.py:444-445`).
- `_is_blocked`·`_is_pagination_limit` 이 JSON 아닌 본문·이상한 모양에서 예외 없이 False.
- 세션 위조·쿠키 주입 같은 우회 코드가 없다(설계 제약 준수).

## 8. 테스트 커버리지

| 테스트 | 검증하는 동작 |
|---|---|
| `tests/test_scrapers.py::TestBuildArticleUrl::test_contains_news_id` | `build_article_url` 형식 |
| `tests/test_scrapers.py::TestTossScraper::test_parse_item` | 대시보드 매핑, `A` 접두어 정규화, naive→KST(`+09:00`) |
| `tests/test_scrapers.py::TestTossScraper::test_parse_item_without_related_stocks` | `relatedStocks` 없음 → `tickers == []` |
| `tests/test_scrapers.py::TestTossScraper::test_parse_item_missing_required_fields` | `newsId`·`title` 없으면 None |
| `tests/test_scrapers.py::TestTossScraper::test_parse_date_invalid` | 잘못된 문자열·None → None |
| `tests/test_scrapers.py::TestTossScraper::test_parse_date_treats_naive_as_kst` | 9시간 밀림 회귀 방지 |
| `tests/test_scrapers.py::TestTossScraper::test_parse_date_respects_explicit_offset` | 오프셋 보존 |
| `tests/test_toss_endpoints.py::TestEventLoopReuse::*` (3개) | 루프별 클라이언트·`async with` 종료(base 동작을 `TossScraper` 로) |
| `tests/test_toss_endpoints.py::TestHelpers::test_news_id_round_trip` / `test_news_id_from_garbage` | URL↔ID 왕복, 쓰레기 URL → None |
| `tests/test_toss_endpoints.py::TestHelpers::test_normalize_stock_code` | 국내·신규 영숫자·해외 코드 |
| `tests/test_toss_endpoints.py::TestHelpers::test_extract_body_text_keeps_body_blocks_only` | 블록 필터·태그 제거 |
| `tests/test_toss_endpoints.py::TestDashboard::test_parse_item_keeps_nation_and_news_id` | `nation`·`news_id`·해외 티커 |
| `tests/test_toss_endpoints.py::TestDashboard::test_strict_raises_on_feed_failure` / `test_lenient_swallows_feed_failure` | strict/lenient |
| `tests/test_toss_endpoints.py::TestDashboard::test_non_retryable_4xx_is_not_retried` | 403 재시도 없음 |
| `tests/test_toss_endpoints.py::TestDashboard::test_sends_referer` | Referer 헤더 |
| `tests/test_toss_endpoints.py::TestArticleDetail::*` (4개) | 상세 매핑, URL 입력, `result: null`→None, 400→None |
| `tests/test_toss_endpoints.py::TestArticleDetailRaw::*` (5개) | raw dict 그대로, URL 입력, null·400→None, 500 전파 |
| `tests/test_toss_endpoints.py::TestCompanyNews::test_ignores_last_page_flag_and_stops_on_empty_body` | `lastPage` 무시, 빈 body 중단, `A` 접두어, `stockCodes: null`, `STOCK`, author |
| `tests/test_toss_endpoints.py::TestCompanyNews::test_since_stops_only_when_whole_page_is_older` | `since` 필터·중단 |
| `tests/test_toss_endpoints.py::TestCompanyNews::test_dedupes_and_sorts_across_pages` | 페이지 간 dedup·정렬 |
| `tests/test_toss_endpoints.py::TestCompanyNews::test_respects_max_pages` | `max_pages` |
| `tests/test_toss_endpoints.py::TestCompanyNews::test_since_accepts_date_as_kst_midnight` | `date` → 00:00 KST 경계 |
| `tests/test_toss_endpoints.py::TestCompanyNews::test_keeps_stock_codes_and_news_type` | `stockCodes`·`newsType` |
| `tests/test_toss_endpoints.py::TestCompanyNews::test_rejects_codes_toss_silently_answers_empty` | ISIN·짧은 코드·빈 코드·7자리 |
| `tests/test_toss_endpoints.py::TestCompanyNews::test_page_number_starts_at_one` / `test_raw_page_returns_items_and_flag` / `test_schema_change_raises` / `test_http_error_raises` | 페이지 인자, raw 반환, `TossResponseError`, 403 전파 |
| `tests/test_toss_endpoints.py::TestCompanyNewsPaginationLimits::*` (7개) | size 0/101/1000, 오프셋 한계 요청 전 차단, 100×100 허용, 한계에서 경고 후 중단, 서버 `pagination-limit` 은 끝으로, 다른 400 은 전파 |
| `tests/test_news_sources.py::TestTossBlocked::test_company_news_raises_blocked` | 차단 → `TossBlockedError`, 하위 클래스 관계, `.response`, 요청 1회 |
| `tests/test_news_sources.py::TestTossBlocked::test_dashboard_lenient_still_raises` | lenient 에서도 올림 |
| `tests/test_news_sources.py::TestTossBlocked::test_detail_does_not_turn_block_into_none` | 상세가 None 으로 뭉개지 않음 |
| `tests/test_news_sources.py::TestTossBlocked::test_other_400_unchanged` | 차단 아닌 400 은 `HTTPStatusError` |
| `tests/test_cli_mcp.py::test_stock_code` | `normalize_stock_code` 를 쓰는 `queries.stock_code` |

### 테스트가 없는 분기(추가할 만한 것)
- 대시보드 정상 경로를 HTTP 목으로 끝까지(`result.news` 에 실제 항목) — 지금은 `_parse_item` 단위 테스트와 빈 `news` 만 있다.
- 대시보드 `result: null`·`news` 키 없음(T3), null 필드(T1), `createdAt` 없음(T2 — 현재 now() 로 채워지는 동작을 고정하거나 고친 동작을 고정).
- 1페이지에서 `pagination-limit` 400 이 오면 올리는지(`toss.py:377` 의 `page > 1`).
- 404 → None(`toss.py:260`), 토스가 아닌 URL 입력 → 요청 없이 None.
- `since` 에 naive `datetime` 을 줄 때 KST 로 보는지(`toss.py:429`).
- `max_pages=0`(T7), 첫 글자 영문 코드(T4).
- `_is_blocked` 가 JSON 이 아닌 400 본문에서 False 인지.
