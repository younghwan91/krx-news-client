"""CLI 와 MCP 서버가 같이 쓰는 DART 조회 조각.

두 진입점이 같은 필터·정렬·자르기를 쓰도록 여기 한 곳에 둔다. 라이브러리 사용자도
그대로 쓸 수 있다.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import cast

from krx_news_client.companies import check_ticker, load_companies, looks_like_code
from krx_news_client.models.payloads import DisclosureRow
from krx_news_client.models.schemas import KST, Company, Disclosure
from krx_news_client.scrapers.dart import DartScraper
from krx_news_client.scrapers.toss import is_stock_code, normalize_stock_code, ticker_list
from krx_news_client.settings import QUERY_LIMITS

# 아래 한도의 정의는 ``settings.QUERY_LIMITS`` 다. 모듈 상수는 하위호환 별칭이다.

#: ``corp_code`` 없는 전체 시장 검색은 하루에도 수십 페이지다. 에이전트가 무심코
#: 한 달치를 부르며 키 한도를 태우지 않게 막는다.
MAX_DAYS = QUERY_LIMITS.max_days

#: 종목을 이만큼까지 주면 회사별(``corp_code``)로 검색한다. 회사마다 보통 한 페이지라
#: 전체 시장 스캔(하루 5~15페이지)보다 싸고, DART 의 3개월 기간 제한도 없다. 더 많으면
#: 회사별 호출 수가 전체 스캔을 넘으므로 전체 시장을 받아 거른다.
MAX_TICKERS_PER_COMPANY_SEARCH = QUERY_LIMITS.max_tickers_per_company_search

#: 회사별 검색의 최대 기간(약 10년). DART 공시는 1999년부터 있다.
MAX_COMPANY_DAYS = QUERY_LIMITS.max_company_days

_NAMES_NEED_KEY = (
    "company names need DART_API_KEY to look up their codes (free at https://opendart.fss.or.kr/); "
    "or pass 6-digit codes such as 005930"
)

MARKETS = {"kospi": "Y", "kosdaq": "K", "konex": "N", "etc": "E"}


def stock_code(code: str) -> str:
    """``005930``·``A005930`` → ``005930``. 그 밖의 형식은 ``ValueError``(조용한 0건 방지).

    이 패키지 안에서는 쓰지 않지만, 라이브러리 사용자에게 열린 이름이라 남긴다.

    Args:
        code: 종목코드(``A`` 접두 허용).

    Returns:
        정규화한 6자리 영숫자 종목코드.

    Raises:
        ValueError: 정규화한 값이 숫자로 시작하는 6자리 영숫자가 아니다.
    """
    if not is_stock_code(code):
        raise ValueError(f"ticker must be a 6-character KRX code like 005930, got {code!r}")
    return normalize_stock_code(code).upper()


def _collapse_spaces(text: str) -> str:
    """이어진 공백을 한 칸으로 접고 양끝을 자른다(DART 제목에는 긴 공백 덩어리가 있다).

    Args:
        text: 공시 제목이나 키워드.

    Returns:
        공백을 접은 문자열.
    """
    return " ".join(text.split())


def _market_code(market: str | None) -> str | None:
    """시장 이름(``kospi`` 등) 또는 DART 코드(Y·K·N·E)를 DART ``corp_cls`` 로.

    Args:
        market: ``MARKETS`` 의 키(대소문자 무시) 또는 그 값. 비면 전체 시장.

    Returns:
        DART 법인구분 코드. ``market`` 이 비었으면 None.

    Raises:
        ValueError: 모르는 시장.
    """
    if not market:
        return None
    code = MARKETS.get(market.lower(), market.upper())
    if code not in MARKETS.values():
        raise ValueError(f"unknown market {market!r}; choose from {sorted(MARKETS)}")
    return code


async def ticker_codes(
    values: str | Sequence[str], dart: DartScraper | None
) -> list[str]:
    """종목코드·DART 회사명 → 6자리 종목코드(입력 순서, 중복 제거).

    이름이 하나라도 있으면 DART 회사 목록이 필요하다(``dart`` 가 None 이면 ``ValueError``).
    코드만이면 요청하지 않는다.

    Args:
        values: 종목코드(``005930``·``A005930``) 또는 DART 정식 회사명. 하나면 문자열로
            줘도 된다(글자 단위로 쪼개지 않는다).
        dart: 이름을 풀 때 회사 목록을 받을 스크레이퍼. 코드만 줄 때는 None 이어도 된다.

    Returns:
        6자리 종목코드 목록(입력 순서, 중복 제거).

    Raises:
        ValueError: 형식이 틀린 값, 이름이 있는데 ``dart`` 가 None, 또는 이름을 하나로
            풀 수 없다(``CompanyDirectory.resolve``).
        DartAPIError: 회사 목록을 받다가 DART 가 오류를 줬다.
        DartQuotaExceededError: 회사 목록을 받다가 모든 키의 일한도가 찼다.
    """
    checked = [check_ticker(v) for v in ticker_list(values)]
    if all(looks_like_code(v) for v in checked):
        return list(dict.fromkeys(checked))
    if dart is None:
        raise ValueError(_NAMES_NEED_KEY)
    directory = await load_companies(dart)
    return list(dict.fromkeys(directory.resolve(v).stock_code for v in checked))


async def recent_disclosures(
    dart: DartScraper,
    *,
    tickers: str | Sequence[str] | None = None,
    keyword: str | None = None,
    days: int = 1,
    market: str | None = None,
    include_corrections: bool = False,
    limit: int | None = 50,
    strict: bool = True,
) -> list[Disclosure]:
    """최근 ``days`` 일(오늘 포함, KST) 공시를 걸러 최신 접수 순으로.

    Args:
        dart: 요청에 쓸 DART 스크레이퍼(키 포함).
        tickers: 6자리 종목코드나 DART 회사명(``"삼성전자"``), 하나면 문자열도 된다. 비우면
            전 종목.
            ``MAX_TICKERS_PER_COMPANY_SEARCH``(10)개까지는 회사별로 검색해 호출이 적고
            기간을 ``MAX_COMPANY_DAYS``(약 10년)까지 늘릴 수 있다.
        keyword: 공시 제목에 들어 있어야 할 말(예: ``"유상증자"``, ``"자기주식"``). 이어진
            공백은 한 칸으로 보고 견준다(화면·JSON 의 제목을 그대로 붙여 넣어도 찾는다).
        days: 0 이면 오늘만, 1 이면 어제·오늘(``scrape_disclosures`` 기본과 같음).
            전체 시장 검색(종목 없음 또는 10개 초과)은 하루에 수십 호출이 들어 최대
            ``MAX_DAYS``(7).
        market: ``kospi``·``kosdaq``·``konex``·``etc`` 또는 DART 코드(Y·K·N·E).
        include_corrections: False 면 정정·첨부 공시를 뺀다.
        limit: 돌려줄 최대 건수. None 이면 전부.
        strict: True(기본)면 DART 오류(``DartAPIError``·HTTP 오류)를 그대로 올린다 -- 키
            오류·점검 중을 "공시 없음"으로 돌려주지 않는다. False 면 목록 조회 오류를 로그로
            넘기고 그때까지 받은 것만 준다. 이 값은
            ``DartScraper.scrape_disclosures`` 에 그대로 넘어간다(회사 목록 조회에는 쓰이지
            않는다).

    Returns:
        조건에 맞는 공시, 접수번호(``rcept_no``) 내림차순, 접수번호마다 한 건. 최대
        ``limit`` 건.

    Raises:
        ValueError: 형식이 틀린 종목·모르는 시장, ``days`` 가 범위 밖, ``limit`` 이 1 미만,
            이름을 하나로 풀 수 없다(모두 요청 전 또는 회사 목록 조회 중에).
        DartAPIError: ``strict=True`` 이고 DART 가 오류를 줬다. 회사 목록 조회 중의
            오류는 ``strict`` 와 상관없이 올라온다.
        DartQuotaExceededError: 모든 키의 일한도가 찼다(``strict`` 와 상관없이).
        httpx.HTTPStatusError: ``strict=True`` 이고 HTTP 오류가 났다.
    """
    checked = [check_ticker(t) for t in ticker_list(tickers)]  # 오타는 요청 전에
    per_company = 0 < len(checked) <= MAX_TICKERS_PER_COMPANY_SEARCH
    max_days = MAX_COMPANY_DAYS if per_company else MAX_DAYS
    if not 0 <= days <= max_days:
        scope = "per-company search" if per_company else (
            f"whole-market search; pass up to {MAX_TICKERS_PER_COMPANY_SEARCH} tickers "
            "for longer ranges"
        )
        raise ValueError(f"days must be between 0 and {max_days} ({scope}), got {days}")
    if limit is not None and limit < 1:
        raise ValueError(f"limit must be positive, got {limit}")
    corp_cls = _market_code(market)
    today = datetime.now(tz=KST)
    bgn_de = (today - timedelta(days=days)).strftime("%Y%m%d")
    end_de = today.strftime("%Y%m%d")
    companies: list[Company] = []
    if per_company:
        directory = await load_companies(dart)
        companies = list(dict.fromkeys(directory.resolve(t) for t in checked))
        codes = {c.stock_code for c in companies}
    else:
        codes = set(await ticker_codes(checked, dart))

    needle = _collapse_spaces(keyword or "")

    def keep(d: Disclosure) -> bool:
        """종목·키워드·정정 조건에 맞는가.

        Args:
            d: 검사할 공시.

        Returns:
            남길 공시면 True.
        """
        return (
            (not codes or d.ticker in codes)
            and needle in _collapse_spaces(d.title)
            and (include_corrections or not d.is_correction)
        )

    def enough(found: list[Disclosure]) -> bool:
        """남은 페이지가 결과(접수번호 상위 ``limit`` 건)를 더는 바꿀 수 없는가.

        DART ``list.json`` 은 접수일 내림차순으로 준다(2026-12-07 실제 요청으로 확인:
        페이지를 넘겨도 날짜가 거꾸로 가지 않는다). 같은 날 안에서는 접수번호 순서가
        아니라서, ``limit`` 번째 공시의 접수일보다 이른 날짜가 나온 뒤에야 멈춘다.
        접수번호 앞 8자리가 접수일이다.

        Args:
            found: 지금까지 받은 공시(DART 응답 순서).

        Returns:
            더 받을 필요가 없으면 True. ``limit`` 이 None 이면 언제나 False.
        """
        if limit is None:
            return False
        kept = sorted({d.rcept_no for d in found if keep(d)}, reverse=True)  # 중복은 한 번
        return len(kept) >= limit and found[-1].rcept_no[:8] < kept[limit - 1][:8]

    items: list[Disclosure] = []
    if per_company:
        for company in companies:
            items.extend(
                await dart.scrape_disclosures(
                    bgn_de=bgn_de, end_de=end_de, corp_cls=corp_cls,
                    corp_code=company.corp_code, strict=strict, stop_when=enough,
                )
            )
    else:
        items = await dart.scrape_disclosures(
            bgn_de=bgn_de, end_de=end_de, corp_cls=corp_cls, strict=strict, stop_when=enough
        )
    # 두 경로 모두 접수번호로 한 번만 남긴다. 페이지를 넘기는 사이 새 공시가 접수되면 앞 페이지
    # 끝의 공시가 다음 페이지로 밀려 두 번 온다 -- 백테스트에 이벤트가 하나 더 생기면 안 된다.
    by_no: dict[str, Disclosure] = {}
    for d in items:
        by_no.setdefault(d.rcept_no, d)
    picked = [d for d in by_no.values() if keep(d)]
    # rcept_dt 에 시각이 없어 같은 날끼리는 접수번호가 곧 접수 순서다.
    picked.sort(key=lambda d: d.rcept_no, reverse=True)
    return picked if limit is None else picked[:limit]


async def disclosure_text(
    dart: DartScraper, rcept_no: str, *, max_chars: int = QUERY_LIMITS.default_max_chars
) -> str:
    """접수번호의 원문 파일들을 태그 걷어낸 텍스트 하나로, ``max_chars`` 에서 자른다.

    없는 접수번호면 ``ValueError`` -- 빈 문자열을 "본문 없음"으로 오해하지 않게 한다.

    Args:
        dart: 요청에 쓸 DART 스크레이퍼(키 포함).
        rcept_no: 14자리 DART 접수번호.
        max_chars: 돌려줄 최대 글자 수(1 이상). 넘으면 자르고 생략 안내를 붙인다.

    Returns:
        파일마다 ``## 파일명`` 머리를 단 텍스트를 빈 줄로 이은 문자열.

    Raises:
        ValueError: ``rcept_no`` 가 14자리 숫자가 아니거나, ``max_chars`` 가 1 미만이거나,
            DART 에 그 접수번호의 원문이 없다.
        DartAPIError: DART 가 오류를 줬다.
        DartQuotaExceededError: 모든 키의 일한도가 찼다.
    """
    if not (rcept_no.isdigit() and len(rcept_no) == 14):
        raise ValueError(f"rcept_no must be 14 digits, got {rcept_no!r}")
    if max_chars < 1:
        raise ValueError(f"max_chars must be positive, got {max_chars}")
    documents = await dart.fetch_document(rcept_no)
    if not documents:
        raise ValueError(f"DART has no document for rcept_no {rcept_no}")
    text = "\n\n".join(f"## {doc.filename}\n\n{doc.text}" for doc in documents)
    if len(text) > max_chars:
        omitted = len(text) - max_chars
        url = f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcept_no}"
        text = (
            f"{text[:max_chars]}\n\n"
            f"[... {omitted:,}자 생략 -- max_chars 를 늘리거나 {url} 에서 더 읽기]"
        )
    return text


def to_disclosure_row(d: Disclosure) -> DisclosureRow:
    """에이전트·JSON 출력용 납작한 행(``DisclosureRow``). 날짜는 접수일(KST).

    Args:
        d: 바꿀 공시.

    Returns:
        ``rcept_no``·``date``(``YYYY-MM-DD``)·``company``·``ticker``·``title``(공백 접음)·
        ``market``·``is_correction``·``url`` 키를 가진 ``DisclosureRow``.
    """
    return {
        "rcept_no": d.rcept_no,
        # UTC 로 읽어 온 값(DB 왕복 등)이면 .date() 가 하루 앞이 된다 -- 접수일은 KST 날짜다.
        "date": d.published_at.astimezone(KST).date().isoformat(),
        "company": d.company,
        "ticker": d.ticker,
        "title": _collapse_spaces(d.title),
        "market": d.corp_cls,
        "is_correction": d.is_correction,
        "url": d.url,
    }


def disclosure_row(d: Disclosure) -> dict[str, str | bool]:
    """``to_disclosure_row`` 와 같은 값을 예전 반환 타입(``dict[str, str | bool]``)으로.

    기존 호출부(CLI·MCP·소비자)의 타입 표기를 깨지 않으려고 남긴다. 새 코드는
    ``to_disclosure_row`` 로 ``DisclosureRow`` 를 받는다.

    Args:
        d: 바꿀 공시.

    Returns:
        ``to_disclosure_row(d)`` 와 같은 키·값의 dict.
    """
    return cast("dict[str, str | bool]", to_disclosure_row(d))
