from __future__ import annotations

import asyncio
import hashlib
import logging
import random
import time
from abc import ABC, abstractmethod
from datetime import date, datetime
from email.utils import parsedate_to_datetime
from typing import Any, Self

import httpx

from krx_news_client.models.schemas import (
    KST,
    Disclosure,
    NewsArticle,
    NewsCategory,
    NewsSource,
)
from krx_news_client.redact import scrub_exception
from krx_news_client.settings import HTTP

logger = logging.getLogger(__name__)

USER_AGENTS = [
    (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
    ),
    (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
    ),
    (
        "Mozilla/5.0 (X11; Linux x86_64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
    ),
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:126.0) Gecko/20100101 Firefox/126.0",
    (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Safari/605.1.15"
    ),
]


#: 공식·공개 소스(네이버 API·연합뉴스 RSS)용 정직한 User-Agent.
LIBRARY_USER_AGENT = (
    "krx-news-client (+https://github.com/younghwan91/krx-news-client)"
)


def make_article_id(source: str, url: str) -> str:
    """소스 이름과 URL 로 기사·공시의 안정적인 ID 를 만든다.

    같은 URL 은 언제나 같은 ID 가 되므로 소비자의 중복 제거 키로 쓸 수 있다.

    Args:
        source: 소스 이름(``NewsSource.value``).
        url: 기사·공시 URL.

    Returns:
        ``"{source}:{URL 의 md5 앞 12자리}"`` 형식의 ID.
    """
    url_hash = hashlib.md5(url.encode(), usedforsecurity=False).hexdigest()[:12]
    return f"{source}:{url_hash}"


def kst_if_naive(moment: datetime) -> datetime:
    """tz 없는 시각은 KST 벽시계로 본다. tz 가 있으면 그대로 둔다.

    한국 소스는 오프셋 없는 KST 를 준다. naive 로 두면 소비자의 ``timestamptz`` 컬럼에서
    9시간 밀린다 -- 이 규칙을 소스마다 따로 적지 않고 여기 한 곳에 둔다.

    Args:
        moment: 시각.

    Returns:
        tz 있는 ``datetime``. 이미 tz 가 있으면 ``moment`` 그대로(오프셋을 바꾸지 않는다).
    """
    return moment if moment.tzinfo is not None else moment.replace(tzinfo=KST)


def parse_rfc822_date(text: str | None) -> datetime | None:
    """RFC 822 ``pubDate``(``Thu, 26 Nov 2026 19:49:41 +0900``)를 KST tz datetime 으로.

    tz 가 없는 값은 KST 로 보고(``kst_if_naive``), 있는 값은 KST 로 바꾼다. 연합뉴스 RSS 와
    네이버 검색 API 가 같은 형식을 쓴다.

    Args:
        text: ``pubDate`` 문자열. None·빈 문자열이면 None.

    Returns:
        KST tz 가 붙은 datetime. 비었거나 해석할 수 없으면 None.
    """
    if not text:
        return None
    try:
        parsed = parsedate_to_datetime(text.strip())
    except (TypeError, ValueError):
        return None
    return kst_if_naive(parsed).astimezone(KST)


def since_to_datetime(since: date | datetime | None) -> datetime | None:
    """``since`` 인자를 tz 있는 비교용 시각으로 맞춘다.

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
    return kst_if_naive(since)


def _is_retryable_status(status_code: int) -> bool:
    """재시도할 HTTP 상태인지 판단한다.

    429·5xx 만 재시도한다. 400/404 같은 4xx 는 다시 보내도 같은 답이다.

    Args:
        status_code: HTTP 응답 상태 코드.

    Returns:
        429 이거나 500 이상이면 True.
    """
    return status_code == 429 or status_code >= 500


class BaseScraper(ABC):
    """모든 스크레이퍼의 공통 HTTP 처리(클라이언트·지연·재시도)와 모델 생성.

    ``async with`` 로 쓰면 빠져나올 때 HTTP 클라이언트를 닫는다.

    Attributes:
        source: 이 스크레이퍼가 만드는 기사·공시의 ``NewsSource``.
        base_url: 소스 API 의 기본 URL.
        min_delay: 요청 사이 무작위 지연의 하한(초).
        max_delay: 요청 사이 무작위 지연의 상한(초).
        timeout: httpx 요청 타임아웃(초).
        max_retries: 429·5xx·연결 오류에서 시도할 최대 횟수(첫 시도 포함).
        default_headers: 소스별 기본 헤더(User-Agent 외). 하위 클래스가 덮어쓴다.
    """

    source: NewsSource
    base_url: str
    # 기본값은 ``settings.HTTP``. 하위 클래스·인스턴스가 덮어쓸 수 있게 클래스 속성으로 둔다.
    min_delay: float = HTTP.min_delay
    max_delay: float = HTTP.max_delay
    timeout: float = HTTP.timeout
    max_retries: int = HTTP.max_retries
    #: 소스별 기본 헤더(User-Agent 외). 하위 클래스가 덮어쓴다.
    default_headers: dict[str, str] = {}

    def __init__(self) -> None:
        """HTTP 클라이언트 없이 시작한다(첫 요청 때 ``get_client`` 가 만든다)."""
        self._client: httpx.AsyncClient | None = None
        self._client_loop: asyncio.AbstractEventLoop | None = None
        self._last_request_time: float = 0

    async def __aenter__(self) -> Self:
        """``async with`` 진입. 스크레이퍼 자신을 돌려준다.

        Returns:
            이 스크레이퍼.
        """
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        """``async with`` 종료. 예외 여부와 무관하게 ``close`` 를 부른다.

        Args:
            *exc_info: 예외 타입·값·트레이스백(쓰지 않는다. 예외는 삼키지 않는다).
        """
        await self.close()

    async def get_client(self) -> httpx.AsyncClient:
        """현재 이벤트 루프에 묶인 httpx 클라이언트를 돌려준다.

        httpx.AsyncClient 의 커넥션 풀은 만들어진 루프에 묶인다. 같은 스크레이퍼로
        ``asyncio.run`` 을 두 번 부르면 첫 루프는 이미 닫혀 있어서, 예전처럼
        ``is_closed`` 만 보고 재사용하면 ``RuntimeError: Event loop is closed`` 가
        난다 -- 그리고 ``scrape_news`` 가 피드별 예외를 삼키므로 **조용히 결측**이
        된다(2026-09-14 scalp-it 이 코스닥 공시를 이렇게 놓쳤다). 루프가 바뀌었으면
        옛 클라이언트는 버리고(죽은 루프에서 aclose 할 수 없다) 새로 만든다.

        새 클라이언트는 ``timeout``·리다이렉트 추적·무작위 User-Agent 와
        ``default_headers`` 로 만든다.

        Returns:
            현재 실행 중인 루프에서 쓸 수 있는 ``httpx.AsyncClient``.
        """
        loop = asyncio.get_running_loop()
        if self._client is not None and self._client_loop is not loop:
            self._client = None
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                timeout=self.timeout,
                follow_redirects=True,
                headers={"User-Agent": random.choice(USER_AGENTS), **self.default_headers},
            )
            self._client_loop = loop
        return self._client

    async def close(self) -> None:
        """HTTP 클라이언트를 닫고 잊는다.

        클라이언트가 만들어진 루프와 지금 루프가 같을 때만 ``aclose`` 한다 --
        죽은 루프의 클라이언트는 닫을 수 없으므로 참조만 버린다.
        """
        if self._client and not self._client.is_closed:
            if self._client_loop is asyncio.get_running_loop():
                await self._client.aclose()
        self._client = None
        self._client_loop = None

    async def _throttle(self) -> None:
        """직전 요청 뒤 ``min_delay``~``max_delay`` 초 무작위 간격이 지나도록 기다린다.

        보낼 시각을 자기 전에 잡아 둔다. 자고 나서 적으면 ``asyncio.gather`` 로 겹친 요청이
        모두 같은 "직전 요청"을 보고 한꺼번에 나간다.
        """
        now = time.monotonic()
        delay = random.uniform(self.min_delay, self.max_delay)
        send_at = max(now, self._last_request_time + delay)
        self._last_request_time = send_at
        if send_at > now:
            try:
                await asyncio.sleep(send_at - now)
            except asyncio.CancelledError:
                # 보내지 않을 요청이 잡아 둔 시각을 지운다. 두면 다음 요청이 그만큼 기다린다.
                self._last_request_time = min(self._last_request_time, time.monotonic())
                raise

    async def fetch(self, url: str, **kwargs: Any) -> httpx.Response:
        """GET 요청을 지연·재시도를 거쳐 보낸다.

        Args:
            url: 요청 URL.
            **kwargs: ``httpx.AsyncClient.request`` 로 그대로 넘길 인자
                (``params``·``headers`` 등).

        Returns:
            2xx 응답.

        Raises:
            httpx.HTTPStatusError: 재시도하지 않는 4xx 이거나 재시도를 다 쓴
                429·5xx. 메시지의 DART 키는 가려져 있다.
            httpx.RequestError: 재시도를 다 쓴 연결·타임아웃 오류.
            RuntimeError: ``max_retries`` 가 1 미만이라 한 번도 보내지 않았다.
        """
        return await self._request("GET", url, **kwargs)

    async def fetch_post(self, url: str, **kwargs: Any) -> httpx.Response:
        """POST 요청을 지연·재시도를 거쳐 보낸다.

        Args:
            url: 요청 URL.
            **kwargs: ``httpx.AsyncClient.request`` 로 그대로 넘길 인자
                (``json``·``data`` 등).

        Returns:
            2xx 응답.

        Raises:
            httpx.HTTPStatusError: 재시도하지 않는 4xx 이거나 재시도를 다 쓴
                429·5xx. 메시지의 DART 키는 가려져 있다.
            httpx.RequestError: 재시도를 다 쓴 연결·타임아웃 오류.
            RuntimeError: ``max_retries`` 가 1 미만이라 한 번도 보내지 않았다.
        """
        return await self._request("POST", url, **kwargs)

    async def _request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        """요청 하나를 보내고 429·5xx·연결 오류면 지수 대기 후 재시도한다.

        첫 시도 전에 ``_throttle`` 로 한 번 기다린다. 429 는 ``min(60, 2**n * 5)``
        초, 5xx·연결 오류는 ``2**n`` 초 뒤 다시 보낸다(``n`` 은 시도 번호).
        올리는 예외는 먼저 ``scrub_exception`` 으로 DART 키를 가린다.

        Args:
            method: HTTP 메서드(``"GET"``·``"POST"``).
            url: 요청 URL.
            **kwargs: ``httpx.AsyncClient.request`` 로 그대로 넘길 인자.

        Returns:
            2xx 응답.

        Raises:
            httpx.HTTPStatusError: 재시도하지 않는 4xx 이거나 재시도를 다 쓴
                429·5xx.
            httpx.RequestError: 재시도를 다 쓴 연결·타임아웃 오류.
            RuntimeError: ``max_retries`` 가 1 미만이라 한 번도 보내지 않았다.
        """
        client = await self.get_client()
        await self._throttle()

        for attempt in range(1, self.max_retries + 1):
            try:
                resp = await client.request(method, url, **kwargs)
                resp.raise_for_status()
                return resp
            except httpx.HTTPStatusError as e:
                # 메시지(``for url '…'``)에 쿼리의 DART 키가 실린다. 올리기 전에 가린다 --
                # 호출부(소비자 포함)가 str(e) 를 로그에 적어도 키가 남지 않게.
                scrub_exception(e)
                status = e.response.status_code
                if not _is_retryable_status(status) or attempt == self.max_retries:
                    raise
                wait = HTTP.retry_wait(attempt, status)
                logger.warning(
                    "%s: HTTP %d on %s, retry %d/%d in %ds",
                    self.source.value, status, method, attempt, self.max_retries, wait,
                )
                await asyncio.sleep(wait)
            except httpx.RequestError as e:
                scrub_exception(e)
                if not str(e):  # httpx 의 타임아웃은 메시지가 비어 있다 -- 원인을 적는다
                    e.args = (f"{type(e).__name__} (timeout {self.timeout:g}s)",)
                if attempt == self.max_retries:
                    raise
                logger.warning(
                    "%s: Request error: %s, retry %d/%d",
                    self.source.value, e, attempt, self.max_retries,
                )
                await asyncio.sleep(HTTP.retry_wait(attempt))

        raise RuntimeError(f"Failed after {self.max_retries} retries")

    @abstractmethod
    async def scrape_news(self) -> list[NewsArticle]:
        """소스의 최신 뉴스를 ``NewsArticle`` 로 가져온다. 하위 클래스가 구현한다.

        Returns:
            정규화된 기사 목록.
        """
        ...

    async def scrape_disclosures(self) -> list[Disclosure]:
        """소스의 공시를 가져온다. 공시가 없는 소스의 기본 구현은 빈 목록이다.

        Returns:
            빈 목록. 공시를 주는 소스(``DartScraper``)가 덮어쓴다.
        """
        return []

    def _make_article(
        self,
        title: str,
        url: str,
        category: NewsCategory,
        content: str = "",
        summary: str = "",
        tickers: list[str] | None = None,
        author: str = "",
        published_at: datetime | None = None,
        **extra: Any,
    ) -> NewsArticle:
        """이 소스의 ``NewsArticle`` 을 만든다. ID 는 ``make_article_id`` 로 정한다.

        Args:
            title: 기사 제목.
            url: 기사 URL(ID 의 근거).
            category: 기사 분류.
            content: 본문.
            summary: 요약.
            tickers: 관련 종목코드. None 이면 빈 목록.
            author: 언론사·작성자.
            published_at: 발행 시각(tz 있는 값). None 이면 지금(KST).
            **extra: ``NewsArticle`` 의 나머지 필드(``news_id`` 등).

        Returns:
            만든 기사.
        """
        return NewsArticle(
            id=make_article_id(self.source.value, url),
            source=self.source,
            category=category,
            title=title,
            url=url,
            content=content,
            summary=summary,
            tickers=tickers or [],
            author=author,
            published_at=published_at or datetime.now(tz=KST),
            **extra,
        )

    def _make_disclosure(
        self,
        title: str,
        url: str,
        company: str,
        ticker: str,
        disclosure_type: str = "",
        published_at: datetime | None = None,
        **extra: Any,
    ) -> Disclosure:
        """이 소스의 ``Disclosure`` 를 만든다. ID 는 ``make_article_id`` 로 정한다.

        Args:
            title: 공시 제목.
            url: 공시 URL(ID 의 근거).
            company: 회사명.
            ticker: 종목코드.
            disclosure_type: 공시 종류.
            published_at: 접수 시각(tz 있는 값). None 이면 지금(KST).
            **extra: ``Disclosure`` 의 나머지 필드(``rcept_no`` 등).

        Returns:
            만든 공시.
        """
        return Disclosure(
            id=make_article_id(self.source.value, url),
            source=self.source,
            title=title,
            url=url,
            company=company,
            ticker=ticker,
            disclosure_type=disclosure_type,
            published_at=published_at or datetime.now(tz=KST),
            **extra,
        )
