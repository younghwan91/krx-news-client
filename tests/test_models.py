from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from krx_news_client.models.schemas import (
    KST,
    Disclosure,
    NewsArticle,
    NewsCategory,
    NewsSource,
)


class TestNewsArticle:
    def test_create_article(self):
        article = NewsArticle(
            id="toss:abc123",
            source=NewsSource.TOSS,
            category=NewsCategory.MARKET,
            title="삼성전자 실적 발표",
            url="https://example.com/article/1",
            content="삼성전자가 분기 실적을 발표했습니다.",
            tickers=["005930"],
            published_at=datetime(2024, 1, 15, 9, 0, tzinfo=KST),
        )
        assert article.source == NewsSource.TOSS
        assert article.tickers == ["005930"]
        assert "삼성전자" in article.title

    def test_article_defaults(self):
        article = NewsArticle(
            id="test:1",
            source=NewsSource.DART,
            category=NewsCategory.DISCLOSURE,
            title="Test",
            url="https://example.com",
            published_at=datetime.now(tz=KST),
        )
        assert article.content == ""
        assert article.tickers == []
        assert article.author == ""

    def test_article_serialization(self):
        article = NewsArticle(
            id="test:1",
            source=NewsSource.TOSS,
            category=NewsCategory.STOCK,
            title="테스트 기사",
            url="https://example.com",
            published_at=datetime(2024, 1, 1, tzinfo=KST),
        )
        json_str = article.model_dump_json()
        restored = NewsArticle.model_validate_json(json_str)
        assert restored.title == article.title
        assert restored.source == article.source


class TestDisclosure:
    def test_create_disclosure(self):
        disc = Disclosure(
            id="dart:xyz789",
            source=NewsSource.DART,
            title="주요사항보고서",
            url="https://dart.fss.or.kr/disclosure/1",
            company="삼성전자",
            ticker="005930",
            disclosure_type="주요사항보고서",
            published_at=datetime(2024, 1, 15, tzinfo=KST),
        )
        assert disc.ticker == "005930"
        assert disc.company == "삼성전자"


class TestTimes:
    """시각은 언제나 KST 다. tz 없는 값은 9시간 밀림(86cc785)의 원인이라 받지 않는다."""

    @staticmethod
    def _filing(**times) -> Disclosure:
        return Disclosure(
            id="1", source=NewsSource.DART, title="t", url="u", company="c", ticker="005930",
            **{"published_at": datetime(2026, 12, 4, tzinfo=KST), **times},
        )

    @pytest.mark.parametrize("field", ["published_at", "collected_at"])
    @pytest.mark.parametrize("value", [datetime(2026, 12, 4), "2026-12-04T09:00:00"])
    def test_naive_time_is_rejected(self, field, value):
        with pytest.raises(ValidationError, match=field):
            self._filing(**{field: value})

    def test_other_timezones_become_kst_at_the_same_instant(self):
        moment = datetime(2026, 12, 3, 15, 0, tzinfo=UTC)
        filing = self._filing(published_at=moment)
        assert filing.published_at == moment
        assert filing.published_at.utcoffset() == timedelta(hours=9)
        assert filing.published_at.date().isoformat() == "2026-12-04"

    def test_json_round_trip_keeps_kst(self):
        filing = self._filing()
        restored = Disclosure.model_validate_json(filing.model_dump_json())
        assert restored == filing and restored.published_at.tzinfo is KST
