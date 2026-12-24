"""``await`` 없이 부르는 동기 함수.

``asyncio`` 를 몰라도 한 줄로 쓰게 하는 입구다. 각 함수는 스크레이퍼를 열어 한 번
부르고 닫는다 -- 폴링 루프처럼 여러 번 부를 때는 비동기 클래스(``YonhapScraper`` 등)를
직접 쓰는 편이 연결을 재사용해 빠르다.

Jupyter 셀처럼 이미 이벤트 루프가 도는 곳에서는 ``asyncio.run`` 을 쓸 수 없어서
별도 스레드의 새 루프에서 돌린다. 결과와 예외는 그대로 돌아온다.
"""

from __future__ import annotations

import asyncio
from collections.abc import Coroutine, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from typing import Any, TypeVar

from krx_news_client import queries
from krx_news_client.companies import check_ticker, load_companies, looks_like_code
from krx_news_client.models.schemas import Company, Disclosure, NewsArticle
from krx_news_client.scrapers.dart import DartScraper
from krx_news_client.scrapers.naver import NaverNewsScraper
from krx_news_client.scrapers.toss import ticker_list
from krx_news_client.scrapers.yonhap import DEFAULT_FEEDS, FEEDS, YonhapScraper
from krx_news_client.settings import QUERY_LIMITS

T = TypeVar("T")


def _run(coro: Coroutine[Any, Any, T]) -> T:
    """코루틴을 끝까지 돌려 결과를 돌려준다.

    도는 이벤트 루프가 없으면 ``asyncio.run``, 이미 있으면(Jupyter 셀 등) 별도 스레드의
    새 루프에서 돌린다.

    Args:
        coro: 돌릴 코루틴.

    Returns:
        코루틴의 결과. 코루틴이 올린 예외는 그대로 올라온다.
    """
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


def _dart(api_key: str | None) -> DartScraper:
    """키를 주면 그 키로, 아니면 환경변수(``DART_API_KEY`` 등)로 DART 스크레이퍼를 만든다.

    Args:
        api_key: DART 키. 비었거나 None 이면 ``DartScraper.from_env()``.

    Returns:
        아직 연결하지 않은 스크레이퍼.

    Raises:
        ValueError: ``api_key`` 가 없고 환경변수에도 키가 없다.
    """
    return DartScraper(api_key) if api_key else DartScraper.from_env()


def _news_code(value: str) -> str:
    """``get_news`` 의 종목 필터 값을 6자리 코드로 맞춘다(``A101000`` → ``101000``).

    연합뉴스 기사에는 ``회사명[101000]`` 꼴의 코드만 있어서, 회사명을 넣으면 아무것도
    걸리지 않는다. 조용한 0건 대신 ``ValueError`` 를 낸다.

    Args:
        value: 종목코드(``A`` 접두 허용).

    Returns:
        6자리 종목코드.

    Raises:
        ValueError: 비었거나, 숫자만인데 6자리가 아니거나, 종목코드가 아니다(회사명).
    """
    code = check_ticker(value)
    if not looks_like_code(code):
        raise ValueError(
            f"get_news tickers must be 6-character KRX codes like 005930, got {value!r}; "
            "look a name up with find_company() first"
        )
    return code


def get_news(
    feeds: str | Sequence[str] = DEFAULT_FEEDS,
    *,
    tickers: str | Sequence[str] | None = None,
    limit: int | None = None,
) -> list[NewsArticle]:
    """연합뉴스 섹션 RSS 최신 기사, 최신순. 키가 필요 없다.

    피드를 읽지 못하면 빈 리스트 대신 예외를 올린다. 연합뉴스 RSS 는 비상업적
    개인 용도만 허용된다(README "뉴스 소스와 이용 조건").

    Args:
        feeds: ``"market"``(기본, 마켓+)·``"economy"``·``"industry"``·``"news"`` 중
            하나 또는 여럿.
        tickers: 이 종목코드가 제목·요약에 ``회사명[005930]`` 으로 적힌 기사만. 문자열
            하나(``"005930"``)도, ``A`` 접두(``"A101000"``)도 받는다. 회사명은 받지 않는다
            (``find_company`` 로 코드를 찾아 넣는다).
        limit: 최대 건수(1 이상). None 이면 피드에 있는 만큼(보통 수십 건).

    Returns:
        기사 목록, ``published_at`` 내림차순.

    Raises:
        ValueError: 모르는 피드 이름·빈 피드 목록, 1 미만의 ``limit``, 또는 ``tickers`` 에
            6자리 종목코드가 아닌 값이 있다.
        YonhapFeedError: 응답이 RSS 2.0 모양이 아니다.
        httpx.HTTPStatusError: HTTP 오류가 났다.
        httpx.RequestError: 재시도 뒤에도 네트워크 오류가 났다.
    """
    if limit is not None and limit < 1:  # 음수 슬라이스는 오래된 기사부터 조용히 버린다
        raise ValueError(f"limit must be positive, got {limit}")
    names = [feeds] if isinstance(feeds, str) else list(feeds)
    if not names:  # 요청 없이 빈 목록을 돌려주면 "기사 없음"으로 읽힌다
        raise ValueError(f"feeds is empty; choose from {sorted(FEEDS)}")
    wanted = {_news_code(t) for t in ticker_list(tickers)}  # 요청 전에 오타를 잡는다

    async def fetch() -> list[NewsArticle]:
        """스크레이퍼를 열어 피드를 엄격 모드(``strict=True``)로 한 번 읽고 닫는다.

        Returns:
            고른 피드들의 기사, 최신순.
        """
        async with YonhapScraper() as yna:
            return await yna.scrape_news(names, strict=True)

    articles = [a for a in _run(fetch()) if not wanted or wanted & set(a.tickers)]
    return articles if limit is None else articles[:limit]


def search_news(
    query: str,
    *,
    limit: int = 100,
    since: date | datetime | None = None,
    tickers: str | Sequence[str] | None = None,
) -> list[NewsArticle]:
    """네이버 뉴스 검색, 최신순. ``NAVER_CLIENT_ID``·``NAVER_CLIENT_SECRET`` 이 필요하다.

    네이버 약관상 결과를 저장하거나 AI 입력으로 쓸 수 없다(README "뉴스 소스와 이용 조건").

    Args:
        query: 검색어. 종목은 이름으로(``"삼성전자"``).
        limit: 최대 건수, 1~1099.
        since: 이 날짜(시각) 이후 기사만.
        tickers: 결과에 붙일 종목코드(``"005930"`` 또는 ``["005930"]``).

    Returns:
        기사 목록, ``published_at`` 내림차순.

    Raises:
        NaverKeyMissingError: 환경변수에 Client ID·Secret 이 없다(``ValueError`` 의 하위).
        ValueError: 빈 검색어 또는 ``limit`` 이 1~1099 밖.
        NaverAPIError: 네이버가 오류를 줬다.
    """

    async def fetch() -> list[NewsArticle]:
        """환경변수 키로 스크레이퍼를 열어 한 번 검색하고 닫는다.

        Returns:
            검색 결과 기사들.
        """
        async with NaverNewsScraper.from_env() as naver:
            return await naver.search_news(query, limit=limit, since=since, tickers=tickers)

    return _run(fetch())


def get_disclosures(
    tickers: str | Sequence[str] | None = None,
    *,
    keyword: str | None = None,
    days: int = 1,
    market: str | None = None,
    include_corrections: bool = False,
    limit: int | None = None,
    api_key: str | None = None,
) -> list[Disclosure]:
    """최근 DART 공시, 최신 접수 순. ``DART_API_KEY``(또는 ``api_key``)가 필요하다.

    Args:
        tickers: 6자리 종목코드나 DART 회사명(``"005930"``, ``["005930", "현대자동차"]``).
            비우면 전 종목.
        keyword: 공시 제목에 들어 있어야 할 말(``"유상증자"``·``"자기주식"``).
        days: 0 이면 오늘만, 1(기본)이면 어제·오늘. 전 종목은 최대 7일, 종목을 10개까지
            주면 회사별로 검색해 최대 3660일(약 10년).
        market: ``"kospi"``·``"kosdaq"``·``"konex"``·``"etc"``.
        include_corrections: True 면 정정·첨부 공시도 넣는다.
        limit: 최대 건수. None 이면 전부.
        api_key: 환경변수 대신 쓸 DART 키.

    Returns:
        공시 목록, 접수번호 내림차순.

    Raises:
        ValueError: 키가 없다, 형식이 틀린 종목·모르는 시장, ``days``·``limit`` 이 범위
            밖, 또는 회사명을 하나로 풀 수 없다.
        DartAPIError: DART 가 오류를 줬다(엄격 경로 -- "공시 없음"으로 돌려주지 않는다).
        DartQuotaExceededError: 모든 키의 일한도가 찼다.
        httpx.HTTPStatusError: HTTP 오류가 났다.
    """

    async def fetch() -> list[Disclosure]:
        """스크레이퍼를 열어 ``queries.recent_disclosures`` 를 한 번 부르고 닫는다.

        Returns:
            조건에 맞는 공시들.
        """
        async with _dart(api_key) as dart:
            return await queries.recent_disclosures(
                dart,
                tickers=ticker_list(tickers),
                keyword=keyword,
                days=days,
                market=market,
                include_corrections=include_corrections,
                limit=limit,
            )

    return _run(fetch())


def read_disclosure(
    rcept_no: str,
    *,
    max_chars: int = QUERY_LIMITS.default_max_chars,
    api_key: str | None = None,
) -> str:
    """접수번호(14자리)의 공시 원문을 태그 걷어낸 텍스트로, ``max_chars`` 에서 자른다.

    접수번호는 ``Disclosure.rcept_no`` 나 공시 URL 끝에 있다. 없는 번호면 ``ValueError``.

    Args:
        rcept_no: 14자리 DART 접수번호.
        max_chars: 돌려줄 최대 글자 수(1 이상).
        api_key: 환경변수 대신 쓸 DART 키.

    Returns:
        파일마다 ``## 파일명`` 머리를 단 원문 텍스트.

    Raises:
        ValueError: 키가 없다, 접수번호 형식이 틀렸다, ``max_chars`` 가 1 미만, 또는
            DART 에 그 원문이 없다.
        DartAPIError: DART 가 오류를 줬다.
        DartQuotaExceededError: 모든 키의 일한도가 찼다.
    """

    async def fetch() -> str:
        """스크레이퍼를 열어 ``queries.disclosure_text`` 를 한 번 부르고 닫는다.

        Returns:
            원문 텍스트.
        """
        async with _dart(api_key) as dart:
            return await queries.disclosure_text(dart, rcept_no, max_chars=max_chars)

    return _run(fetch())


def find_company(name_or_code: str, *, api_key: str | None = None) -> Company:
    """종목코드나 DART 회사명으로 상장사를 찾는다. ``DART_API_KEY``(또는 ``api_key``)가 필요하다.

    회사명은 DART 의 정식 이름이다(``"현대차"`` 가 아니라 ``"현대자동차"``). 못 찾으면 가까운
    이름을 담은 ``ValueError``. 회사 목록(약 3.6MB)은 처음 한 번 받아 하루 동안 메모리에 둔다.

    Args:
        name_or_code: 6자리 종목코드(``"005930"``) 또는 DART 정식 회사명.
        api_key: 환경변수 대신 쓸 DART 키.

    Returns:
        찾은 상장사.

    Raises:
        ValueError: 키가 없다, 못 찾았다, 또는 하나로 정할 수 없다(메시지에 후보).
        DartAPIError: 회사 목록을 받다가 DART 가 오류를 줬다.
        DartQuotaExceededError: 모든 키의 일한도가 찼다.
    """

    async def fetch() -> Company:
        """스크레이퍼를 열어 회사 목록에서 찾고 닫는다.

        Returns:
            찾은 상장사.
        """
        async with _dart(api_key) as dart:
            return (await load_companies(dart)).resolve(name_or_code)

    return _run(fetch())
