"""``tickers`` 에 문자열 하나를 넘겨도 글자 단위로 쪼개지지 않는지(#53)."""

from __future__ import annotations

import pytest

from krx_news_client import NaverNewsScraper, get_disclosures, get_news, search_news
from krx_news_client.scrapers.toss import is_stock_code, ticker_list


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, []),
        ("005930", ["005930"]),
        (["005930", "000660"], ["005930", "000660"]),
        (("삼성전자",), ["삼성전자"]),
        ([], []),
    ],
)
def test_ticker_list_wraps_a_single_string(value, expected):
    assert ticker_list(value) == expected


@pytest.mark.parametrize(
    ("value", "ok"),
    [("005930", True), ("A101000", True), ("0068Y0", True), ("5930", False), ("삼성전자", False)],
)
def test_is_stock_code(value, ok):
    assert is_stock_code(value) is ok


def test_get_news_accepts_one_string_ticker(mocked_sources):
    assert [a.tickers for a in get_news(tickers="101000")] == [["101000"]]


def test_get_news_normalizes_a_prefix(mocked_sources):
    assert [a.tickers for a in get_news(tickers=["A101000"])] == [["101000"]]


@pytest.mark.parametrize("bad", ["5930", "삼성전자", ""])
def test_get_news_rejects_non_codes_before_any_request(httpx_mock, bad):
    with pytest.raises(ValueError):
        get_news(tickers=[bad])
    assert httpx_mock.get_requests() == []  # 조용한 0건 대신 요청 전에 오류


def test_get_disclosures_accepts_one_string_ticker(mocked_sources):
    filings = get_disclosures("005930")
    assert filings and {d.ticker for d in filings} == {"005930"}


def test_search_news_attaches_the_whole_code(mocked_sources):
    news = search_news("삼성전자", tickers="005930", limit=3)
    assert news and all(a.tickers[0] == "005930" for a in news)
    assert all("0" not in a.tickers for a in news)  # ['0','0','5','9','3','0'] 가 아니다


async def test_naver_scraper_rejects_names_as_tickers(httpx_mock):
    async with NaverNewsScraper("id", "secret") as naver:
        with pytest.raises(ValueError, match="6-character"):
            await naver.search_news("삼성전자", tickers=["삼성전자"])
    assert httpx_mock.get_requests() == []
