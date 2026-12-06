# src/krx_news_client/scrapers/yonhap.py

기준 커밋: ed3ccab

## 1. 역할

연합뉴스가 공개로 내놓은 **섹션 RSS**(`https://www.yna.co.kr/rss/{feed}.xml`)를 읽어 `NewsArticle` 로 정규화하는 모듈이다. 키가 필요 없고 기사 페이지는 긁지 않는다(`yonhap.py:1-4`). 토스 차단 뒤 이 라이브러리의 **기본 뉴스 소스**다: `get_news()`(easy.py:42-67), 인자 없는 `krx-news`(cli.py:5, 392-393), `krx-news watch`(cli.py:261), `krx-news doctor` 의 네트워크 점검(doctor.py:71-78)이 모두 이 모듈을 쓴다.

**설계 제약(결함이 아니다).**
- 2026-11-26 확인: `robots.txt` 가 `/rss/` 를 허용하고, RSS 안내는 비상업적 블로그·개인 용도만 허용하며, 피드 `<copyright>` 는 "무단 전재-재배포, AI 학습 및 활용 금지"다(`yonhap.py:4-10`, README.md:134). 그래서 개인·비상업 용도의 제목·요약·링크 수집용이고(`yonhap.py:12-13`), MCP 서버에 넣지 않는다(mcp_server.py:7-10).
- 피드는 섹션별 최신 기사 스냅샷(약 120건, 시간당 갱신)이며 과거 페이징이 없다. 폴링하며 `Deduplicator` 로 새 기사만 거르는 용도다(`yonhap.py:15-16`).
- 브라우저인 척하지 않고 라이브러리 User-Agent 를 보낸다(`yonhap.py:90-91`). 요청 간 0.5~1.0초 지연, CLI 는 30초보다 자주 폴링하지 않는다(cli.py:45-46).

### 이 모듈을 import 하는 곳

| 호출부 | 가져오는 것 | 쓰임 |
|---|---|---|
| `src/krx_news_client/__init__.py:43` | `YonhapFeedError`, `YonhapScraper` | 공개 API 재수출(`__init__.py:71-72`) |
| `src/krx_news_client/easy.py:24` | `DEFAULT_FEEDS`, `YonhapScraper` | `get_news(feeds=DEFAULT_FEEDS, …)`(`easy.py:43`): `async with YonhapScraper()` → `scrape_news(names, strict=True)`(`easy.py:63-64`). 문자열 하나는 리스트로 감싼다(`easy.py:59`) |
| `src/krx_news_client/cli.py:43` | `FEEDS`, `YonhapFeedError`, `YonhapScraper` | `news`: `scrape_news(args.feed or ["market"])`(`cli.py:158-159`, lenient). `watch`: `watch_once` 에서 `scrape_news(feeds)`(`cli.py:234`, lenient), `async with YonhapScraper()`(`cli.py:261`). `--feed` 선택지 `sorted(FEEDS)`(`cli.py:322`, `327`). `YonhapFeedError` → 종료 코드 1(`cli.py:406-409`) |
| `src/krx_news_client/doctor.py:24` | `YonhapScraper` | `_check_yonhap`: `fetch_feed("market")`(`doctor.py:73-74`, strict) |
| `src/krx_news_client/scrapers/naver.py:36` | `extract_tickers` | 네이버 제목·요약에서 `[종목코드]` 추출(`naver.py:237`) |
| `tests/conftest.py:15`, `tests/test_news_sources.py:29-30`, `tests/test_cli_mcp.py:13`, `tests/test_readme_gallery.py:16` | 클래스·예외 | 테스트 |

### 이 모듈이 import 하는 것

- 표준 라이브러리: `logging`(`yonhap.py:21`), `re`(`yonhap.py:22`), `Iterable`(`yonhap.py:23`), `datetime`(`yonhap.py:24`), `parsedate_to_datetime`(`yonhap.py:25`)
- `lxml.etree`(`yonhap.py:27`) — 기본 의존성(pyproject.toml:30)
- `KST`·`NewsArticle`·`NewsCategory`·`NewsSource`(`yonhap.py:29`)
- `LIBRARY_USER_AGENT`·`BaseScraper`(`yonhap.py:30`, base.py:46-48, 61)

`httpx` 는 직접 import 하지 않는다(응답은 `BaseScraper.fetch` 가 준다).

## 2. 모듈 상수

| 이름 | 위치 | 값 | 의미 |
|---|---|---|---|
| `logger` | `yonhap.py:32` | `logging.getLogger(__name__)` | lenient 피드 실패 로그(`yonhap.py:114`) |
| `RSS_URL` | `yonhap.py:34` | `https://www.yna.co.kr/rss/{feed}.xml` | 피드 URL 템플릿 |
| `FEEDS` | `yonhap.py:37-42` | `market→MARKET`, `economy→ECONOMY`, `industry→ECONOMY`, `news→BREAKING` | 허용 피드 이름 → 카테고리. `market` 은 마켓+(증권부 기사·공시 속보), `news` 는 전 섹션 최신 |
| `DEFAULT_FEEDS` | `yonhap.py:43` | `("market",)` | `scrape_news`·`easy.get_news` 기본값 |
| `_DC` | `yonhap.py:45` | `{http://purl.org/dc/elements/1.1/}` | Dublin Core 네임스페이스(`dc:creator`) |
| `_TICKER_RE` | `yonhap.py:48` | `\[([0-9][0-9A-Z]{5})\]` | `회사명[005930]`·`[0193K0]` 표기. 첫 글자 숫자 + 영숫자 5자(`yonhap.py:46-47`) |
| `_NEWS_ID_RE` | `yonhap.py:49` | `/view/([A-Z0-9]+)` | 링크에서 기사 ID(`AKR…`) |
| `_XML_PARSER` | `yonhap.py:50` | `XMLParser(resolve_entities=False, no_network=True, huge_tree=False)` | 외부 엔티티(XXE)·엔티티 확장·네트워크 접근·초대형 트리를 막는 공유 파서 |

## 3. 공개 인터페이스

| 이름 | 종류 | 시그니처 | 반환 | 예외 | 비고 |
|---|---|---|---|---|---|
| `YonhapFeedError` | 예외 클래스 | `YonhapFeedError(ValueError)` (`yonhap.py:53-54`) | — | — | RSS 2.0 모양(`rss/channel`)이 아니거나 XML 이 아님 |
| `extract_tickers` | 함수 | `(*texts: str) -> list[str]` (`yonhap.py:57`) | 등장 순서, 중복 없는 6자 코드 | 문자열이 아닌 truthy 값이면 `TypeError` | 네이버도 쓴다 |
| `parse_rss_date` | 함수 | `(text: str \| None) -> datetime \| None` (`yonhap.py:66`) | KST aware datetime 또는 None | 문자열이 아닌 truthy 값이면 `AttributeError` | RFC 822 `pubDate` |
| `YonhapScraper` | 클래스 | `YonhapScraper()` (base.py:71-74) | — | — | 키 없음, `async with` 지원 |
| `YonhapScraper.source` | 클래스 속성 | `NewsSource.YONHAP` (`yonhap.py:86`) | | | `id` 접두어 `yonhap:` |
| `YonhapScraper.base_url` | 클래스 속성 | `"https://www.yna.co.kr"` (`yonhap.py:87`) | | | base 가 쓰지 않는다 |
| `YonhapScraper.min_delay`/`max_delay` | 클래스 속성 | `0.5` / `1.0` 초 (`yonhap.py:88-89`) | | | 피드 사이 무작위 지연(base.py:111-116) |
| `YonhapScraper.default_headers` | 클래스 속성 | `{"User-Agent": LIBRARY_USER_AGENT}` (`yonhap.py:91`) | | | base 의 브라우저 UA 를 덮는다 |
| `timeout` / `max_retries` | 상속 | `15.0` / `3` (base.py:66-67) | | | |
| `scrape_news` | async 메서드 | `(feeds: Iterable[str] = ("market",), *, strict: bool = False) -> list[NewsArticle]` (`yonhap.py:93-95`) | 여러 피드 합집합, `id` 중복 제거, `published_at` 내림차순 | 모르는 피드 `ValueError`(요청 전, strict 무관). `strict=True` 면 첫 피드 실패 그대로 | |
| `fetch_feed` | async 메서드 | `(feed: str) -> list[NewsArticle]` (`yonhap.py:120`) | 피드 하나, 피드 순서 그대로 | `ValueError`(모르는 피드), `httpx.HTTPStatusError`, `httpx.RequestError`, `YonhapFeedError` | 항상 엄격 |
| `parse_feed` | 메서드 | `(xml: bytes, category: NewsCategory) -> list[NewsArticle]` (`yonhap.py:127`) | 파싱된 기사(피드 순서) | `YonhapFeedError` | 네트워크 없이 쓸 수 있다(테스트·오프라인) |

## 4. 데이터 흐름

### 4.1 HTTP 경로

`fetch_feed` → `BaseScraper.fetch`(GET, base.py:118-119) → `BaseScraper._request`(base.py:124-156).

- 엔드포인트: `GET https://www.yna.co.kr/rss/{market|economy|industry|news}.xml`(`yonhap.py:124`). 쿼리·인증 없음.
- 헤더: `User-Agent: krx-news-client (+https://github.com/younghwan91/krx-news-client)`(base.py:46-48, 99; `yonhap.py:91`).
- 타임아웃 15초, 리다이렉트 따라감(base.py:96-98).
- 스로틀: 직전 요청 뒤 `uniform(0.5, 1.0)` 초(base.py:111-116). 첫 요청은 기다리지 않는다(`_last_request_time=0`, base.py:74).
- 재시도: 429(10초·20초)·5xx(2초·4초)·네트워크 오류(2초·4초) 최대 3회. 404 등 4xx 는 즉시(base.py:56-58, 128-154).
- 응답 본문은 **bytes**(`resp.content`)로 파서에 넘긴다(`yonhap.py:125`) — XML 선언의 인코딩을 lxml 이 해석한다.

```mermaid
sequenceDiagram
    participant C as 호출자
    participant Y as YonhapScraper
    participant B as BaseScraper._request
    participant R as www.yna.co.kr/rss
    C->>Y: scrape_news(["market","economy"], strict)
    Y->>Y: 모르는 피드 검사 (ValueError)
    loop 피드마다
        Y->>B: fetch(RSS_URL)
        B->>R: GET (라이브러리 UA, 0.5~1.0s 간격)
        R-->>B: RSS 2.0 XML
        B-->>Y: Response
        Y->>Y: parse_feed → _parse_item
        Note over Y: 실패 시 strict면 올림, 아니면 logger.exception 후 다음 피드
    end
    Y->>Y: id 로 setdefault, published_at 내림차순
    Y-->>C: list[NewsArticle]
```

### 4.2 `scrape_news` (`yonhap.py:93-118`)

1. `names = list(feeds)`(`yonhap.py:103`). 이터러블을 한 번만 소비한다.
2. `FEEDS` 에 없는 이름을 모아 있으면 `ValueError(f"unknown Yonhap feed(s) {unknown}; choose from [...]")` — **요청 전**, `strict` 와 무관(`yonhap.py:104-106`).
3. 이름 순서대로 `fetch_feed(name)`(`yonhap.py:108-110`).
   - 예외(`Exception`)가 나면 `strict` 면 올리고(`yonhap.py:112-113`), 아니면 `logger.exception("Failed to scrape Yonhap feed %s", name)` 후 다음 피드(`yonhap.py:114-115`). `asyncio.CancelledError`·`KeyboardInterrupt` 는 `BaseException` 이라 삼키지 않는다.
4. 기사마다 `by_id.setdefault(article.id, article)`(`yonhap.py:116-117`) — 여러 피드에 같은 기사(같은 링크)가 있으면 **먼저 나온 피드의 카테고리**로 한 번만 남는다.
5. `published_at` 내림차순 정렬(`yonhap.py:118`). 같은 시각은 삽입 순서(안정 정렬).

### 4.3 `fetch_feed` (`yonhap.py:120-125`)

피드 이름 검증(`yonhap.py:122-123`) → `fetch(RSS_URL.format(feed=feed))`(`yonhap.py:124`) → `parse_feed(resp.content, FEEDS[feed])`(`yonhap.py:125`). 예외를 잡지 않는다.

### 4.4 `parse_feed` (`yonhap.py:127-139`)

1. `etree.fromstring(xml, parser=_XML_PARSER)`(`yonhap.py:129`). `XMLSyntaxError` → `YonhapFeedError("Yonhap RSS is not valid XML: …") from e`(`yonhap.py:130-131`).
2. 루트 태그가 정확히 `"rss"` 면 `root.find("channel")`, 아니면 None(`yonhap.py:132`). None 이면 `YonhapFeedError(f"unexpected Yonhap RSS root <{root.tag}>")`(`yonhap.py:133-134`). 루트에 기본 네임스페이스가 붙거나(`{ns}rss`) Atom 피드로 바뀌면 이 오류가 난다 — 조용한 0건이 아니다.
3. `channel.iterfind("item")` 의 각 `<item>` 을 `_parse_item(item, category)` 로, None 은 버린다(`yonhap.py:135-139`).

### 4.5 필드 매핑 (`_parse_item`, `yonhap.py:141-160`)

| RSS 요소(`<item>`) | `NewsArticle` 필드 | 변환 |
|---|---|---|
| `title` | `title` | `findtext` → strip(`yonhap.py:142`). CDATA 는 그대로 텍스트. 비면 항목 버림(`yonhap.py:145-146`) |
| `link`, 비면 `guid` | `url`, `original_url` | strip(`yonhap.py:143`). 비면 항목 버림. `original_url` 에도 같은 값(`yonhap.py:159`) |
| (url) | `id` | `yonhap:` + md5(url)[:12](base.py:51-53, 178) |
| `pubDate` | `published_at` | `parse_rss_date`: RFC 822 파싱, 오프셋 있으면 KST 로 **변환**, naive 면 KST 부착(`yonhap.py:144`, `66-76`). None 이면 항목 버림 |
| `description` | `summary` | strip(`yonhap.py:147`). 태그 제거·엔티티 해제는 하지 않는다 |
| `title`+`description` | `tickers` | `extract_tickers(title, summary)`: `[0-9][0-9A-Z]{5}` 대괄호 표기, 등장 순서·중복 제거(`yonhap.py:154`, `57-63`). 표기가 없는 시장 기사는 `[]` |
| `dc:creator` | `author` | strip(`yonhap.py:155`), 없으면 `""` |
| url 의 `/view/<ID>` | `news_id` | `_NEWS_ID_RE.search(url)`, 없으면 `""`(`yonhap.py:148`, `157`) |
| (피드) | `category` | `FEEDS[feed]`(`yonhap.py:125`, `152`) |
| — | `nation` | 고정 `"KR"`(`yonhap.py:158`) |
| — | `content`, `news_type`, `sentiment` | 기본값 `""`. RSS 에 본문이 없다(`yonhap.py:82-83`) |
| — | `source` | `NewsSource.YONHAP`(`yonhap.py:86`) |

녹화 픽스처 예: `tests/fixtures/yonhap_market.xml:15-20` 의 첫 항목은 `title="KS인더스트리, 50억원 유상증자…"`, `url=news_id 링크 AKR20261126185200008`, `published_at=2026-11-26 19:49:41+09:00`, `author="증권부"`, `tickers=["101000"]`(요약의 `KS인더스트리[101000]`)이 된다(`tests/test_news_sources.py:54-64`).

### 4.6 시간대

`parse_rss_date` 는 항상 KST aware datetime 을 돌려준다(`yonhap.py:74-76`). 연합뉴스 `pubDate` 는 `+0900` 을 달고 오므로(`tests/fixtures/yonhap_market.xml:18`) `astimezone(KST)` 는 값을 바꾸지 않는다. `pubDate` 가 없거나 해석이 안 되면 기사를 버린다 — 현재 시각으로 채우지 않는다.

## 5. 함수·클래스별 상세

### `YonhapFeedError` (`yonhap.py:53-54`)
`ValueError` 하위 빈 클래스. `parse_feed` 두 곳(`yonhap.py:131`, `134`)에서만 올린다. CLI 는 이 예외를 종료 코드 1 로 한 줄 출력한다(cli.py:406-409) — 다만 CLI 의 `news`·`watch` 는 lenient 호출이라 실제로는 로그로만 남는다(7장 Y1).

### `extract_tickers(*texts)` (`yonhap.py:57-63`)
`dict[str, None]` 을 순서 있는 집합으로 쓴다(`yonhap.py:59`). 텍스트마다 `_TICKER_RE.findall(text or "")`(`yonhap.py:61`) — None·빈 문자열 허용. 앞 텍스트(제목)의 코드가 먼저 온다. 대괄호 표기만 인식하고 `삼성전자(005930)` 같은 괄호 표기·`A005930` 은 인식하지 않는다. 6자 숫자로 시작하는 대괄호 안의 다른 값(예: `[202611]`)도 코드로 잡는다(7장 Y4).

### `parse_rss_date(text)` (`yonhap.py:66-76`)
falsy → None. `parsedate_to_datetime(text.strip())` 의 `TypeError`·`ValueError` → None(`yonhap.py:70-73`). naive → KST 부착, aware → KST 변환. `naver.parse_pub_date`(naver.py:77-86)와 본문이 같다.

### `class YonhapScraper(BaseScraper)` (`yonhap.py:79-91`)
`__init__` 을 두지 않는다. 클래스 속성은 3장 참고.

### `YonhapScraper.scrape_news(feeds, *, strict)` (`yonhap.py:93-118`)
4.2 참고. 가장자리:
- `feeds` 에 문자열 하나(`"market"`)를 주면 `list("market")` 이 글자 목록이 되어 `ValueError`(모르는 피드) — 시끄럽게 실패한다. `easy.get_news` 는 감싸서 막는다(easy.py:59).
- 빈 `feeds` → 요청 없이 `[]`.
- 같은 이름을 두 번 주면 두 번 요청하지만 결과는 `id` 로 걸러진다.
- `strict=False` 에서 모든 피드가 실패하면 `[]`(로그는 남음, `tests/test_news_sources.py:99`).

### `YonhapScraper.fetch_feed(feed)` (`yonhap.py:120-125`)
4.3 참고. `feed` 가 해시 불가 값이면 `feed not in FEEDS` 에서 `TypeError`.

### `YonhapScraper.parse_feed(xml, category)` (`yonhap.py:127-139`)
4.4 참고. 인스턴스 상태를 쓰지 않는다(`self._make_article` 의 `self.source` 만). `xml` 에 인코딩 선언이 있는 **str** 을 넘기면 lxml 이 `ValueError("Unicode strings with encoding declaration are not supported…")` 를 올리는데 `XMLSyntaxError` 만 잡으므로 `YonhapFeedError` 로 바뀌지 않는다(7장 Y3). 빈 바이트는 `XMLSyntaxError` → `YonhapFeedError`. `<channel>` 에 `<item>` 이 없으면 `[]`.

### `YonhapScraper._parse_item(item, category)` (`yonhap.py:141-160`)
4.5 참고. `findtext` 는 요소가 없으면 None, 비어 있으면 `""` 라서 `or` 로 `link`→`guid` 대체가 된다(`yonhap.py:143`). 외부 엔티티가 든 제목은 엔티티가 풀리지 않아 텍스트가 비고 항목이 버려진다(`tests/test_news_sources.py:101-108`).

## 6. 오류·예외 모델

| 경로 | 언제 | `fetch_feed`·`scrape_news(strict=True)` | `scrape_news(strict=False)` |
|---|---|---|---|
| 모르는 피드 이름 | 인자 | `ValueError`(요청 전) | `ValueError`(요청 전, strict 무관) |
| HTTP 4xx | 404 등 | `httpx.HTTPStatusError` | 로그 후 그 피드 생략 |
| HTTP 429·5xx | 3회 재시도 후 | `httpx.HTTPStatusError` | 로그 후 생략 |
| 네트워크 | 3회 재시도 후 | `httpx.RequestError` 하위 | 로그 후 생략 |
| XML 아님 | 점검 페이지(깨진 HTML) 등 | `YonhapFeedError("…not valid XML…")` | 로그 후 생략 |
| RSS 아님 | 루트가 `rss` 가 아니거나 `channel` 없음 | `YonhapFeedError("unexpected Yonhap RSS root <…>")` | 로그 후 생략 |
| 항목 필드 누락 | `title`·`link/guid`·`pubDate` 중 하나 | 그 항목만 조용히 버림 | 같음 |

호출부별로 보이는 것:
- `easy.get_news` 는 `strict=True` 라 위 예외가 그대로 사용자에게 간다(easy.py:56, 64).
- `doctor._check_yonhap` 은 `fetch_feed` 의 모든 예외를 "받지 못했습니다" 실패로 보고한다(doctor.py:75-77).
- CLI `news`·`watch` 는 lenient 라 피드 실패가 stderr 로그(설정에 따라)로만 남는다(cli.py:159, 234).

## 7. 리뷰 소견

### Y1 — Low — CLI 가 lenient 호출이라 연합뉴스 장애가 "기사가 없다"로 보인다 (호출부 쪽 결함, 원인은 이 모듈 기본값)
- 위치: `yonhap.py:94`(`strict=False` 기본) ↔ cli.py:159, cli.py:172-173, cli.py:234
- 문제: `krx-news news` 는 `scrape_news(args.feed or ["market"])` 를 lenient 로 부른다. 연합뉴스가 503 이거나 네트워크가 막히면 예외가 로그로만 남고 `[]` 가 돌아와 CLI 는 "조건에 맞는 기사가 지금 피드에 없습니다."를 찍고 종료 코드 0 을 낸다. `cli.py:406` 이 `YonhapFeedError` 를 잡도록 준비돼 있지만 lenient 호출이라 도달하지 않는다. "조용한 0건보다 예외" 방침(CLAUDE.md:21-22)과 어긋난다. `watch` 는 같은 이유로 장애 중 아무것도 찍지 않는다.
- 실패 시나리오: 회사 방화벽이 `yna.co.kr` 를 막은 상태에서 `uvx krx-news-client` → "기사가 없다" + 종료 코드 0. 로깅을 설정하지 않았으면 `logger.exception` 이 Python 의 lastResort 핸들러로 stderr 에 트레이스백을 찍기는 하지만, 본문 출력과 종료 코드는 정상 실행과 같아 스크립트·사용자는 피드가 비었다고 오해한다.
- 수정(cli.py 쪽):
  ```python
  # before
  articles = await yna.scrape_news(args.feed or ["market"])
  # after
  articles = await yna.scrape_news(args.feed or ["market"], strict=True)
  ```
  그리고 `cli.py:406` 절에 `httpx.HTTPError` 를 더한다. `watch` 는 한 바퀴 실패를 경고 한 줄로 찍고 계속 도는 편이 맞다.
- 확신도: CONFIRMED(코드 경로 추적).

### Y2 — Nit — 피드 간 중복 제거 키가 URL 해시라 링크 변형에 약하다
- 위치: `yonhap.py:116-117`
- 문제: `article.id` 는 링크 전체의 해시(base.py:51-53)다. 같은 기사가 섹션별로 다른 쿼리(`?section=…`)를 단 링크로 나오면 `news_id` 는 같아도 둘 다 남는다. 소비자의 `Deduplicator`(dedup.py:20-24)도 `id` 를 쓴다.
- 실패 시나리오: `market` 피드 `…/view/AKR1?input=1195m`, `news` 피드 `…/view/AKR1` → 같은 기사 두 건.
- 수정: `key = article.news_id or article.id` 로 거르거나, `url` 에서 쿼리를 떼고 해시한다(후자는 `id` 가 바뀌므로 기존 소비자 dedup 키에 영향 — CHANGELOG 기록 필요).
- 확신도: PLAUSIBLE(녹화 픽스처의 링크는 쿼리가 없다, `tests/fixtures/yonhap_market.xml:16`).

### Y3 — Nit — `parse_feed` 가 str 입력의 lxml `ValueError` 를 `YonhapFeedError` 로 바꾸지 않는다
- 위치: `yonhap.py:128-131`
- 문제: 타입 힌트는 `bytes` 지만 공개 메서드라 `parse_feed(resp.text, …)` 처럼 str 을 넘기기 쉽다. 인코딩 선언이 있는 str 은 lxml 이 `ValueError` 를 올린다.
- 수정: `if isinstance(xml, str): xml = xml.encode("utf-8")` 또는 `except (etree.XMLSyntaxError, ValueError)`.
- 확신도: CONFIRMED(lxml 동작), 영향은 오용 시에만.

### Y4 — Nit — 티커 정규식의 오탐 가능성
- 위치: `yonhap.py:48`
- 문제: 대괄호 안 6자리 숫자면 무엇이든 코드로 본다. 연합뉴스 기사에 `[202611]` 같은 날짜·번호 표기가 들어가면 `tickers` 에 들어간다.
- 수정: 필요하면 호출부에서 `CompanyDirectory` 로 실재하는 코드만 남긴다. 정규식 자체는 연합뉴스 표기 규칙과 잘 맞으므로 바꾸지 않는 편이 낫다.
- 확신도: PLAUSIBLE(실제 오탐 사례는 확인하지 못했다).

### Y5 — Nit — `description` 의 태그·엔티티를 정리하지 않는다
- 위치: `yonhap.py:147`
- 문제: 네이버는 `clean_text` 로 태그·엔티티를 정리하지만(naver.py:72-74) 연합뉴스 요약은 strip 만 한다. CDATA 안에 `<img>`·`&amp;` 가 섞이면 그대로 `summary` 에 들어간다.
- 수정: 네이버의 `clean_text` 를 공통 함수로 옮겨 쓴다.
- 확신도: PLAUSIBLE(녹화 픽스처의 요약은 평문이다).

### Y6 — Nit — 중복 함수
- `parse_rss_date`(`yonhap.py:66-76`)와 `naver.parse_pub_date`(naver.py:77-86)가 같다. `extract_tickers` 는 이미 공유되고 있어 시간 파서도 한 곳에 두면 시간대 규칙을 한 번에 관리한다.

### 확인했고 문제없는 것
- XML 보안: `resolve_entities=False`·`no_network=True`·`huge_tree=False`(`yonhap.py:50`)로 XXE·외부 DTD·엔티티 확장·초대형 문서를 막는다(`tests/test_news_sources.py:101-108`). 모듈 전역 파서 하나를 공유하지만, lxml 은 파서 인스턴스의 동시 사용을 내부 잠금으로 직렬화한다고 알려져 있어 `easy._run` 의 스레드 실행(easy.py:34-35)에서도 문제가 없을 것으로 본다(이 레포에서 실측하지는 않았다).
- 형식 이상은 조용한 0건이 아니라 `YonhapFeedError` 다(`yonhap.py:130-134`).
- 모르는 피드 이름은 strict 여부와 무관하게 요청 전에 `ValueError`(`yonhap.py:104-106`) — 오타가 lenient 모드에서 빈 결과로 묻히지 않는다.
- `pubDate` 를 해석 못 하면 기사를 버린다 — 현재 시각으로 채우지 않는다(`yonhap.py:144-146`).
- `published_at` 은 항상 KST aware, 정렬·비교에서 aware/naive 충돌이 없다.
- 정직한 User-Agent(`yonhap.py:90-91`, `tests/test_news_sources.py:80-84`), 기사 페이지 미수집, 0.5~1.0초 지연 — 이용 조건·예의 측면의 설계 제약을 지킨다.
- `extract_tickers` 의 첫 글자 숫자 규칙이 `companies.looks_like_code`(companies.py:40-43)와 일치한다.
- lenient 루프가 `Exception` 만 잡아 취소(`CancelledError`)·Ctrl+C 를 삼키지 않는다(`yonhap.py:111`).

## 8. 테스트 커버리지

| 테스트 | 검증하는 동작 |
|---|---|
| `tests/test_news_sources.py::TestYonhap::test_parses_recorded_feed` | 녹화 피드 4건 파싱, `source`·`category`, 제목, `tickers=["101000"]`, `news_id`, `author`(`dc:creator`), KST aware·19시, 빈 `content`, 티커 없는 기사 존재, 최신순 정렬 |
| `tests/test_news_sources.py::TestYonhap::test_dedups_across_feeds` | 두 피드에 같은 기사 → 4건 |
| `tests/test_news_sources.py::TestYonhap::test_sends_honest_user_agent` | 라이브러리 UA |
| `tests/test_news_sources.py::TestYonhap::test_unknown_feed_raises` | 모르는 피드 `ValueError` |
| `tests/test_news_sources.py::TestYonhap::test_non_rss_strict_raises_lenient_logs` | `<html></html>`(유효 XML, 루트 다름) → strict `YonhapFeedError`, lenient `[]` |
| `tests/test_news_sources.py::TestYonhap::test_ignores_external_entities` | XXE 미해석 |
| `tests/test_easy.py::test_get_news_without_await` / `test_get_news_filters_tickers_and_limits` / `test_get_news_accepts_one_feed_name` / `test_get_news_inside_running_loop` | `easy.get_news` 경유: 정렬, 티커 필터, 문자열 피드 이름, 실행 중 루프(스레드) |
| `tests/test_cli_mcp.py::test_cli_without_arguments_prints_yonhap_market` | 인자 없는 CLI → `/rss/market.xml` |
| `tests/test_cli_mcp.py::test_cli_news_ticker_filter_and_json` | CLI 티커 필터·JSON |
| `tests/test_cli_mcp.py::test_cli_watch_once_shows_news_and_disclosures` / `test_watch_once_only_returns_new_items` | `watch_once` 의 연합뉴스 + `Deduplicator` |
| `tests/test_doctor.py::test_yonhap_down_fails` (+ `yonhap_ok` 픽스처를 쓰는 테스트들) | `fetch_feed` 실패 → doctor 실패, 정상 시 건수 보고 |
| `tests/test_readme_gallery.py::test_quick_start_runs` / `test_gallery_snippet_runs` | README 빠른 시작·`yna.scrape_news(["market", "industry"])` 조각 |
| `tests/test_news_sources.py::TestNaver::test_search_parses_and_sends_keys` | (간접) `extract_tickers` 를 네이버가 쓰는 경로 |

픽스처: `tests/fixtures/yonhap_market.xml` 은 2026-11-26 실제 응답에서 4건만 남긴 녹화본이다(`tests/test_news_sources.py:3-5`). `tests/conftest.py:111-116` 은 모든 섹션 URL 에 같은 픽스처를 돌려준다.

### 테스트가 없는 분기(추가할 만한 것)
- 깨진 XML(`b"<rss"`) → `"not valid XML"` 분기(`yonhap.py:130-131`). 현재 테스트의 `<html></html>` 은 유효 XML 이라 루트 검사 분기만 탄다.
- `fetch_feed` 에 모르는 이름 직접 전달(`yonhap.py:122-123`).
- `link` 가 빈 항목의 `guid` 대체, `title`·`pubDate` 누락 항목 버림, `/view/` 없는 링크 → `news_id == ""`.
- `parse_rss_date` 의 잘못된 값·naive·다른 오프셋 변환.
- lenient 모드에서 HTTP 오류(404·503)가 다른 피드 결과를 막지 않는지(현재는 형식 오류만).
- `test_ignores_external_entities` 는 `/etc/passwd` 가 없는 환경(Windows CI)에서는 엔티티가 풀려도 실패하지 않을 수 있다. 존재가 보장되는 임시 파일을 만들어 가리키면 더 단단하다.
