"""네이버 검색 API(뉴스) -- 키워드·종목명으로 찾는 공식 뉴스 검색.

공식 오픈 API(https://developers.naver.com/docs/serviceapi/search/news/news.md)만
부른다. 네이버 금융 페이지는 robots ``Disallow: /`` 라 긁지 않는다.

- 인증: 네이버 개발자 센터(https://developers.naver.com/apps/#/register)에서
  애플리케이션을 등록하고 "검색" API 를 고르면 Client ID·Secret 이 나온다(무료).
  환경변수 ``NAVER_CLIENT_ID``·``NAVER_CLIENT_SECRET`` 로 넘긴다.
- 한도: 검색 API 전체 하루 25,000회, ``display`` 1~100, ``start`` 1~1000(그래서
  한 검색어로 최대 1,099건까지만 넘길 수 있다), ``sort`` 는 ``sim``·``date``.

이용 약관(2026-11-26 확인, https://developers.naver.com/products/terms/ 의
"네이버 검색 API 서비스")이 다른 소스보다 빡빡하다. 호출자가 지켜야 한다:

- 결과가 네이버 검색결과임을 표시하고, 원본 출처와 원본 링크를 함께 보여 줄 것.
- 결과를 복사·저장·캐싱하지 말 것(예외: 서비스 연속성용 임시 보관 -- 서버는 이력
  조회 목적 최대 21일). 장기 아카이브·백테스트 적재 용도로는 쓸 수 없다.
- 데이터를 AI 에 입력하거나 학습·평가에 쓰지 말 것, 제3자에게 제공·판매하지 말 것.
"""

from __future__ import annotations

import html
from collections.abc import Mapping, Sequence
from datetime import date, datetime
from typing import Any

import httpx

from krx_news_client.models.schemas import NewsArticle, NewsCategory, NewsSource
from krx_news_client.scrapers.base import (
    LIBRARY_USER_AGENT,
    BaseScraper,
    parse_rfc822_date,
    since_to_datetime,
)
from krx_news_client.scrapers.toss import (
    _TAG_RE,
    is_stock_code,
    normalize_stock_code,
    ticker_list,
)
from krx_news_client.scrapers.yonhap import extract_tickers
from krx_news_client.settings import NAVER_CLIENT_ID_ENV, NAVER_CLIENT_SECRET_ENV, Settings

NEWS_SEARCH_URL = "https://openapi.naver.com/v1/search/news.json"
#: 하위호환 별칭. 정의는 ``settings.NAVER_CLIENT_ID_ENV``·``NAVER_CLIENT_SECRET_ENV``.
CLIENT_ID_ENV = NAVER_CLIENT_ID_ENV
CLIENT_SECRET_ENV = NAVER_CLIENT_SECRET_ENV
MAX_DISPLAY = 100
MAX_START = 1000
SORTS = ("date", "sim")
#: 키 발급 안내. 키가 없거나 거절될 때 예외 메시지에 붙인다.
KEY_HELP = (
    "Register an app at https://developers.naver.com/apps/#/register, enable the "
    "'검색' (Search) API, then export NAVER_CLIENT_ID and NAVER_CLIENT_SECRET "
    "(free, 25,000 calls/day)."
)
#: ``scrape_news()`` 가 기본으로 찾는 시장 전체 검색어.
DEFAULT_MARKET_QUERIES: tuple[str, ...] = ("증시",)



class NaverAPIError(RuntimeError):
    """네이버 검색 API 가 오류를 돌려줬다(``errorCode`` 예: ``SE01``·``024``).

    Attributes:
        status_code: HTTP 상태 코드. 401/403 이면 메시지에 키 발급 안내(``KEY_HELP``)가 붙는다.
        code: 네이버 ``errorCode``(예: ``SE01``·``024``). 없으면 빈 문자열.
    """

    def __init__(self, status_code: int, code: str, message: str) -> None:
        """오류 정보를 담고 사람이 읽을 메시지를 만든다.

        Args:
            status_code: HTTP 상태 코드.
            code: 네이버 ``errorCode``. 모르면 빈 문자열.
            message: 네이버 ``errorMessage`` 또는 HTTP reason phrase.
        """
        self.status_code = status_code
        self.code = code
        hint = f" -- {KEY_HELP}" if status_code in (401, 403) else ""
        super().__init__(f"Naver search API {status_code} {code}: {message}{hint}")


class NaverKeyMissingError(ValueError):
    """Client ID·Secret 이 없다. 메시지에 발급 방법이 들어 있다."""


def clean_text(text: str | None) -> str:
    """검색어 강조 ``<b>`` 태그와 HTML 엔티티(``&quot;``)를 걷어낸다.

    Args:
        text: 네이버가 준 제목·요약. None 이면 빈 문자열로 본다.

    Returns:
        태그를 지우고 엔티티를 푼 뒤 앞뒤 공백을 자른 문자열.
    """
    return html.unescape(_TAG_RE.sub("", text or "")).strip()


#: ``pubDate`` 파서. 정의는 ``base.parse_rfc822_date``; 이 이름은 하위호환 별칭이다.
parse_pub_date = parse_rfc822_date


class NaverNewsScraper(BaseScraper):
    """네이버 뉴스 검색 → ``NewsArticle``. Client ID·Secret 이 필요하다.

    ``url`` 은 네이버 뉴스 링크(네이버에 없는 기사면 원문 링크), ``original_url`` 은
    언론사 원문, ``summary`` 는 네이버가 준 요약 패시지, ``content`` 는 비어 있다.
    ``author`` 는 비어 있다 -- API 가 언론사 이름을 주지 않는다(원문 도메인으로 판단).

    Attributes:
        source: 항상 ``NewsSource.NAVER``.
        base_url: 네이버 오픈 API 주소.
        min_delay: 요청 사이 최소 지연(초). 공식 키 API 라 0.1 고정.
        max_delay: 요청 사이 최대 지연(초). 0.1 고정.
        default_headers: 정직한 라이브러리 User-Agent(``LIBRARY_USER_AGENT``).
    """

    source = NewsSource.NAVER
    base_url = "https://openapi.naver.com"
    # 공식 키 API 라 토스용 무작위 지연이 필요 없다. 한도는 서버가 일 25,000회로 건다.
    min_delay = 0.1
    max_delay = 0.1
    default_headers = {"User-Agent": LIBRARY_USER_AGENT}

    def __init__(self, client_id: str, client_secret: str) -> None:
        """키로 스크레이퍼를 만든다. 요청은 아직 보내지 않는다.

        Args:
            client_id: 네이버 개발자 센터의 Client ID. 앞뒤 공백은 자른다.
            client_secret: 같은 애플리케이션의 Client Secret. 앞뒤 공백은 자른다.

        Raises:
            ValueError: 값에 헤더로 보낼 수 없는 글자가 있다(메시지에 값은 없다).
            NaverKeyMissingError: 둘 중 하나라도 비었다. 메시지에 발급 방법이 있다.
        """
        super().__init__()
        # 파일에서 읽은 키에는 줄바꿈이 붙기 쉽다. 헤더에 못 쓰는 글자가 남으면 HTTP 라이브러리가
        # 값을 통째로 담은 오류를 내고, 그것이 로그에 남는다 -- 여기서 값 없이 막는다.
        # ``os.environ.get`` 의 None 도 "키 없음"으로 안내한다.
        client_id, client_secret = (client_id or "").strip(), (client_secret or "").strip()
        for name, value in ((CLIENT_ID_ENV, client_id), (CLIENT_SECRET_ENV, client_secret)):
            if not (value.isascii() and value.isprintable()):
                raise ValueError(f"{name} contains characters that cannot be sent; copy it again")
        if not client_id or not client_secret:
            raise NaverKeyMissingError(f"Naver client id/secret missing. {KEY_HELP}")
        self._client_id = client_id
        self._client_secret = client_secret

    def __repr__(self) -> str:  # 키를 repr 에 싣지 않는다
        """키를 가린 표현(``NaverNewsScraper(client_id='***')``).

        Returns:
            Client ID·Secret 이 들어 있지 않은 문자열.
        """
        return f"{type(self).__name__}(client_id='***')"

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> NaverNewsScraper:
        """``NAVER_CLIENT_ID``·``NAVER_CLIENT_SECRET`` 에서 키를 읽는다. 없으면 발급 안내로 실패.

        Args:
            env: 키를 읽을 매핑. None 이면 ``os.environ``. 값의 앞뒤 공백은 자른다.

        Returns:
            두 키를 넣은 스크레이퍼.

        Raises:
            NaverKeyMissingError: 둘 중 하나라도 없거나 비었다. 메시지에 빠진 변수 이름과
                발급 방법이 있다.
        """
        settings = Settings.from_env(env)
        client_id, client_secret = settings.naver_client_id, settings.naver_client_secret
        missing = [
            name
            for name, value in ((CLIENT_ID_ENV, client_id), (CLIENT_SECRET_ENV, client_secret))
            if not value
        ]
        if missing:
            raise NaverKeyMissingError(f"{' and '.join(missing)} not set. {KEY_HELP}")
        return cls(client_id, client_secret)

    async def search_news_page(
        self, query: str, *, display: int = MAX_DISPLAY, start: int = 1, sort: str = "date"
    ) -> dict[str, Any]:
        """검색 한 페이지, 원본 JSON 그대로(``total``·``start``·``display``·``items``).

        Args:
            query: 검색어. 비어 있으면 안 된다.
            display: 한 페이지 건수, 1~100.
            start: 시작 위치(1부터), 1~1000.
            sort: ``"date"``(최신순) 또는 ``"sim"``(정확도순).

        Returns:
            네이버 응답 JSON. ``items`` 가 리스트임은 확인했다.

        Raises:
            ValueError: 빈 검색어, ``display`` 1~100 밖, ``start`` 1~1000 밖, 모르는
                ``sort`` -- 요청 전에 막는다(네이버는 400 SE02/SE03/SE04).
            NaverAPIError: 네이버가 오류를 줬다. 401/403 이면 키 발급 안내가 붙는다.
                응답이 JSON 이 아니거나 ``items`` 리스트가 없을 때도 이 예외다.
            httpx.RequestError: 재시도 뒤에도 네트워크 오류가 났다(``BaseScraper.fetch``).
        """
        if not query or not query.strip():
            raise ValueError("query must not be empty")
        if not 1 <= display <= MAX_DISPLAY:
            raise ValueError(f"display must be 1..{MAX_DISPLAY} (got {display})")
        if not 1 <= start <= MAX_START:
            raise ValueError(f"start must be 1..{MAX_START} (got {start})")
        if sort not in SORTS:
            raise ValueError(f"sort must be one of {SORTS} (got {sort!r})")
        try:
            resp = await self.fetch(
                NEWS_SEARCH_URL,
                params={"query": query, "display": display, "start": start, "sort": sort},
                headers={
                    "X-Naver-Client-Id": self._client_id,
                    "X-Naver-Client-Secret": self._client_secret,
                },
                # 리다이렉트를 따라가면 httpx 가 이 헤더들을 다른 호스트에도 보낸다.
                follow_redirects=False,
            )
        except httpx.HTTPStatusError as e:
            raise self._api_error(e.response) from e
        try:
            payload = resp.json()
        except ValueError as e:  # 그대로 두면 CLI 가 "잘못된 인자"(종료 2)로 다룬다
            raise NaverAPIError(resp.status_code, "", "non-JSON response") from e
        if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
            raise NaverAPIError(resp.status_code, "", "unexpected payload (no items list)")
        return payload

    async def search_news(
        self,
        query: str,
        *,
        limit: int = 100,
        sort: str = "date",
        since: date | datetime | None = None,
        tickers: str | Sequence[str] | None = None,
        category: NewsCategory = NewsCategory.STOCK,
    ) -> list[NewsArticle]:
        """검색어 하나로 최대 ``limit`` 건. 결과는 최신순(``sort="date"``) 또는 정확도순.

        Args:
            query: 검색어. 종목은 이름으로 찾는다(``"삼성전자"``) -- 6자리 코드로는
                기사가 거의 안 걸린다.
            limit: 최대 건수, 1~1099(``start`` ≤ 1000 이라 그 너머는 못 넘긴다).
            sort: ``"date"``(최신순) 또는 ``"sim"``(정확도순).
            since: 이 시각 이후 기사만(``date`` 면 그날 00:00 KST). ``sort="date"`` 일
                때 한 페이지가 통째로 이보다 오래됐으면 더 넘기지 않는다.
            tickers: 결과에 붙일 종목코드(예: ``"005930"`` 또는 ``["005930"]``, ``A`` 접두
                허용). 비우면 제목·요약의 ``회사명[005930]`` 표기에서만 뽑는다 --
                검색어 결과가 그 종목 기사라는 보장이 없어서 자동으로 붙이지 않는다.
            category: 결과 기사에 붙일 카테고리(기본 ``NewsCategory.STOCK``).

        Returns:
            id 중복을 뺀 기사 최대 ``limit`` 건. ``sort="date"`` 면 ``published_at``
            내림차순.

        Raises:
            ValueError: ``limit`` 이 1~1099 밖, ``tickers`` 에 6자리 종목코드가 아닌 값이
                있거나 ``search_news_page`` 의 인자 검사에 걸렸다(빈 검색어, 모르는
                ``sort``).
            NaverAPIError: 네이버가 오류를 줬거나(``search_news_page``), 결과가 있는데
                제목·링크·발행 시각을 하나도 읽지 못했다.
        """
        if not 1 <= limit <= MAX_START + MAX_DISPLAY - 1:
            raise ValueError(f"limit must be 1..{MAX_START + MAX_DISPLAY - 1} (got {limit})")
        codes = [normalize_stock_code(t).upper() for t in ticker_list(tickers)]
        bad = [t for t in codes if not is_stock_code(t)]
        if bad:  # 이름은 기사에 붙일 수 없다 -- 조용히 틀린 tickers 를 만들지 않는다
            raise ValueError(f"tickers must be 6-character KRX codes like 005930, got {bad}")
        since_at = since_to_datetime(since)
        by_id: dict[str, NewsArticle] = {}
        any_parsed = False
        start, overlap = 1, 0  # overlap: 마지막 페이지를 start=1000 으로 당겨 겹친 건수
        while len(by_id) < limit:
            display = min(MAX_DISPLAY, limit - len(by_id) + overlap)
            payload = await self.search_news_page(query, display=display, start=start, sort=sort)
            items = payload["items"]
            parsed = [
                a for item in items if (a := self._parse_item(item, category, codes)) is not None
            ]
            any_parsed = any_parsed or bool(parsed)
            # 형식 변경을 "검색 결과 없음"으로 넘기지 않는다. 앞 페이지를 읽었다면 형식은 그대로이고
            # 마지막 페이지의 한두 건만 이상한 것이니, 받은 기사를 버리지 않는다.
            if items and not any_parsed:
                raise NaverAPIError(
                    200, "",
                    f"none of the {len(items)} items has a readable title, link and pubDate",
                )
            for article in parsed:
                if since_at is None or article.published_at >= since_at:
                    by_id.setdefault(article.id, article)
            if len(items) < display:
                break
            if (
                since_at is not None
                and sort == "date"
                and parsed
                and max(a.published_at for a in parsed) < since_at
            ):
                break
            if start >= MAX_START:
                break
            # start 는 1000 까지다. 1001 이 되면 1000 으로 당겨 1000~1099 를 받는다(겹친 1건은
            # id 로 걸러진다) -- 그래야 limit 상한 1099 까지 실제로 닿는다.
            overlap = max(0, start + display - MAX_START)
            start = min(start + display, MAX_START)
        articles = list(by_id.values())[:limit]
        if sort == "date":
            articles.sort(key=lambda a: a.published_at, reverse=True)
        return articles

    async def scrape_news(
        self, queries: str | Sequence[str] = DEFAULT_MARKET_QUERIES, *, limit: int = 100
    ) -> list[NewsArticle]:
        """시장 전체 검색어(기본 ``"증시"``)의 최신 기사, 최신순·id 중복 제거.

        Args:
            queries: 차례로 찾을 검색어들(기본 ``DEFAULT_MARKET_QUERIES``). 하나면 문자열로
                줘도 된다(글자 단위로 쪼개지 않는다).
            limit: 검색어 하나당 최대 건수, 1~1099.

        Returns:
            ``NewsCategory.MARKET`` 기사들, ``published_at`` 내림차순.

        Raises:
            ValueError: ``limit`` 이나 검색어가 ``search_news`` 의 검사에 걸렸다.
            NaverAPIError: 네이버가 오류를 줬다. 검색어 하나가 실패하면 전체가 실패한다.
        """
        by_id: dict[str, NewsArticle] = {}
        for query in [queries] if isinstance(queries, str) else queries:
            for article in await self.search_news(
                query, limit=limit, category=NewsCategory.MARKET
            ):
                by_id.setdefault(article.id, article)
        return sorted(by_id.values(), key=lambda a: a.published_at, reverse=True)

    def _parse_item(
        self, item: dict[str, Any], category: NewsCategory, tickers: Sequence[str] | None
    ) -> NewsArticle | None:
        """검색 결과 ``items`` 한 줄을 ``NewsArticle`` 로.

        Args:
            item: 네이버 ``items`` 의 원소(``title``·``link``·``originallink``·
                ``description``·``pubDate``).
            category: 기사에 붙일 카테고리.
            tickers: 호출자가 준 종목코드. 제목·요약에서 뽑은 코드 앞에 순서대로 둔다.

        Returns:
            기사. 제목·링크·발행 시각 중 하나라도 없으면 None(건너뛴다).
        """
        title = clean_text(item.get("title"))
        url = str(item.get("link") or item.get("originallink") or "").strip()
        published_at = parse_rfc822_date(item.get("pubDate"))
        if not title or not url or published_at is None:
            return None
        summary = clean_text(item.get("description"))
        found = extract_tickers(title, summary)
        return self._make_article(
            title=title,
            url=url,
            category=category,
            summary=summary,
            tickers=list(dict.fromkeys([*(tickers or []), *found])),
            published_at=published_at,
            nation="KR",
            original_url=str(item.get("originallink") or "").strip(),
        )

    @staticmethod
    def _api_error(response: httpx.Response) -> NaverAPIError:
        """오류 응답 본문(``errorCode``·``errorMessage``)으로 ``NaverAPIError`` 를 만든다.

        Args:
            response: 2xx 가 아닌 HTTP 응답. 본문이 JSON 객체가 아니어도 된다.

        Returns:
            올릴 예외(던지지 않고 돌려준다). 메시지가 없으면 HTTP reason phrase 를 쓴다.
        """
        try:
            body = response.json()
        except ValueError:
            body = {}
        if not isinstance(body, dict):
            body = {}
        return NaverAPIError(
            response.status_code,
            str(body.get("errorCode") or ""),
            str(body.get("errorMessage") or response.reason_phrase),
        )
