"""감사에서 나온 작은 경계 문제 묶음(#61)."""

from __future__ import annotations

import io
import re
from datetime import UTC, datetime

import httpx
import pytest

from krx_news_client import DartScraper, NaverNewsScraper
from krx_news_client.cli import _first_batch, main
from krx_news_client.companies import check_ticker
from krx_news_client.models.schemas import (
    KST,
    Disclosure,
    NewsArticle,
    NewsCategory,
    NewsSource,
)
from krx_news_client.queries import disclosure_row, stock_code
from krx_news_client.scrapers.base import BaseScraper
from krx_news_client.scrapers.toss import TossScraper

NAVER_URL = re.compile(r"https://openapi\.naver\.com/v1/search/news\.json.*")
LIST_URL = re.compile(r"https://opendart\.fss\.or\.kr/api/list\.json.*")


@pytest.fixture(autouse=True)
def no_delay(monkeypatch):
    for cls in (BaseScraper, NaverNewsScraper):
        monkeypatch.setattr(cls, "min_delay", 0)
        monkeypatch.setattr(cls, "max_delay", 0)


# --- 소문자 종목코드 -----------------------------------------------------------


@pytest.mark.parametrize("value", ["0193k0", "A0193k0", " 0193K0 "])
def test_lowercase_codes_are_uppercased(value):
    assert check_ticker(value) == "0193K0"  # 연합뉴스는 [0193K0] 로 적는다
    assert stock_code(value.strip()) == "0193K0"


# --- 시각이 없으면 "지금"으로 채우지 않는다 ------------------------------------


@pytest.mark.parametrize("created_at", [None, "", "어제"])
def test_toss_dashboard_item_without_time_is_dropped(created_at):
    item = {"newsId": "n1", "title": "제목", "createdAt": created_at}
    assert TossScraper()._parse_item(item, NewsCategory.MARKET) is None


def _list_payload(row: dict) -> dict:
    return {"status": "000", "message": "정상", "total_page": 1, "list": [row]}


async def test_dart_bad_rcept_dt_falls_back_to_the_receipt_number(httpx_mock):
    row = {
        "rcept_no": "20261203000123", "rcept_dt": None, "corp_name": "삼성전자",
        "stock_code": "005930", "report_nm": "주요사항보고서",
    }
    httpx_mock.add_response(url=LIST_URL, json=_list_payload(row))
    async with DartScraper("k") as dart:
        [filing] = await dart.scrape_disclosures(bgn_de="20261203", end_de="20261203")
    assert filing.published_at == datetime(2026, 12, 3, tzinfo=KST)


# --- DART null 필드 --------------------------------------------------------------


async def test_dart_null_company_and_code_do_not_stop_the_scrape(httpx_mock):
    row = {
        "rcept_no": "20261204000001", "rcept_dt": "20261204", "corp_name": None,
        "stock_code": None, "report_nm": "기타공시",
    }
    httpx_mock.add_response(url=LIST_URL, json=_list_payload(row))
    async with DartScraper("k") as dart:
        [filing] = await dart.scrape_disclosures(bgn_de="20261204", end_de="20261204")
    assert filing.company == "" and filing.ticker == ""


# --- disclosure_row 날짜는 KST ----------------------------------------------------


def test_disclosure_row_date_is_the_kst_day():
    filing = Disclosure(
        id="dart:x", source=NewsSource.DART, title="t", url="u", company="c", ticker="005930",
        published_at=datetime(2026, 12, 3, 15, 0, tzinfo=UTC),  # = 12월 4일 00:00 KST
        rcept_no="20261204000001",
    )
    assert disclosure_row(filing)["date"] == "2026-12-04"


# --- watch 첫 화면 ------------------------------------------------------------------


def _article(n: int) -> NewsArticle:
    return NewsArticle(
        id=f"n{n}", source=NewsSource.YONHAP, category=NewsCategory.MARKET, title=f"기사 {n}",
        url=f"https://example.com/{n}", published_at=datetime(2026, 12, 4, 9, n, tzinfo=KST),
    )


def _filing(n: int) -> Disclosure:
    return Disclosure(
        id=f"d{n}", source=NewsSource.DART, title=f"공시 {n}", url=f"u{n}", company="c",
        ticker="005930", published_at=datetime(2026, 12, 4, tzinfo=KST),
        rcept_no=f"2026120400000{n}",
    )


def test_first_batch_keeps_disclosures_that_sort_before_articles():
    # 공시는 00:00 KST 라 앞에 온다. 합쳐서 뒤 2건만 자르면 공시가 늘 잘렸다.
    items = [_filing(1), _filing(2), *(_article(n) for n in range(5))]
    picked = _first_batch(items, 2)
    assert [x.id for x in picked] == ["d1", "d2", "n3", "n4"]


def test_first_batch_limit_zero_shows_nothing():
    assert _first_batch([_filing(1), _article(1)], 0) == []


def test_watch_rejects_a_negative_limit():
    with pytest.raises(SystemExit, match="--limit"):
        main(["watch", "--once", "--limit", "-1"], out=io.StringIO())


# --- 네이버 1,099건 -------------------------------------------------------------------


def _naver_pool(request: httpx.Request) -> httpx.Response:
    start = int(request.url.params["start"])
    display = int(request.url.params["display"])
    items = [
        {
            "title": f"기사 {n}", "link": f"https://n.news.naver.com/a/{n}",
            "originallink": f"https://press.example/{n}", "description": "",
            "pubDate": "Thu, 26 Nov 2026 10:00:00 +0900",
        }
        for n in range(start, min(start + display, 1101))  # 결과 1,100건
    ]
    return httpx.Response(200, json={"total": 1100, "items": items})


async def test_naver_reaches_the_documented_1099_cap(httpx_mock):
    httpx_mock.add_callback(_naver_pool, url=NAVER_URL, is_reusable=True)
    async with NaverNewsScraper("cid", "cs") as naver:
        articles = await naver.search_news("코스피", limit=1099)
    assert len(articles) == 1099
    last = httpx_mock.get_requests()[-1].url.params
    assert (last["start"], last["display"]) == ("1000", "100")  # 1001 이 아니라 1000 으로 당긴다
