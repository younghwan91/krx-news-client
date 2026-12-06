from __future__ import annotations

import json
import logging
import re
import urllib.parse
from collections.abc import Sequence
from datetime import date, datetime
from typing import Any

import httpx

from krx_news_client.models.schemas import KST, NewsArticle, NewsCategory, NewsSource
from krx_news_client.scrapers.base import BaseScraper

logger = logging.getLogger(__name__)

# 토스가 주는 ``createdAt``은 오프셋 없는 KST 벽시계다("2026-09-05T18:10:12").
# 그대로 naive 로 두면 소비자가 ``timestamptz`` 컬럼(세션 TZ=UTC)에 넣는 순간
# 9시간 미래로 밀린다 — 2026-09-13 실제로 그렇게 밀려 있는 걸 발견해 고쳤다
# (quant-airflow news_articles 의 시각 분포가 장중엔 비고 저녁 17~18시에 몰려
# 보였다. 9시간 되돌리면 장전 08시·개장 09시·마감 15시 피크로 정확히 맞는다).

API_BASE = "https://wts-info-api.tossinvest.com"
DASHBOARD_NEWS_URL = f"{API_BASE}/api/v1/dashboard/wts/news"
#: 기사 모달용 상세. 대시보드 피드(요약만)와 달리 본문 블록·원문 URL·감성 라벨·
#: 관련 종목 전체를 언론사와 무관하게 같은 모양으로 준다. 없는 기사는 200
#: ``{"result": null}``, 형식이 틀린 ID 는 400. (daytrade-it 에서 2026-09-13 발견)
NEWS_DETAIL_URL = f"{API_BASE}/api/v2/news/{{news_id}}"
#: 종목별 뉴스 히스토리. 대시보드는 스냅샷이라 백필이 안 되는데 이건 과거로 계속
#: 넘길 수 있다. 코드는 **6자리만** 받는다 -- ``A005930``·ISIN 은 오류 없이 빈
#: 목록이 온다. (daytrade-it 에서 2026-09-15 확인)
#:
#: 페이징 함정(2026-09-15 실측, 005930 size=100 8페이지):
#: - ``lastPage`` 는 믿으면 안 된다. 페이지가 ``size`` 보다 1~3건 모자라면(서버가
#:   일부를 걸러내는 듯) 뒤에 페이지가 더 있어도 True 가 온다 -- 1페이지부터 True.
#:   끝은 빈 ``body`` 로만 판단한다.
#: - "최신순"은 대략적일 뿐이다. 페이지 안도 정렬돼 있지 않고, 이웃 페이지의 시각
#:   범위가 하루쯤 겹친다. 그래서 ``since`` 는 **페이지 전체**가 그보다 오래됐을
#:   때만 멈추는 조건으로 쓴다.
COMPANY_NEWS_URL = f"{API_BASE}/api/v2/news/companies/{{code}}"
#: 종목별 뉴스 페이징 한계(2026-10-05 실측, 005930·000660).
#: - ``size`` 는 1~100. **101 이상이면 토스가 오류 없이 빈 body 를 준다**(조용한
#:   0건이라 라이브러리가 ``ValueError`` 로 막는다). 0 은 400.
#: - ``number * size`` 가 10,000 을 넘으면 400 ``bad-request.pagination-limit``
#:   (size=100 이면 101페이지, size=50 이면 201페이지). 한계는 페이지 수가 아니라
#:   **오프셋**이라 size 를 줄여도 더 과거로는 못 간다. 대형주는 10,000건이
#:   6개월도 안 된다(daytrade-it 백필 2026-09-16).
MAX_COMPANY_NEWS_PAGE_SIZE = 100
MAX_COMPANY_NEWS_OFFSET = 10_000
PAGINATION_LIMIT_CODE = "bad-request.pagination-limit"

# dashboard feed type -> NewsCategory
FEED_TYPES: dict[str, NewsCategory] = {
    "ALL_HIGHLIGHT": NewsCategory.MARKET,
    "HOT": NewsCategory.BREAKING,
    "SOARING_STOCK": NewsCategory.STOCK,
}

_BODY_BLOCK_TYPES = ("summary", "sub_headline", "text")
_STOCK_CODE_RE = re.compile(r"^[0-9A-Z]{6}$")


class TossResponseError(ValueError):
    """토스 응답이 예상한 모양(``result.body`` 리스트 등)이 아니다.

    비공식 API 라 형식이 예고 없이 바뀔 수 있다. 백필 경로에서 이걸 빈 결과로
    뭉개면 조용한 결측이 되므로 예외로 올린다.
    """


#: 토스가 세션 없는 요청을 거절할 때 주는 400 의 ``error.code``(2026-11-26 실측:
#: ``{"error":{"statusCode":400,"code":"invalid-client-state","message":null}}``).
BLOCKED_ERROR_CODE = "invalid-client-state"
#: ``TossBlockedError`` 메시지. 우회(브라우저 세션 위조)는 하지 않는다 -- 접근 통제다.
BLOCKED_HELP = (
    "Toss now rejects requests without a browser session (400 invalid-client-state, "
    "since about 2026-10-30), so TossScraper cannot fetch news. Use YonhapScraper (no key, "
    "Yonhap RSS, non-commercial use) or NaverNewsScraper.from_env() (official Naver "
    "Search API, free NAVER_CLIENT_ID/NAVER_CLIENT_SECRET). DartScraper is unaffected."
)


class TossBlockedError(TossResponseError):
    """토스가 요청을 세션 검사(``400 invalid-client-state``)로 거절했다.

    2026-10-30 무렵부터(10-29 마지막 성공, 11-26 처음 원인 확인, 12-06 재확인) 브라우저 세션 쿠키
    없는 요청은 전부 이 응답을 받는다. 다시 보내도
    같으므로 재시도하지 않고, ``scrape_news(strict=False)``·``fetch_article_detail``
    에서도 삼키지 않고 올린다(조용한 0건·None 이 되지 않게). 대체 소스는
    ``YonhapScraper``·``NaverNewsScraper``. ``response`` 에 원 응답이 있다.
    우회(브라우저 세션 위조)는 하지 않는다 -- 접근 통제다.

    Attributes:
        response: 거절한 원 응답(없으면 None).
    """

    def __init__(self, response: httpx.Response | None = None) -> None:
        """메시지를 ``BLOCKED_HELP`` 로 고정해 만든다.

        Args:
            response: 거절한 원 응답.
        """
        self.response = response
        super().__init__(BLOCKED_HELP)


def _is_blocked(response: httpx.Response) -> bool:
    """응답이 토스의 세션 차단(400 ``invalid-client-state``)인가.

    Args:
        response: 검사할 응답.

    Returns:
        400 이고 ``error.code`` 가 ``BLOCKED_ERROR_CODE`` 면 True. 본문이 JSON 이
        아니거나 모양이 다르면 False.
    """
    if response.status_code != 400:
        return False
    try:
        return (response.json().get("error") or {}).get("code") == BLOCKED_ERROR_CODE
    except (ValueError, AttributeError):
        return False


_TAG_RE = re.compile(r"<[^>]+>")


def build_article_url(news_id: str) -> str:
    """토스 newsId 로 기사 페이지 URL 을 만든다(``news_id_from_url`` 의 역).

    Args:
        news_id: 토스 newsId.

    Returns:
        ``https://tossinvest.com/news?contentType=news&contentParams=…`` 형식 URL.
    """
    content_params = json.dumps(
        {"id": news_id}, ensure_ascii=False, separators=(",", ":")
    )
    query = urllib.parse.urlencode(
        {"contentType": "news", "contentParams": content_params}
    )
    return f"https://tossinvest.com/news?{query}"


def news_id_from_url(url: str) -> str | None:
    """``build_article_url`` 의 역. 토스 기사 URL 에서 newsId 를 꺼낸다.

    Args:
        url: 토스 기사 URL(문자열이 아니면 ``str`` 로 바꿔 읽는다).

    Returns:
        newsId. ``contentParams`` 가 없거나 형식이 틀리면 None.
    """
    try:
        params = urllib.parse.parse_qs(urllib.parse.urlparse(str(url)).query)
        return str(json.loads(params["contentParams"][0])["id"])
    except (KeyError, IndexError, ValueError, TypeError):
        return None


def normalize_stock_code(code: str) -> str:
    """토스 한국 종목코드(``A005930``·``A0193K0``)를 6자리로.

    7자리이고 ``A`` 로 시작할 때만 벗긴다 -- 해외 코드(``AMX…``, ``NAS…``)에
    ``removeprefix("A")`` 를 무조건 걸면 코드가 망가진다.

    Args:
        code: 토스 종목코드. 앞뒤 공백은 벗기고, None 은 빈 문자열로 다룬다.

    Returns:
        ``A`` 를 벗긴 6자리 코드, 해당하지 않으면 공백만 벗긴 원래 코드.
    """
    code = str(code or "").strip()
    if len(code) == 7 and code.startswith("A"):
        return code[1:]
    return code


def is_stock_code(value: str) -> bool:
    """6자리 KRX 종목코드 꼴인가(``005930``·``A005930``·``0068Y0``). 숫자로 시작해야 한다.

    Args:
        value: 검사할 값(``A`` 접두 허용).

    Returns:
        ``normalize_stock_code`` 한 값이 숫자로 시작하는 ASCII 영숫자 6자리면 True.
    """
    code = normalize_stock_code(value)
    return len(code) == 6 and code.isascii() and code.isalnum() and code[0].isdigit()


def ticker_list(tickers: str | Sequence[str] | None) -> list[str]:
    """``tickers`` 인자를 리스트로 만든다. 문자열 하나는 ``[값]`` 으로 감싼다.

    ``set("005930")`` 처럼 문자열을 그대로 돌면 글자 단위로 쪼개져 조용히 틀린
    결과가 나온다. 종목 목록을 받는 공개 함수는 모두 이 함수로 받는다.

    Args:
        tickers: 종목코드·회사명 하나, 여럿, 또는 None.

    Returns:
        값들의 리스트(순서 그대로). None·빈 값이면 빈 리스트.
    """
    if tickers is None:
        return []
    if isinstance(tickers, str):
        return [tickers]
    return list(tickers)


def _is_pagination_limit(response: httpx.Response) -> bool:
    """400 응답이 토스의 오프셋 한계(``bad-request.pagination-limit``)인가.

    Args:
        response: 검사할 응답.

    Returns:
        400 이고 ``error.code`` 가 ``PAGINATION_LIMIT_CODE`` 면 True. 본문이 JSON 이
        아니거나 모양이 다르면 False.
    """
    if response.status_code != 400:
        return False
    try:
        return (response.json().get("error") or {}).get("code") == PAGINATION_LIMIT_CODE
    except (ValueError, AttributeError):
        return False


def extract_body_text(blocks: list[dict[str, Any]] | None) -> str:
    """상세 응답의 ``content`` 블록에서 본문(요약·소제목·문단)만 태그 없이 잇는다.

    Args:
        blocks: 상세 응답의 ``content`` 블록 목록. None 이면 빈 문자열.

    Returns:
        ``summary``·``sub_headline``·``text`` 블록의 텍스트를 줄바꿈으로 이은 것
        (빈 블록은 뺀다).
    """
    parts = [
        _TAG_RE.sub("", block.get("content") or "").strip()
        for block in blocks or []
        if block.get("type") in _BODY_BLOCK_TYPES
    ]
    return "\n".join(p for p in parts if p)


class TossScraper(BaseScraper):
    """토스증권 WTS 뉴스(비공식 내부 API) 클라이언트.

    2026-10-30 무렵부터 토스가 브라우저 세션 없는 요청을 ``400 invalid-client-state``
    로 거절해 지금은 모든 요청이 ``TossBlockedError`` 로 끝난다. 세션 위조로
    우회하지 않는다(``BLOCKED_HELP`` 의 대체 소스를 쓸 것).

    Attributes:
        source: ``NewsSource.TOSS``.
        base_url: 토스 WTS 정보 API 기본 URL(``API_BASE``).
        min_delay: 요청 사이 무작위 지연의 하한(초).
        max_delay: 요청 사이 무작위 지연의 상한(초).
        default_headers: 모든 요청에 붙일 헤더(``Referer``).
    """

    source = NewsSource.TOSS
    base_url = API_BASE
    min_delay = 0.5
    max_delay = 1.5
    default_headers = {"Referer": "https://tossinvest.com/"}

    async def _request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        """세션 차단(``400 invalid-client-state``)이면 ``TossBlockedError`` 로 바꿔 올린다.

        Args:
            method: HTTP 메서드.
            url: 요청 URL.
            **kwargs: ``httpx.AsyncClient.request`` 로 그대로 넘길 인자.

        Returns:
            2xx 응답.

        Raises:
            TossBlockedError: 토스가 세션 검사로 거절했다(재시도하지 않는다 -- 400).
            httpx.HTTPStatusError: 그 밖의 HTTP 오류(재시도 후).
            httpx.RequestError: 연결·타임아웃 오류(재시도 후).
        """
        try:
            return await super()._request(method, url, **kwargs)
        except httpx.HTTPStatusError as e:
            if _is_blocked(e.response):
                raise TossBlockedError(e.response) from e
            raise

    async def scrape_news(self, *, strict: bool = False) -> list[NewsArticle]:
        """대시보드 3개 피드의 현재 스냅샷.

        대시보드는 증분 피드가 아니라 스냅샷이다(30초 간격이면 몇 분 동안 거의
        100% 중복) -- 폴링한다면 ``news_id`` 로 중복을 걸러야 한다. 응답에 본문이
        없으므로 ``content`` 는 비어 있다; 본문은 ``fetch_article_detail``.

        Args:
            strict: False(기본)면 피드 하나가 실패해도 로그만 남기고 나머지를
                돌려준다. True 면 첫 실패를 그대로 올린다 -- 결측을 조용히 넘기면
                안 되는 호출부용.

        Returns:
            ``ALL_HIGHLIGHT``·``HOT``·``SOARING_STOCK`` 피드 순으로 이은 기사 목록
            (피드 사이 중복은 그대로 둔다).

        Raises:
            TossBlockedError: 토스가 세션 검사로 거절했다(``strict`` 와 무관).
            httpx.HTTPStatusError: ``strict=True`` 이고 HTTP 오류(재시도 후).
            httpx.RequestError: ``strict=True`` 이고 연결·타임아웃 오류(재시도 후).
        """
        articles: list[NewsArticle] = []
        for feed_type, category in FEED_TYPES.items():
            try:
                articles.extend(await self._fetch_feed(feed_type, category))
            except TossBlockedError:
                raise  # 피드마다 같은 차단이다 -- 로그 세 줄 뒤 빈 목록으로 뭉개지 않는다.
            except Exception:
                if strict:
                    raise
                logger.exception("Failed to scrape Toss feed %s", feed_type)
        return articles

    async def _fetch_feed(
        self, feed_type: str, category: NewsCategory
    ) -> list[NewsArticle]:
        """대시보드 피드 하나를 받아 ``NewsArticle`` 로 바꾼다.

        Args:
            feed_type: 토스 피드 종류(``FEED_TYPES`` 의 키).
            category: 이 피드의 기사에 붙일 분류.

        Returns:
            ``newsId``·``title`` 이 있는 항목만 바꾼 기사 목록.

        Raises:
            TossBlockedError: 토스가 세션 검사로 거절했다.
            httpx.HTTPStatusError: 그 밖의 HTTP 오류(재시도 후).
            httpx.RequestError: 연결·타임아웃 오류(재시도 후).
        """
        resp = await self.fetch_post(
            DASHBOARD_NEWS_URL, json={"type": feed_type}
        )
        payload = resp.json()
        items = payload.get("result", {}).get("news", [])
        return [
            article
            for item in items
            if (article := self._parse_item(item, category)) is not None
        ]

    def _parse_item(self, item: dict[str, Any], category: NewsCategory) -> NewsArticle | None:
        """대시보드 피드 항목 하나를 ``NewsArticle`` 로 바꾼다.

        Args:
            item: 피드 응답 ``result.news`` 의 항목.
            category: 붙일 분류.

        Returns:
            기사. ``newsId``·``title``·읽을 수 있는 ``createdAt`` 중 하나라도 없으면 None
            (종목별 경로와 같다 -- 시각을 수집 시각으로 채우면 백테스트 입력이 틀린다).
        """
        news_id = item.get("newsId")
        title = item.get("title")
        published_at = self._parse_date(item.get("createdAt"))
        if not news_id or not title or published_at is None:
            return None

        return self._make_article(
            title=title,
            url=build_article_url(news_id),
            category=category,
            content=item.get("contentText", ""),
            summary=item.get("summary", ""),
            tickers=self._extract_tickers(item),
            author=item.get("source", ""),
            published_at=published_at,
            news_id=news_id,
            news_type=item.get("newsType") or "",
            nation=item.get("nation") or "",
        )

    async def fetch_article_detail_raw(self, news_id_or_url: str) -> dict[str, Any] | None:
        """기사 상세 응답의 ``result.kr`` dict 그대로. 없는 기사면 None.

        ``NewsArticle`` 이 버리는 것(본문 블록의 ``type``·이미지, ``source.code``,
        ``ticsTitles`` 등)이 필요한 호출부용 raw 경로 -- ``company_news_page`` 와
        같은 성격이다(daytrade-it 이 원본 payload 를 아카이브하려고 같은 요청을
        따로 짜고 있던 것을 여기로 옮겼다). ``fetch_article_detail`` 은 이 위에서
        파싱만 한다.

        없는 ID 는 200 ``{"result": null}``, 형식이 틀린 ID 는 400 -- 둘 다 None.
        그 외 HTTP 오류는 그대로 올린다.

        Args:
            news_id_or_url: 토스 newsId(``NewsArticle.news_id``) 또는 토스 기사 URL
                (``NewsArticle.url``).

        Returns:
            ``result.kr`` dict. 없는 기사(200 ``result: null``·400·404), 비었거나
            dict 가 아닌 응답, newsId 를 꺼낼 수 없는 URL 이면 None.

        Raises:
            TossBlockedError: 토스가 세션 검사로 거절했다(None 으로 삼키지 않는다).
            httpx.HTTPStatusError: 400·404 외의 HTTP 오류(재시도 후).
            httpx.RequestError: 연결·타임아웃 오류(재시도 후).
        """
        news_id = news_id_from_url(news_id_or_url) if "://" in news_id_or_url else news_id_or_url
        if not news_id:
            return None
        try:
            resp = await self.fetch(NEWS_DETAIL_URL.format(news_id=news_id))
        except httpx.HTTPStatusError as e:
            if e.response.status_code in (400, 404):
                return None
            raise
        payload = resp.json()
        result = payload.get("result") if isinstance(payload, dict) else None
        detail = result.get("kr") if isinstance(result, dict) else None
        return detail if isinstance(detail, dict) and detail else None

    async def fetch_article_detail(self, news_id_or_url: str) -> NewsArticle | None:
        """기사 하나의 전체 본문. 없는 기사면 None.

        반환 ``NewsArticle`` 은 ``content`` 에 본문 전체, ``summary`` 에 토스 요약
        문장, ``sentiment``·``original_url`` 까지 채운다. ``category`` 는 상세에
        정보가 없어 ``MARKET`` 이다. 원본 dict 가 필요하면 ``fetch_article_detail_raw``.

        Args:
            news_id_or_url: 토스 newsId(``NewsArticle.news_id``) 또는 토스 기사 URL
                (``NewsArticle.url``).

        Returns:
            기사. 없는 기사, 제목이 없는 응답, newsId 를 꺼낼 수 없는 URL 이면 None.

        Raises:
            TossBlockedError: 토스가 세션 검사로 거절했다(None 으로 삼키지 않는다).
            httpx.HTTPStatusError: 400·404 외의 HTTP 오류(재시도 후).
            httpx.RequestError: 연결·타임아웃 오류(재시도 후).
        """
        # URL(→ ``NewsArticle.id`` 해시)은 요청한 ID 로 만든다 -- 응답의 ``id`` 가
        # 형식이 달라도 소비자의 dedup 키가 흔들리지 않게.
        news_id = news_id_from_url(news_id_or_url) if "://" in news_id_or_url else news_id_or_url
        detail = await self.fetch_article_detail_raw(news_id_or_url)
        if not news_id or not detail or not detail.get("title"):
            return None

        source = detail.get("source") or {}
        return self._make_article(
            title=detail["title"],
            url=build_article_url(news_id),
            category=NewsCategory.MARKET,
            content=extract_body_text(detail.get("content")),
            summary="\n".join(detail.get("summarySentences") or []),
            tickers=[normalize_stock_code(c) for c in detail.get("stockCodes") or [] if c],
            author=source.get("name", "") if isinstance(source, dict) else str(source),
            published_at=self._parse_date(detail.get("createdAt")),
            news_id=news_id,
            news_type=detail.get("newsType") or "",
            sentiment=detail.get("sentiment") or "",
            original_url=detail.get("linkUrl") or "",
        )

    async def company_news_page(
        self, code: str, number: int = 1, size: int = 100
    ) -> tuple[list[dict[str, Any]], bool]:
        """종목별 뉴스 한 페이지, 원본 dict 그대로 → ``(items, last_page)``.

        ``NewsArticle`` 에 없는 필드(``source.code``·``ticsTitles``·``stockInfo`` 등)가
        필요한 호출부용 raw 경로. HTTP 오류·형식 이상은 예외로 올린다(엄격).
        ``last_page`` 는 토스가 준 값을 그대로 전하지만 **믿으면 안 된다**
        (``COMPANY_NEWS_URL`` 주석).

        Args:
            code: 종목코드. ``005930`` 또는 ``A005930`` (6자리로 정규화).
            number: 페이지 번호(1부터).
            size: 페이지 크기, 1~100.

        Returns:
            ``(items, last_page)``. ``items`` 는 ``result.body`` 의 원본 dict 목록,
            ``last_page`` 는 토스의 ``lastPage``(믿지 말 것).

        Raises:
            ValueError: 코드가 6자리 형식이 아니거나, ``number < 1``(토스는 400),
                ``size`` 가 1~100 밖(101 이상은 토스가 **조용히 빈 body**),
                ``number * size > 10_000``(토스는 400 ``pagination-limit``).
                마지막 둘은 요청을 보내기 전에 막는다.
            TossResponseError: 응답에 ``result.body`` 리스트가 없다.
            TossBlockedError: 토스가 세션 검사로 거절했다.
            httpx.HTTPStatusError: 그 밖의 HTTP 오류(재시도 후).
            httpx.RequestError: 연결·타임아웃 오류(재시도 후).
        """
        stock_code = self._validate_code(code)
        self._validate_page(number, size)
        resp = await self.fetch(
            COMPANY_NEWS_URL.format(code=stock_code),
            params={"number": number, "size": size},
        )
        payload = resp.json()
        result = payload.get("result") if isinstance(payload, dict) else None
        body = result.get("body") if isinstance(result, dict) else None
        if not isinstance(result, dict) or not isinstance(body, list):
            raise TossResponseError(f"unexpected Toss company news payload for {stock_code}")
        return body, bool(result.get("lastPage"))

    async def scrape_company_news(
        self,
        code: str,
        *,
        since: date | datetime | None = None,
        max_pages: int = 10,
        page_size: int = 100,
    ) -> list[NewsArticle]:
        """종목 하나의 뉴스를 과거로 넘겨 모은다(백필 가능). 결과는 최신순, id 중복 제거.

        종목 페이지에는 시장 전체 기사(예: "코스피 마감")도 섞인다 -- 이런 기사는
        ``tickers`` 가 비어 있다. 요청 간격은 ``BaseScraper`` 의 0.5~1.5초 무작위
        지연을 그대로 쓴다(``min_delay``/``max_delay`` 로 조절).

        빈 페이지가 오면 끝으로 본다. 2페이지 이후에 서버가 400
        ``pagination-limit`` 을 주면 경고 로그를 남기고 그때까지 모은 것을 돌려준다.

        Args:
            code: 종목코드. ``005930`` 또는 ``A005930`` (6자리로 정규화). ISIN 등
                다른 형식은 ``ValueError`` -- 토스는 이런 코드에 오류 없이 0건을 준다.
            since: 이 시각 이후 기사만. ``date`` 면 그날 00:00 KST, naive
                ``datetime`` 이면 KST 로 본다. 한 페이지가 통째로 이보다 오래됐으면
                더 넘기지 않는다(``COMPANY_NEWS_URL`` 주석 참고).
            max_pages: 최대 페이지 수(페이지당 ``page_size`` 건). 토스의 오프셋
                한계(``number * page_size <= 10_000``)를 넘는 페이지는 부르지
                않고 경고 로그만 남긴다 -- 그 너머는 토스가 400 을 준다.
            page_size: 페이지 크기, 1~100. 101 이상은 토스가 오류 없이 빈 결과를
                주므로 ``ValueError``.

        Returns:
            ``published_at`` 내림차순(최신순)으로 정렬한, ``news_id`` 로 중복을 뺀
            기사 목록(``since`` 이후만).

        Raises:
            ValueError: 코드가 6자리 형식이 아니거나 ``page_size`` 가 1~100 밖이다.
            TossBlockedError: 토스가 세션 검사로 거절했다.
            TossResponseError: 응답에 ``result.body`` 리스트가 없다.
            httpx.HTTPStatusError: HTTP 오류(재시도 후). 2페이지 이후의
                ``pagination-limit`` 400 은 예외 대신 거기서 멈춘다.
            httpx.RequestError: 연결·타임아웃 오류(재시도 후).
        """
        stock_code = self._validate_code(code)
        self._validate_page(1, page_size)
        since_at = self._since_to_datetime(since)

        last_allowed_page = MAX_COMPANY_NEWS_OFFSET // page_size
        by_id: dict[str, NewsArticle] = {}
        for page in range(1, max_pages + 1):
            if page > last_allowed_page:
                logger.warning(
                    "Toss company news %s: hit pagination cap (%d pages x %d) -- "
                    "older articles are unreachable via this endpoint",
                    stock_code, last_allowed_page, page_size,
                )
                break
            try:
                body, _last_page = await self.company_news_page(stock_code, page, page_size)
            except httpx.HTTPStatusError as e:
                # 토스가 한계를 낮춰도 모은 것까지는 돌려준다. 1페이지부터 400 이면
                # 한계가 아니라 다른 문제라 그대로 올린다.
                if page > 1 and _is_pagination_limit(e.response):
                    logger.warning(
                        "Toss company news %s: server pagination limit at page %d",
                        stock_code, page,
                    )
                    break
                raise
            if not body:
                break
            parsed = [
                article
                for item in body
                if (article := self._parse_company_item(item)) is not None
            ]
            for article in parsed:
                if since_at is None or article.published_at >= since_at:
                    # 페이지 경계에서 새 기사가 끼어들면 같은 기사가 두 번 온다.
                    by_id.setdefault(article.news_id, article)
            if since_at is not None and parsed and max(a.published_at for a in parsed) < since_at:
                break
        return sorted(by_id.values(), key=lambda a: a.published_at, reverse=True)

    @staticmethod
    def _validate_code(code: str) -> str:
        """종목코드를 6자리로 정규화하고 형식을 확인한다.

        토스는 형식이 틀린 코드(ISIN 등)에 오류 없이 0건을 주므로 여기서 막는다.

        Args:
            code: ``005930`` 또는 ``A005930`` 형식 종목코드.

        Returns:
            6자리 코드(숫자·영대문자).

        Raises:
            ValueError: 정규화한 코드가 6자리 숫자·영대문자가 아니다.
        """
        stock_code = normalize_stock_code(code)
        if not _STOCK_CODE_RE.match(stock_code):
            raise ValueError(
                f"Toss company news needs a 6-char KRX code like 005930 (got {code!r})"
            )
        return stock_code

    @staticmethod
    def _validate_page(number: int, size: int) -> None:
        """페이지 번호·크기가 토스 종목별 뉴스 한계 안인지 요청 전에 확인한다.

        Args:
            number: 페이지 번호(1부터).
            size: 페이지 크기.

        Raises:
            ValueError: ``number < 1``, ``size`` 가 1~``MAX_COMPANY_NEWS_PAGE_SIZE`` 밖,
                또는 ``number * size > MAX_COMPANY_NEWS_OFFSET``.
        """
        if number < 1:
            raise ValueError(f"number starts at 1 (got {number})")
        if not 1 <= size <= MAX_COMPANY_NEWS_PAGE_SIZE:
            raise ValueError(
                f"size must be 1..{MAX_COMPANY_NEWS_PAGE_SIZE} (got {size}); "
                "Toss silently returns an empty page above 100"
            )
        if number * size > MAX_COMPANY_NEWS_OFFSET:
            raise ValueError(
                f"number * size must be <= {MAX_COMPANY_NEWS_OFFSET} (got {number} x {size}); "
                "Toss answers 400 pagination-limit beyond that offset"
            )

    @staticmethod
    def _since_to_datetime(since: date | datetime | None) -> datetime | None:
        """``since`` 를 tz 있는 비교용 시각으로 바꾼다.

        Args:
            since: ``date`` 면 그날 00:00 KST, naive ``datetime`` 이면 KST 로 본다.
                tz 있는 ``datetime`` 은 그대로.

        Returns:
            tz 있는 ``datetime``. ``since`` 가 None 이면 None.
        """
        if since is None:
            return None
        if not isinstance(since, datetime):
            return datetime(since.year, since.month, since.day, tzinfo=KST)
        return since if since.tzinfo is not None else since.replace(tzinfo=KST)

    def _parse_company_item(self, item: dict[str, Any]) -> NewsArticle | None:
        """종목별 뉴스 항목 하나를 ``NewsArticle``(``STOCK`` 분류, ``nation="KR"``)로 바꾼다.

        Args:
            item: 종목별 뉴스 응답 ``result.body`` 의 항목.

        Returns:
            기사. ``id``·``title``·읽을 수 있는 ``createdAt`` 중 하나라도 없으면 None.
        """
        news_id = item.get("id")
        title = item.get("title")
        published_at = self._parse_date(item.get("createdAt"))
        if not news_id or not title or published_at is None:
            return None
        source = item.get("source") or {}
        return self._make_article(
            title=title,
            url=build_article_url(news_id),
            category=NewsCategory.STOCK,
            content=item.get("contentText") or "",
            summary=item.get("summary") or "",
            # 시장 전체 기사는 stockCodes 가 null -- 조회한 종목을 억지로 붙이지 않는다.
            tickers=[normalize_stock_code(c) for c in item.get("stockCodes") or [] if c],
            author=source.get("name", "") if isinstance(source, dict) else str(source),
            published_at=published_at,
            news_id=news_id,
            news_type=item.get("newsType") or "",
            nation="KR",
        )

    @staticmethod
    def _extract_tickers(item: dict[str, Any]) -> list[str]:
        """피드 항목의 ``relatedStocks`` 에서 종목코드를 6자리로 모은다.

        Args:
            item: 대시보드 피드 항목.

        Returns:
            ``stockCode`` 가 있는 관련 종목의 정규화한 코드 목록(응답 순서).
        """
        tickers: list[str] = []
        for stock in item.get("relatedStocks") or []:
            code = stock.get("stockCode", "")
            if code:
                tickers.append(normalize_stock_code(code))
        return tickers

    @staticmethod
    def _parse_date(text: str | None) -> datetime | None:
        """토스 ``createdAt``을 **tz 있는** datetime 으로 읽는다.

        오프셋이 없으면 KST 로 간주한다(토스는 한국 서비스이고, 실측 시각 분포가
        KST 장 시간대와 맞는다 — 모듈 상단 ``KST`` 주석 참고). 오프셋이 붙어
        오면 그걸 그대로 존중한다.

        Args:
            text: ISO 8601 시각 문자열.

        Returns:
            tz 있는 ``datetime``. 비었거나 형식이 틀리면 None.
        """
        if not text:
            return None
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            return None
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=KST)
        return parsed
