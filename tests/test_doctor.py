"""``krx-news doctor``: 키·네트워크·선택 설치를 한 번에 점검한다.

키 설정에서 막힌 사람이 처음 부르는 명령이다. 키 값은 절대 찍지 않고, 키가 없으면 그
사람의 OS 에 맞는 설정 명령을 보여 준다.
"""

from __future__ import annotations

import io
import re
import unicodedata

import pytest

from krx_news_client.doctor import key_setup_hint, run_doctor

LIST_URL = re.compile(r"https://opendart\.fss\.or\.kr/api/list\.json.*")
NAVER_URL = re.compile(r"https://openapi\.naver\.com/v1/search/news\.json.*")
YNA_URL = re.compile(r"https://www\.yna\.co\.kr/rss/[a-z]+\.xml")

ALL_KEYS = {
    "DART_API_KEY": "dart-secret-123",
    "NAVER_CLIENT_ID": "naver-id-456",
    "NAVER_CLIENT_SECRET": "naver-secret-789",
}


@pytest.fixture
def yonhap_ok(httpx_mock):
    from tests.conftest import FIXTURES

    httpx_mock.add_response(url=YNA_URL, content=(FIXTURES / "yonhap_market.xml").read_bytes())
    return httpx_mock


def _doctor(env, platform="linux") -> tuple[int, str]:
    out = io.StringIO()
    import asyncio

    code = asyncio.run(run_doctor(out, env=env, platform=platform))
    return code, out.getvalue()


def test_all_good(yonhap_ok):
    yonhap_ok.add_response(url=LIST_URL, json={"status": "013", "message": "no data"})
    yonhap_ok.add_response(url=NAVER_URL, json={"total": 1, "start": 1, "display": 1, "items": []})
    code, out = _doctor(ALL_KEYS)
    assert code == 0
    assert out.count("✓") >= 3
    for secret in ALL_KEYS.values():
        assert secret not in out  # 키 값은 화면에 남기지 않는다


def test_no_keys_is_not_a_failure_but_explains(yonhap_ok):
    code, out = _doctor({})
    assert code == 0
    assert "opendart.fss.or.kr" in out and "developers.naver.com" in out
    assert "export DART_API_KEY=" in out


def test_broken_dart_key_fails(yonhap_ok):
    yonhap_ok.add_response(
        url=LIST_URL, json={"status": "010", "message": "등록되지 않은 키입니다."}
    )
    code, out = _doctor({"DART_API_KEY": "wrong"})
    assert code == 1
    assert "✗" in out and "010" in out


def test_quota_exhausted_is_reported(yonhap_ok):
    yonhap_ok.add_response(url=LIST_URL, json={"status": "020", "message": "한도 초과"})
    code, out = _doctor({"DART_API_KEY": "k"})
    assert code == 1 and "한도" in out


def test_naver_401_fails(yonhap_ok):
    yonhap_ok.add_response(
        url=NAVER_URL, status_code=401,
        json={"errorCode": "024", "errorMessage": "Authentication failed"},
    )
    code, out = _doctor({k: v for k, v in ALL_KEYS.items() if k.startswith("NAVER")})
    assert code == 1 and "401" in out


def test_yonhap_down_fails(httpx_mock, monkeypatch):
    from krx_news_client.scrapers.base import BaseScraper

    monkeypatch.setattr(BaseScraper, "max_retries", 1)
    httpx_mock.add_response(url=YNA_URL, status_code=503)
    code, out = _doctor({})
    assert code == 1 and "✗" in out


def test_windows_hint_uses_powershell():
    hint = key_setup_hint(["DART_API_KEY"], platform="win32")
    assert '$env:DART_API_KEY="' in hint and "setx DART_API_KEY" in hint
    assert "export" not in hint


def test_unix_hint_uses_export():
    hint = key_setup_hint(["NAVER_CLIENT_ID", "NAVER_CLIENT_SECRET"], platform="darwin")
    assert "export NAVER_CLIENT_ID=" in hint and "export NAVER_CLIENT_SECRET=" in hint


def test_cli_doctor_subcommand(yonhap_ok, monkeypatch):
    from krx_news_client.cli import main

    for name in ALL_KEYS:
        monkeypatch.delenv(name, raising=False)
    out = io.StringIO()
    assert main(["doctor"], out=out) == 0
    assert "연합뉴스" in out.getvalue()


def test_columns_line_up_with_korean_names(yonhap_ok):
    # 한글은 터미널에서 2칸이다. 메시지가 같은 칸에서 시작해야 읽힌다.
    def width(text: str) -> int:
        return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)

    _, out = _doctor({})
    starts = [
        width(m.string[: m.start(2)])
        for line in out.splitlines()
        if (m := re.match(r"^[✓✗–] (.+?)\s{2,}(\S.*)$", line))
    ]
    assert len(starts) >= 5 and len(set(starts)) == 1, starts


def test_cli_survives_a_cp949_stdout(yonhap_ok, monkeypatch):
    # Windows 에서 `krx-news doctor > out.txt` 처럼 돌리면 stdout 이 cp949 다. ✓·✗·– 가
    # cp949 에 없어 UnicodeEncodeError 로 멈추면 안 된다.
    import sys

    from krx_news_client.cli import main

    for name in ALL_KEYS:
        monkeypatch.delenv(name, raising=False)
    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="cp949", errors="strict")
    monkeypatch.setattr(sys, "stdout", stream)
    assert main(["doctor"]) == 0
    stream.flush()
    assert "연합뉴스".encode("cp949") in raw.getvalue()


def _key_url(key: str) -> re.Pattern[str]:
    return re.compile(rf"https://opendart\.fss\.or\.kr/api/list\.json\?crtfc_key={key}&.*")


def test_every_backup_dart_key_is_checked(yonhap_ok):
    # 실제 호출은 키를 번갈아 쓴다. 예비 키 오타는 두 번에 한 번 실패하므로 따로 본다(#57).
    yonhap_ok.add_response(url=_key_url("good-key"), json={"status": "013", "message": "no data"})
    yonhap_ok.add_response(
        url=_key_url("typo-key"), json={"status": "010", "message": "등록되지 않은 키입니다."}
    )
    code, out = _doctor({"DART_API_KEY": "good-key", "DART_API_KEY_2": "typo-key"})
    assert code == 1
    assert re.search(r"✓ DART 키 1\s+DART_API_KEY 동작합니다", out)
    assert re.search(r"✗ DART 키 2\s+DART_API_KEY_2: DART 가 거절했습니다: .*010", out)
    assert "DART_API_KEY_2 값을 다시 확인하세요" in out
    assert "good-key" not in out and "typo-key" not in out  # 키 값은 찍지 않는다


def test_two_good_dart_keys_pass(yonhap_ok):
    yonhap_ok.add_response(
        url=LIST_URL, json={"status": "013", "message": "no data"}, is_reusable=True
    )
    code, out = _doctor({"DART_API_KEY": "a", "DART_API_KEY_3": "c"})
    assert code == 0
    assert "DART 키 1" in out and "DART 키 2" in out and "DART_API_KEY_3 동작합니다" in out
    assert len(yonhap_ok.get_requests(url=LIST_URL)) == 2
