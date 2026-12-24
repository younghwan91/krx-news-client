"""``krx-news`` 명령. 설치 없이 ``uvx krx-news-client`` 로도 돈다.

::

    krx-news                          # 연합뉴스 마켓+ 최신 기사 (키 없음)
    krx-news news --ticker 005930     # 관심 종목 기사만
    krx-news watch -t 삼성전자 000660   # 새 기사·공시가 뜰 때마다 한 줄씩 (Ctrl+C 로 끝)
    krx-news dart --keyword 유상증자   # 최근 공시 (DART_API_KEY)
    krx-news doc 20261125000001       # 공시 원문 텍스트
    krx-news search 삼성전자           # 네이버 뉴스 검색 (NAVER_CLIENT_ID/SECRET)
    krx-news doctor                   # 키·네트워크 점검 (키 설정이 막힐 때)
    krx-news mcp                      # AI 에이전트용 MCP 서버 (krx-news-client[mcp])

표준 라이브러리 ``argparse`` 만 쓴다 -- 라이브러리 의존성을 늘리지 않는다.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import logging
import os
import re
import sys
from collections.abc import Sequence
from datetime import date, datetime
from typing import Any, TextIO

import httpx

# ``cli._version`` 이라는 이름으로도 계속 import 할 수 있게 둔다.
from krx_news_client._version import package_version as _version
from krx_news_client.dedup import Deduplicator
from krx_news_client.doctor import DART_SIGNUP, key_setup_hint, run_doctor
from krx_news_client.models.payloads import DISCLOSURE_ROW_FIELDS
from krx_news_client.models.schemas import KST, Disclosure, NewsArticle
from krx_news_client.queries import (
    MARKETS,
    MAX_COMPANY_DAYS,
    MAX_DAYS,
    MAX_TICKERS_PER_COMPANY_SEARCH,
    disclosure_row,
    disclosure_text,
    recent_disclosures,
    ticker_codes,
)
from krx_news_client.redact import mask_secrets
from krx_news_client.scrapers.dart import DartAPIError, DartQuotaExceededError, DartScraper
from krx_news_client.scrapers.naver import NaverAPIError, NaverNewsScraper
from krx_news_client.scrapers.yonhap import FEEDS, YonhapFeedError, YonhapScraper
from krx_news_client.settings import (
    DART_API_KEY_ENV,
    QUERY_LIMITS,
    WATCH_LIMITS,
    Settings,
)

logger = logging.getLogger(__name__)

# 아래 두 간격의 정의는 ``settings.WATCH_LIMITS`` 다. 모듈 상수는 하위호환 별칭이다.
#: 연합뉴스 RSS 를 이보다 자주 부르지 않는다 -- 공개 피드에 예의를 지킨다.
MIN_WATCH_INTERVAL = WATCH_LIMITS.min_interval
#: DART 전체 시장 검색은 한 번에 수십 호출이다. 5분 간격이면 하루 한도의 3분의 1 안쪽.
MIN_DART_INTERVAL = WATCH_LIMITS.min_dart_interval
#: ``watch`` 가 한 바퀴 넘기고 계속 도는 DART 쪽 오류. 그 밖의 예외는 그대로 올린다.
WATCH_DART_ERRORS: tuple[type[Exception], ...] = (
    DartAPIError, DartQuotaExceededError, httpx.HTTPError
)


def _dart_key_help() -> str:
    """DART 키가 없을 때 보여 줄 안내 문구를 만든다.

    발급 주소, 사용자의 OS 에 맞는 키 설정 명령, ``krx-news doctor`` 로
    확인하라는 말을 담는다.

    Returns:
        여러 줄짜리 안내 문자열.
    """
    return (
        f"{DART_API_KEY_ENV} 가 없습니다. 발급: {DART_SIGNUP}\n"
        f"{key_setup_hint([DART_API_KEY_ENV])}\n"
        "넣은 뒤 `krx-news doctor` 로 확인하세요."
    )


class _Style:
    """터미널일 때만 색을 입힌다. ``NO_COLOR`` 를 따른다(https://no-color.org).

    Attributes:
        on: 색을 입힐지. 스트림이 터미널이고 ``NO_COLOR`` 가 비었을 때만 참.
    """

    def __init__(self, stream: TextIO) -> None:
        """출력 스트림을 보고 색을 켤지 정한다.

        Args:
            stream: 출력할 스트림. ``isatty()`` 가 참이어야 색을 입힌다.
        """
        self.on = stream.isatty() and not Settings.from_env().no_color

    def _wrap(self, code: str, text: str) -> str:
        """``text`` 를 ANSI SGR ``code`` 로 감싼다. 색이 꺼져 있으면 그대로.

        Args:
            code: ANSI SGR 코드(예: ``"2"`` 흐리게, ``"36"`` 청록).
            text: 감쌀 글.

        Returns:
            색 코드로 감싼 글, 또는 ``text`` 그대로.
        """
        return f"\033[{code}m{text}\033[0m" if self.on else text

    def dim(self, text: str) -> str:
        """흐리게(시각·URL·안내 문구).

        Args:
            text: 꾸밀 글.

        Returns:
            흐리게 감싼 글. 색이 꺼져 있으면 그대로.
        """
        return self._wrap("2", text)

    def bold(self, text: str) -> str:
        """굵게(회사명·``watch`` 머리줄).

        Args:
            text: 꾸밀 글.

        Returns:
            굵게 감싼 글. 색이 꺼져 있으면 그대로.
        """
        return self._wrap("1", text)

    def accent(self, text: str) -> str:
        """청록(종목코드).

        Args:
            text: 꾸밀 글.

        Returns:
            청록으로 감싼 글. 색이 꺼져 있으면 그대로.
        """
        return self._wrap("36", text)

    def warn(self, text: str) -> str:
        """노랑(``[정정]`` 표시).

        Args:
            text: 꾸밀 글.

        Returns:
            노랑으로 감싼 글. 색이 꺼져 있으면 그대로.
        """
        return self._wrap("33", text)


#: 화면에 찍지 않을 제어 문자(C0·DEL·C1). 줄바꿈과 탭은 남긴다.
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")


def _printable(text: str) -> str:
    """원격에서 온 글을 터미널에 찍기 전에 제어 문자를 뺀다.

    공시·기사 글에 ESC 가 섞이면 화면을 지우거나 앞 줄을 덮어쓸 수 있다. 라이브러리가 돌려주는
    모델과 ``--json`` 은 원문 그대로 둔다.

    Args:
        text: 제목·회사명·URL·원문 등.

    Returns:
        제어 문자를 뺀 글.
    """
    return _CONTROL_RE.sub("", text)


def _article_line(a: NewsArticle, style: _Style) -> str:
    """기사 한 건을 두 줄로: KST 시각·종목코드·제목, 그 아래 URL.

    Args:
        a: 보여 줄 기사.
        style: 색 설정.

    Returns:
        줄바꿈이 든 두 줄짜리 문자열.
    """
    when = a.published_at.astimezone(KST).strftime("%m-%d %H:%M")
    tickers = style.accent(_printable(" ".join(a.tickers))) + " " if a.tickers else ""
    title, url = " ".join(_printable(a.title).split()), _printable(a.url)
    return f"{style.dim(when)}  {tickers}{title}\n             {style.dim(url)}"


def _disclosure_line(d: Disclosure, style: _Style) -> str:
    """공시 한 건을 두 줄로: 접수일·종목코드·회사명·제목, 그 아래 URL.

    종목코드가 없으면 ``------``, 정정 공시는 ``[정정]`` 을 앞에 붙인다.
    제목 안의 긴 공백 덩어리는 한 칸으로 접는다.

    Args:
        d: 보여 줄 공시.
        style: 색 설정.

    Returns:
        줄바꿈이 든 두 줄짜리 문자열.
    """
    tag = style.warn("[정정] ") if d.is_correction else ""
    code = style.accent(_printable(d.ticker) or "------")
    company, title = _printable(d.company), " ".join(_printable(d.title).split())
    return (
        f"{style.dim(d.published_at.strftime('%m-%d').ljust(11))}  {code} {style.bold(company)}  "
        f"{tag}{title}\n             {style.dim(_printable(d.url))}"
    )


#: 화면·JSON 출력의 기본 최대 건수. ``--csv`` 는 ``-n`` 을 주지 않으면 전부 저장한다.
DEFAULT_LIMITS = {"news": 20, "dart": 30, "search": 20}

#: ``--json``·``--csv`` 의 기사 열(모델 필드 순서).
ARTICLE_FIELDS = ("id", "source", "title", "url", "summary", "tickers", "published_at",
                  "original_url")
#: ``--csv`` 의 공시 열(``disclosure_row`` 와 같은 순서). 정의는 ``DisclosureRow``.
DISCLOSURE_FIELDS = DISCLOSURE_ROW_FIELDS


def _article_json(a: NewsArticle) -> dict[str, Any]:
    """``--json``·``--csv`` 에 쓸 기사 dict(``ARTICLE_FIELDS`` 열만).

    Args:
        a: 기사.

    Returns:
        ``model_dump(mode="json")`` 결과. 시각은 ISO 문자열,
        ``tickers`` 는 리스트.
    """
    return a.model_dump(mode="json", include=set(ARTICLE_FIELDS))


def _emit_json(rows: list[dict[str, Any]], out: TextIO) -> None:
    """``rows`` 를 들여쓴 JSON 배열로 쓴다(한글은 이스케이프하지 않는다).

    Args:
        rows: 쓸 행들.
        out: 출력 스트림.
    """
    json.dump(rows, out, ensure_ascii=False, indent=2)
    out.write("\n")


def _watch_json(x: NewsArticle | Disclosure) -> str:
    """``watch --json`` 의 한 줄(JSON Lines)을 만든다. ``kind`` 로 기사·공시를 가른다.

    Args:
        x: 출력할 기사 또는 공시.

    Returns:
        ``kind`` 가 ``"news"`` 또는 ``"disclosure"`` 인 JSON 한 줄(줄바꿈 없음).
    """
    row: dict[str, Any]
    if isinstance(x, Disclosure):
        row = {"kind": "disclosure", **disclosure_row(x)}
    else:
        row = {"kind": "news", **_article_json(x)}
    return json.dumps(row, ensure_ascii=False)


#: 엑셀·구글 시트가 수식으로 읽는 첫 글자(OWASP "CSV Injection").
CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _csv_cell(value: Any) -> Any:
    """CSV 한 칸 값. 리스트는 공백으로 잇고, 수식으로 읽힐 문자열 앞에는 ``'`` 를 붙인다.

    기사 제목·요약은 제3자 콘텐츠라 ``=HYPERLINK(...)`` 같은 값이 그대로 들어가면
    엑셀이 열 때 수식으로 실행한다. ``-3% 급락`` 같은 제목도 ``#NAME?`` 으로 보인다.
    문자열만 바꾸고 bool·숫자·빈 값은 그대로 둔다.

    Args:
        value: 행의 값.

    Returns:
        CSV 에 쓸 값.
    """
    if isinstance(value, list):
        value = " ".join(value)
    if isinstance(value, str) and value.startswith(CSV_FORMULA_PREFIXES):
        return "'" + value
    return value


def _write_csv(
    rows: list[dict[str, Any]], fields: Sequence[str], path: str, out: TextIO
) -> None:
    """엑셀에서 바로 열리게 UTF-8 BOM 으로 쓴다(BOM 이 없으면 한글 엑셀이 cp949 로 읽어 깨진다).

    리스트 값(``tickers``)은 공백으로 이어 한 칸에 넣고, ``= + - @`` 등으로 시작하는
    문자열은 수식으로 실행되지 않게 ``'`` 를 붙인다(``_csv_cell``). 다 쓰면 몇 건을
    어디에 저장했는지 ``out`` 에 한 줄 알린다.

    Args:
        rows: 쓸 행들.
        fields: 열 이름. 이 순서로 쓴다.
        path: 저장할 파일 경로. 이미 있으면 덮어쓴다.
        out: 저장 결과 안내를 쓸 스트림.

    Raises:
        OSError: 파일을 열거나 쓸 수 없을 때.
    """
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(fields))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: _csv_cell(v) for k, v in row.items()})
    print(f"{len(rows)}건을 {path} 에 저장했습니다.", file=out)


def _dart_from_env() -> DartScraper:
    """환경변수(``DART_API_KEY`` 등)의 키로 DART 스크레이퍼를 만든다.

    Returns:
        ``DartScraper.from_env()`` 로 만든 스크레이퍼.

    Raises:
        SystemExit: 키가 없을 때. 발급·설정 안내(``_dart_key_help``)를
            메시지로 담아 트레이스백 없이 끝낸다.
    """
    try:
        return DartScraper.from_env()
    except ValueError as e:
        raise SystemExit(f"krx-news: {_dart_key_help()}") from e


async def _codes(values: Sequence[str]) -> list[str]:
    """``-t`` 값(종목코드·회사명) → 6자리 코드. 이름은 DART 회사 목록으로 푼다(키 있을 때).

    Args:
        values: ``-t`` 로 받은 종목코드·회사명. 비면 요청 없이 빈 리스트.

    Returns:
        6자리 종목코드(입력 순서, 중복 제거).

    Raises:
        ValueError: 형식이 틀린 값, DART 키 없이 준 회사명, 찾을 수 없는
            회사명(``ticker_codes``).
    """
    if not values:
        return []
    dart = DartScraper.from_env() if Settings.from_env().has_dart_key else None
    try:
        return await ticker_codes(values, dart)
    finally:
        if dart is not None:
            await dart.close()


async def _cmd_news(args: argparse.Namespace, out: TextIO) -> int:
    """``krx-news news``(기본 명령): 연합뉴스 RSS 최신 기사를 보여 준다.

    ``--ticker`` 를 주면 그 종목이 태그된 기사만 남긴다. ``--json``·``--csv``
    가 없으면 사람이 읽는 두 줄 형식에 출처 표시를 붙인다.

    Args:
        args: 파싱한 인자(``feed``·``ticker``·``limit``·``json``·``csv``).
        out: 출력 스트림.

    Returns:
        프로세스 종료 코드. 조건에 맞는 기사가 없어도 0.

    Raises:
        ValueError: 종목코드·회사명이 잘못됐거나 ``--limit`` 이 1 미만일 때.
        YonhapFeedError: 응답이 RSS 모양이 아닐 때. 한 번 부르고 끝나는
            명령이라 ``strict=True`` 로 불러 장애를 "기사 없음"으로 숨기지 않는다.
        httpx.HTTPError: 재시도 뒤에도 피드 요청이 실패했을 때.
    """
    if args.limit is not None and args.limit < 1:
        raise ValueError(f"--limit must be positive, got {args.limit}")
    codes = set(await _codes(args.ticker))
    async with YonhapScraper() as yna:
        # 한 번 부르고 끝나는 명령이다 -- 피드 장애를 "기사 없음"(종료 0)으로 보이지 않는다.
        articles = await yna.scrape_news(args.feed or ["market"], strict=True)
    if codes:
        articles = [a for a in articles if codes & set(a.tickers)]
    articles = articles[: args.limit]
    if args.json:
        _emit_json([_article_json(a) for a in articles], out)
        return 0
    if args.csv:
        _write_csv([_article_json(a) for a in articles], ARTICLE_FIELDS, args.csv, out)
        return 0
    style = _Style(out)
    for a in articles:
        print(_article_line(a, style), file=out)
    if not articles:
        print(style.dim("조건에 맞는 기사가 지금 피드에 없습니다."), file=out)
    print(style.dim("출처: 연합뉴스 RSS (비상업적 개인 용도)"), file=out)
    return 0


def _days_since(since: str) -> int:
    """``--since YYYY-MM-DD`` 를 그날부터 오늘(KST)까지의 날짜 수로 바꾼다.

    ``recent_disclosures`` 의 ``days`` 로 넘긴다. 기간 상한(전 종목 7일, 종목을 주면
    3660일)은 ``recent_disclosures`` 가 검사한다.

    Args:
        since: ``YYYY-MM-DD`` 형식의 시작일.

    Returns:
        오늘(KST)에서 ``since`` 를 뺀 날짜 수. 오늘이면 0.

    Raises:
        ValueError: 형식이 틀렸거나 미래 날짜일 때.
    """
    try:
        start = datetime.strptime(since, "%Y-%m-%d").date()
    except ValueError:
        raise ValueError(f"--since must be a date like 2026-01-01, got {since!r}") from None
    today = datetime.now(tz=KST).date()
    if start > today:
        raise ValueError(f"--since {start} is in the future (today is {today} KST)")
    return (today - start).days


async def _cmd_dart(args: argparse.Namespace, out: TextIO) -> int:
    """``krx-news dart``: 최근 DART 공시를 최신 접수 순으로 보여 준다.

    Args:
        args: 파싱한 인자(``ticker``·``keyword``·``days``·``since``·``market``·
            ``corrections``·``limit``·``json``·``csv``). ``days``·``since`` 를 둘 다
            안 주면 ``days=1``(어제·오늘).
        out: 출력 스트림.

    Returns:
        프로세스 종료 코드. 조건에 맞는 공시가 없어도 0.

    Raises:
        SystemExit: DART 키가 없을 때(``_dart_from_env``).
        ValueError: 잘못된 종목·기간(``--since`` 형식·미래 날짜 포함)·시장·건수.
        DartAPIError: DART 가 오류 상태를 돌려줬을 때.
        DartQuotaExceededError: 모든 키가 하루 한도를 넘었을 때.
        httpx.HTTPError: 재시도 뒤에도 DART 요청이 실패했을 때.
    """
    if args.since is not None:
        days = _days_since(args.since)  # 키 확인보다 먼저 -- 날짜 오타는 키가 없어도 알린다
    else:
        # --days 기본값(1)은 여기서 채운다. argparse 기본값으로 두면 Python 3.11 에서
        # `-d 1 --since ...` 가 상호 배타 검사를 빠져나간다(기본값과 같은 값은 "안 준 것"으로 본다).
        days = 1 if args.days is None else args.days
    async with _dart_from_env() as dart:
        items = await recent_disclosures(
            dart,
            tickers=args.ticker,
            keyword=args.keyword,
            days=days,
            market=args.market,
            include_corrections=args.corrections,
            limit=args.limit,
        )
    if args.json:
        _emit_json([disclosure_row(d) for d in items], out)
        return 0
    if args.csv:
        _write_csv([disclosure_row(d) for d in items], DISCLOSURE_FIELDS, args.csv, out)
        return 0
    style = _Style(out)
    for d in items:
        print(_disclosure_line(d, style), file=out)
    if not items:
        print(style.dim("조건에 맞는 공시가 없습니다."), file=out)
    return 0


async def _cmd_doc(args: argparse.Namespace, out: TextIO) -> int:
    """``krx-news doc``: 공시 원문을 태그 걷어낸 텍스트로 보여 준다.

    Args:
        args: 파싱한 인자(``rcept_no``·``max_chars``).
        out: 출력 스트림.

    Returns:
        프로세스 종료 코드(성공 0).

    Raises:
        SystemExit: DART 키가 없을 때(``_dart_from_env``).
        ValueError: 접수번호가 14자리 숫자가 아니거나 ``max_chars`` 가 1 미만,
            또는 DART 에 그 접수번호의 문서가 없을 때.
        DartAPIError: DART 가 오류 상태를 돌려줬을 때. 예: 방금 접수된 공시는
            원문이 아직 없어 "014 파일이 존재하지 않습니다".
        DartQuotaExceededError: 모든 키가 하루 한도를 넘었을 때.
        httpx.HTTPError: 재시도 뒤에도 DART 요청이 실패했을 때.
    """
    async with _dart_from_env() as dart:
        text = await disclosure_text(dart, args.rcept_no, max_chars=args.max_chars)
    print(_printable(text), file=out)
    return 0


async def _cmd_search(args: argparse.Namespace, out: TextIO) -> int:
    """``krx-news search``: 네이버 검색 API 로 뉴스를 찾는다.

    네이버 약관 때문에 ``--csv`` 파일 저장은 없고, 화면 출력에는 원문 링크와
    출처 표시를 함께 붙인다.

    Args:
        args: 파싱한 인자(``query``·``ticker``·``limit``·``json``).
        out: 출력 스트림.

    Returns:
        프로세스 종료 코드(성공 0).

    Raises:
        ValueError: 잘못된 종목·인자, 또는 네이버 키가 없을 때
            (``NaverKeyMissingError`` 는 ``ValueError`` 하위).
        NaverAPIError: 네이버가 오류를 돌려줬을 때(키 거절 등).
        httpx.HTTPError: 재시도 뒤에도 요청이 실패했을 때.
    """
    tickers = await _codes(args.ticker) or None
    async with NaverNewsScraper.from_env() as naver:
        articles = await naver.search_news(args.query, limit=args.limit, tickers=tickers)
    if args.json:
        _emit_json([_article_json(a) for a in articles], out)
        return 0
    style = _Style(out)
    for a in articles:
        print(_article_line(a, style), file=out)
    print(style.dim("출처: 네이버 검색 API -- 원문 링크를 함께 표시하고 결과를 저장하지 마세요."),
          file=out)
    return 0


async def watch_once(
    yna: YonhapScraper,
    dart: DartScraper | None,
    seen: Deduplicator,
    codes: set[str],
    feeds: Sequence[str],
    *,
    dart_errors: list[Exception] | None = None,
    failed_feeds: list[str] | None = None,
) -> list[NewsArticle | Disclosure]:
    """한 바퀴: 처음 보는 기사·공시만, 오래된 것부터.

    폴링이라 관용적이다. 한 바퀴의 피드·DART 오류는 로그로 넘기고 다음
    바퀴에 다시 받는다.

    Args:
        yna: 연합뉴스 스크레이퍼.
        dart: DART 스크레이퍼. None 이면 이번 바퀴는 공시를 받지 않는다.
        seen: 이미 보여 준 항목을 기억하는 중복 제거기. 바퀴마다 갱신된다.
        codes: 남길 6자리 종목코드. 비면 전 종목.
        feeds: 읽을 연합뉴스 섹션(``FEEDS`` 의 키).
        dart_errors: 주면 DART 쪽 오류(``WATCH_DART_ERRORS``)를 올리지 않고 여기에
            담은 뒤 이번 바퀴의 기사만 돌려준다(``krx-news watch`` 가 쓴다). 이때는 목록
            조회 오류도 담는다 -- 일부만 받은 바퀴를 성공으로 보지 않게. None 이면 목록
            조회 오류는 로그로 넘기고, 회사 목록 오류와 한도 초과는 그대로 올린다.
        failed_feeds: 주면 이번 바퀴에 받지 못한 섹션 이름을 여기에 담는다.

    Returns:
        새 기사·공시를 ``published_at``(같으면 접수번호) 오름차순으로.

    Raises:
        DartAPIError: ``dart_errors`` 가 None 이고 회사 목록 조회 중 DART 가 오류를 줬다.
        DartQuotaExceededError: ``dart_errors`` 가 None 이고 모든 키의 일한도가 찼다.
        httpx.HTTPError: ``dart_errors`` 가 None 이고 회사 목록 조회 중 HTTP 오류가 났다.
    """
    found: list[NewsArticle | Disclosure] = []
    for feed in feeds:
        try:
            articles = await yna.scrape_news([feed], strict=True)
        except (YonhapFeedError, httpx.HTTPError) as e:
            logger.warning("Failed to scrape Yonhap feed %s: %s", feed, e)
            if failed_feeds is not None:
                failed_feeds.append(feed)
            continue
        found.extend(a for a in seen.filter_new(articles) if not codes or codes & set(a.tickers))
    if dart is not None:
        # 오늘 것만 -- 폴링마다 어제까지 훑으면 키 하루 한도(2만 건)를 금방 넘긴다.
        # 폴링이라 관용: 한 바퀴의 DART 오류는 로그로 넘기고 다음 바퀴에 다시 받는다.
        # 회사 목록(corpCode.xml) 조회 오류와 한도 초과는 strict 와 상관없이 올라오므로
        # 여기서 받아 둔다. 그래야 이미 본 것으로 표시한 기사를 잃지 않는다.
        try:
            disclosures = await recent_disclosures(
                dart, tickers=sorted(codes), days=0, limit=None, strict=dart_errors is not None
            )
        except WATCH_DART_ERRORS as e:
            if dart_errors is None:
                raise
            dart_errors.append(e)
        else:
            found.extend(seen.filter_new(disclosures))
    found.sort(key=lambda x: (x.published_at, getattr(x, "rcept_no", "")))
    return found


def _first_batch(
    items: list[NewsArticle | Disclosure], limit: int
) -> list[NewsArticle | Disclosure]:
    """``watch`` 첫 화면에 보여 줄 항목: 기사와 공시를 따로 최근 ``limit`` 건씩.

    공시는 접수일 00:00 KST 라 오늘 기사보다 앞에 정렬된다. 합친 목록에서 뒤
    ``limit`` 건만 자르면 공시가 늘 잘리고, 잘린 것은 이미 본 것으로 표시돼 다시
    나오지 않는다. 그래서 종류마다 따로 자른다.

    Args:
        items: ``watch_once`` 가 돌려준 첫 바퀴 항목(오래된 것부터).
        limit: 종류마다 보여 줄 건수. 0 이면 아무것도 보여 주지 않는다(새 것만).

    Returns:
        고른 항목, ``items`` 와 같은 순서.
    """
    if limit <= 0:
        return []
    news = [x for x in items if not isinstance(x, Disclosure)][-limit:]
    filings = [x for x in items if isinstance(x, Disclosure)][-limit:]
    keep = {id(x) for x in [*news, *filings]}
    return [x for x in items if id(x) in keep]


def _warn_dart_error(error: Exception, dart_interval: int) -> None:
    """``watch`` 가 넘긴 DART 오류를 stderr 에 한 줄로 알린다(키 값은 가린다).

    stdout 은 기사·공시 줄(또는 JSON Lines)만 나가게 둔다.

    Args:
        error: ``watch_once`` 가 받아 둔 DART 쪽 오류.
        dart_interval: 다음 공시 폴링까지의 초(``--dart-interval``).
    """
    style = _Style(sys.stderr)
    if isinstance(error, DartQuotaExceededError):
        message = "DART 하루 호출 한도를 넘었습니다. 오늘은 공시 폴링을 멈추고 뉴스만 계속합니다."
    else:
        detail = mask_secrets(f"{type(error).__name__}: {error}")
        message = (
            f"DART 오류로 이번 공시 폴링을 건너뜁니다({dart_interval}초 뒤 다시 시도): {detail}"
        )
    print(style.warn(f"krx-news watch: {message}"), file=sys.stderr, flush=True)


async def _cmd_watch(args: argparse.Namespace, out: TextIO) -> int:
    """``krx-news watch``: 새 기사·공시가 뜰 때마다 한 줄씩 찍는다.

    연합뉴스는 ``--interval`` 초마다, DART 공시는 ``DART_API_KEY`` 가 있을 때만
    ``--dart-interval`` 초마다 폴링한다. 시작할 때는 기사·공시 각각 최근 ``--limit`` 건만
    보여 준다(``--backlog`` 면 전부). Ctrl+C 로 끝낸다.

    DART 쪽 오류(점검·HTTP 오류·회사 목록 실패)는 stderr 에 한 줄 알리고 다음
    ``--dart-interval`` 에 다시 시도한다. 하루 한도를 넘으면 그 KST 날짜 동안은
    공시를 쉬고 뉴스만 계속한다.

    Args:
        args: 파싱한 인자(``interval``·``dart_interval``·``ticker``·``feed``·
            ``limit``·``backlog``·``once``·``json``).
        out: 출력 스트림. 줄마다 flush 한다.

    Returns:
        프로세스 종료 코드. ``--once`` 로 한 바퀴만 돌면 0, 켜 둔 소스가 모두
        실패했으면 1. 그 밖에는 중단(``KeyboardInterrupt``)될 때까지 돌아오지 않는다.

    Raises:
        SystemExit: ``--interval`` 이 ``MIN_WATCH_INTERVAL`` 보다, 또는
            ``--dart-interval`` 이 ``MIN_DART_INTERVAL`` 보다 짧을 때, ``--limit`` 이
            음수일 때.
        ValueError: 종목코드·회사명이 잘못됐을 때.
    """
    if args.interval < MIN_WATCH_INTERVAL:
        raise SystemExit(f"krx-news: --interval must be at least {MIN_WATCH_INTERVAL} seconds")
    if args.dart_interval < MIN_DART_INTERVAL:
        raise SystemExit(
            f"krx-news: --dart-interval must be at least {MIN_DART_INTERVAL} seconds"
        )
    if args.limit < 0:
        raise SystemExit("krx-news: --limit must be 0 or more")
    codes = set(await _codes(args.ticker))
    style = _Style(out)
    dart = None
    if Settings.from_env().has_dart_key:
        dart = DartScraper.from_env()
    seen: Deduplicator[NewsArticle | Disclosure] = Deduplicator()
    target = ", ".join(sorted(codes)) or "전 종목"
    sources = "연합뉴스" + (" + DART 공시" if dart else " (DART_API_KEY 를 넣으면 공시도)")
    if not args.json:  # JSON Lines 를 읽는 쪽(jq·봇)은 첫 줄부터 JSON 이어야 한다
        print(style.bold(f"krx-news watch: {target} · {sources} · {args.interval}초마다"), file=out)
    async with YonhapScraper() as yna:
        try:
            # 시작할 때의 밀린 항목은 --limit 건만 보인다. 첫 폴링이 실패한 소스는 처음 성공한
            # 바퀴에 밀린 항목이 온다 -- 그것을 "새로 뜬 것"으로 찍지 않게 소스마다 따로 센다.
            feeds = args.feed or ["market"]
            feeds_pending, dart_pending = set(feeds), True
            started = datetime.now(tz=KST)
            last_dart = float("-inf")
            quota_day: date | None = None  # 한도를 넘긴 KST 날짜. 그날은 공시를 쉰다
            loop = asyncio.get_running_loop()
            while True:
                today = datetime.now(tz=KST).date()
                poll_dart = (
                    dart is not None
                    and quota_day != today
                    and loop.time() - last_dart >= args.dart_interval
                )
                if poll_dart:
                    last_dart = loop.time()
                errors: list[Exception] = []
                failed: list[str] = []
                items = await watch_once(
                    yna, dart if poll_dart else None, seen, codes, feeds,
                    dart_errors=errors, failed_feeds=failed,
                )
                for e in errors:
                    if isinstance(e, DartQuotaExceededError):
                        quota_day = today
                    _warn_dart_error(e, args.dart_interval)
                first_feeds = bool(feeds_pending - set(failed))
                first_dart = dart_pending and poll_dart and not errors
                if not args.backlog and (first_feeds or first_dart):
                    old = [
                        x for x in items
                        if (first_dart if isinstance(x, Disclosure)
                            else first_feeds and x.published_at < started)
                    ]
                    hidden = {id(x) for x in old} - {id(x) for x in _first_batch(old, args.limit)}
                    items = [x for x in items if id(x) not in hidden]
                feeds_pending &= set(failed)
                dart_pending = dart_pending and not first_dart
                for x in items:
                    if args.json:
                        line = _watch_json(x)
                    elif isinstance(x, Disclosure):
                        line = _disclosure_line(x, style)
                    else:
                        line = _article_line(x, style)
                    print(line, file=out, flush=True)
                if args.once:
                    # 켜 둔 소스가 모두 실패했으면 cron 이 "새 것 없음"과 구분할 수 있게 1.
                    nothing_worked = len(failed) == len(feeds) and (dart is None or bool(errors))
                    return 1 if nothing_worked else 0
                await asyncio.sleep(args.interval)
        finally:
            if dart is not None:
                await dart.close()


def _cmd_mcp(args: argparse.Namespace, out: TextIO) -> int:
    """``krx-news mcp``: stdio MCP 서버를 띄운다(``krx-news-client-mcp`` 와 같다).

    비동기 처리기가 아니라 ``main`` 이 ``asyncio.run`` 없이 바로 부른다.
    ``mcp_server`` 는 이 명령을 쓸 때만 import 한다(lazy import).

    Args:
        args: 파싱한 인자. 쓰지 않는다(다른 처리기와 모양을 맞춘다).
        out: 출력 스트림. 쓰지 않는다(MCP 는 stdio 로 말한다).

    Returns:
        프로세스 종료 코드(``mcp_server.main`` 의 반환값).

    Raises:
        SystemExit: ``mcp`` extra 가 설치되지 않았을 때.
    """
    from krx_news_client.mcp_server import main as mcp_main

    return mcp_main([])


def build_parser() -> argparse.ArgumentParser:
    """``krx-news`` 의 argparse 파서를 만든다.

    하위 명령: ``news``·``watch``·``dart``·``doc``·``search``·``doctor``·
    ``mcp``. README 의 명령 예시가 이 파서로 파싱되는지 테스트가 확인한다.

    Returns:
        하위 명령이 모두 붙은 파서. 고른 명령은 ``args.command`` 에 들어간다.
    """
    parser = argparse.ArgumentParser(
        prog="krx-news",
        description=(
            "한국 증시 뉴스·DART 공시를 터미널에서. 인자 없이 실행하면 연합뉴스 마켓+ 최신 기사."
        ),
        epilog="예: krx-news watch -t 삼성전자 000660   |   krx-news dart -t 현대자동차 -d 90",
    )
    parser.add_argument("--version", action="version", version=f"krx-news {_version()}")
    sub = parser.add_subparsers(dest="command")

    def ticker_arg(p: argparse.ArgumentParser) -> None:
        """``--ticker``/``-t``(종목코드·회사명 여러 개) 옵션을 붙인다.

        Args:
            p: 옵션을 붙일 하위 명령 파서.
        """
        p.add_argument("--ticker", "-t", nargs="+", default=[], metavar="CODE",
                       help="6자리 종목코드나 DART 회사명(여럿 가능), 예: 005930 삼성전자. "
                            "회사명은 DART_API_KEY 가 있어야 풉니다")

    def common(p: argparse.ArgumentParser, command: str, *, csv_file: bool = True) -> None:
        """``--limit``/``-n`` 과 서로 배타인 출력 형식(``--json``·``--csv``)을 붙인다.

        Args:
            p: 옵션을 붙일 하위 명령 파서.
            command: 명령 이름. ``DEFAULT_LIMITS`` 에서 도움말의 기본 건수를 찾는다.
            csv_file: False 면 ``--csv`` 를 붙이지 않는다(네이버 약관상 저장 금지).
        """
        csv_note = ", --csv 는 전부" if csv_file else ""
        p.add_argument("--limit", "-n", type=int, default=None,
                       help=f"최대 건수 (기본 {DEFAULT_LIMITS[command]}{csv_note})")
        fmt = p.add_mutually_exclusive_group()
        fmt.add_argument("--json", action="store_true", help="JSON 으로 출력")
        if csv_file:
            fmt.add_argument("--csv", metavar="FILE",
                             help="CSV 파일로 저장 (엑셀에서 바로 열리는 UTF-8 BOM)")

    news = sub.add_parser("news", help="연합뉴스 최신 기사 (키 없음, 기본 명령)")
    news.add_argument("--feed", "-f", nargs="+", choices=sorted(FEEDS), help="섹션 (기본 market)")
    ticker_arg(news)
    common(news, "news")

    watch = sub.add_parser("watch", help="새 기사·공시를 실시간으로 (Ctrl+C 로 종료)")
    watch.add_argument("--feed", "-f", nargs="+", choices=sorted(FEEDS), help="섹션 (기본 market)")
    ticker_arg(watch)
    watch.add_argument("--interval", "-i", type=int, default=WATCH_LIMITS.default_interval,
                       help=f"폴링 간격 초 (기본 {WATCH_LIMITS.default_interval})")
    watch.add_argument("--dart-interval", type=int, default=WATCH_LIMITS.default_dart_interval,
                       help=f"DART 공시 폴링 간격 초 (기본 {WATCH_LIMITS.default_dart_interval}, "
                            f"최소 {MIN_DART_INTERVAL})")
    watch.add_argument(
        "--limit", "-n", type=int, default=10,
        help="시작할 때 보여 줄 최근 건수(기사·공시 각각). 0 이면 새로 뜬 것만",
    )
    watch.add_argument("--backlog", action="store_true", help="시작할 때 피드 전체를 보여 준다")
    watch.add_argument("--once", action="store_true", help="한 바퀴만 돌고 끝낸다")
    watch.add_argument("--json", action="store_true",
                       help='항목마다 JSON 한 줄(JSON Lines), "kind" 는 news 또는 disclosure')

    dart = sub.add_parser("dart", help="최근 DART 공시 (DART_API_KEY)")
    ticker_arg(dart)
    dart.add_argument("--keyword", "-k", help="제목 키워드, 예: 유상증자·자기주식·공급계약")
    period = dart.add_mutually_exclusive_group()
    period.add_argument("--days", "-d", type=int, default=None,
                        help=f"최근 며칠 (0=오늘만, 기본 1=어제·오늘). 전 종목은 최대 {MAX_DAYS}, "
                             f"종목을 {MAX_TICKERS_PER_COMPANY_SEARCH}개까지 주면 최대 "
                             f"{MAX_COMPANY_DAYS}")
    period.add_argument("--since", metavar="YYYY-MM-DD",
                        help="이 날짜(KST)부터 오늘까지, 예: 2026-01-01. --days 와 함께 못 씀")
    dart.add_argument("--market", "-m", choices=sorted(MARKETS), help="시장")
    dart.add_argument("--corrections", action="store_true", help="정정·첨부 공시도 포함")
    common(dart, "dart")

    doc = sub.add_parser("doc", help="공시 원문 텍스트 (DART_API_KEY)")
    doc.add_argument("rcept_no", help="14자리 접수번호 (krx-news dart 출력의 URL 끝)")
    doc.add_argument(
        "--max-chars",
        type=int,
        default=QUERY_LIMITS.default_max_chars,
        help=f"최대 글자 수 (기본 {QUERY_LIMITS.default_max_chars})",
    )

    search = sub.add_parser("search", help="네이버 뉴스 검색 (NAVER_CLIENT_ID/SECRET)")
    search.add_argument("query", help="검색어, 예: 삼성전자")
    ticker_arg(search)
    # 네이버 약관은 검색 결과 저장을 금한다(서버 이력 조회용 21일 예외) -- 파일 저장은 주지 않는다.
    common(search, "search", csv_file=False)

    sub.add_parser("doctor", help="키·네트워크·선택 설치 점검 (키 값은 찍지 않음)")
    sub.add_parser("mcp", help="AI 에이전트용 MCP 서버 실행 (pip install 'krx-news-client[mcp]')")
    return parser


_COMMANDS = {
    "news": _cmd_news,
    "watch": _cmd_watch,
    "dart": _cmd_dart,
    "doc": _cmd_doc,
    "search": _cmd_search,
    "doctor": lambda args, out: run_doctor(out),
}


def _tolerate_unencodable(stream: TextIO) -> None:
    """못 쓰는 글자는 ``?`` 로 바꾸게 한다(인코딩은 그대로).

    Windows 에서 출력을 파일·파이프로 돌리면 stdout 이 cp949 라 ✓·이모지·일부 한자를 못 쓴다.
    그대로 두면 ``UnicodeEncodeError`` 로 명령이 멈춘다.

    Args:
        stream: 고칠 스트림(보통 ``sys.stdout``·``sys.stderr``). ``errors`` 가
            ``"strict"`` 이고 ``reconfigure`` 가 있을 때만 바꾸고, 못 바꾸면
            그대로 둔다.
    """
    if getattr(stream, "errors", None) == "strict" and hasattr(stream, "reconfigure"):
        try:
            stream.reconfigure(errors="replace")
        except (ValueError, OSError):  # pragma: no cover - 이미 쓰기 시작한 스트림 등
            pass


def _discard_stdout(stream: TextIO) -> None:
    """쓸 수 없게 된 stdout 을 ``os.devnull`` 로 돌린다.

    그대로 두면 파이썬이 끝날 때 남은 버퍼를 다시 쓰다 "Exception ignored ..." 를 찍고 120 으로
    끝난다(https://docs.python.org/3/library/signal.html#note-on-sigpipe).

    Args:
        stream: 명령이 쓰던 스트림. ``sys.stdout`` 이 아니면 그대로 둔다.
    """
    if stream is not sys.stdout:
        return
    try:
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, stream.fileno())
        os.close(devnull)
    except (OSError, ValueError):  # fileno 가 없는 스트림(테스트 캡처 등)
        pass


def main(argv: Sequence[str] | None = None, out: TextIO | None = None) -> int:
    """``krx-news``·``krx-news-client`` 콘솔 스크립트의 진입점.

    인자가 없거나 첫 인자가 옵션이면(``-h``·``--help``·``--version`` 제외)
    ``news`` 명령으로 본다. 외부 서비스 오류와 잘못된 인자는 트레이스백 대신
    stderr 에 ``krx-news: ...`` 한 줄로 알린다.

    Args:
        argv: 명령행 인자(프로그램 이름 제외). None 이면 ``sys.argv[1:]``.
        out: 명령 출력을 쓸 스트림. None 이면 ``sys.stdout`` 이고, 이때
            stdout·stderr 가 못 쓰는 글자를 ``?`` 로 바꾸게 한다. 오류 한 줄은
            ``out`` 과 상관없이 ``sys.stderr`` 로 간다.

    Returns:
        프로세스 종료 코드. 0 성공, 1 외부 서비스 실패(DART·네이버·연합뉴스·
        HTTP)나 출력 실패(``--csv`` 경로·디스크), 2 잘못된 인자·네이버 키
        없음(``ValueError``), 130 Ctrl+C.

    Raises:
        SystemExit: argparse 가 끝낼 때(``--help``·``--version``·잘못된 옵션),
            DART 키가 없을 때, ``watch`` 폴링 간격이 너무 짧을 때, ``mcp``
            extra 가 없을 때.
    """
    if out is None:
        _tolerate_unencodable(sys.stdout)
        _tolerate_unencodable(sys.stderr)
    out = out or sys.stdout
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser()
    if not argv or argv[0].startswith("-") and argv[0] not in {"-h", "--help", "--version"}:
        argv = ["news", *argv]
    args = parser.parse_args(argv)
    if args.command in DEFAULT_LIMITS and args.limit is None and not getattr(args, "csv", None):
        args.limit = DEFAULT_LIMITS[args.command]
    if args.command == "mcp":
        return _cmd_mcp(args, out)
    try:
        code = asyncio.run(_COMMANDS[args.command](args, out))
        out.flush()  # 버퍼에 남은 글의 쓰기 오류도 여기서 잡는다
        return code
    except KeyboardInterrupt:
        return 130
    except BrokenPipeError:  # `krx-news | head` 처럼 읽는 쪽이 먼저 닫았다. 오류가 아니다
        _discard_stdout(out)
        return 0
    except OSError as e:  # --csv 경로가 없거나 디스크가 찼다
        _discard_stdout(out)
        print(f"krx-news: {e}", file=sys.stderr)
        return 1
    except (
        DartAPIError, DartQuotaExceededError, NaverAPIError, YonhapFeedError, httpx.HTTPError
    ) as e:
        # 외부 서비스 쪽 실패(종료 1). YonhapFeedError 는 ValueError 하위라 아래보다 먼저 잡는다.
        # 예: 방금 접수된 공시는 원문이 아직 없어 DART 가 "014 파일이 존재하지 않습니다".
        # httpx 오류 메시지는 BaseScraper 가 이미 키를 가려 두었다.
        print(f"krx-news: {e}", file=sys.stderr)
        return 1
    except ValueError as e:  # 잘못된 인자·키 없음 -- 트레이스백 대신 한 줄로
        print(f"krx-news: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
