"""``examples/`` 의 예제를 네트워크 없이 불러 핵심 로직을 실행한다.

``stock_alert`` 는 무한 루프라 그대로는 테스트가 안 된다. 한 주기(``check_once``)만 떼어
직접 만든 ``NewsArticle`` 로 돌린다. ``filings_to_csv`` 는 목 응답(``mocked_sources``)으로
``main()`` 을 그대로 돌린다. 라이브러리 API 가 바뀌면 예제가 깨진 걸 알게 한다.
"""

from __future__ import annotations

import codecs
import csv
import importlib.util
import io
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path
from types import ModuleType

import pytest

from krx_news_client import KST, Deduplicator, NewsArticle, NewsCategory, NewsSource

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
LIST_URL = re.compile(r"https://opendart\.fss\.or\.kr/api/list\.json.*")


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
        published_at=datetime(2026, 12, 6, 9, 0, tzinfo=KST),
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


def test_stock_alert_reports_every_matching_stock(stock_alert: ModuleType) -> None:
    both = _article(1, "외국인 순매수 상위", tickers=["005930", "000660"])
    names = [name for name, _ in stock_alert.check_once([both], Deduplicator())]
    assert names == ["삼성전자", "SK하이닉스"]


def test_stock_alert_check_once_ignores_unwatched(stock_alert: ModuleType) -> None:
    unrelated = [_article(1, "원·달러 환율 하락"), _article(2, "국고채 금리 혼조")]
    assert stock_alert.check_once(unrelated, Deduplicator()) == []


# --- filings_to_csv ------------------------------------------------------------


@pytest.fixture(scope="module")
def filings_to_csv() -> ModuleType:
    return _load("filings_to_csv")


def test_filings_to_csv_saves_excel_csv(
    filings_to_csv: ModuleType, mocked_sources, tmp_path, monkeypatch, capsys
) -> None:
    pytest.importorskip("pandas")
    monkeypatch.chdir(tmp_path)
    assert filings_to_csv.main(["삼성전자"]) == 0

    raw = (tmp_path / "삼성전자_공시.csv").read_bytes()
    assert raw.startswith(codecs.BOM_UTF8)  # BOM 이 없으면 엑셀이 cp949 로 읽어 한글이 깨진다
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    # 목 응답 세 건 중 [기재정정]·SK하이닉스는 빠진다
    assert [(r["company"], r["title"]) for r in rows] == [("삼성전자", "현금ㆍ현물배당결정")]

    out = capsys.readouterr().out
    assert "1건을 삼성전자_공시.csv" in out
    assert "1건  현금ㆍ현물배당결정" in out  # 제목에 자주 나온 말

    params = mocked_sources.get_requests(url=LIST_URL)[-1].url.params
    assert params["corp_code"] == "00126380"  # 회사명 → 그 회사만 검색
    assert params["bgn_de"] == (datetime.now(tz=KST) - timedelta(days=365)).strftime("%Y%m%d")


def test_filings_to_csv_without_key_points_to_doctor(
    filings_to_csv: ModuleType, httpx_mock, tmp_path, monkeypatch, capsys
) -> None:
    monkeypatch.delenv("DART_API_KEY", raising=False)
    monkeypatch.chdir(tmp_path)
    assert filings_to_csv.main(["삼성전자"]) == 1
    assert "krx-news doctor" in capsys.readouterr().out
    assert not list(tmp_path.iterdir())  # 파일을 만들지 않는다
    assert not httpx_mock.get_requests()


def test_filings_to_csv_title_words(filings_to_csv: ModuleType) -> None:
    counts = filings_to_csv.title_words([
        "주요사항보고서(자기주식취득결정)",
        "주요사항보고서(자기주식처분결정)",
        "분기보고서 (2026.09)",
        "임원ㆍ주요주주특정증권등소유상황보고서",
    ])
    assert counts.most_common(1) == [("주요사항보고서", 2)]
    assert counts["자기주식취득결정"] == counts["분기보고서"] == 1
    assert counts["임원ㆍ주요주주특정증권등소유상황보고서"] == 1  # ㆍ 에서는 나누지 않는다
    assert "2026.09" not in counts  # 글자 없는 조각은 세지 않는다
