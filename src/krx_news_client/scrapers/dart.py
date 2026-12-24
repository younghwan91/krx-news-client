from __future__ import annotations

import asyncio
import calendar
import io
import logging
import re
import zipfile
import zlib
from collections.abc import Callable, Mapping, Sequence
from datetime import date, datetime, timedelta
from typing import IO, Any, NamedTuple, TypeVar

import httpx
from lxml import etree

from krx_news_client.models.schemas import (
    KST,
    Company,
    Disclosure,
    DisclosureDocument,
    NewsArticle,
    NewsSource,
    is_correction,
)
from krx_news_client.redact import install_log_masking
from krx_news_client.scrapers.base import BaseScraper
from krx_news_client.settings import DART_KEY_ENV, read_env_values

logger = logging.getLogger(__name__)

DETAIL_URL = "https://dart.fss.or.kr/dsaf001/main.do?rcept_no={rcept_no}"

#: ``from_env`` 가 순서대로 읽는 환경변수(scalp-it ``adapters/dart.py`` 와 같은 이름).
#: 정의는 ``settings.DART_KEY_ENV``; 이 이름은 하위호환 별칭이다.
DEFAULT_KEY_ENV = DART_KEY_ENV

#: ``corp_code`` 없이 list.json 을 부르면 검색기간이 **달력 3개월**로 제한된다
#: (``100 corp_code가 없는 경우 검색기간은 3개월만 가능합니다``). 90일 고정으로
#: 자르면 2월이 낀 구간에서 이 오류가 난다.
MAX_SPAN_MONTHS = 3
#: 공시 원문 zip 을 풀었을 때 허용하는 크기 합계(바이트). 사업보고서 묶음도 수십 MB 안쪽이다.
#: 넘으면 압축 폭탄이거나 DART 쪽 이상으로 보고 `DartAPIError` 를 낸다.
MAX_DOCUMENT_BYTES = 50 * 1024 * 1024

#: DART 응답 status. 일한도 소진 시 이 값이 온다.
QUOTA_EXHAUSTED_STATUS = "020"

#: DART 의 짧은 메시지만으로는 다음에 할 일을 알기 어려운 상태에 덧붙이는 말.
_STATUS_HINTS = {
    "010": " -- check DART_API_KEY (`krx-news doctor` tests it)",
    "014": " -- a filing just received may not have its text yet; retry later or open it on "
    "dart.fss.or.kr",
}
_OK = "000"
_NO_DATA = "013"


class DartQuotaExceededError(Exception):
    """구성된 DART API 키가 **전부** 일한도(020)를 소진했다.

    호출부(예: 여러 키를 순환하는 상위 오케스트레이터)가 "그 날짜 범위에
    공시가 없었다"(status=013, 조용히 빈 리스트 반환)와 "한도 초과로 못
    가져왔다"를 구분할 수 있도록 별도 예외로 알린다 — 둘 다 빈 리스트로
    뭉개면 백테스팅용 히스토리에 조용한 결측이 생긴다.
    """


class DartAPIError(Exception):
    """DART가 성공(000)·데이터없음(013)·한도초과(020) 외의 상태를 돌려주었다.

    ``search_disclosures``/``search_disclosures_all``은 이 오류를 그대로
    올린다(엄격) -- 백필처럼 결측을 조용히 넘기면 안 되는 호출부를 위해서다.
    ``scrape_disclosures``(기존 "최근 뉴스 피드" 용도)는 이 오류를 페이지
    단위로 잡아 로그만 남기고 계속하는 예전 관용적(lenient) 동작을 유지한다.
    """


def _add_months(day: date, months: int) -> date:
    """달력 월 더하기. 말일 넘침(1/31 + 1개월)은 그 달 말일로 자른다.

    Args:
        day: 기준 날짜.
        months: 더할 개월 수.

    Returns:
        ``months`` 개월 뒤의 같은 일(그 달에 없으면 말일).
    """
    month_index = day.month - 1 + months
    year, month = day.year + month_index // 12, month_index % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def quarter_ranges(start: str, end: str) -> list[tuple[str, str]]:
    """``[start, end]``(``YYYYMMDD``)를 **달력 3개월 이하** 구간들로 쪼갠다.

    DART 가 ``corp_code`` 없는 검색을 3개월로 제한하므로 여러 해 백필은 이렇게
    나눠 불러야 한다(scalp-it ``cli_dart.py`` 에서 옮김, pandas 의존 제거).

    Args:
        start: 시작일, ``YYYYMMDD``(포함).
        end: 종료일, ``YYYYMMDD``(포함).

    Returns:
        ``(구간 시작, 구간 끝)`` ``YYYYMMDD`` 쌍의 목록. 구간은 이어지고 겹치지
        않는다.

    Raises:
        ValueError: ``start``·``end`` 가 ``YYYYMMDD`` 형식이 아니거나 ``start`` 가
            ``end`` 보다 늦다(빈 목록을 돌려주면 백필이 그 기간을 "공시 없음"으로
            적재한다).
    """
    cursor = datetime.strptime(start, "%Y%m%d").date()
    finish = datetime.strptime(end, "%Y%m%d").date()
    if cursor > finish:
        raise ValueError(f"start {start} is after end {end}")
    ranges: list[tuple[str, str]] = []
    while cursor <= finish:
        stop = min(_add_months(cursor, MAX_SPAN_MONTHS) - timedelta(days=1), finish)
        ranges.append((cursor.strftime("%Y%m%d"), stop.strftime("%Y%m%d")))
        cursor = stop + timedelta(days=1)
    return ranges


#: 이 태그 안의 글은 본문에 넣지 않는다. ``style``·``script``·``head`` 는 표시되는 글이 아니고,
#: 나머지는 예전 구현(BeautifulSoup ``get_text``)이 빼던 것이라 그대로 뺀다.
_NO_TEXT_TAGS = frozenset({"style", "script", "head", "template", "rt", "rp"})
_SPACES_RE = re.compile(r"[ \t\u00a0]+")


class _TextCollector:
    """lxml 파서 target. 트리를 만들지 않고 숨기는 태그 밖의 글만 모은다.

    태그·주석·처리 명령이 나올 때마다 줄을 끊는다(``앞<!-- -->뒤`` 는 두 줄). 한 조각이
    ``data`` 여러 번에 나뉘어 올 수 있어(``A&amp;B``) 글 사이가 아니라 이벤트마다 끊는다.
    """

    def __init__(self) -> None:
        self._parts: list[str] = []
        self._hidden = 0  # 열려 있는 ``_NO_TEXT_TAGS`` 수

    def _cut(self, *_: object) -> None:
        self._parts.append("\n")

    def start(self, tag: str, attrib: object) -> None:
        self._cut()
        if tag in _NO_TEXT_TAGS:
            self._hidden += 1

    def end(self, tag: str) -> None:
        """닫는 태그. 파서는 닫지 않은 태그에도 짝을 맞춰 부른다."""
        self._cut()
        if tag in _NO_TEXT_TAGS:
            self._hidden -= 1

    def data(self, data: str) -> None:
        if not self._hidden:
            self._parts.append(data)

    comment = pi = doctype = _cut

    def close(self) -> str:
        return "".join(self._parts)


def _html_to_text(markup: str) -> str:
    """공시 원문 마크업에서 태그를 걷어낸 텍스트를 만든다.

    ``style``·``script``·``head`` 는 버리고, 줄마다 연속 공백(NBSP 포함)을 하나로
    줄인 뒤 빈 줄을 뺀다.

    Args:
        markup: 공시 원문(XML/HTML) 문자열.

    Returns:
        줄바꿈으로 이은 본문 텍스트.
    """
    # 원문은 XML(dart4.xsd)이지만 태그를 걷어낸 텍스트만 필요해 HTML 파서로 읽는다(깨진
    # 마크업에 관대하다). 사업보고서는 수 MB 라 트리(BeautifulSoup 는 1MB 에 1초 남짓)를 만들지
    # 않고 파서가 주는 글만 받는다. 맨 앞 BOM 하나는 뗀다(예전 구현과 같다).
    parser = etree.HTMLParser(target=_TextCollector(), recover=True)
    parser.feed(markup.removeprefix("\ufeff"))
    lines = (line.strip() for line in _SPACES_RE.sub(" ", parser.close()).splitlines())
    return "\n".join(line for line in lines if line)


def parse_corp_code_xml(content: bytes) -> list[Company]:
    """``corpCode.xml`` zip(또는 압축을 푼 XML) → 상장사(종목코드가 있는 곳)만.

    압축을 풀면 XML 이 약 30MB 라 통째로 메모리에 올리지 않는다. zip 안 파일을 바로
    스트리밍으로 읽고(``_parse_corp_code_stream``), 처리한 ``<list>`` 요소는 비운다.
    엔티티 확장·네트워크 접근은 끈다.

    Args:
        content: DART 가 준 zip 바이트(``PK`` 로 시작) 또는 XML 바이트.

    Returns:
        ``stock_code`` 가 있는 회사만 담은 ``Company`` 목록.

    Raises:
        DartAPIError: zip 이 깨졌거나 비었거나, XML 이 깨졌다(전송이 잘린 경우 등).
    """
    if content[:2] != b"PK":
        return _parse_corp_code_stream(io.BytesIO(content))
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            names = [n for n in archive.namelist() if not n.endswith("/")]
            if not names:
                raise DartAPIError("DART corpCode zip is empty")
            with archive.open(names[0]) as stream:
                return _parse_corp_code_stream(stream)
    except (zipfile.BadZipFile, EOFError, zlib.error) as e:
        raise DartAPIError(f"DART corpCode zip is broken: {e}") from e


def _parse_corp_code_stream(stream: IO[bytes]) -> list[Company]:
    """``corpCode.xml`` 스트림을 ``<list>`` 요소 단위로 읽어 상장사만 모은다.

    ``iterparse`` 로 한 요소씩 읽고 바로 비워, 피크 메모리가 XML 크기에 비례하지 않는다.

    Args:
        stream: XML 바이트 스트림.

    Returns:
        ``stock_code`` 가 있는 회사만 담은 ``Company`` 목록(문서 순서).

    Raises:
        DartAPIError: XML 이 깨졌다.
    """
    companies: list[Company] = []
    # 30MB 라 huge_tree 가 필요하다. 대신 엔티티 확장은 끈다(엔티티 폭탄 방지).
    events = etree.iterparse(
        stream, events=("end",), tag="list",
        huge_tree=True, resolve_entities=False, no_network=True,
    )
    try:
        for _, element in events:
            row = {child.tag: (child.text or "").strip() for child in element}
            # 읽은 요소와 앞 형제들을 버려 트리가 쌓이지 않게 한다.
            element.clear(keep_tail=True)
            parent = element.getparent()
            while parent is not None and element.getprevious() is not None:
                del parent[0]
            if row.get("stock_code"):
                companies.append(
                    Company(
                        corp_code=row.get("corp_code", ""),
                        name=row.get("corp_name", ""),
                        stock_code=row["stock_code"],
                        eng_name=row.get("corp_eng_name", ""),
                        modify_date=row.get("modify_date", ""),
                    )
                )
    except etree.XMLSyntaxError as e:
        raise DartAPIError(f"DART corpCode XML is broken: {e}") from e
    return companies


def _receipt_date(text: str) -> datetime | None:
    """``YYYYMMDD`` 접수일을 그날 00:00 KST(tz 있음)로 읽는다.

    Args:
        text: ``YYYYMMDD`` 문자열.

    Returns:
        tz 있는 ``datetime``. 형식이 틀리면 None.
    """
    try:
        return datetime.strptime(text, "%Y%m%d").replace(tzinfo=KST)
    except ValueError:
        return None


def _json_object(resp: httpx.Response, what: str) -> dict[str, Any]:
    """DART JSON 응답을 dict 로 읽는다. 점검 안내 HTML 같은 응답은 ``DartAPIError``.

    ``resp.json()`` 의 ``JSONDecodeError`` 는 ``ValueError`` 의 하위라, 그대로 두면 CLI 는
    "잘못된 인자"(종료 코드 2), MCP 는 "인자를 고쳐라"로 다룬다. DART 쪽 문제로 알린다.

    Args:
        resp: DART 응답.
        what: 오류 메시지에 넣을 API 이름(예: ``"list.json"``).

    Returns:
        응답 JSON 객체.

    Raises:
        DartAPIError: 본문이 JSON 이 아니거나 JSON 객체가 아니다.
    """
    content_type = resp.headers.get("content-type", "?")
    try:
        data = resp.json()
    except ValueError as e:
        raise DartAPIError(
            f"DART {what} returned non-JSON ({content_type}); DART may be under maintenance"
        ) from e
    if not isinstance(data, dict):
        raise DartAPIError(f"DART {what} returned {type(data).__name__}, not a JSON object")
    return data


def _decode(raw: bytes) -> str:
    """DART 원문 바이트를 UTF-8, 안 되면 cp949 로 읽는다.

    Args:
        raw: 원문 바이트.

    Returns:
        디코딩한 문자열. 둘 다 실패하면 UTF-8 로 읽고 깨진 바이트는 대체 문자로.
    """
    # 원문 meta 는 euc-kr 이라고 적혀 있어도 실제 바이트는 UTF-8 인 경우가 많다.
    for encoding in ("utf-8", "cp949"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


_T = TypeVar("_T")


class _Rejected(NamedTuple):
    """DART 가 성공(000)·데이터 없음(013)이 아닌 상태로 답했다.

    Attributes:
        status: DART 상태 코드. 응답에서 못 읽었으면 list.json 은 None, zip API 는 ``"?"``.
        message: DART 가 준 설명.
    """

    status: str | None
    message: str | None


def _read_list_page(resp: httpx.Response) -> dict[str, Any] | _Rejected:
    """``list.json`` 응답 한 페이지를 읽는다.

    Args:
        resp: DART 응답.

    Returns:
        성공(000)이면 ``list`` 키를 채운 응답 dict, 데이터 없음(013)이면 ``list=[]``·
        ``total_page=0``·``total_count=0`` 으로 채운 dict, 그 밖의 상태는 ``_Rejected``.

    Raises:
        DartAPIError: 본문이 JSON 객체가 아니다(점검 안내 HTML 등).
    """
    data = _json_object(resp, "list.json")
    status = data.get("status")
    if status == _OK:
        data.setdefault("list", [])
        return data
    if status == _NO_DATA:
        # 공시가 하루도 없는 구간은 실제로 존재한다. 오류가 아니다.
        return {**data, "list": [], "total_page": 0, "total_count": 0}
    return _Rejected(status, data.get("message"))


def _unseen_rows(rows: Sequence[dict[str, Any]], seen: set[str]) -> list[dict[str, Any]]:
    """앞 페이지에서 이미 받은 접수번호를 뺀 행들. ``seen`` 에 새 접수번호를 더한다.

    페이지를 넘기는 사이 새 공시가 접수되면 앞 페이지 끝의 공시가 다음 페이지로 밀려 두 번
    온다. 백테스트 입력에 이벤트가 하나 더 생기면 안 된다.

    Args:
        rows: ``list.json`` 한 페이지의 원본 행.
        seen: 지금까지 받은 접수번호. 제자리에서 바꾼다.

    Returns:
        처음 보는 행(순서 그대로). 접수번호가 없는 행은 견줄 수 없으므로 남긴다.
    """
    fresh: list[dict[str, Any]] = []
    for row in rows:
        rcept_no = str(row.get("rcept_no") or "")
        if rcept_no in seen:
            continue
        if rcept_no:
            seen.add(rcept_no)
        fresh.append(row)
    return fresh


def _read_zip(resp: httpx.Response) -> bytes | None | _Rejected:
    """zip 을 주는 API(``corpCode.xml``·``document.xml``)의 응답을 읽는다.

    DART 는 성공 시 zip 을, 실패 시 ``<result><status>`` XML 을 준다.

    Args:
        resp: DART 응답.

    Returns:
        zip 바이트, 데이터 없음(013)이면 None, 그 밖의 상태는 ``_Rejected``(상태를 못
        읽으면 ``?``).
    """
    content = resp.content
    if content[:2] == b"PK":
        return content
    status_match = re.search(rb"<status>(\d+)</status>", content)
    message_match = re.search(rb"<message>(.*?)</message>", content, re.S)
    status = status_match.group(1).decode() if status_match else "?"
    if status == _NO_DATA:
        return None
    return _Rejected(status, _decode(message_match.group(1)) if message_match else "")


class DartScraper(BaseScraper):
    """DART OpenAPI(공식, 키 필요) 공시 클라이언트.

    여러 키를 주면 한도 초과(020)마다 다음 키로 넘긴다. 엄격 경로
    (``search_disclosures*``·``fetch_companies``·``fetch_document``)는 오류를 올리고,
    ``scrape_disclosures`` 는 기본으로 관용적이다(``strict`` 로 바꿀 수 있다).

    Attributes:
        source: ``NewsSource.DART``.
        base_url: DART OpenAPI 기본 URL.
        min_delay: 요청 사이 최소 지연(초). 기본 0 -- 아래 주석 참고.
        max_delay: 요청 사이 최대 지연(초). 기본 0.
        api_keys: 로테이션할 API 키 목록(빈 문자열은 뺀다).
        api_key: 첫 번째 키(없으면 ``""``). 단일 키 호출부와의 하위호환용.
    """

    source = NewsSource.DART
    base_url = "https://opendart.fss.or.kr/api"

    #: BaseScraper's 0.5-2.0s randomized delay exists to be polite to Toss's
    #: unofficial dashboard scrape. DART is an official, keyed API whose only
    #: real constraint is the daily quota (enforced server-side via status
    #: 020, handled by key rotation above) -- inheriting Toss's throttle here
    #: would make a multi-year backfill (tens of thousands of calls) take
    #: hours instead of minutes for no correctness benefit. A caller wanting
    #: to be gentler can still pass ``sleep`` at the call site (scalp-it's
    #: former adapter did, at 0.05s).
    min_delay: float = 0.0
    max_delay: float = 0.0

    def __init__(self, api_key: str | Sequence[str]) -> None:
        """키(들)로 스크레이퍼를 만들고 DART 키 로그 마스킹을 건다.

        Args:
            api_key: 단일 키(문자열) 또는 여러 키(로테이션용 시퀀스). 여러 키는
                일 20,000건 한도를 넘겨야 하는 대량 백필에 필요하다 -- scalp-it이
                10년치 공시 수집에 키 3개를 로테이션하던 로직을 여기로 옮겼다.
                앞뒤 공백은 자르고 빈 키는 버린다.
        """
        super().__init__()
        # 키는 URL 쿼리로만 보낼 수 있어 httpx 의 ``HTTP Request:`` INFO 로그에 그대로
        # 실린다. 사용자 로그 레벨은 건드리지 않고, 레코드에서 값만 ``***`` 로 가린다.
        # (import 시가 아니라 여기서 -- 라이브러리를 import 만 한 코드의 로깅을 바꾸지 않는다.)
        install_log_masking()
        keys = [api_key] if isinstance(api_key, str) else [str(k) for k in api_key]
        self.api_keys: list[str] = [k.strip() for k in keys if k.strip()]
        #: 단일 키만 쓰던 기존 호출부와의 하위호환(``self.api_key`` 참조).
        self.api_key = self.api_keys[0] if self.api_keys else ""
        self._key_cursor = 0
        #: 마지막 응답이 한도 초과(020)였던 키. 빼지 않고 순서만 뒤로 미룬다 -- 한도가 언제
        #: 풀리는지 몰라도 되고, 나머지 키가 막혀 다시 써 봤을 때 성공하면 표시를 지운다.
        self._exhausted: set[str] = set()

    @classmethod
    def from_env(
        cls,
        names: Sequence[str] = DEFAULT_KEY_ENV,
        env: Mapping[str, str] | None = None,
    ) -> DartScraper:
        """환경변수(기본 ``DART_API_KEY``, ``_2``, ``_3``)에서 키를 모아 만든다.

        설정된 키가 하나도 없으면 ``ValueError`` -- 키 없이 조용히 빈 결과를
        내는 스크레이퍼를 만들지 않는다.

        Args:
            names: 순서대로 읽을 환경변수 이름. 비었거나 공백뿐인 값은 건너뛴다.
            env: 읽을 매핑. None 이면 ``os.environ``.

        Returns:
            찾은 키들로 만든 스크레이퍼.

        Raises:
            ValueError: 설정된 키가 하나도 없다.
        """
        keys = list(read_env_values(names, env))
        if not keys:
            raise ValueError(
                f"DART API key not configured (checked: {', '.join(names)}). "
                "Get a free key at https://opendart.fss.or.kr/ (인증키 신청) and set DART_API_KEY."
            )
        return cls(keys)

    def _keys_in_turn(self) -> list[str]:
        """요청 하나가 써 볼 키 순서. 키마다 한 번씩, 요청마다 시작 키를 한 칸 옮긴다.

        순서를 요청 시작 때 정해 둔다. 시도할 때마다 공유 커서를 읽으면 ``asyncio.gather`` 로
        겹친 다른 요청이 그 사이 커서를 옮겨, 소진된 키를 두 번 쓰고 살아 있는 키는 건너뛴 채
        "모든 키 소진"으로 끝난다.

        Returns:
            ``api_keys`` 를 시작 위치만큼 돌리고, 한도가 찼던 키를 뒤로 보낸 목록. 키가
            없으면 빈 목록.
        """
        start = self._key_cursor % max(1, len(self.api_keys))
        self._key_cursor += 1
        turn = self.api_keys[start:] + self.api_keys[:start]
        return sorted(turn, key=self._exhausted.__contains__)  # 안정 정렬이라 나머지 순서는 그대로

    async def scrape_news(self) -> list[NewsArticle]:
        """DART 는 뉴스가 없으므로 언제나 빈 목록이다.

        Returns:
            빈 목록.
        """
        return []

    async def search_disclosures(
        self,
        *,
        bgn_de: str,
        end_de: str,
        corp_cls: str | None = None,
        page_no: int = 1,
        page_count: int = 100,
        corp_code: str | None = None,
    ) -> dict[str, Any]:
        """공시검색(``list.json``) 한 페이지, 원본 JSON 그대로.

        키가 여럿이면 한 키가 한도 초과(020)를 보고할 때 다음 키로 넘어가
        재시도한다 -- 모든 키가 소진돼야 ``DartQuotaExceededError``. 그 외의
        오류 상태(예: "010 등록되지 않은 키")는 ``DartAPIError``로 즉시
        올린다 -- 백필처럼 결측을 조용히 넘기면 안 되는 호출부를 위한 엄격
        경로다(관용적 처리가 필요하면 ``scrape_disclosures``를 쓸 것).

        Args:
            bgn_de: 검색 시작일, ``YYYYMMDD``.
            end_de: 검색 종료일, ``YYYYMMDD``. ``corp_code`` 가 없으면 시작일부터
                달력 3개월 안이어야 한다(DART 제한).
            corp_cls: 시장 구분(``Y``=KOSPI, ``K``=KOSDAQ, ``N``=KONEX, ``E``=기타).
                None 이면 전체 시장.
            page_no: 페이지 번호(1부터).
            page_count: 페이지당 건수.
            corp_code: DART 고유번호(8자리)로 한 회사만. 이때는 3개월 제한이 없다.

        Returns:
            ``list.json`` 응답 dict. ``list`` 키는 언제나 있다. 데이터 없음(013)은
            ``list=[]``, ``total_page=0``, ``total_count=0`` 으로 채워 돌려준다.

        Raises:
            DartQuotaExceededError: 키가 없거나 모든 키가 일한도(020)를 소진했다.
            DartAPIError: 000·013·020 외의 상태, 또는 응답이 JSON 객체가 아니다(점검
                안내 HTML 등).
            httpx.HTTPStatusError: HTTP 오류(재시도 후).
            httpx.RequestError: 연결·타임아웃 오류(재시도 후).
        """
        params = {
            "bgn_de": bgn_de,
            "end_de": end_de,
            "page_no": str(page_no),
            "page_count": str(page_count),
        }
        if corp_cls:
            params["corp_cls"] = corp_cls
        if corp_code:
            # 회사 하나로 좁히면 DART 의 3개월 기간 제한이 없다(2026-12-06 확인: 10년도 000).
            params["corp_code"] = corp_code
        # "API" 는 예전부터 쓰던 오류 문구("DART API error: ...")를 그대로 두려는 이름이다.
        return await self._get_rotating_keys(
            f"{self.base_url}/list.json", params, "API", _read_list_page
        )

    async def search_disclosures_all(
        self,
        *,
        bgn_de: str,
        end_de: str,
        corp_cls: str | None = None,
    ) -> list[dict[str, Any]]:
        """구간의 모든 페이지를 raw dict 리스트로 모은다.

        DART 자체가 ``corp_code`` 없는 검색을 달력 3개월로 제한한다 -- 여러
        해에 걸친 백필은 구간을 쪼개야 한다 -- ``search_disclosures_range``를
        쓰면 ``quarter_ranges``로 알아서 나눈다.

        Args:
            bgn_de: 검색 시작일, ``YYYYMMDD``.
            end_de: 검색 종료일, ``YYYYMMDD``(시작일부터 달력 3개월 안).
            corp_cls: 시장 구분(``Y``·``K``·``N``·``E``). None 이면 전체 시장.

        Returns:
            모든 페이지의 ``list`` 항목(원본 dict)을 이은 목록. 접수번호마다 한 건이다
            (페이지를 넘기는 사이 새 공시가 접수되면 DART 가 같은 행을 두 번 준다).

        Raises:
            DartQuotaExceededError: 키가 없거나 모든 키가 일한도(020)를 소진했다.
            DartAPIError: 000·013·020 외의 상태.
            httpx.HTTPStatusError: HTTP 오류(재시도 후).
            httpx.RequestError: 연결·타임아웃 오류(재시도 후).
        """
        rows: list[dict[str, Any]] = []
        seen: set[str] = set()
        page = 1
        while True:
            payload = await self.search_disclosures(
                bgn_de=bgn_de, end_de=end_de, corp_cls=corp_cls, page_no=page
            )
            rows.extend(_unseen_rows(payload.get("list") or [], seen))
            total_page = int(payload.get("total_page") or 0)
            if page >= total_page:
                return rows
            page += 1

    async def search_disclosures_range(
        self,
        *,
        bgn_de: str,
        end_de: str,
        corp_cls: str | Sequence[str] | None = None,
    ) -> list[dict[str, Any]]:
        """3개월 제한을 넘는 기간도 한 번에. ``quarter_ranges`` × ``corp_cls`` 로 돈다.

        엄격 경로다(``search_disclosures`` 와 같은 예외). 중간에 한도가 다 차면
        ``DartQuotaExceededError`` 로 멈추므로, 이어받으려면 호출부가 구간 단위로
        진행 상황을 기록할 것.

        Args:
            bgn_de: 시작일, ``YYYYMMDD``.
            end_de: 종료일, ``YYYYMMDD``. 기간 길이에 제한이 없다.
            corp_cls: 하나(``"Y"``), 여럿(``["Y", "K"]``), 또는 None(전체 시장).

        Returns:
            구간 순, 같은 구간 안에서는 ``corp_cls`` 순으로 이은 원본 dict 목록.

        Raises:
            ValueError: ``bgn_de``·``end_de`` 가 ``YYYYMMDD`` 형식이 아니거나 시작일이
                종료일보다 늦다, 또는 ``corp_cls`` 가 빈 목록이다(요청 전에).
            DartQuotaExceededError: 키가 없거나 모든 키가 일한도(020)를 소진했다.
            DartAPIError: 000·013·020 외의 상태.
            httpx.HTTPStatusError: HTTP 오류(재시도 후).
            httpx.RequestError: 연결·타임아웃 오류(재시도 후).
        """
        classes: list[str | None]
        if corp_cls is None or isinstance(corp_cls, str):
            classes = [corp_cls]
        else:
            classes = list(corp_cls)
            if not classes:  # 빈 목록을 돌려주면 백필이 그 기간을 "공시 없음"으로 적재한다
                raise ValueError("corp_cls is an empty list; pass None for the whole market")
        rows: list[dict[str, Any]] = []
        for bgn, stop in quarter_ranges(bgn_de, end_de):
            for cls_ in classes:
                rows.extend(
                    await self.search_disclosures_all(bgn_de=bgn, end_de=stop, corp_cls=cls_)
                )
        return rows

    async def fetch_companies(self) -> list[Company]:
        """DART 고유번호 목록(``corpCode.xml``)의 **상장사**만.

        한 번에 zip 약 3.6MB(XML 30MB, 회사 12만 곳 중 상장 약 4천 곳, 2026-12-06 확인)를
        받는다. 반복 조회는 ``krx_news_client.companies.load_companies`` 가 하루 동안
        메모리에 두고 쓴다. 엄격 경로다: 한도 초과는 다음 키, 그 외 오류는 ``DartAPIError``.

        Returns:
            종목코드가 있는 회사의 ``Company`` 목록.

        Raises:
            DartAPIError: 데이터 없음(013) 또는 그 밖의 오류 상태, 또는 목록에 상장사가 없다.
            DartQuotaExceededError: 키가 없거나 모든 키가 일한도(020)를 소진했다.
            httpx.HTTPStatusError: HTTP 오류(재시도 후).
            httpx.RequestError: 연결·타임아웃 오류(재시도 후).
        """
        content = await self._get_rotating_keys(
            f"{self.base_url}/corpCode.xml", {}, "corpCode", _read_zip
        )
        if content is None:
            raise DartAPIError("DART corpCode error: 013 no data")
        # 수십 MB XML 파싱(0.5~1.5초)이 이벤트 루프를 막지 않게 스레드에서 돈다.
        companies = await asyncio.to_thread(parse_corp_code_xml, content)
        if not companies:  # 빈 목록이 하루 캐시되면 모든 종목이 "없는 종목"이 된다
            raise DartAPIError("DART corpCode list has no listed companies")
        return companies

    async def _get_rotating_keys(
        self,
        url: str,
        params: dict[str, str],
        what: str,
        read: Callable[[httpx.Response], _T | _Rejected],
    ) -> _T:
        """요청 하나를 키를 돌려 가며 보낸다. 모든 DART API 호출이 이 한 곳을 지난다.

        한도 초과(020)면 다음 키로 다시 보내고, 키가 다 차면 ``DartQuotaExceededError``,
        그 외 오류 상태는 다음 키를 쓰지 않고 바로 ``DartAPIError``.

        Args:
            url: 요청 URL.
            params: ``crtfc_key`` 외의 쿼리 파라미터.
            what: 오류 메시지에 넣을 API 이름(예: ``"document"``).
            read: 응답을 결과로 바꾸는 함수. 성공·데이터 없음이 아니면 ``_Rejected``.

        Returns:
            ``read`` 가 돌려준 결과.

        Raises:
            DartQuotaExceededError: 키가 없거나 모든 키가 일한도(020)를 소진했다.
            DartAPIError: 000·013·020 외의 오류 상태, 또는 ``read`` 가 올린 것.
            httpx.HTTPStatusError: HTTP 오류(재시도 후).
            httpx.RequestError: 연결·타임아웃 오류(재시도 후).
        """
        if not self.api_keys:
            raise DartQuotaExceededError("no DART API key configured")

        last_message = ""
        for key in self._keys_in_turn():
            resp = await self.fetch(url, params={"crtfc_key": key, **params})
            result = read(resp)
            if not isinstance(result, _Rejected):
                self._exhausted.discard(key)
                return result
            last_message = f"{result.status} {result.message}"
            if result.status != QUOTA_EXHAUSTED_STATUS:
                hint = _STATUS_HINTS.get(result.status or "", "")
                raise DartAPIError(f"DART {what} error: {last_message}{hint}")
            self._exhausted.add(key)
        raise DartQuotaExceededError(
            f"all {len(self.api_keys)} configured DART key(s) exhausted daily quota: {last_message}"
        )

    async def fetch_document(self, rcept_no: str) -> list[DisclosureDocument]:
        """공시 원문(``document.xml``). 접수번호 하나에 파일이 여럿일 수 있다.

        없는 접수번호(013)는 빈 리스트, 한도 초과(020)는 다음 키로 넘기고, 그 외
        상태는 ``DartAPIError``.

        Args:
            rcept_no: 접수번호(14자리).

        Returns:
            zip 안 파일마다 하나씩, 원문 마크업과 태그를 걷어낸 텍스트를 담은
            ``DisclosureDocument`` 목록.

        Raises:
            DartQuotaExceededError: 키가 없거나 모든 키가 일한도(020)를 소진했다.
            DartAPIError: 013·020 외의 오류 상태.
            httpx.HTTPStatusError: HTTP 오류(재시도 후).
            httpx.RequestError: 연결·타임아웃 오류(재시도 후).
        """
        content = await self._get_rotating_keys(
            f"{self.base_url}/document.xml", {"rcept_no": rcept_no}, "document", _read_zip
        )
        if content is None:
            return []
        # 수 MB 마크업 파싱이 이벤트 루프(MCP 서버 등)를 막지 않게 스레드에서 돈다.
        return await asyncio.to_thread(self._unzip_document, rcept_no, content)

    @staticmethod
    def _unzip_document(rcept_no: str, content: bytes) -> list[DisclosureDocument]:
        """``document.xml`` zip 의 파일(디렉터리 제외)을 ``DisclosureDocument`` 로 푼다.

        Args:
            rcept_no: 문서에 붙일 접수번호.
            content: zip 바이트.

        Returns:
            파일마다 하나씩, zip 안 순서대로.

        Raises:
            DartAPIError: zip 이 깨졌거나(전송이 잘린 경우 등) 파일이 하나도 없거나,
                풀었을 때 크기 합계가 ``MAX_DOCUMENT_BYTES`` 를 넘는다.
        """
        documents: list[DisclosureDocument] = []
        try:
            archive = zipfile.ZipFile(io.BytesIO(content))
        except zipfile.BadZipFile as e:
            raise DartAPIError(f"DART document zip for {rcept_no} is broken: {e}") from e
        with archive:
            files = [info for info in archive.infolist() if not info.is_dir()]
            if not files:  # 없는 접수번호는 013 으로 온다. 200 에 빈 zip 은 DART 쪽 문제다
                raise DartAPIError(f"DART document zip for {rcept_no} is empty")
            unzipped = sum(info.file_size for info in files)
            if unzipped > MAX_DOCUMENT_BYTES:  # 압축 폭탄·이상 응답을 메모리에 풀지 않는다
                raise DartAPIError(
                    f"DART document zip for {rcept_no} unpacks to {unzipped:,} bytes, "
                    f"over the {MAX_DOCUMENT_BYTES:,}-byte limit"
                )
            for info in files:
                try:
                    raw = archive.read(info)
                except (zipfile.BadZipFile, EOFError, zlib.error) as e:
                    raise DartAPIError(
                        f"DART document zip for {rcept_no} is broken: {e}"
                    ) from e
                markup = _decode(raw)
                documents.append(
                    DisclosureDocument(
                        rcept_no=rcept_no,
                        filename=info.filename,
                        html=markup,
                        text=_html_to_text(markup),
                    )
                )
        return documents

    async def scrape_disclosures(
        self,
        *,
        bgn_de: str | None = None,
        end_de: str | None = None,
        corp_cls: str | None = None,
        corp_code: str | None = None,
        strict: bool = False,
        stop_when: Callable[[list[Disclosure]], bool] | None = None,
    ) -> list[Disclosure]:
        """기간의 공시를 가져와 ``Disclosure`` 모델로 바꾼다.

        기본(``strict=False``)은 ``search_disclosures``/``search_disclosures_all`` 과
        달리, 한도 초과가 아닌 오류(``DartAPIError``, HTTP·연결 오류 등 모든 예외)를
        올리지 않고 로그로 남긴 뒤 그 페이지에서 수집을 멈추고 그때까지 모은 것을
        돌려준다 -- 이 메서드는 실시간 폴링 루프에 쓰이고, 거기서는 나쁜 페이지
        하나를 건너뛰는 편이 루프를 죽이는 것보다 낫다. ``DartQuotaExceededError``
        는 그래도 올린다 -- 폴러와 백필 모두 키 한도가 다 찼다는 걸 알아야 한다.
        키가 하나도 없으면 경고 로그만 남기고 빈 목록을 돌려준다.

        ``published_at`` 은 접수일(``rcept_dt``) 00:00 KST(tz 있음)다. ``rcept_dt`` 를 못
        읽으면 접수번호 앞 8자리(접수일)로, 그것도 못 읽으면 경고를 남기고 지금(KST)으로
        둔다. ``corp_name``·``stock_code`` 가 JSON ``null`` 이면 빈 문자열로 둔다.

        Args:
            bgn_de: 구간 시작, ``YYYYMMDD``. 생략하면 어제(KST) -- 이 스크레이퍼가
                처음 만들어진 "최근 뉴스 피드" 용도.
            end_de: 구간 끝, ``YYYYMMDD``. 생략하면 오늘(KST).
            corp_cls: DART 상장시장 필터(``Y``=KOSPI, ``K``=KOSDAQ,
                ``N``=KONEX, ``E``=기타). ``None`` 이면 전체 시장 -- 파라미터를
                빼고 부를 때 DART 자체의 기본값과 같다.
            corp_code: DART 고유번호(8자리)로 한 회사만. 이때는 DART 의 3개월 기간
                제한이 없다. ``Company.corp_code`` 에서 얻는다.
            strict: True 면 첫 오류(``DartAPIError``·HTTP 오류·키 없음)를 그대로
                올린다. 한 번 부르고 끝나는 조회(CLI ``dart``·MCP·``get_disclosures``)용이다
                -- 오류를 "공시 없음"으로 돌려주면 안 된다.
            stop_when: 페이지를 하나 받을 때마다 지금까지 모은 공시로 부른다. True 를
                돌려주면 남은 페이지를 받지 않는다(``recent_disclosures`` 가 ``limit`` 을
                채우면 멈추는 데 쓴다). None(기본)이면 마지막 페이지까지 받는다.

        Returns:
            ``Disclosure`` 목록(DART 응답 순서, 접수번호마다 한 건). ``strict=False`` 에서 중간에
            실패했으면 그때까지 모은 일부. ``stop_when`` 이 True 를 돌려줬으면 그 페이지까지.

        Raises:
            DartQuotaExceededError: 모든 키가 일한도(020)를 소진했다(``strict`` 와
                무관). ``strict=True`` 인데 키가 없을 때도 이것이다.
            DartAPIError: ``strict=True`` 이고 000·013·020 외의 상태가 왔다.
            httpx.HTTPStatusError: ``strict=True`` 이고 HTTP 오류(재시도 후).
            httpx.RequestError: ``strict=True`` 이고 연결·타임아웃 오류(재시도 후).
        """
        if not self.api_keys and not strict:
            logger.warning("DART API key not configured – skipping disclosure scrape")
            return []

        # 기본 범위(어제~오늘)는 **KST 기준 영업일**이어야 한다 -- UTC 로 재면
        # KST 09:00 이전엔 하루 전 날짜가 나온다.
        today = datetime.now(tz=KST)
        yesterday = today - timedelta(days=1)
        bgn_de = bgn_de or yesterday.strftime("%Y%m%d")
        end_de = end_de or today.strftime("%Y%m%d")

        disclosures: list[Disclosure] = []
        seen: set[str] = set()
        page = 1
        while True:
            try:
                payload = await self.search_disclosures(
                    bgn_de=bgn_de, end_de=end_de, corp_cls=corp_cls, page_no=page,
                    corp_code=corp_code,
                )
            except DartQuotaExceededError:
                raise
            except Exception:  # noqa: BLE001 - lenient by design, see docstring
                if strict:
                    raise
                logger.exception(
                    "DART API request failed (page %d), stopping with partial results", page
                )
                break
            rows = _unseen_rows(payload.get("list") or [], seen)
            disclosures.extend(self._to_disclosure(item) for item in rows)
            total_page = int(payload.get("total_page") or 0)
            if page >= total_page:
                break
            if stop_when is not None and stop_when(disclosures):
                logger.info("DART: stopped after page %d of %d (enough rows)", page, total_page)
                break
            page += 1

        logger.info("DART: collected %d disclosures (%s ~ %s)", len(disclosures), bgn_de, end_de)
        return disclosures

    def _to_disclosure(self, item: dict[str, Any]) -> Disclosure:
        """``list.json`` 의 한 행을 ``Disclosure`` 로 바꾼다.

        ``published_at`` 은 접수일(``rcept_dt``) 00:00 KST(tz 있음)다. ``rcept_dt`` 를 못
        읽으면 접수번호 앞 8자리(접수일)로, 그것도 못 읽으면 경고를 남기고 지금(KST)으로
        둔다. ``corp_name``·``stock_code`` 가 JSON ``null`` 이면 빈 문자열로 둔다.

        Args:
            item: ``list.json`` 응답 ``list`` 의 원본 dict 하나.

        Returns:
            정규화한 공시.
        """
        rcept_no = str(item.get("rcept_no") or "")
        url = DETAIL_URL.format(rcept_no=rcept_no)
        rcept_dt = str(item.get("rcept_dt") or "")

        # rcept_dt 는 접수'일'(KST)이라 시각이 없다 -- 00:00 KST 로 둔다.
        # tz 를 붙이는 이유는 toss.py 의 ``KST`` 주석과 같다: naive 로
        # 두면 소비자의 timestamptz 컬럼에서 9시간 밀린다(날짜까지 넘어간다).
        published_at = _receipt_date(rcept_dt) or _receipt_date(rcept_no[:8])
        if published_at is None:
            logger.warning(
                "DART row %r has no readable receipt date; using the current time", rcept_no
            )
            published_at = datetime.now(tz=KST)

        # report_nm 뒤에 공백이 줄줄이 붙어 오는 경우가 있다.
        report_nm = str(item.get("report_nm") or "").strip()
        return self._make_disclosure(
            title=report_nm,
            url=url,
            company=item.get("corp_name") or "",
            ticker=item.get("stock_code") or "",
            disclosure_type=report_nm,
            published_at=published_at,
            rcept_no=rcept_no,
            corp_code=item.get("corp_code") or "",
            corp_cls=item.get("corp_cls") or "",
            rm=item.get("rm") or "",
            is_correction=is_correction(report_nm),
        )
