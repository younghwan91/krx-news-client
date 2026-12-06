"""``krx-news doctor``: 키·네트워크·선택 설치를 한 번에 점검한다.

키 설정에서 막힌 사람이 처음 부르는 명령이다. 키 값은 찍지 않는다. 키가 없으면 그 사람의
OS 에 맞는 설정 명령(Windows 는 PowerShell)을 보여 준다.

실패로 치는 것은 "켜 두었는데 동작하지 않는 것"뿐이다(종료 코드 1). 키가 없는 것은 선택이라
안내만 하고 0 을 돌려준다.
"""

from __future__ import annotations

import importlib.util
import os
import platform as platform_module
import sys
import unicodedata
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import TextIO

from krx_news_client.models.schemas import KST
from krx_news_client.scrapers.dart import DartAPIError, DartQuotaExceededError, DartScraper
from krx_news_client.scrapers.naver import NaverAPIError, NaverNewsScraper
from krx_news_client.scrapers.yonhap import YonhapScraper

DART_SIGNUP = "https://opendart.fss.or.kr/ (회원가입 → 인증키 신청, 무료)"
NAVER_SIGNUP = 'https://developers.naver.com/apps/#/register ("검색" API 선택, 무료)'

OK, FAIL, SKIP = "✓", "✗", "–"


def key_setup_hint(names: Sequence[str], *, platform: str | None = None) -> str:
    """환경변수를 넣는 명령. Windows 는 PowerShell, 그 밖은 셸 ``export``."""
    platform = platform or sys.platform
    if platform.startswith("win"):
        now = "; ".join(f'$env:{n}="발급받은값"' for n in names)
        keep = "; ".join(f'setx {n} "발급받은값"' for n in names)
        return (
            f"PowerShell 지금 창에서만: {now}\n"
            f"계속 쓰려면(새 창부터 적용): {keep}"
        )
    now = "; ".join(f"export {n}=발급받은값" for n in names)
    return f"{now}\n계속 쓰려면 같은 줄을 ~/.zshrc 나 ~/.bashrc 에 넣으세요."


def _version() -> str:
    from krx_news_client.cli import _version as cli_version

    return cli_version()


def _pad(text: str, width: int) -> str:
    """터미널 폭 기준으로 채운다(한글은 2칸)."""
    used = sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in text)
    return text + " " * max(1, width - used)


class _Report:
    def __init__(self, out: TextIO) -> None:
        self.out = out
        self.failed = False

    def line(self, mark: str, name: str, message: str, hint: str = "") -> None:
        if mark == FAIL:
            self.failed = True
        print(f"{mark} {_pad(name, 16)}{message}", file=self.out)
        for row in hint.splitlines():
            print(f"    {row}", file=self.out)


async def _check_yonhap(report: _Report) -> None:
    try:
        async with YonhapScraper() as yna:
            articles = await yna.fetch_feed("market")
    except Exception as e:  # noqa: BLE001 -- 무엇이든 한 줄로 보여 준다
        report.line(FAIL, "연합뉴스 RSS", f"받지 못했습니다: {e}", "네트워크·방화벽을 확인하세요.")
        return
    report.line(OK, "연합뉴스 RSS", f"마켓+ 기사 {len(articles)}건 (키 없음)")


async def _check_dart(report: _Report, env: Mapping[str, str], platform: str) -> None:
    try:
        dart = DartScraper.from_env(env=env)
    except ValueError:
        report.line(
            SKIP, "DART 키", "설정 안 됨 (공시·원문·회사명 검색에 필요)",
            f"발급: {DART_SIGNUP}\n" + key_setup_hint(["DART_API_KEY"], platform=platform),
        )
        return
    today = datetime.now(tz=KST).strftime("%Y%m%d")
    try:
        async with dart:
            await dart.search_disclosures(bgn_de=today, end_de=today, page_count=1)
    except DartQuotaExceededError as e:
        report.line(FAIL, "DART 키", f"오늘 호출 한도(키당 2만 건)를 다 썼습니다: {e}",
                    "내일 다시 쓰거나 DART_API_KEY_2 에 두 번째 키를 넣으세요.")
        return
    except DartAPIError as e:
        report.line(FAIL, "DART 키", f"DART 가 거절했습니다: {e}",
                    f"키를 다시 확인하세요: {DART_SIGNUP}")
        return
    except Exception as e:  # noqa: BLE001
        report.line(FAIL, "DART 키", f"DART 에 닿지 못했습니다: {e}")
        return
    report.line(OK, "DART 키", f"동작합니다 (키 {len(dart.api_keys)}개)")


async def _check_naver(report: _Report, env: Mapping[str, str], platform: str) -> None:
    names = ["NAVER_CLIENT_ID", "NAVER_CLIENT_SECRET"]
    if not all(str(env.get(n) or "").strip() for n in names):
        report.line(
            SKIP, "네이버 검색 키", "설정 안 됨 (krx-news search·search_news 에 필요)",
            f"발급: {NAVER_SIGNUP}\n" + key_setup_hint(names, platform=platform),
        )
        return
    try:
        async with NaverNewsScraper.from_env(env=env) as naver:
            await naver.search_news_page("증시", display=1)
    except NaverAPIError as e:
        report.line(FAIL, "네이버 검색 키", f"네이버가 거절했습니다: {e}")
        return
    except Exception as e:  # noqa: BLE001
        report.line(FAIL, "네이버 검색 키", f"네이버에 닿지 못했습니다: {e}")
        return
    report.line(OK, "네이버 검색 키", "동작합니다")


def _check_extras(report: _Report) -> None:
    for module, extra, purpose in (
        ("pandas", "pandas", "to_dataframe"),
        ("mcp", "mcp", "AI 에이전트용 MCP 서버"),
    ):
        if importlib.util.find_spec(module) is not None:
            report.line(OK, module, f"설치됨 ({purpose})")
        else:
            report.line(SKIP, module, f"설치 안 됨 (선택: {purpose})",
                        f"pip install 'krx-news-client[{extra}]'")


async def run_doctor(
    out: TextIO, *, env: Mapping[str, str] | None = None, platform: str | None = None
) -> int:
    """점검 결과를 ``out`` 에 쓰고, 켜 둔 것 중 하나라도 동작하지 않으면 1."""
    env = os.environ if env is None else env
    platform = platform or sys.platform
    report = _Report(out)
    print(
        f"krx-news doctor -- krx-news-client {_version()}, Python "
        f"{platform_module.python_version()}, {platform}",
        file=out,
    )
    await _check_yonhap(report)
    await _check_dart(report, env, platform)
    await _check_naver(report, env, platform)
    _check_extras(report)
    if report.failed:
        print("\n✗ 표시를 먼저 고치세요. 키 값은 이 화면에 찍지 않습니다.", file=out)
        return 1
    print("\n키 값은 이 화면에 찍지 않습니다.", file=out)
    return 0
