"""키가 로그·다른 호스트로 새지 않는지, 원격 글이 터미널을 조작하지 못하는지."""

from __future__ import annotations

import io
import logging
import re
import subprocess
from datetime import datetime
from pathlib import Path

import pytest

from krx_news_client import (
    KST,
    DartScraper,
    Disclosure,
    NaverAPIError,
    NaverNewsScraper,
    NewsArticle,
    NewsCategory,
    NewsSource,
    cli,
)
from krx_news_client.scrapers.base import BaseScraper, make_article_id

ROOT = Path(__file__).resolve().parent.parent
SECRET = "FAKESECRET"


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr(NaverNewsScraper, "min_delay", 0)
    monkeypatch.setattr(NaverNewsScraper, "max_delay", 0)
    monkeypatch.setattr(BaseScraper, "max_retries", 1)


async def test_naver_secret_with_newline_is_trimmed(httpx_mock, caplog):
    caplog.set_level(logging.DEBUG)
    httpx_mock.add_response(json={"items": []})
    async with NaverNewsScraper("id\n", f" {SECRET}\r\n") as naver:
        await naver.search_news_page("증시")
    assert httpx_mock.get_request().headers["X-Naver-Client-Secret"] == SECRET
    assert SECRET not in caplog.text


@pytest.mark.parametrize("bad", [f"{SECRET}\nx", f"{SECRET}한글"])
def test_unsendable_naver_secret_is_rejected_without_showing_it(bad):
    with pytest.raises(ValueError, match="NAVER_CLIENT_SECRET") as caught:
        NaverNewsScraper("id", bad)
    assert SECRET not in str(caught.value)


async def test_naver_keys_do_not_follow_a_redirect(httpx_mock):
    httpx_mock.add_response(
        url=re.compile(r"https://openapi\.naver\.com/.*"), status_code=302,
        headers={"location": "http://other.example/x"},
    )
    async with NaverNewsScraper("id", SECRET) as naver:
        with pytest.raises(NaverAPIError):
            await naver.search_news_page("증시")
    assert {r.url.host for r in httpx_mock.get_requests()} == {"openapi.naver.com"}


def test_dart_keys_are_trimmed():
    assert DartScraper(["k1\n", "  ", " k2"]).api_keys == ["k1", "k2"]


def test_article_id_value_is_stable():
    # 소비자 DB 의 중복 제거 키다. 해시 호출을 바꿔도 값은 그대로여야 한다.
    assert make_article_id("dart", "https://example.com/1") == "dart:d1b6b50e8a83"


# --- 터미널 제어 문자 ---------------------------------------------------------------

EVIL = "\x1b]0;PWN\x07\x1b[2J\x9b2J"


def test_screen_lines_drop_control_characters():
    now = datetime.now(tz=KST)
    article = NewsArticle(
        id="1", source=NewsSource.YONHAP, category=NewsCategory.MARKET, url="https://u/1" + EVIL,
        title=f"급등{EVIL}\n가짜 줄", published_at=now,
    )
    filing = Disclosure(
        id="2", source=NewsSource.DART, title=f"배당{EVIL}", url="https://u/2",
        company=f"삼성{EVIL}전자", ticker="005930", published_at=now,
    )
    style = cli._Style(io.StringIO())
    lines = cli._article_line(article, style) + "\n" + cli._disclosure_line(filing, style)
    assert not re.search(r"[\x00-\x09\x0b-\x1f\x7f-\x9f]", lines)
    assert len(lines.splitlines()) == 4  # 제목의 줄바꿈으로 가짜 줄을 만들 수 없다
    assert "급등" in lines and "005930" in lines


def test_doc_output_keeps_lines_but_not_escapes(monkeypatch):
    async def text(*_args, **_kwargs):
        return f"첫 줄\n둘째\t칸{EVIL}"

    monkeypatch.setenv("DART_API_KEY", "k")
    monkeypatch.setattr(cli, "disclosure_text", text)
    out = io.StringIO()
    assert cli.main(["doc", "20261204000001"], out=out) == 0
    assert out.getvalue().startswith("첫 줄\n둘째\t칸]0;PWN")
    assert "\x1b" not in out.getvalue() and "\x9b" not in out.getvalue()


# --- 레포 위생 -------------------------------------------------------------------


@pytest.mark.skipif(not (ROOT / ".git").exists(), reason="git 체크아웃이 아니다")
def test_env_variants_are_ignored():
    names = [".env", ".env.local", ".env.production"]
    done = subprocess.run(
        ["git", "check-ignore", "--no-index", *names, ".env.example"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
    )
    assert done.stdout.split() == names


def test_publish_workflow_pins_actions_and_isolates_the_pypi_identity():
    text = (ROOT / ".github/workflows/publish.yml").read_text(encoding="utf-8")
    uses = re.findall(r"uses: \S+@(\S+)", text)
    assert uses and all(re.fullmatch(r"[0-9a-f]{40}", ref) for ref in uses)
    build, publish = text.split("\n  publish:\n")
    assert "id-token: write" not in build and "id-token: write" in publish
    assert "run:" not in publish  # 신원을 쥔 잡에서는 아무 코드도 돌리지 않는다
