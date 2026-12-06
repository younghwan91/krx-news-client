"""``--csv`` 가 수식으로 읽힐 셀을 그대로 쓰지 않는지(#54, OWASP CSV Injection)."""

from __future__ import annotations

import csv
import io

import pytest

from krx_news_client.cli import _csv_cell, _write_csv


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ('=HYPERLINK("http://example.com","클릭")', '\'=HYPERLINK("http://example.com","클릭")'),
        ("-3% 급락", "'-3% 급락"),
        ("+15% 상한가", "'+15% 상한가"),
        ("@SUM(A1:A2)", "'@SUM(A1:A2)"),
        ("\t=1+1", "'\t=1+1"),
        ("삼성전자 -3%", "삼성전자 -3%"),  # 중간의 - 는 그대로
        ("", ""),
        (False, False),  # is_correction 같은 bool 은 그대로
        (3, 3),
        (None, None),
        (["005930", "000660"], "005930 000660"),
    ],
)
def test_csv_cell(value, expected):
    assert _csv_cell(value) == expected


def test_write_csv_escapes_formula_cells(tmp_path):
    path = tmp_path / "news.csv"
    rows = [{
        "title": '=HYPERLINK("http://example.com")',
        "summary": "-3% 급락",
        "tickers": ["005930"],
        "is_correction": False,
    }]
    _write_csv(rows, ["title", "summary", "tickers", "is_correction"], str(path), io.StringIO())

    (row,) = csv.DictReader(io.StringIO(path.read_text(encoding="utf-8-sig")))
    assert row["title"].startswith("'=")
    assert row["summary"] == "'-3% 급락"
    assert row["tickers"] == "005930"
    assert row["is_correction"] == "False"
