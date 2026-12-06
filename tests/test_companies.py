"""종목명 → 종목코드·DART 고유번호(``companies``)와 그걸 쓰는 공시 조회.

사람은 "삼성전자"라고 입력한다. 이름을 틀리게 풀면 엉뚱한 회사의 공시가 백테스트·알림에
들어가므로, 확신할 수 없으면 후보를 담아 ``ValueError`` 를 올린다.
"""

from __future__ import annotations

import io
import json
import re

import pytest

from krx_news_client import (
    Company,
    CompanyDirectory,
    DartAPIError,
    DartScraper,
    find_company,
    get_disclosures,
)
from krx_news_client.cli import main
from krx_news_client.companies import load_companies
from krx_news_client.queries import MAX_TICKERS_PER_COMPANY_SEARCH, recent_disclosures
from tests.conftest import CORP_CODE_URL, corp_code_zip

LIST_URL = re.compile(r"https://opendart\.fss\.or\.kr/api/list\.json.*")


@pytest.fixture
def directory() -> CompanyDirectory:
    return CompanyDirectory.from_corp_code_xml(corp_code_zip())


# --- DartScraper.fetch_companies --------------------------------------------


async def test_fetch_companies_keeps_listed_only(httpx_mock):
    httpx_mock.add_response(url=CORP_CODE_URL, content=corp_code_zip())
    async with DartScraper("k") as dart:
        companies = await dart.fetch_companies()
    assert {c.name for c in companies} >= {"삼성전자", "현대자동차"}
    assert "다코" not in {c.name for c in companies}  # 비상장
    samsung = next(c for c in companies if c.stock_code == "005930")
    assert samsung == Company(
        corp_code="00126380", name="삼성전자", eng_name="SAMSUNG ELECTRONICS CO,.LTD",
        stock_code="005930", modify_date="20260101",
    )


async def test_fetch_companies_raises_on_error_status(httpx_mock):
    httpx_mock.add_response(
        url=CORP_CODE_URL,
        content="<result><status>010</status><message>등록되지 않은 키</message></result>".encode(),
    )
    async with DartScraper("k") as dart:
        with pytest.raises(DartAPIError, match="010"):
            await dart.fetch_companies()


async def test_fetch_companies_rotates_key_on_quota(httpx_mock):
    httpx_mock.add_response(
        url=CORP_CODE_URL,
        content="<result><status>020</status><message>한도 초과</message></result>".encode(),
    )
    httpx_mock.add_response(url=CORP_CODE_URL, content=corp_code_zip())
    async with DartScraper(["k1", "k2"]) as dart:
        assert await dart.fetch_companies()
    keys = [r.url.params["crtfc_key"] for r in httpx_mock.get_requests()]
    assert keys == ["k1", "k2"]


# --- CompanyDirectory.resolve -------------------------------------------------


@pytest.mark.parametrize("query", ["삼성전자", " 삼성 전자 ", "005930", "A005930"])
def test_resolve_name_or_code(directory, query):
    assert directory.resolve(query).stock_code == "005930"


def test_resolve_ignores_latin_case(directory):
    assert directory.resolve("sk하이닉스").stock_code == "000660"


@pytest.mark.parametrize("name", ["SIMPAC", "simpac"])
def test_resolve_six_letter_latin_name_is_a_name(directory, name):
    # 종목코드는 숫자로 시작한다(0068Y0 같은 새 코드 포함). SIMPAC 은 회사명이다.
    assert directory.resolve(name).stock_code == "009160"


def test_resolve_same_name_picks_current_company(directory):
    # 옛 삼성물산(000830, 2015 합병)과 현재 삼성물산(028260)이 같은 이름이다.
    assert directory.resolve("삼성물산").stock_code == "028260"


def test_resolve_refuses_to_guess_between_equals(directory):
    with pytest.raises(ValueError, match="111110.*222220|222220.*111110"):
        directory.resolve("동명A")


def test_resolve_unknown_name_suggests_close_ones(directory):
    with pytest.raises(ValueError, match="현대자동차"):
        directory.resolve("현대차")


def test_resolve_code_missing_from_dart(directory):
    with pytest.raises(ValueError, match="ETF"):
        directory.resolve("069500")


@pytest.mark.parametrize("bad", ["12", "5930", ""])
def test_resolve_rejects_malformed_codes(directory, bad):
    with pytest.raises(ValueError):
        directory.resolve(bad)


# --- load_companies cache ----------------------------------------------------


async def test_load_companies_downloads_once_per_day(httpx_mock):
    httpx_mock.add_response(url=CORP_CODE_URL, content=corp_code_zip())
    async with DartScraper("k") as dart:
        first = await load_companies(dart)
        second = await load_companies(dart)
    assert first is second
    assert len(httpx_mock.get_requests(url=CORP_CODE_URL)) == 1


# --- recent_disclosures with names --------------------------------------------


def _rows():
    def row(no, corp, code, title):
        return {
            "corp_code": "00126380", "corp_name": corp, "stock_code": code, "corp_cls": "Y",
            "report_nm": title, "rcept_no": no, "rcept_dt": "20261126", "rm": "",
        }

    return [
        row("20261126000001", "삼성전자", "005930", "주요사항보고서(자기주식취득결정)"),
        row("20261126000002", "SK하이닉스", "000660", "단일판매ㆍ공급계약체결"),
    ]


@pytest.fixture
def dart_mock(httpx_mock, monkeypatch):
    monkeypatch.setenv("DART_API_KEY", "k")
    httpx_mock.add_response(
        url=CORP_CODE_URL, content=corp_code_zip(), is_reusable=True, is_optional=True
    )
    httpx_mock.add_response(
        url=LIST_URL,
        json={"status": "000", "message": "정상", "total_page": 1, "list": _rows()},
        is_reusable=True, is_optional=True,
    )
    return httpx_mock


async def test_recent_disclosures_by_name_searches_that_company(dart_mock):
    async with DartScraper("k") as dart:
        rows = await recent_disclosures(dart, tickers=["삼성전자"], days=30)
    assert [d.ticker for d in rows] == ["005930"]
    params = dart_mock.get_requests(url=LIST_URL)[-1].url.params
    assert params["corp_code"] == "00126380"


async def test_recent_disclosures_whole_market_still_capped(dart_mock):
    async with DartScraper("k") as dart:
        with pytest.raises(ValueError, match="7"):
            await recent_disclosures(dart, days=30)


async def test_many_tickers_scan_the_market_instead(dart_mock):
    codes = [f"{n:06d}" for n in range(MAX_TICKERS_PER_COMPANY_SEARCH)] + ["005930"]
    async with DartScraper("k") as dart:
        rows = await recent_disclosures(dart, tickers=codes)
        with pytest.raises(ValueError, match="7"):
            await recent_disclosures(dart, tickers=codes, days=30)
    assert [d.ticker for d in rows] == ["005930"]
    assert "corp_code" not in dart_mock.get_requests(url=LIST_URL)[-1].url.params
    assert not dart_mock.get_requests(url=CORP_CODE_URL)  # 6자리 코드만이면 목록이 필요 없다


async def test_unknown_name_fails_before_listing(dart_mock):
    async with DartScraper("k") as dart:
        with pytest.raises(ValueError, match="현대자동차"):
            await recent_disclosures(dart, tickers=["현대차"])
    assert not dart_mock.get_requests(url=LIST_URL)


# --- easy · CLI ---------------------------------------------------------------


def test_find_company(dart_mock):
    assert find_company("현대자동차").stock_code == "005380"


def test_get_disclosures_by_name(dart_mock):
    assert [d.company for d in get_disclosures(["삼성전자"], days=90)] == ["삼성전자"]


def test_cli_dart_by_name(dart_mock):
    out = io.StringIO()
    assert main(["dart", "-t", "삼성전자", "--json"], out=out) == 0
    assert [r["ticker"] for r in json.loads(out.getvalue())] == ["005930"]


def test_cli_news_name_without_key_explains(monkeypatch, capsys):
    monkeypatch.delenv("DART_API_KEY", raising=False)
    assert main(["news", "-t", "삼성전자"], out=io.StringIO()) == 2
    err = capsys.readouterr().err
    assert "DART_API_KEY" in err and "005930" in err
