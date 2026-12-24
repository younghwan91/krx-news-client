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

from krx_news_client._version import package_version
from krx_news_client.models.schemas import KST
from krx_news_client.scrapers.dart import (
    DEFAULT_KEY_ENV,
    DartAPIError,
    DartQuotaExceededError,
    DartScraper,
)
from krx_news_client.scrapers.naver import NaverAPIError, NaverNewsScraper
from krx_news_client.scrapers.yonhap import YonhapScraper
from krx_news_client.settings import DART_API_KEY_ENV, NAVER_KEY_ENV

DART_SIGNUP = "https://opendart.fss.or.kr/ (회원가입 → 인증키 신청, 무료)"
NAVER_SIGNUP = 'https://developers.naver.com/apps/#/register ("검색" API 선택, 무료)'

OK, FAIL, SKIP = "✓", "✗", "–"


def key_setup_hint(names: Sequence[str], *, platform: str | None = None) -> str:
    """환경변수를 넣는 명령. Windows 는 PowerShell, 그 밖은 셸 ``export``.

    키 값 자리는 ``발급받은값`` 으로 비워 둔다. Windows 는 지금 창에서만 쓰는
    ``$env:`` 와 새 창부터 남는 ``setx`` 를, 그 밖은 ``export`` 와 셸 설정
    파일(``~/.zshrc``·``~/.bashrc``)에 넣으라는 안내를 함께 준다.

    Args:
        names: 설정할 환경변수 이름들(예: ``["DART_API_KEY"]``).
        platform: ``sys.platform`` 형식의 OS 이름. None 이면 지금 OS.
            ``win`` 으로 시작하면 Windows 로 본다.

    Returns:
        두 줄짜리 안내 문자열.
    """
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


def _pad(text: str, width: int) -> str:
    """터미널 폭 기준으로 채운다(한글은 2칸).

    Args:
        text: 채울 글.
        width: 맞출 터미널 칸 수.

    Returns:
        뒤에 공백을 붙인 글. 이미 ``width`` 이상이어도 공백 한 칸은 붙인다.
    """
    used = sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in text)
    return text + " " * max(1, width - used)


class _Report:
    """점검 결과를 한 줄씩 쓰고, 실패가 있었는지 기억한다.

    Attributes:
        out: 결과를 쓸 스트림.
        failed: ``FAIL`` 줄을 한 번이라도 썼으면 참(종료 코드 1).
    """

    def __init__(self, out: TextIO) -> None:
        """빈 보고서를 만든다.

        Args:
            out: 결과를 쓸 스트림.
        """
        self.out = out
        self.failed = False

    def line(self, mark: str, name: str, message: str, hint: str = "") -> None:
        """점검 한 줄과, 있으면 들여쓴 안내 줄들을 쓴다.

        Args:
            mark: ``OK``·``FAIL``·``SKIP`` 중 하나. ``FAIL`` 이면 ``failed`` 를 켠다.
            name: 점검 항목 이름(16칸에 맞춰 채운다).
            message: 결과 설명.
            hint: 다음에 할 일. 여러 줄이면 줄마다 네 칸 들여 쓴다.
        """
        if mark == FAIL:
            self.failed = True
        print(f"{mark} {_pad(name, 16)}{message}", file=self.out)
        for row in hint.splitlines():
            print(f"    {row}", file=self.out)


#: 점검은 한 번만 시도한다. 방화벽에 막힌 곳에서는 재시도·대기까지 더해 몇 분이 걸렸다.
_TRIES = 1


async def _check_yonhap(report: _Report) -> None:
    """연합뉴스 마켓+ RSS 를 한 번 받아 본다(키 없음).

    어떤 예외든 잡아 ``FAIL`` 한 줄(네트워크·방화벽 안내)로 남긴다.

    Args:
        report: 결과를 쓸 보고서.
    """
    try:
        async with YonhapScraper() as yna:
            yna.max_retries = _TRIES
            articles = await yna.fetch_feed("market")
    except Exception as e:  # noqa: BLE001 -- 무엇이든 한 줄로 보여 준다
        report.line(FAIL, "연합뉴스 RSS", f"받지 못했습니다: {e}", "네트워크·방화벽을 확인하세요.")
        return
    report.line(OK, "연합뉴스 RSS", f"마켓+ 기사 {len(articles)}건 (키 없음)")


async def _check_dart(report: _Report, env: Mapping[str, str], platform: str) -> None:
    """DART 키마다(``DART_API_KEY``·``_2``·``_3``) 오늘 공시 목록 한 건을 요청해 본다.

    실제 호출은 키를 번갈아 쓰므로 예비 키 하나만 틀려도 두 번에 한 번 실패한다.
    그래서 키를 하나씩 따로 확인하고, 키가 여럿이면 줄마다 "키 1"·"키 2" 로
    보인다(키 값은 찍지 않는다). 키가 없으면 ``SKIP`` 과 발급·설정 안내, 한도
    소진·DART 거절·연결 실패는 각각 ``FAIL`` 과 고칠 환경변수 이름으로 남긴다.
    예외는 밖으로 내보내지 않는다.

    Args:
        report: 결과를 쓸 보고서.
        env: 키를 읽을 환경변수.
        platform: 설정 안내를 고를 OS 이름(``key_setup_hint`` 참고).
    """
    keys = [
        (name, value)
        for name in DEFAULT_KEY_ENV
        if (value := str(env.get(name) or "").strip())
    ]
    if not keys:
        report.line(
            SKIP, "DART 키", "설정 안 됨 (공시·원문·회사명 검색에 필요)",
            f"발급: {DART_SIGNUP}\n" + key_setup_hint([DART_API_KEY_ENV], platform=platform),
        )
        return
    today = datetime.now(tz=KST).strftime("%Y%m%d")
    for number, (name, key) in enumerate(keys, start=1):
        label = "DART 키" if len(keys) == 1 else f"DART 키 {number}"
        try:
            async with DartScraper(key) as dart:
                dart.max_retries = _TRIES
                await dart.search_disclosures(bgn_de=today, end_de=today, page_count=1)
        except DartQuotaExceededError as e:
            spare = "" if len(keys) > 1 else " 또는 DART_API_KEY_2 에 두 번째 키를 넣으세요"
            report.line(FAIL, label, f"{name}: 오늘 호출 한도(키당 2만 건)를 다 썼습니다: {e}",
                        f"내일 다시 쓰세요{spare}.")
            continue
        except DartAPIError as e:
            report.line(FAIL, label, f"{name}: DART 가 거절했습니다: {e}",
                        f"{name} 값을 다시 확인하세요: {DART_SIGNUP}")
            continue
        except Exception as e:  # noqa: BLE001
            report.line(FAIL, label, f"{name}: DART 에 닿지 못했습니다: {e}")
            continue
        message = f"동작합니다 (키 {len(keys)}개)" if len(keys) == 1 else f"{name} 동작합니다"
        report.line(OK, label, message)


async def _check_naver(report: _Report, env: Mapping[str, str], platform: str) -> None:
    """네이버 검색 키로 "증시" 검색 한 건을 요청해 본다.

    ID·Secret 이 둘 다 비면 ``SKIP`` 과 발급·설정 안내, 하나만 비거나 네이버 거절·연결
    실패는 ``FAIL`` 로 남긴다. 예외는 밖으로 내보내지 않는다.

    Args:
        report: 결과를 쓸 보고서.
        env: 키를 읽을 환경변수.
        platform: 설정 안내를 고를 OS 이름(``key_setup_hint`` 참고).
    """
    names = list(NAVER_KEY_ENV)
    missing = [n for n in names if not str(env.get(n) or "").strip()]
    if len(missing) == 1:  # 켜려던 것이다 -- "설정 안 됨"으로 넘기면 어느 값이 빠졌는지 모른다
        report.line(FAIL, "네이버 검색 키", f"{missing[0]} 가 비어 있습니다 (ID·Secret 둘 다 필요)",
                    key_setup_hint(missing, platform=platform))
        return
    if missing:
        report.line(
            SKIP, "네이버 검색 키", "설정 안 됨 (krx-news search·search_news 에 필요)",
            f"발급: {NAVER_SIGNUP}\n" + key_setup_hint(names, platform=platform),
        )
        return
    try:
        async with NaverNewsScraper.from_env(env=env) as naver:
            naver.max_retries = _TRIES
            await naver.search_news_page("증시", display=1)
    except NaverAPIError as e:
        report.line(FAIL, "네이버 검색 키", f"네이버가 거절했습니다: {e}")
        return
    except Exception as e:  # noqa: BLE001
        report.line(FAIL, "네이버 검색 키", f"네이버에 닿지 못했습니다: {e}")
        return
    report.line(OK, "네이버 검색 키", "동작합니다")


def _check_extras(report: _Report) -> None:
    """선택 설치(``pandas``·``mcp`` extra)가 있는지 본다. 없으면 설치 명령을 안내한다.

    Args:
        report: 결과를 쓸 보고서.
    """
    for module, extra, purpose in (
        ("pandas", "pandas", "to_dataframe"),
        ("mcp", "mcp", "AI 에이전트용 MCP 서버"),
    ):
        if importlib.util.find_spec(module) is not None:
            report.line(OK, module, f"설치됨 ({purpose})")
        else:
            report.line(SKIP, module, f"설치 안 됨 (선택: {purpose})",
                        f'pip install "krx-news-client[{extra}]"')


async def run_doctor(
    out: TextIO, *, env: Mapping[str, str] | None = None, platform: str | None = None
) -> int:
    """점검 결과를 ``out`` 에 쓰고, 켜 둔 것 중 하나라도 동작하지 않으면 1.

    버전·Python·OS 머리줄, 연합뉴스·DART·네이버·선택 설치 점검을 차례로
    쓴다. 키 값은 찍지 않는다. ``krx-news doctor`` 가 부른다.

    Args:
        out: 결과를 쓸 스트림.
        env: 키를 읽을 환경변수. None 이면 ``os.environ``.
        platform: ``sys.platform`` 형식의 OS 이름. None 이면 지금 OS.

    Returns:
        프로세스 종료 코드. ``FAIL`` 이 하나라도 있으면 1, 아니면 0(키가
        없는 것은 선택이라 0).
    """
    env = os.environ if env is None else env
    platform = platform or sys.platform
    report = _Report(out)
    print(
        f"krx-news doctor -- krx-news-client {package_version()}, Python "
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
