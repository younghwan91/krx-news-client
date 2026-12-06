"""종목명·종목코드 → 상장사(``Company``). DART 고유번호 목록으로 푼다.

사람은 "삼성전자"라고 입력한다. 이름을 틀리게 풀면 엉뚱한 회사의 공시가 알림·백테스트에
들어가므로, 확신할 수 없을 때는 후보를 담아 ``ValueError`` 를 올린다.

- 이름은 DART 의 정식 회사명과 같아야 한다(띄어쓰기·영문 대소문자는 무시). "현대차"는
  없고 "현대자동차"가 있다 -- 이런 경우 오류 메시지에 가까운 이름을 적는다.
- 같은 이름이 둘이면(옛 법인과 합병 뒤 법인, 예: 삼성물산 000830·028260) DART 변경일이
  가장 최근인 곳을 고른다. 변경일까지 같으면 고르지 않고 오류를 낸다.

목록(약 3.6MB)은 프로세스 메모리에 하루 동안 둔다. 디스크에는 쓰지 않는다.
"""

from __future__ import annotations

import difflib
import time
from collections import defaultdict
from collections.abc import Iterable

from krx_news_client.models.schemas import Company
from krx_news_client.scrapers.dart import DartScraper, parse_corp_code_xml
from krx_news_client.scrapers.toss import normalize_stock_code

#: 회사 목록을 다시 받기 전까지 쓰는 시간(초). 상장·사명 변경은 하루 단위면 충분하다.
CACHE_SECONDS = 24 * 60 * 60

_cache: dict[str, tuple[float, CompanyDirectory]] = {}


def clear_cache() -> None:
    """메모리에 둔 회사 목록을 버린다(다음 조회 때 다시 받는다)."""
    _cache.clear()


def _key(name: str) -> str:
    return "".join(name.split()).casefold()


def looks_like_code(value: str) -> bool:
    """6자리 종목코드 꼴인가(``005930``·``A005930``·``0068Y0``). 숫자로 시작해야 한다."""
    code = normalize_stock_code(value)
    return len(code) == 6 and code.isascii() and code.isalnum() and code[0].isdigit()


def check_ticker(value: str) -> str:
    """종목코드면 6자리로, 이름이면 다듬어서 돌려준다. 숫자만인데 6자리가 아니면 ``ValueError``.

    이름 풀이(회사 목록 다운로드) 전에 오타를 잡아 헛호출을 막는다.
    """
    text = str(value or "").strip()
    if looks_like_code(text):
        return normalize_stock_code(text)
    if not text or text.isdigit():
        raise ValueError(
            f"ticker must be a 6-character KRX code like 005930 or a company name like "
            f"삼성전자, got {value!r}"
        )
    return text


class CompanyDirectory:
    """상장사 목록에서 종목코드·회사명으로 찾는다."""

    def __init__(self, companies: Iterable[Company]) -> None:
        self.companies = list(companies)
        self._by_code = {c.stock_code: c for c in self.companies}
        self._by_name: dict[str, list[Company]] = defaultdict(list)
        for c in self.companies:
            self._by_name[_key(c.name)].append(c)

    @classmethod
    def from_corp_code_xml(cls, content: bytes) -> CompanyDirectory:
        """``corpCode.xml`` zip(또는 압축을 푼 XML) 바이트에서 만든다. 테스트·오프라인용."""
        return cls(parse_corp_code_xml(content))

    def __len__(self) -> int:
        return len(self.companies)

    def resolve(self, query: str) -> Company:
        """종목코드(``005930``) 또는 DART 회사명(``삼성전자``)으로 상장사 하나를 찾는다.

        못 찾거나 하나로 정할 수 없으면 ``ValueError`` (메시지에 후보를 적는다).
        """
        text = check_ticker(query)
        if looks_like_code(text):
            found = self._by_code.get(text)
            if found is None:
                raise ValueError(
                    f"{text} is not in DART's company list. ETF·ETN and other funds do not file "
                    "DART disclosures; check the code."
                )
            return found
        candidates = self._by_name.get(_key(text), [])
        if not candidates:
            raise ValueError(f"no listed company named {text!r} in DART.{self._suggest(text)}")
        ranked = sorted(candidates, key=lambda c: c.modify_date, reverse=True)
        if len(ranked) > 1 and ranked[0].modify_date == ranked[1].modify_date:
            options = ", ".join(f"{c.stock_code} ({c.name})" for c in ranked)
            raise ValueError(f"{text!r} matches more than one company: {options}. Use the code.")
        return ranked[0]

    def _suggest(self, text: str) -> str:
        key = _key(text)
        names = {_key(c.name): c for c in self.companies}
        close = difflib.get_close_matches(key, names, n=5, cutoff=0.6)
        close += [n for n in names if key in n and n not in close][: 5 - len(close)]
        if not close:
            return " Use the formal name as DART lists it, or the 6-digit code."
        hints = ", ".join(f"{names[n].name} ({names[n].stock_code})" for n in close)
        return f" Did you mean: {hints}?"


async def load_companies(dart: DartScraper) -> CompanyDirectory:
    """DART 회사 목록. 처음 한 번 받아 ``CACHE_SECONDS`` 동안 메모리에서 다시 쓴다."""
    cached = _cache.get("directory")
    if cached is not None and time.monotonic() - cached[0] < CACHE_SECONDS:
        return cached[1]
    directory = CompanyDirectory(await dart.fetch_companies())
    _cache["directory"] = (time.monotonic(), directory)
    return directory
