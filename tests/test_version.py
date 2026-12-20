"""버전 문자열이 나오는 네 곳: ``krx-news --version``·``krx-news-client-mcp --version``·
``doctor`` 머리줄·MCP 서버 메타데이터. 모두 설치된 패키지 메타데이터에서 읽는다."""

from __future__ import annotations

import asyncio
import importlib.metadata
import io

import pytest

from krx_news_client import DartScraper
from krx_news_client.cli import main
from krx_news_client.doctor import run_doctor
from krx_news_client.mcp_server import build_server
from krx_news_client.mcp_server import main as mcp_main

INSTALLED = importlib.metadata.version("krx-news-client")


@pytest.fixture(params=["installed", "source-tree"])
def expected(request, monkeypatch) -> str:
    """설치된 버전, 또는 메타데이터가 없을 때(소스 트리에서 바로 실행)의 ``0+unknown``."""
    if request.param == "installed":
        return INSTALLED

    def missing(name: str) -> str:
        raise importlib.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(importlib.metadata, "version", missing)
    return "0+unknown"


def test_cli_version(expected, capsys):
    with pytest.raises(SystemExit) as stop:
        main(["--version"])
    assert stop.value.code == 0
    assert capsys.readouterr().out == f"krx-news {expected}\n"


def test_mcp_entry_point_version(expected, capsys):
    assert mcp_main(["--version"]) == 0
    assert capsys.readouterr().out == f"krx-news-client-mcp {expected}\n"


def test_mcp_server_metadata_version(expected):
    pytest.importorskip("mcp")
    assert build_server(lambda: DartScraper("k")).version == expected


def test_doctor_header_version(expected, mocked_sources):
    out = io.StringIO()
    asyncio.run(run_doctor(out, env={}, platform="linux"))
    assert out.getvalue().startswith(f"krx-news doctor -- krx-news-client {expected}, Python ")
