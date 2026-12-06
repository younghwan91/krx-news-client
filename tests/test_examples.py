"""``examples/`` 의 예제를 네트워크 없이 불러 핵심 로직을 실행한다.

예제는 무한 루프라 그대로는 테스트가 안 된다. 한 주기(``check_once``)만 떼어
직접 만든 ``NewsArticle`` 로 돌려, 라이브러리 API 가 바뀌면 예제가 깨진 걸 알게 한다.
"""

from __future__ import annotations

import importlib.util
import sys
from datetime import datetime
from pathlib import Path
from types import ModuleType

import pytest

from krx_news_client import Deduplicator, NewsArticle, NewsCategory, NewsSource

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"example_{name}", EXAMPLES / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # @dataclass 가 모듈을 sys.modules 에서 찾는다
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def stock_alert() -> ModuleType:
    return _load("stock_alert")


def _article(n: int, title: str, tickers: list[str] | None = None) -> NewsArticle:
    return NewsArticle(
        id=f"yonhap:{n}",
        source=NewsSource.YONHAP,
        category=NewsCategory.MARKET,
        title=title,
        url=f"https://example.com/{n}",
        tickers=tickers or [],
        published_at=datetime(2026, 12, 6, 9, 0),
    )


def test_stock_alert_check_once_alerts_matches_once(stock_alert: ModuleType) -> None:
    articles = [
        _article(1, "삼성전자, 4분기 영업이익 개선 전망"),
        _article(2, "코스피 보합 마감"),  # 관심 종목과 무관
        _article(3, "외국인 순매수 상위", tickers=["000660"]),  # 제목 대신 티커로 매칭
    ]
    dedup: Deduplicator[NewsArticle] = Deduplicator()

    first = stock_alert.check_once(articles, dedup)
    assert [(name, a.id) for name, a in first] == [
        ("삼성전자", "yonhap:1"),
        ("SK하이닉스", "yonhap:3"),
    ]

    # 다음 주기에 같은 스냅샷이 다시 와도 알리지 않는다
    assert stock_alert.check_once(articles, dedup) == []

    # 새 기사만 알린다
    new = _article(4, "현대차 전기차 판매 증가")
    second = stock_alert.check_once([*articles, new], dedup)
    assert [(name, a.id) for name, a in second] == [("현대차", "yonhap:4")]


def test_stock_alert_check_once_ignores_unwatched(stock_alert: ModuleType) -> None:
    unrelated = [_article(1, "원·달러 환율 하락"), _article(2, "국고채 금리 혼조")]
    assert stock_alert.check_once(unrelated, Deduplicator()) == []
