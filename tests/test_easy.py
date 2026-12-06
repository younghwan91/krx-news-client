"""동기 함수(``get_news`` 등)를 목 응답으로 실행한다.

이 함수들은 ``async``·``await`` 를 모르는 사용자가 처음 만나는 입구다. 일반 스크립트와
이미 이벤트 루프가 도는 Jupyter 양쪽에서 같은 결과를 내야 한다.
"""

from __future__ import annotations

import pytest

from krx_news_client import (
    Disclosure,
    NewsArticle,
    get_disclosures,
    get_news,
    read_disclosure,
    search_news,
)


def test_get_news_without_await(mocked_sources):
    articles = get_news()
    assert articles and all(isinstance(a, NewsArticle) for a in articles)
    assert articles == sorted(articles, key=lambda a: a.published_at, reverse=True)


def test_get_news_filters_tickers_and_limits(mocked_sources):
    assert [a.tickers for a in get_news(tickers=["101000"])] == [["101000"]]
    assert len(get_news(limit=2)) == 2


def test_get_news_accepts_one_feed_name(mocked_sources):
    assert get_news("industry")
    with pytest.raises(ValueError, match="unknown Yonhap feed"):
        get_news("stocks")


async def test_get_news_inside_running_loop(mocked_sources):
    # Jupyter 셀은 이미 이벤트 루프 안이라 asyncio.run 이 RuntimeError 를 낸다.
    assert get_news(tickers=["101000"])


def test_get_disclosures_skips_corrections_by_default(mocked_sources):
    filings = get_disclosures(["005930"])
    assert [d.title for d in filings] == ["현금ㆍ현물배당결정"]
    assert all(isinstance(d, Disclosure) for d in filings)
    assert len(get_disclosures(["005930"], include_corrections=True)) == 2


def test_get_disclosures_keyword_and_all_tickers(mocked_sources):
    assert [d.company for d in get_disclosures(keyword="공급계약")] == ["SK하이닉스"]
    assert len(get_disclosures()) == 2


def test_get_disclosures_takes_api_key_argument(mocked_sources, monkeypatch):
    monkeypatch.delenv("DART_API_KEY")
    assert get_disclosures(["000660"], api_key="test-key")


def test_get_disclosures_without_key_explains_how_to_get_one(mocked_sources, monkeypatch):
    monkeypatch.delenv("DART_API_KEY")
    with pytest.raises(ValueError, match="opendart.fss.or.kr"):
        get_disclosures()


def test_read_disclosure_returns_text(mocked_sources):
    assert "배당 결정" in read_disclosure("20261125000002")


def test_search_news_with_limit(mocked_sources):
    news = search_news("삼성전자", tickers=["005930"], limit=3)
    assert len(news) == 3
    assert all(a.tickers[0] == "005930" for a in news)
