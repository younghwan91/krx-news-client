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
from krx_news_client.companies import load_companies
from krx_news_client.models.schemas import Company, Disclosure, NewsArticle
from krx_news_client.scrapers.dart import DartScraper
from krx_news_client.scrapers.naver import NaverNewsScraper
from krx_news_client.scrapers.yonhap import DEFAULT_FEEDS, YonhapScraper

T = TypeVar("T")


def _run(coro: Coroutine[Any, Any, T]) -> T:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


def _dart(api_key: str | None) -> DartScraper:
    return DartScraper(api_key) if api_key else DartScraper.from_env()


def get_news(
    feeds: str | Sequence[str] = DEFAULT_FEEDS,
    *,
    tickers: Sequence[str] | None = None,
    limit: int | None = None,
) -> list[NewsArticle]:
    """연합뉴스 섹션 RSS 최신 기사, 최신순. 키가 필요 없다.

    Args:
        feeds: ``"market"``(기본, 마켓+)·``"economy"``·``"industry"``·``"news"`` 중
            하나 또는 여럿.
        tickers: 이 종목코드가 제목·요약에 ``회사명[005930]`` 으로 적힌 기사만.
        limit: 최대 건수. None 이면 피드에 있는 만큼(보통 수십 건).

    피드를 읽지 못하면 빈 리스트 대신 예외를 올린다. 연합뉴스 RSS 는 비상업적
    개인 용도만 허용된다(README "뉴스 소스와 이용 조건").
    """
    names = [feeds] if isinstance(feeds, str) else list(feeds)
    wanted = set(tickers or [])

    async def fetch() -> list[NewsArticle]:
        async with YonhapScraper() as yna:
            return await yna.scrape_news(names, strict=True)

    articles = [a for a in _run(fetch()) if not wanted or wanted & set(a.tickers)]
    return articles if limit is None else articles[:limit]


def search_news(
    query: str,
    *,
    limit: int = 100,
    since: date | datetime | None = None,
    tickers: Sequence[str] | None = None,
) -> list[NewsArticle]:
    """네이버 뉴스 검색, 최신순. ``NAVER_CLIENT_ID``·``NAVER_CLIENT_SECRET`` 이 필요하다.

    Args:
        query: 검색어. 종목은 이름으로(``"삼성전자"``).
        limit: 최대 건수, 1~1099.
        since: 이 날짜(시각) 이후 기사만.
        tickers: 결과에 붙일 종목코드(``["005930"]``).

    네이버 약관상 결과를 저장하거나 AI 입력으로 쓸 수 없다(README "뉴스 소스와 이용 조건").
    """

    async def fetch() -> list[NewsArticle]:
        async with NaverNewsScraper.from_env() as naver:
            return await naver.search_news(query, limit=limit, since=since, tickers=tickers)

    return _run(fetch())


def get_disclosures(
    tickers: Sequence[str] | None = None,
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
        tickers: 6자리 종목코드나 DART 회사명(``["005930", "현대자동차"]``). 비우면 전 종목.
        keyword: 공시 제목에 들어 있어야 할 말(``"유상증자"``·``"자기주식"``).
        days: 0 이면 오늘만, 1(기본)이면 어제·오늘. 전 종목은 최대 7일, 종목을 10개까지
            주면 회사별로 검색해 최대 3660일(약 10년).
        market: ``"kospi"``·``"kosdaq"``·``"konex"``·``"etc"``.
        include_corrections: True 면 정정·첨부 공시도 넣는다.
        limit: 최대 건수. None 이면 전부.
        api_key: 환경변수 대신 쓸 DART 키.
    """

    async def fetch() -> list[Disclosure]:
        async with _dart(api_key) as dart:
            return await queries.recent_disclosures(
                dart,
                tickers=list(tickers or []),
                keyword=keyword,
                days=days,
                market=market,
                include_corrections=include_corrections,
                limit=limit,
            )

    return _run(fetch())


def read_disclosure(rcept_no: str, *, max_chars: int = 8000, api_key: str | None = None) -> str:
    """접수번호(14자리)의 공시 원문을 태그 걷어낸 텍스트로, ``max_chars`` 에서 자른다.

    접수번호는 ``Disclosure.rcept_no`` 나 공시 URL 끝에 있다. 없는 번호면 ``ValueError``.
    """

    async def fetch() -> str:
        async with _dart(api_key) as dart:
            return await queries.disclosure_text(dart, rcept_no, max_chars=max_chars)

    return _run(fetch())


def find_company(name_or_code: str, *, api_key: str | None = None) -> Company:
    """종목코드나 DART 회사명으로 상장사를 찾는다. ``DART_API_KEY``(또는 ``api_key``)가 필요하다.

    회사명은 DART 의 정식 이름이다(``"현대차"`` 가 아니라 ``"현대자동차"``). 못 찾으면 가까운
    이름을 담은 ``ValueError``. 회사 목록(약 3.6MB)은 처음 한 번 받아 하루 동안 메모리에 둔다.
    """

    async def fetch() -> Company:
        async with _dart(api_key) as dart:
            return (await load_companies(dart)).resolve(name_or_code)

    return _run(fetch())
