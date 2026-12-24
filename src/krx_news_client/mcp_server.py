"""AI 에이전트(Claude·Cursor 등)용 MCP 서버 -- DART 공시 전용.

::

    uvx --from "krx-news-client[mcp]" krx-news-client-mcp

**왜 뉴스 도구가 없나.** 연합뉴스 RSS 는 "AI 학습 및 활용 금지", 네이버 검색 API 약관은
결과를 AI 입력으로 쓰는 것을 금한다(README "뉴스 소스와 이용 조건", 2026-11-26 확인).
MCP 도구 결과는 그대로 LLM 입력이 되므로 두 소스는 여기 넣지 않는다. DART 는 금융감독원
공식 Open API 라 이 제약이 없다.

``mcp`` 패키지는 이 모듈에서만 import 한다 -- 기본 설치(``pip install krx-news-client``)에
의존성을 더하지 않는다.
"""

from __future__ import annotations

import argparse
import functools
import json
import sys
from collections.abc import Awaitable, Callable, Sequence
from typing import TYPE_CHECKING, Annotated, Any

import httpx

from krx_news_client._version import package_version
from krx_news_client.queries import (
    MAX_COMPANY_DAYS,
    MAX_DAYS,
    disclosure_row,
    disclosure_text,
    recent_disclosures,
)
from krx_news_client.scrapers.dart import DartAPIError, DartQuotaExceededError, DartScraper
from krx_news_client.settings import DART_API_KEY_ENV, QUERY_LIMITS

if TYPE_CHECKING:
    # 타입 표기 전용. 실제 import 는 build_server 안에서 한다(mcp 는 선택 설치).
    from mcp.server.mcpserver import MCPServer

_INSTRUCTIONS = f"""\
한국 상장사 DART 전자공시를 읽는 도구입니다.
1) recent_disclosures 로 최근 공시를 찾고(종목코드나 회사명·제목 키워드·시장으로 거름),
2) read_disclosure 에 그 결과의 rcept_no 를 넣어 원문 본문을 읽습니다.
종목을 주면 회사별로 검색해 최대 {MAX_COMPANY_DAYS}일까지 볼 수 있습니다. 종목 없이
전체 시장을 볼 때는 하루치에도 DART 호출이 수십 번 들어 최대 {MAX_DAYS}일입니다.
회사명은 DART 정식 이름이어야 합니다(현대차가 아니라 현대자동차). 틀리면 오류에 후보가 나옵니다.
공시 접수일은 KST 날짜이고 시각은 없습니다.
답할 때 공시 URL(dart.fss.or.kr)을 출처로 함께 보여 주세요. 투자 권유는 하지 마세요.
"""

#: 도구 하나가 한 번에 돌려주는 상한. 결과는 그대로 모델의 컨텍스트에 들어간다.
#: 라이브러리와 CLI 에는 적용하지 않는다.
MAX_ROWS = 200
MAX_TEXT_CHARS = 100_000

_MISSING_KEY = (
    f"{DART_API_KEY_ENV} is not set. Get a free key at https://opendart.fss.or.kr/ and add it "
    "to this server's env in your MCP client config."
)


def build_server(
    dart_factory: Callable[[], DartScraper] = DartScraper.from_env,
) -> MCPServer:
    """서버 객체를 만든다. 테스트는 ``dart_factory`` 로 목 스크레이퍼를 넣는다.

    도구 ``recent_disclosures``·``read_disclosure``(둘 다 읽기 전용)와 프롬프트
    ``disclosure_briefing`` 을 등록한다. 뉴스 도구는 넣지 않는다(모듈 설명 참고).

    Args:
        dart_factory: 도구를 부를 때마다 새 ``DartScraper`` 를 만드는 함수.
            ``ValueError``(키 없음)를 내면 도구는 발급 안내가 담긴
            ``ToolError`` 로 답한다.

    Returns:
        ``run("stdio")`` 로 띄울 수 있는 MCP 서버.

    Raises:
        SystemExit: ``mcp`` extra 가 설치되지 않았을 때(설치 명령 안내).
    """
    try:
        from mcp.server.mcpserver import MCPServer
        from mcp.server.mcpserver.exceptions import ToolError
        from mcp.types import CallToolResult, TextContent, ToolAnnotations
    except ImportError as e:  # pragma: no cover - 설치 안내
        raise SystemExit(
            'krx-news-client-mcp needs the mcp extra: pip install "krx-news-client[mcp]"'
        ) from e

    class StrictServer(MCPServer):
        """모르는 인자를 거절하는 서버. SDK 는 조용히 버린다.

        ``ticker`` 를 ``tickers`` 로 잘못 적은 호출이 전체 시장 결과를 정상 응답으로 받으면,
        모델은 엉뚱한 회사의 공시를 그 종목의 것으로 답한다.
        """

        async def call_tool(self, name: str, arguments: dict[str, Any], *args: Any, **kwargs: Any):
            """인자 이름을 도구 스키마와 견준 뒤 부른다.

            Args:
                name: 도구 이름.
                arguments: 클라이언트가 보낸 인자.
                *args: SDK 가 넘기는 나머지 위치 인자(문맥).
                **kwargs: SDK 가 넘기는 나머지 키워드 인자.

            Returns:
                도구 결과.

            Raises:
                ToolError: 스키마에 없는 인자가 있다.
            """
            for tool in await self.list_tools():
                known = tool.input_schema.get("properties", {})
                unknown = sorted(set(arguments) - set(known))
                if tool.name == name and unknown:
                    raise ToolError(
                        f"unknown argument(s) {', '.join(unknown)}; {name} takes {', '.join(known)}"
                    )
            return await super().call_tool(name, arguments, *args, **kwargs)

    server = StrictServer(
        name="krx-news-client",
        title="DART 전자공시 (Korean stock filings)",
        instructions=_INSTRUCTIONS,
        website_url="https://github.com/younghwan91/krx-news-client#ai-에이전트mcp",
        version=package_version(),
    )
    read_only = ToolAnnotations(readOnlyHint=True, openWorldHint=True, idempotentHint=True)

    def open_dart() -> DartScraper:
        """``dart_factory`` 로 스크레이퍼를 만든다.

        Returns:
            새 ``DartScraper``. 호출자가 ``async with`` 로 닫는다.

        Raises:
            ToolError: 키가 없을 때(``_MISSING_KEY`` 안내).
        """
        try:
            return dart_factory()
        except ValueError as e:
            raise ToolError(_MISSING_KEY) from e

    def expected_errors(
        fn: Callable[..., Awaitable[Any]],
    ) -> Callable[..., Awaitable[Any]]:
        """잘못된 인자·DART 오류는 모델이 읽고 고칠 수 있게 메시지째 돌려준다.

        SDK 는 ``ToolError`` 가 아닌 예외의 메시지를 숨긴다("Error executing tool").
        재시도 뒤에도 실패한 HTTP 오류(DART 점검·503)도 그대로 알려, 모델이 "공시 없음"이
        아니라 "DART 에 닿지 못함"이라고 답하게 한다. 메시지의 키는 이미 가려져 있다.

        ``functools.wraps`` 로 감싸므로 SDK 는 ``__wrapped__`` 를 따라가 원래 함수의
        시그니처·docstring 으로 도구 스키마와 설명을 만든다.

        Args:
            fn: 감쌀 비동기 도구 함수.

        Returns:
            ``ValueError``·``DartAPIError``·``DartQuotaExceededError``·
            ``httpx.HTTPError`` 를 ``ToolError`` 로 바꿔 올리는 래퍼.
        """

        @functools.wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            """``fn`` 을 부르고, 예상한 오류를 ``ToolError`` 로 바꾼다.

            Args:
                *args: ``fn`` 에 그대로 넘길 위치 인자.
                **kwargs: ``fn`` 에 그대로 넘길 키워드 인자.

            Returns:
                ``fn`` 의 반환값.

            Raises:
                ToolError: ``fn`` 이 ``ValueError``·``DartAPIError``·
                    ``DartQuotaExceededError``·``httpx.HTTPError`` 를 냈을 때.
                    메시지는 원래 예외의 ``str``.
            """
            try:
                return await fn(*args, **kwargs)
            except (ValueError, DartAPIError, DartQuotaExceededError, httpx.HTTPError) as e:
                raise ToolError(str(e)) from e

        return wrapper

    async def recent_disclosures_tool(
        ticker: str | None = None,
        keyword: str | None = None,
        days: int = 1,
        market: str | None = None,
        include_corrections: bool = False,
        limit: int = 30,
    ) -> CallToolResult:
        """Recent Korean DART filings (공시), newest first.

        Args:
            ticker: 6-digit KRX code such as "005930", or the company name as DART lists it
                such as "삼성전자" or "현대자동차" (not "현대차"). Omit for the whole market.
            keyword: Text the filing title must contain, in Korean, e.g. "유상증자" (rights
                offering), "자기주식" (buyback), "공급계약" (supply contract), "배당" (dividend).
            days: 0 = today only, 1 = yesterday and today (default). Up to 3660 with a
                ticker, up to 7 for the whole market.
            market: "kospi", "kosdaq", "konex" or "etc".
            include_corrections: Include amended (정정) filings. They are left out by default.
            limit: Maximum rows, default 30, at most 200. A note follows when more match.

        Each row has rcept_no; pass it to read_disclosure for the full text.

        Returns:
            Rows with rcept_no, date (KST filing date), company, ticker, title,
            market, is_correction and url (dart.fss.or.kr).
        """
        if not 1 <= limit <= MAX_ROWS:
            raise ValueError(f"limit must be between 1 and {MAX_ROWS}, got {limit}")
        if not ticker and days > MAX_DAYS:
            raise ValueError(
                f"days must be at most {MAX_DAYS} for the whole market, got {days}; "
                f"pass ticker to search one company up to {MAX_COMPANY_DAYS} days back"
            )
        async with open_dart() as dart:
            items = await recent_disclosures(
                dart,
                tickers=[ticker] if ticker else None,
                keyword=keyword,
                days=days,
                market=market,
                include_corrections=include_corrections,
                limit=limit + 1,  # 하나 더 받아 잘렸는지 안다
            )
        rows = [dict(disclosure_row(d)) for d in items[:limit]]
        notes = []
        if not rows:
            notes.append(f"No filings match (days={days}).")
        if len(items) > limit:
            notes.append(
                f"Only the newest {limit} are shown and more match. Raise limit (at most "
                f"{MAX_ROWS}) or narrow days or keyword; do not report {limit} as the total."
            )
        if not rows and not include_corrections:
            notes.append(
                "Amended (정정) filings were left out; set include_corrections=true to see them."
            )
        texts = [json.dumps(row, ensure_ascii=False, indent=2) for row in rows] + notes
        return CallToolResult(
            content=[TextContent(type="text", text=text) for text in texts],
            structured_content={"result": rows},
        )

    # SDK 는 반환 타입으로 결과 스키마를 만든다. 이 모듈의 표기는 문자열로 남고(annotations)
    # CallToolResult 는 이 함수 안에서만 import 하므로, SDK 가 이름을 찾지 못한다. 실제 타입을
    # 넣어 등록한다.
    recent_disclosures_tool.__annotations__["return"] = Annotated[
        CallToolResult, list[dict[str, Any]]
    ]
    server.tool(name="recent_disclosures", title="최근 DART 공시 찾기", annotations=read_only)(
        expected_errors(recent_disclosures_tool)
    )

    @server.tool(title="공시 원문 읽기", annotations=read_only)
    @expected_errors
    async def read_disclosure(
        rcept_no: str, max_chars: int = QUERY_LIMITS.default_max_chars
    ) -> str:
        """Full text of one DART filing, tags stripped, truncated at max_chars.

        Args:
            rcept_no: 14-digit receipt number from recent_disclosures (or the end of a
                dart.fss.or.kr URL).
            max_chars: Maximum characters to return (default 8000, at most 100000). Raise it
                to read on.

        Returns:
            The filing text. When cut, it ends with a note of how many characters
            were left out.
        """
        if max_chars > MAX_TEXT_CHARS:
            raise ValueError(
                f"max_chars must be at most {MAX_TEXT_CHARS}, got {max_chars}; "
                "read the rest of a longer filing at its dart.fss.or.kr URL"
            )
        async with open_dart() as dart:
            return await disclosure_text(dart, rcept_no, max_chars=max_chars)

    @server.prompt(title="종목 공시 브리핑")
    def disclosure_briefing(ticker: str, days: str = "7") -> str:
        """한 종목의 최근 공시를 찾아 원문을 읽고 브리핑한다.

        Args:
            ticker: 6자리 종목코드나 DART 회사명.
            days: 최근 며칠(기본 "7"). 프롬프트 문구에 그대로 들어간다.

        Returns:
            모델에게 줄 지시문.
        """
        return (
            f"recent_disclosures(ticker={ticker!r}, days={days}) 로 공시를 찾고, 정정이 아닌 "
            "주요 공시 3건까지 read_disclosure 로 원문을 읽어 무엇이 결정됐는지(금액·일정·상대방) "
            "한 건에 세 줄로 정리해 줘. 각 공시 URL 을 붙이고, 투자 판단은 하지 마."
        )

    return server


def main(argv: Sequence[str] | None = None) -> int:
    """``krx-news-client-mcp`` 진입점: stdio MCP 서버를 띄운다.

    Args:
        argv: 명령행 인자(프로그램 이름 제외). None 이면 ``sys.argv[1:]``.

    Returns:
        프로세스 종료 코드. ``--version`` 이면 버전을 찍고 0, 아니면 서버가
        끝난 뒤 0.

    Raises:
        SystemExit: argparse 가 끝낼 때(``--help``·잘못된 옵션), 또는 ``mcp``
            extra 가 설치되지 않았을 때.
    """
    parser = argparse.ArgumentParser(
        prog="krx-news-client-mcp",
        description="DART 공시를 AI 에이전트에 주는 MCP 서버 (stdio). DART_API_KEY 가 필요합니다.",
        epilog=(
            "Claude Code: claude mcp add krx-news -e DART_API_KEY=... -- "
            'uvx --from "krx-news-client[mcp]" krx-news-client-mcp'
        ),
    )
    parser.add_argument("--version", action="store_true", help="버전을 찍고 끝낸다")
    args = parser.parse_args(list(sys.argv[1:] if argv is None else argv))
    if args.version:
        print(f"krx-news-client-mcp {package_version()}")
        return 0
    build_server().run("stdio")
    return 0


__all__ = ["build_server", "main"]


if __name__ == "__main__":
    sys.exit(main())
