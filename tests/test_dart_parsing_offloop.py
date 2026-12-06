"""회사 목록·공시 원문 파싱이 이벤트 루프 밖에서 돌고, 원문 zip 크기에 상한이 있는지(#59)."""

from __future__ import annotations

import io
import threading
import zipfile

import pytest

import krx_news_client.scrapers.dart as dart_module
from krx_news_client import DartScraper
from krx_news_client.scrapers.dart import DartAPIError, parse_corp_code_xml
from tests.conftest import CORP_CODE_URL, CORP_ROWS, corp_code_zip


def _xml_from_zip(content: bytes) -> bytes:
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        return archive.read(archive.namelist()[0])


def test_streaming_parse_keeps_listed_companies_in_order():
    companies = parse_corp_code_xml(corp_code_zip())
    listed = [row for row in CORP_ROWS if row[3].strip()]  # 다코(종목코드 공백)는 빠진다
    assert [(c.corp_code, c.name, c.stock_code) for c in companies] == [
        (corp, name, code) for corp, name, _, code, _ in listed
    ]
    assert companies[0].eng_name == "SAMSUNG ELECTRONICS CO,.LTD"
    assert companies[0].modify_date == "20260101"


def test_zip_and_plain_xml_give_the_same_result():
    content = corp_code_zip()
    assert parse_corp_code_xml(content) == parse_corp_code_xml(_xml_from_zip(content))


def test_entities_are_not_expanded():
    xml = (
        b'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY x "EXPANDED">]>'
        b"<result><list><corp_code>1</corp_code><corp_name>&x;</corp_name>"
        b"<stock_code>005930</stock_code></list></result>"
    )
    [company] = parse_corp_code_xml(xml)
    assert "EXPANDED" not in company.name


async def test_company_list_is_parsed_off_the_event_loop(httpx_mock, monkeypatch):
    httpx_mock.add_response(url=CORP_CODE_URL, content=corp_code_zip())
    threads: list[int] = []
    original = dart_module.parse_corp_code_xml

    def spy(content: bytes):
        threads.append(threading.get_ident())
        return original(content)

    monkeypatch.setattr(dart_module, "parse_corp_code_xml", spy)
    async with DartScraper("k") as dart:
        companies = await dart.fetch_companies()
    assert companies and threads and threads[0] != threading.get_ident()


async def test_document_is_parsed_off_the_event_loop(httpx_mock, monkeypatch):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("a.xml", "<html><body><p>본문</p></body></html>".encode())
    httpx_mock.add_response(content=buffer.getvalue())
    threads: list[int] = []
    original = dart_module._html_to_text

    def spy(markup: str) -> str:
        threads.append(threading.get_ident())
        return original(markup)

    monkeypatch.setattr(dart_module, "_html_to_text", spy)
    async with DartScraper("k") as dart:
        [doc] = await dart.fetch_document("20261204000001")
    assert doc.text == "본문"
    assert threads and threads[0] != threading.get_ident()


async def test_document_over_the_size_limit_is_refused(httpx_mock, monkeypatch):
    monkeypatch.setattr(dart_module, "MAX_DOCUMENT_BYTES", 1_000)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("big.xml", "<p>" + "가" * 2_000 + "</p>")  # 잘 압축되지만 풀면 크다
    httpx_mock.add_response(content=buffer.getvalue())
    async with DartScraper("k") as dart:
        with pytest.raises(DartAPIError, match="over the 1,000-byte limit"):
            await dart.fetch_document("20261204000001")
