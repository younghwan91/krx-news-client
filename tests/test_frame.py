"""``to_dataframe`` 와 CLI ``--csv``.

퀀트 사용자 대부분은 pandas 에서 일한다. 시각은 KST tz 를 그대로 가져가야 한다 --
naive 로 바뀌면 DB 에서 9시간 밀린다(86cc785 전례).
"""

from __future__ import annotations

import csv
import io
import json
import sys
from datetime import UTC, datetime

import pytest

from krx_news_client import (
    KST,
    Company,
    Disclosure,
    NewsArticle,
    NewsCategory,
    NewsSource,
    to_dataframe,
)
from krx_news_client.cli import main

pd = pytest.importorskip("pandas")


def _filing(no: str = "20261204000387") -> Disclosure:
    return Disclosure(
        id=f"dart:{no}", source=NewsSource.DART, title="주요사항보고서(자기주식처분결정)",
        url=f"https://dart.fss.or.kr/dsaf001/main.do?rcept_no={no}", company="인텔리안테크",
        ticker="009300", published_at=datetime(2026, 12, 4, tzinfo=KST), rcept_no=no,
    )


def _article() -> NewsArticle:
    return NewsArticle(
        id="yonhap:1", source=NewsSource.YONHAP, category=NewsCategory.MARKET,
        title="삼전닉스 급등", url="https://www.yna.co.kr/view/AKR1",
        tickers=["005930", "000660"], published_at=datetime(2026, 12, 4, 15, 55, tzinfo=KST),
    )


def test_disclosures_frame_leads_with_readable_columns():
    df = to_dataframe([_filing()])
    assert list(df.columns[:6]) == ["published_at", "source", "company", "ticker", "title", "url"]
    assert {"rcept_no", "is_correction", "corp_cls"} <= set(df.columns)
    assert df.loc[0, "source"] == "dart" and type(df.loc[0, "source"]) is str


def test_timestamps_stay_kst_aware():
    df = to_dataframe([_filing()])
    stamp = df.loc[0, "published_at"]
    assert stamp.tzinfo is not None
    assert stamp.to_pydatetime() == datetime(2026, 12, 4, tzinfo=KST)
    assert stamp.utcoffset().total_seconds() == 9 * 3600


def test_news_and_filings_share_one_frame():
    df = to_dataframe([_article(), _filing()])
    assert list(df["source"]) == ["yonhap", "dart"]  # 넣은 순서 그대로
    assert df.loc[0, "tickers"] == ["005930", "000660"]
    assert pd.isna(df.loc[0, "rcept_no"]) and pd.isna(df.loc[1, "tickers"])


def test_empty_input_keeps_common_columns():
    df = to_dataframe([])
    assert df.empty and {"published_at", "source", "title", "url"} <= set(df.columns)
    assert df["published_at"].dtype == to_dataframe([_filing()])["published_at"].dtype
    assert list(df["published_at"].dt.date) == []


def test_reloaded_and_foreign_times_stay_one_datetime_column():
    fresh, article = _filing(), _article()
    reloaded = Disclosure.model_validate_json(fresh.model_dump_json())
    utc = NewsArticle(**{**article.model_dump(), "published_at": datetime(2026, 12, 4, tzinfo=UTC)})
    df = to_dataframe([fresh, reloaded, utc])
    assert list(df["published_at"].dt.hour) == [0, 0, 9]  # object 열이면 .dt 가 실패한다


def test_csv_reads_back_with_the_documented_options(tmp_path):
    path = tmp_path / "x.csv"
    to_dataframe([_filing()]).to_csv(path, index=False, encoding="utf-8-sig")
    codes = {"ticker": str, "corp_code": str, "rcept_no": str}
    df = pd.read_csv(path, dtype=codes, parse_dates=["published_at"])
    assert df.loc[0, "ticker"] == "009300" and df.loc[0, "rcept_no"] == "20261204000387"
    assert df["published_at"].dt.hour.tolist() == [0]


def test_companies_frame():
    company = Company(corp_code="00126380", name="삼성전자", stock_code="005930")
    df = to_dataframe([company])
    assert df.loc[0, "stock_code"] == "005930" and df.loc[0, "name"] == "삼성전자"


def test_missing_pandas_says_how_to_install(monkeypatch):
    monkeypatch.setitem(sys.modules, "pandas", None)
    with pytest.raises(ImportError, match=r"krx-news-client\[pandas\]"):
        to_dataframe([_filing()])


# --- CLI --csv ---------------------------------------------------------------


def test_cli_news_csv_opens_in_excel(mocked_sources, tmp_path):
    path = tmp_path / "news.csv"
    out = io.StringIO()
    assert main(["news", "-t", "101000", "--csv", str(path)], out=out) == 0
    raw = path.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")  # BOM: 한글 엑셀이 UTF-8 로 연다
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    assert len(rows) == 1 and rows[0]["tickers"] == "101000"
    assert "KS인더스트리" in rows[0]["title"]
    assert str(path) in out.getvalue()


def test_cli_dart_csv(mocked_sources, tmp_path):
    path = tmp_path / "dart.csv"
    assert main(["dart", "-t", "삼성전자", "--csv", str(path)], out=io.StringIO()) == 0
    rows = list(csv.DictReader(io.StringIO(path.read_text(encoding="utf-8-sig"))))
    assert [r["ticker"] for r in rows] == ["005930"]
    assert rows[0]["rcept_no"] == "20261125000002"


def test_cli_json_and_csv_together_is_an_error(tmp_path):
    with pytest.raises(SystemExit):
        main(["news", "--json", "--csv", str(tmp_path / "x.csv")], out=io.StringIO())


def test_cli_search_has_no_csv(tmp_path):
    # 네이버 약관이 결과 저장을 금한다 -- 파일로 저장하는 길을 열지 않는다.
    with pytest.raises(SystemExit):
        main(["search", "삼성전자", "--csv", str(tmp_path / "x.csv")], out=io.StringIO())


def test_cli_csv_saves_everything_unless_limit_given(mocked_sources, tmp_path, monkeypatch):
    # 화면 출력은 기본 30건이지만, 파일로 1년치를 저장하려는 사람은 전부를 기대한다.
    import krx_news_client.cli as cli

    monkeypatch.setattr(cli, "DEFAULT_LIMITS", {**cli.DEFAULT_LIMITS, "dart": 1})
    path = tmp_path / "all.csv"
    main(["dart", "--corrections", "--csv", str(path)], out=io.StringIO())
    assert len(list(csv.DictReader(path.open(encoding="utf-8-sig")))) == 3
    main(["dart", "--corrections", "--csv", str(path), "-n", "2"], out=io.StringIO())
    assert len(list(csv.DictReader(path.open(encoding="utf-8-sig")))) == 2
    out = io.StringIO()
    main(["dart", "--corrections", "--json"], out=out)
    assert len(json.loads(out.getvalue())) == 1
