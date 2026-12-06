# src/krx_news_client/scrapers/naver.py

기준 커밋: ed3ccab

## 1. 역할

네이버 **공식** 검색 API(뉴스, `https://openapi.naver.com/v1/search/news.json`)로 키워드·종목명 뉴스를 찾아 `NewsArticle` 로 정규화하는 모듈이다(`naver.py:1-4`). 네이버 금융 페이지는 robots `Disallow: /` 라 긁지 않는다(`naver.py:3-4`). 토스 차단(2026-10-30 무렵) 뒤 연합뉴스 RSS 와 함께 대체 뉴스 소스 역할을 한다(toss.py:75-80 의 `BLOCKED_HELP` 가 이 클래스를 안내한다).

**설계 제약(결함이 아니다).**
- 인증은 Client ID·Secret(무료, `NAVER_CLIENT_ID`·`NAVER_CLIENT_SECRET`)이고 한도는 검색 API 전체 하루 25,000회, `display` 1~100, `start` 1~1000, `sort` 는 `sim`·`date`(`naver.py:6-10`).
- 이용 약관(2026-11-26 확인): 네이버 검색결과임과 원본 출처·링크를 표시해야 하고, 결과를 저장·캐싱할 수 없으며(서버 이력 조회용 최대 21일 예외), AI 입력·학습·제3자 제공이 금지된다(`naver.py:12-18`, README.md:135). 그래서 이 소스는 MCP 서버에 넣지 않고(mcp_server.py:7-10), CLI `search` 에는 `--csv` 가 없다(cli.py:354-355). 라이브러리는 요청만 대신하고 준수는 호출자 몫이다(README.md:132).
- 공식 키 API 라 지연을 0.1초로 짧게 둔다(`naver.py:99-101`).

### 이 모듈을 import 하는 곳

| 호출부 | 가져오는 것 | 쓰임 |
|---|---|---|
| `src/krx_news_client/__init__.py:31-35` | `NaverAPIError`, `NaverKeyMissingError`, `NaverNewsScraper` | 공개 API 재수출(`__init__.py:59-61`) |
| `src/krx_news_client/easy.py:23` | `NaverNewsScraper` | `search_news()` 동기 입구: `NaverNewsScraper.from_env()`(`easy.py:89`) → `search_news(query, limit, since, tickers)`(`easy.py:90`) |
| `src/krx_news_client/cli.py:42` | `NaverAPIError`, `NaverNewsScraper` | `krx-news search`: `from_env()`(`cli.py:212`) → `search_news(args.query, limit=args.limit, tickers=…)`(`cli.py:213`). `NaverAPIError` 는 종료 코드 1 의 한 줄 오류(`cli.py:406-409`) |
| `src/krx_news_client/doctor.py:23` | `NaverAPIError`, `NaverNewsScraper` | `_check_naver`: `from_env(env=env)` → `search_news_page("증시", display=1)`(`doctor.py:117-118`), `NaverAPIError` 를 "거절"로 보고(`doctor.py:119-121`) |
| `tests/conftest.py:15`, `tests/test_news_sources.py:21-23`, `tests/test_readme_gallery.py:16` | 클래스·예외 | 테스트 |

### 이 모듈이 import 하는 것

- 표준 라이브러리: `html`(`naver.py:23`), `logging`(`naver.py:24`), `os`(`naver.py:25`), `re`(`naver.py:26`), `Mapping`·`Sequence`(`naver.py:27`), `date`·`datetime`(`naver.py:28`), `parsedate_to_datetime`(`naver.py:29`), `Any`(`naver.py:30`)
- `httpx`(`naver.py:32`)
- `KST`·`NewsArticle`·`NewsCategory`·`NewsSource`(`naver.py:34`)
- `LIBRARY_USER_AGENT`·`BaseScraper`(`naver.py:35`, base.py:46-48, 61)
- `extract_tickers` from `scrapers.yonhap`(`naver.py:36`) — 연합뉴스 모듈의 `회사명[005930]` 추출기를 재사용한다. 이 때문에 naver 를 import 하면 yonhap(과 `lxml`)도 올라온다. `lxml` 은 기본 의존성이라(pyproject.toml:30) 문제는 없다.

## 2. 모듈 상수

| 이름 | 위치 | 값 | 의미 |
|---|---|---|---|
| `logger` | `naver.py:38` | `logging.getLogger(__name__)` | 정의만 있고 이 파일에서 쓰지 않는다 |
| `NEWS_SEARCH_URL` | `naver.py:40` | `https://openapi.naver.com/v1/search/news.json` | 유일한 엔드포인트(GET) |
| `CLIENT_ID_ENV` / `CLIENT_SECRET_ENV` | `naver.py:41-42` | `"NAVER_CLIENT_ID"` / `"NAVER_CLIENT_SECRET"` | `from_env` 가 읽는 환경변수 이름 |
| `MAX_DISPLAY` | `naver.py:43` | `100` | 한 페이지 최대 건수 |
| `MAX_START` | `naver.py:44` | `1000` | `start` 최댓값 |
| `SORTS` | `naver.py:45` | `("date", "sim")` | 허용 정렬 |
| `KEY_HELP` | `naver.py:47-51` | 영문 안내 | 키 없음·401/403 오류 메시지에 붙는다 |
| `DEFAULT_MARKET_QUERIES` | `naver.py:53` | `("증시",)` | `scrape_news()` 기본 검색어 |
| `_TAG_RE` | `naver.py:55` | `<[^>]+>` | `<b>` 강조 태그 제거 |

## 3. 공개 인터페이스

| 이름 | 종류 | 시그니처 | 반환 | 예외 | 비고 |
|---|---|---|---|---|---|
| `NaverAPIError` | 예외 클래스 | `NaverAPIError(status_code: int, code: str, message: str)` (`naver.py:58-65`) | — | — | `RuntimeError` 하위. `.status_code`, `.code`. 401/403 이면 메시지에 `KEY_HELP` |
| `NaverKeyMissingError` | 예외 클래스 | `NaverKeyMissingError(ValueError)` (`naver.py:68-69`) | — | — | 키 없음. 메시지에 발급 방법 |
| `clean_text` | 함수 | `(text: str \| None) -> str` (`naver.py:72`) | 태그 제거 → HTML 엔티티 해제 → strip | 없음 | |
| `parse_pub_date` | 함수 | `(text: str \| None) -> datetime \| None` (`naver.py:77`) | KST aware datetime 또는 None | 없음 | RFC 822 |
| `NaverNewsScraper` | 클래스 | `NaverNewsScraper(client_id: str, client_secret: str)` (`naver.py:104`) | — | `NaverKeyMissingError`(둘 중 하나라도 falsy) | `async with` 지원(base.py:76-80) |
| `NaverNewsScraper.source` | 클래스 속성 | `NewsSource.NAVER` (`naver.py:97`) | | | `id` 접두어 `naver:` |
| `NaverNewsScraper.base_url` | 클래스 속성 | `"https://openapi.naver.com"` (`naver.py:98`) | | | base 가 쓰지 않는다 |
| `NaverNewsScraper.min_delay`/`max_delay` | 클래스 속성 | `0.1` / `0.1` 초 (`naver.py:100-101`) | | | 요청 간 고정 0.1초(base.py:111-116) |
| `NaverNewsScraper.default_headers` | 클래스 속성 | `{"User-Agent": LIBRARY_USER_AGENT}` (`naver.py:102`) | | | base 의 브라우저 UA 를 덮어쓴다(base.py:99 의 `**self.default_headers` 가 뒤에 온다) |
| `timeout` / `max_retries` | 상속 속성 | `15.0` / `3` (base.py:66-67) | | | 429·5xx·네트워크 오류 재시도 |
| `from_env` | classmethod | `(env: Mapping[str, str] \| None = None) -> NaverNewsScraper` (`naver.py:114-127`) | 인스턴스 | `NaverKeyMissingError`(빠진 이름만 나열) | `env` 생략 시 `os.environ` |
| `search_news_page` | async 메서드 | `(query: str, *, display: int = 100, start: int = 1, sort: str = "date") -> dict[str, Any]` (`naver.py:129-131`) | 원본 JSON dict(`total`·`start`·`display`·`items`…) | `ValueError`(인자), `NaverAPIError`(HTTP 오류·`items` 없음), `httpx.RequestError`, `json.JSONDecodeError` | 요청 1회 |
| `search_news` | async 메서드 | `(query: str, *, limit: int = 100, sort: str = "date", since: date \| datetime \| None = None, tickers: Sequence[str] \| None = None, category: NewsCategory = NewsCategory.STOCK) -> list[NewsArticle]` (`naver.py:163-172`) | 최대 `limit` 건. `sort="date"` 면 최신순, `"sim"` 이면 API 순서 | `search_news_page` 와 같음 + `limit` 범위 `ValueError` | 여러 페이지 |
| `scrape_news` | async 메서드 | `(queries: Sequence[str] = ("증시",), *, limit: int = 100) -> list[NewsArticle]` (`naver.py:216-218`) | 검색어별 결과 합집합, `id` 중복 제거, 최신순 | `search_news` 와 같음(검색어 하나라도 실패하면 전체 실패) | `category=MARKET` |
| `close`·`get_client`·`fetch` | 상속 | base.py:82-119 | | | |

## 4. 데이터 흐름

### 4.1 HTTP 경로

`search_news_page` → `BaseScraper.fetch`(GET, base.py:118-119) → `BaseScraper._request`(base.py:124-156).

- 엔드포인트: `GET https://openapi.naver.com/v1/search/news.json`
- 쿼리: `query`, `display`, `start`, `sort`(`naver.py:150`)
- 인증 헤더(요청별): `X-Naver-Client-Id`, `X-Naver-Client-Secret`(`naver.py:151-154`). 클라이언트 기본 헤더가 아니라 요청 인자로 넘기므로 `httpx.AsyncClient` 의 공유 헤더에 키가 남지 않는다. 키가 URL 에 실리지 않아 `HTTPStatusError` 메시지·httpx INFO 로그에도 키가 없다.
- 클라이언트 헤더: `User-Agent: krx-news-client (+https://github.com/younghwan91/krx-news-client)`(base.py:46-48, `naver.py:102`)
- 타임아웃 15초, 리다이렉트 따라감(base.py:96-98)
- 스로틀: 직전 요청 뒤 0.1초(base.py:111-116)
- 재시도: 429 는 10초·20초 대기 후 최대 3회, 5xx 는 2초·4초, 네트워크 오류 2초·4초(base.py:128-154). 400·401·403 등은 즉시.

### 4.2 `search_news_page` (`naver.py:129-161`)

1. 검증(요청 전): 빈 검색어·공백만(`naver.py:139-140`), `display ∉ [1,100]`(`naver.py:141-142`), `start ∉ [1,1000]`(`naver.py:143-144`), `sort ∉ SORTS`(`naver.py:145-146`) → `ValueError`.
2. `fetch(...)`(`naver.py:148-155`). `httpx.HTTPStatusError` 는 `_api_error(e.response)` 로 바꿔 `from e` 로 올린다(`naver.py:156-157`).
3. `resp.json()`(`naver.py:158`). dict 가 아니거나 `items` 가 list 가 아니면 `NaverAPIError(resp.status_code, "", "unexpected payload (no items list)")`(`naver.py:159-160`).
4. payload dict 를 그대로 반환(`naver.py:161`).

### 4.3 `search_news` (`naver.py:163-214`)

```mermaid
flowchart TD
    A[search_news] --> V{1 <= limit <= 1099}
    V -- 아니오 --> E1[ValueError]
    V -- 예 --> S[since → aware datetime]
    S --> L{len by_id < limit 그리고 start <= 1000}
    L -- 아니오 --> R[limit 까지 자르고 date 면 최신순 정렬]
    L -- 예 --> P[display = min 100, limit - len; search_news_page]
    P --> Q[_parse_item 각 항목, since 필터, id setdefault]
    Q --> B1{len items < display}
    B1 -- 예 --> R
    B1 -- 아니오 --> B2{since 있고 sort=date 이고 페이지 최댓값 < since}
    B2 -- 예 --> R
    B2 -- 아니오 --> N[start += display] --> L
```

1. `limit` 검증: `1 <= limit <= MAX_START + MAX_DISPLAY - 1`(= 1099), 아니면 `ValueError`(`naver.py:186-187`).
2. `since` → `_since_to_datetime`: `date` 는 그날 00:00 KST, naive `datetime` 은 KST 부착, aware 는 그대로(`naver.py:188`, `naver.py:264-269`).
3. `by_id: dict[str, NewsArticle]`, `start = 1`(`naver.py:189-190`).
4. 루프 조건 `len(by_id) < limit and start <= MAX_START`(`naver.py:191`).
   - `display = min(100, limit - len(by_id))`(`naver.py:192`) — 이미 모은 만큼 줄여서 요청한다.
   - `search_news_page(query, display, start, sort)`(`naver.py:193`).
   - `items` 를 `_parse_item(item, category, tickers)` 로 파싱, None 제외(`naver.py:194-197`).
   - `since` 가 없거나 `published_at >= since_at` 인 기사만 `by_id.setdefault(article.id, article)`(`naver.py:198-200`). `id` 는 `naver:` + md5(url)[:12](base.py:51-53).
   - `len(items) < display` 면 마지막 페이지로 보고 중단(`naver.py:201-202`).
   - `since` 가 있고 `sort == "date"` 이고 파싱된 항목이 있고 그 최댓값이 `since_at` 보다 이전이면 중단(`naver.py:203-209`). `sim` 정렬은 시각 순서가 없어 조기 중단하지 않는다.
   - `start += display`(`naver.py:210`).
5. `list(by_id.values())[:limit]`(`naver.py:211`) — `display` 계산상 `by_id` 가 `limit` 을 넘지 않아 실제로는 자르지 않는다.
6. `sort == "date"` 면 `published_at` 내림차순 정렬(`naver.py:212-213`). `sim` 이면 API 가 준 순서(삽입 순서) 유지.

### 4.4 `scrape_news` (`naver.py:216-226`)

검색어마다 `search_news(query, limit=limit, category=NewsCategory.MARKET)`(`naver.py:222-224`)를 **순서대로** 부르고 `id` 로 합친다(`naver.py:225`). `published_at` 내림차순 정렬해 반환(`naver.py:226`). 검색어당 최대 `limit` 건이라 전체는 최대 `len(queries) * limit` 건이다.

### 4.5 필드 매핑 (`_parse_item`, `naver.py:228-247`)

| 원본 키(`items[]`) | `NewsArticle` 필드 | 변환 |
|---|---|---|
| `title` | `title` | `clean_text`: `<b>` 등 태그 제거 → `html.unescape`(`&quot;`→`"`) → strip(`naver.py:231`, `72-74`). 비면 항목 버림 |
| `link`, 없으면 `originallink` | `url` | `str(... or "").strip()`(`naver.py:232`). 비면 항목 버림. 네이버 뉴스에 있는 기사면 `n.news.naver.com` 링크, 아니면 언론사 링크 |
| (url) | `id` | `naver:` + md5(url)[:12](base.py:178) |
| `pubDate` | `published_at` | `parse_pub_date`: RFC 822 파싱, 오프셋 있으면 KST 로 **변환**, 없으면 KST 부착(`naver.py:233`, `77-86`). None 이면 항목 버림(`naver.py:234-235`) |
| `description` | `summary` | `clean_text`(`naver.py:236`) |
| `title`+`description`(정제 후) | `tickers` | 호출자 `tickers` 를 앞에, `extract_tickers(title, summary)`(yonhap.py:57-63; `[0-9][0-9A-Z]{5}` 대괄호 표기) 결과를 뒤에 붙이고 `dict.fromkeys` 로 순서 보존 중복 제거(`naver.py:237`, `243`) |
| `originallink` | `original_url` | `str(... or "").strip()`(`naver.py:246`) |
| (인자) | `category` | `search_news` 의 `category`(기본 `STOCK`, `scrape_news` 는 `MARKET`) |
| — | `nation` | 고정 `"KR"`(`naver.py:245`) |
| — | `content`, `author`, `news_id`, `news_type`, `sentiment` | 기본값 `""`. API 가 본문·언론사 이름·기사 ID 를 주지 않는다(`naver.py:92-94`) |
| — | `source` | `NewsSource.NAVER`(`naver.py:97`) |

태그 제거를 엔티티 해제보다 **먼저** 하므로, 기사 제목에 실제로 들어 있던 `<`·`>`(네이버가 `&lt;`·`&gt;` 로 보냄)는 태그로 오인되지 않고 문자로 살아난다.

### 4.6 시간대

`parse_pub_date` 는 항상 `KST` aware datetime 을 돌려준다(`naver.py:84-86`). 오프셋이 `+0000` 등이어도 `astimezone(KST)` 로 KST 벽시계로 바꾼다 — 토스 `_parse_date`(toss.py:478)가 오프셋을 그대로 두는 것과 다르다. `since` 도 aware 라 비교가 안전하다.

## 5. 함수·클래스별 상세

### `NaverAPIError(status_code, code, message)` (`naver.py:58-65`)
`RuntimeError` 하위. `.status_code`·`.code` 저장(`naver.py:62-63`). 401·403 이면 `" -- " + KEY_HELP` 를 덧붙인다(`naver.py:64`). 메시지 형식 `"Naver search API {status} {code}: {message}{hint}"`(`naver.py:65`). `ValueError` 가 아니므로 CLI 의 `except ValueError`(cli.py:403) 가 아니라 별도 절(cli.py:406)에서 잡힌다. `.response` 는 없다(원 예외는 `__cause__`).

### `NaverKeyMissingError` (`naver.py:68-69`)
`ValueError` 하위 빈 클래스. `__init__`(`naver.py:107`)과 `from_env`(`naver.py:126`)가 올린다. CLI 에서는 `except ValueError` 가 잡아 종료 코드 2(cli.py:403-405).

### `clean_text(text)` (`naver.py:72-74`)
None·빈 값 → `""`. 태그 제거 → `html.unescape` → strip. 예외 없음. `&amp;lt;b&amp;gt;` 같은 이중 이스케이프는 한 번만 풀려 `<b>` 문자열이 남는다(네이버가 이중 이스케이프를 보내지 않으면 무관).

### `parse_pub_date(text)` (`naver.py:77-86`)
falsy → None(`naver.py:78-79`). `parsedate_to_datetime(text.strip())`, `TypeError`·`ValueError` → None(`naver.py:80-83`). naive(예: `-0000`) → KST 부착(`naver.py:84-85`), aware → KST 로 변환(`naver.py:86`). `text` 가 문자열이 아니면 `.strip()` 에서 `AttributeError`(잡히지 않음). 연합뉴스의 `parse_rss_date`(yonhap.py:66-76)와 본문이 같다.

### `class NaverNewsScraper(BaseScraper)` (`naver.py:89-102`)
클래스 속성은 3장 참고. docstring(`naver.py:90-95`)이 출력 필드 의미(`url`·`original_url`·`summary`·빈 `content`·빈 `author`)를 정한다.

### `NaverNewsScraper.__init__(client_id, client_secret)` (`naver.py:104-109`)
`super().__init__()` 후(클라이언트 상태 초기화, base.py:71-74) 둘 중 하나라도 falsy 면 `NaverKeyMissingError`. 값을 strip 하지 않는다 — `from_env` 는 strip 한다(`naver.py:118-119`). 키는 `_client_id`·`_client_secret` 에 평문으로 둔다.

### `NaverNewsScraper.__repr__()` (`naver.py:111-112`)
`NaverNewsScraper(client_id='***')` — 키를 repr 에 싣지 않는다(`tests/test_news_sources.py:118-120`).

### `NaverNewsScraper.from_env(env=None)` (`naver.py:114-127`)
`env` 가 None 이면 `os.environ`(`naver.py:117`). 두 값을 `str(... or "").strip()`(`naver.py:118-119`). 빈 이름만 모아 `" and "` 로 이어 `NaverKeyMissingError`(`naver.py:120-126`). 정상이면 `cls(client_id, client_secret)`(`naver.py:127`).

### `NaverNewsScraper.search_news_page(query, *, display, start, sort)` (`naver.py:129-161`)
4.2 참고. 200 인데 JSON 이 아니면 `resp.json()` 의 `json.JSONDecodeError` 가 그대로 올라간다(`NaverAPIError` 로 감싸지 않는다). `httpx.RequestError`(네트워크)도 감싸지 않는다.

### `NaverNewsScraper.search_news(query, *, limit, sort, since, tickers, category)` (`naver.py:163-214`)
4.3 참고. 가장자리:
- `sort` 검증은 첫 `search_news_page` 호출에서 한다(요청 전).
- 페이지 간 같은 기사(새 기사가 끼어들어 밀린 경우)는 `id` 로 걸러져 `len(by_id)` 가 덜 늘고, 다음 페이지에서 보충된다.
- `limit` 이 1001~1099 이면 실제로는 최대 1000 건만 모은다(7장 N2).
- `tickers` 에 문자열 하나를 주면 글자 단위로 쪼개진다(7장 N1).
- 호출자가 준 `tickers` 는 정규화·검증하지 않고 붙인다(7장 N4).

### `NaverNewsScraper.scrape_news(queries, *, limit)` (`naver.py:216-226`)
4.4 참고. `BaseScraper.scrape_news` 추상 메서드(base.py:158-160)를 구현한다. 연합뉴스·토스와 달리 `strict` 가 없고 한 검색어의 실패가 전체 실패다. 빈 `queries` 면 요청 없이 `[]`. 문자열 하나를 주면 글자별 검색이 된다(7장 N1).

### `NaverNewsScraper._parse_item(item, category, tickers)` (`naver.py:228-247`)
4.5 참고. 필수: 정제된 `title`, `link`/`originallink`, 해석되는 `pubDate`. `item` 이 dict 가 아니면 `AttributeError`. `title`·`description` 이 문자열이 아니면 `_TAG_RE.sub` 에서 `TypeError`.

### `NaverNewsScraper._api_error(response)` (staticmethod, `naver.py:249-261`)
본문 JSON 파싱 실패(`ValueError`) 또는 dict 아님 → `{}`(`naver.py:251-256`). `errorCode`(없으면 `""`), `errorMessage`(없으면 `response.reason_phrase`)로 `NaverAPIError` 를 만든다(`naver.py:257-261`). 반환만 하고 올리지는 않는다(호출부 `naver.py:157` 이 올린다).

### `_since_to_datetime(since)` (모듈 함수, `naver.py:264-269`)
toss.py:423-429 와 같은 로직. `date`·`datetime`·None 이 아니면 `AttributeError`.

## 6. 오류·예외 모델

| 경로 | 언제 | 호출자가 보는 것 |
|---|---|---|
| 키 없음 | `__init__`·`from_env` | `NaverKeyMissingError`(`ValueError`), 메시지에 `KEY_HELP` |
| 인자 오류 | 빈 검색어, `display`·`start`·`sort`·`limit` 범위 밖 | 요청 전 `ValueError` |
| HTTP 4xx | 401/403(키 오류), 400(SE01~SE06 등) | `NaverAPIError(status, errorCode, errorMessage)`, 401/403 은 발급 안내 포함. 원 `HTTPStatusError` 는 `__cause__` |
| HTTP 429·5xx | base 재시도 3회 소진 후 | `NaverAPIError`(마지막 응답 기준). 429 는 최대 약 30초를 기다린 뒤다(base.py:140) |
| 네트워크 | 연결·타임아웃, 3회 재시도 후 | `httpx.RequestError` 하위 그대로(감싸지 않음) |
| 200 이지만 `items` 없음 | 형식 변경 | `NaverAPIError(200, "", "unexpected payload (no items list)")` |
| 200 이지만 비 JSON | 프록시·점검 페이지 | `json.JSONDecodeError` |

호출부의 처리: CLI 는 `NaverAPIError` 를 종료 코드 1, `NaverKeyMissingError`·`ValueError` 를 종료 코드 2 로 한 줄 출력한다(cli.py:403-409). `httpx.RequestError` 는 CLI 가 잡지 않아 트레이스백이 난다(cli.py:399-409 에 해당 절 없음). doctor 는 `NaverAPIError` 를 "거절", 그 밖의 예외를 "닿지 못함"으로 보고한다(doctor.py:119-124).

## 7. 리뷰 소견

### N1 — Medium — 문자열 하나를 `tickers`·`queries` 에 주면 글자 단위로 쪼개진다
- 위치: `naver.py:170`·`naver.py:243`(`tickers`), `naver.py:217`·`naver.py:221`(`queries`)
- 문제: `str` 은 `Sequence[str]` 이라 타입 검사도 통과한다. `[*(tickers or [])]` 와 `for query in queries` 가 글자를 하나씩 꺼낸다. 같은 라이브러리의 `easy.get_news` 는 이 함정을 알고 `[feeds] if isinstance(feeds, str)` 로 막는다(easy.py:59), `YonhapScraper.scrape_news` 는 글자가 모르는 피드 이름이라 `ValueError` 로 시끄럽게 실패한다.
- 실패 시나리오:
  - `await naver.search_news("삼성전자", tickers="005930")` → 모든 기사의 `tickers == ["0", "5", "9", "3"]`(+ 본문 추출 코드). 오류 없음. `easy.search_news(..., tickers="005930")`(easy.py:90)도 같다.
  - `await naver.scrape_news("코스피")` → `"코"`, `"스"`, `"피"` 세 글자로 각각 검색해 엉뚱한 기사 최대 300건을 돌려준다. 한도도 3배로 쓴다.
- 수정:
  ```python
  # search_news 앞부분
  if isinstance(tickers, str):
      tickers = [tickers]
  # scrape_news 앞부분
  if isinstance(queries, str):
      queries = [queries]
  ```
  (또는 `TypeError` 로 거절.)
- 확신도: CONFIRMED.

### N2 — Low — `limit` 1001~1099 는 도달할 수 없다(최대 1000건)
- 위치: `naver.py:186-187`(허용 범위), `naver.py:191`, `naver.py:210`; 문서 `naver.py:178`, `naver.py:9-10`, README.md:124, easy.py:81
- 문제: `start` 는 1, 101, …, 901 다음 1001 이 되고, `start <= MAX_START` 조건으로 루프가 끝난다. 1000~1099 번째 항목을 받으려면 마지막 요청이 `start=1000` 이어야 하는데 그런 요청을 만들지 않는다.
- 실패 시나리오: `search_news("코스피", limit=1099)`(결과가 충분한 검색어) → 10 페이지 뒤 1000 건으로 끝난다. 문서상 1,099 건을 기대한 호출자는 99 건이 조용히 모자란다.
- 수정(가장 단순한 것: 상한을 실제 도달 가능한 값으로 낮추고 문서를 맞춘다):
  ```python
  # before
  if not 1 <= limit <= MAX_START + MAX_DISPLAY - 1:
  # after
  if not 1 <= limit <= MAX_START:
  ```
  1,099 건을 정말 지원하려면 마지막 요청을 `start=1000` 으로 당기고, 다시 받는 겹침 건수만큼 `display` 를 늘려야 한다(`start = min(start + display, MAX_START)` 만 바꾸면 겹친 1건이 `display` 한 칸을 먹어 1,098 건이 된다).
- 확신도: CONFIRMED.

### N3 — Low — 일한도 초과 429 도 base 가 재시도해 약 30초를 허비한다
- 위치: `naver.py:148-157` → base.py:138-145
- 문제: base 는 429 를 일시적 제한으로 보고 10초·20초 기다린다. 네이버의 일 25,000회 한도 초과도 429 로 오면 하루가 지나기 전에는 같은 답이다.
- 실패 시나리오: 한도를 다 쓴 상태에서 `search_news` → 30초 대기 후 `NaverAPIError(429, …)`. doctor·CLI 사용자는 그동안 멈춘 것처럼 본다.
- 수정: `NaverNewsScraper.max_retries = 1` 로 두거나, `_request` 를 덮어 429 본문의 `errorCode` 가 한도 초과면 바로 `NaverAPIError` 를 올린다.
- 확신도: PLAUSIBLE(네이버가 일한도 초과에 429 를 쓰는지는 이 레포에 실측 기록이 없다).

### N4 — Low — 호출자가 준 `tickers` 를 정규화하지 않는다
- 위치: `naver.py:243`
- 문제: `tickers=["A005930"]` 이 그대로 붙는다. 본문에서 뽑은 코드는 6자리라 한 기사에 `["A005930", "005930"]` 처럼 같은 종목이 두 형식으로 남는다. `normalize_stock_code`(toss.py:129-138)·`queries.stock_code`(queries.py:37-42)가 이미 있다.
- 수정: `given = [normalize_stock_code(t) for t in tickers or []]` 후 합친다(검증까지 하려면 `queries.stock_code`). CLI 는 이미 `_codes` 로 정규화해 넘긴다(cli.py:211).
- 확신도: CONFIRMED.

### N5 — Nit — `__init__` 이 키를 strip 하지 않는다
- 위치: `naver.py:106-109`
- 문제: `from_env` 는 strip(`naver.py:118-119`)하지만 직접 생성은 `" id "` 를 그대로 헤더에 넣어 401 을 받는다.
- 수정: `client_id, client_secret = str(client_id or "").strip(), str(client_secret or "").strip()` 후 검사.
- 확신도: CONFIRMED.

### N6 — Nit — 쓰지 않는 `logger`, 중복 함수
- `logger`(`naver.py:38`)는 정의만 있다.
- `_since_to_datetime`(`naver.py:264-269`)은 toss.py:423-429 와, `parse_pub_date`(`naver.py:77-86`)는 yonhap.py:66-76 과 본문이 같다. 공통 모듈로 모으면 시간대 규칙을 한 곳에서 관리한다.

### 확인했고 문제없는 것
- 키는 요청 헤더로만 가고 URL·예외 메시지·repr 에 실리지 않는다(`naver.py:151-154`, `111-112`). `NaverAPIError` 메시지는 상태·코드·서버 메시지만 담는다.
- 정직한 User-Agent 가 base 의 브라우저 UA 를 덮는다(base.py:99 에서 `default_headers` 가 나중에 펼쳐진다; `tests/test_news_sources.py:80-84` 는 연합뉴스로 같은 메커니즘을 확인).
- 인자 검증이 요청 전에 이뤄져 네이버의 400(SE02/SE03/SE04)을 쓰지 않는다(`naver.py:139-146`).
- `pubDate` 를 해석 못 하면 항목을 버린다 — 현재 시각으로 채우지 않는다(`naver.py:234-235`).
- `published_at` 은 항상 KST aware 라 `since` 비교·정렬에서 aware/naive `TypeError` 가 없다.
- `sort="sim"` 에서 `since` 조기 중단을 하지 않는 것이 맞다(`naver.py:205`) — 정확도순은 시각 순서가 없다.
- 태그 제거 → 엔티티 해제 순서가 맞다(`naver.py:74`).
- 결과를 저장·캐싱하는 코드가 없다(약관 제약 준수, 저장은 호출자 몫).

## 8. 테스트 커버리지

| 테스트 | 검증하는 동작 |
|---|---|
| `tests/test_news_sources.py::TestNaver::test_from_env_missing_key_says_how_to_get_one` | 빠진 이름만 메시지에, 발급 안내 포함 |
| `tests/test_news_sources.py::TestNaver::test_repr_hides_key` | repr 에 키 없음 |
| `tests/test_news_sources.py::TestNaver::test_search_parses_and_sends_keys` | 인증 헤더, `query`·`sort` 파라미터, `<b>`·`&quot;` 제거, `url`(네이버 링크)·`original_url`, KST aware, 호출자 티커 + `[000660]` 추출 순서 |
| `tests/test_news_sources.py::TestNaver::test_since_filters_and_stops` | `since=date` 필터(3건 중 2건) |
| `tests/test_news_sources.py::TestNaver::test_pages_until_limit` | `limit=150` → `start` 1, 101 두 페이지, 둘째 페이지 `display=50` |
| `tests/test_news_sources.py::TestNaver::test_validates_before_request` | `display=101`·`start=1001`·`sort="new"` → 요청 전 `ValueError` |
| `tests/test_news_sources.py::TestNaver::test_auth_error_points_to_key_registration` | 401 → `NaverAPIError`, `.code`·`.status_code`, 발급 안내 |
| `tests/test_easy.py::test_search_news_with_limit` | `easy.search_news` → `from_env` → `search_news`, 호출자 티커가 맨 앞 |
| `tests/test_doctor.py::test_all_good` | `search_news_page(display=1)` 성공 경로, 키 값 비노출 |
| `tests/test_doctor.py::test_no_keys_is_not_a_failure_but_explains` | 키 없으면 요청하지 않음(doctor 쪽 사전 검사) |
| `tests/test_doctor.py::test_naver_401_fails` | 401 → `NaverAPIError` → doctor 실패 |
| `tests/test_readme_gallery.py::test_gallery_snippet_runs` | README 의 `naver.search_news(..., since=..., limit=20)` 조각 |

`tests/conftest.py:80-85` 의 `_naver_search` 콜백은 `start`·`display` 로 픽스처(`tests/fixtures/naver_news.json`, 합성 3건)를 잘라 돌려준다.

### 테스트가 없는 분기(추가할 만한 것)
- `scrape_news` 전체(기본 검색어, 여러 검색어 합치기·중복 제거·`MARKET` 카테고리).
- `sort="sim"` 에서 정렬하지 않는 것, `since` 조기 중단을 하지 않는 것.
- `limit` 범위 밖(0, 1100) `ValueError`, 빈 검색어.
- `limit=1099` 가 실제로 몇 건을 주는지(N2 를 드러낸다).
- `items` 없는 200 → `NaverAPIError`, 비 JSON 오류 본문 → `_api_error` 가 `reason_phrase` 를 쓰는지.
- `__init__` 에 빈 키 직접 전달.
- `parse_pub_date` 의 naive(`-0000`)·잘못된 값·다른 오프셋(`+0000` → KST 변환).
- `link` 없는 항목이 `originallink` 로 대체되는지, `pubDate` 없는 항목이 버려지는지.
- 문자열 `tickers`·`queries`(N1).
