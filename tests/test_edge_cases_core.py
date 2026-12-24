"""HTTP 없이 도는 핵심 로직의 경계 사례(dedup·redact·companies·queries·frame·schemas).

기존 테스트가 다루지 않은 경계(크기 1 캐시, 10개 종목 경계, 3660일 상한, 전각 숫자, 빈 입력,
틀린 타입)만 모았다. 공시 조회는 ``DartScraper`` 대신 같은 메서드를 가진 가짜 객체로 돌린다.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from types import SimpleNamespace

import httpx
import pytest
from pydantic import ValidationError

from krx_news_client import companies
from krx_news_client.companies import (
    CACHE_SECONDS,
    CompanyDirectory,
    check_ticker,
    clear_cache,
    load_companies,
    looks_like_code,
)
from krx_news_client.dedup import Deduplicator, default_key
from krx_news_client.frame import EMPTY_COLUMNS, to_dataframe
from krx_news_client.models.schemas import (
    KST,
    Company,
    Disclosure,
    DisclosureDocument,
    NewsArticle,
    NewsCategory,
    NewsSource,
    is_correction,
)
from krx_news_client.queries import (
    MAX_COMPANY_DAYS,
    MAX_DAYS,
    MAX_TICKERS_PER_COMPANY_SEARCH,
    disclosure_row,
    disclosure_text,
    recent_disclosures,
    stock_code,
    ticker_codes,
)
from krx_news_client.redact import (
    SecretMaskingFilter,
    install_log_masking,
    mask_secrets,
    scrub_exception,
)
from tests.conftest import corp_code_zip

SECRET = "EDGEKEY0123456789abcdef"
KST_OFFSET = timedelta(hours=9)

#: 회사별 검색 경계(10개)를 넘길 수 있게 11곳. 이름·코드·고유번호가 번호로 맞물린다.
COMPANIES = [
    Company(
        corp_code=f"{n:08d}", name=f"회사{n}", stock_code=f"{n:06d}", modify_date="20260101"
    )
    for n in range(1, 12)
]


def _filing(rcept_no: str = "", ticker: str = "005930", id_: str = "dart:x") -> Disclosure:
    return Disclosure(
        id=id_, source=NewsSource.DART, title="주요사항보고서", url="https://dart.example/x",
        company="회사", ticker=ticker, published_at=datetime(2026, 12, 4, tzinfo=KST),
        rcept_no=rcept_no,
    )


def _article(id_: str = "yonhap:1") -> NewsArticle:
    return NewsArticle(
        id=id_, source=NewsSource.YONHAP, category=NewsCategory.MARKET, title="기사",
        url="https://www.yna.co.kr/view/AKR1", published_at=datetime(2026, 12, 4, tzinfo=KST),
    )


class FakeDart:
    """``queries``·``load_companies`` 가 부르는 메서드만 흉내 낸다(HTTP 없음)."""

    def __init__(self, *, listed=(), rows=(), documents=()) -> None:
        self.listed = list(listed)
        self.rows = list(rows)
        self.documents = list(documents)
        self.calls: list[dict] = []
        self.company_fetches = 0
        self.document_fetches = 0

    async def fetch_companies(self) -> list[Company]:
        self.company_fetches += 1
        return list(self.listed)

    async def scrape_disclosures(self, **kwargs) -> list[Disclosure]:
        self.calls.append(kwargs)
        return list(self.rows)

    async def fetch_document(self, rcept_no: str) -> list[DisclosureDocument]:
        self.document_fetches += 1
        return list(self.documents)


def _span_days(call: dict) -> int:
    bgn = datetime.strptime(call["bgn_de"], "%Y%m%d")
    end = datetime.strptime(call["end_de"], "%Y%m%d")
    return (end - bgn).days


# --- dedup -------------------------------------------------------------------


class TestDeduplicatorEdges:
    def test_batch_larger_than_max_size_is_not_new_again(self):
        dedup = Deduplicator(key=lambda x: x, max_size=3)
        assert dedup.filter_new([1, 2, 3, 4, 5]) == [1, 2, 3, 4, 5]
        assert dedup.filter_new([1, 2, 3, 4, 5]) == []
        dedup.filter_new([6])  # 작은 묶음이 오면 max_size 로 돌아간다
        assert len(dedup) == 3 and 6 in dedup

    def test_mark_seen_remembers_a_batch_larger_than_max_size(self):
        dedup = Deduplicator(key=lambda x: x, max_size=2)
        dedup.mark_seen([1, 2, 3])
        assert dedup.filter_new([1, 2, 3]) == []

    def test_max_size_one_keeps_only_the_latest_key(self):
        dedup = Deduplicator(key=lambda x: x, max_size=1)
        assert dedup.filter_new([1]) == [1] and dedup.filter_new([2]) == [2]
        assert len(dedup) == 1
        assert 2 in dedup and 1 not in dedup

    def test_rehit_moves_key_to_end_before_trim(self):
        dedup = Deduplicator(key=lambda x: x, max_size=2)
        # 1 이 다시 오면 최근으로 옮겨지고, 다음 묶음에서 가장 오래된 2 가 빠진다.
        assert dedup.filter_new([1, 2, 1]) == [1, 2]
        assert dedup.filter_new([3]) == [3]
        assert 1 in dedup and 2 not in dedup

    def test_seen_again_is_refreshed_and_survives_eviction(self):
        dedup = Deduplicator(key=lambda x: x, max_size=2)
        dedup.filter_new([1, 2])
        assert dedup.filter_new([1]) == []
        assert dedup.filter_new([3]) == [3]
        assert 1 in dedup and 2 not in dedup

    def test_empty_and_generator_input(self):
        dedup = Deduplicator(key=lambda x: x)
        assert dedup.filter_new([]) == []
        assert len(dedup) == 0
        assert dedup.filter_new(ch for ch in "aab") == ["a", "b"]

    def test_mark_seen_blocks_later_items(self):
        dedup = Deduplicator(key=lambda x: x)
        assert dedup.mark_seen([1, 2]) is None
        assert dedup.filter_new([2, 3, 1]) == [3]

    def test_default_key_prefers_rcept_no(self):
        assert default_key(_filing(rcept_no="20261204000001")) == "dart:20261204000001"
        assert default_key(_filing(rcept_no="", id_="dart:abc")) == "dart:abc"
        assert default_key(_article(id_="yonhap:9")) == "yonhap:9"

    def test_default_key_merges_one_filing_with_different_ids(self):
        first = _filing(rcept_no="20261204000001", id_="dart:a")
        second = _filing(rcept_no="20261204000001", id_="dart:b")
        assert Deduplicator().filter_new([first, second]) == [first]


# --- redact ------------------------------------------------------------------


class TestMaskSecretsEdges:
    @pytest.mark.parametrize(
        ("raw", "masked"),
        [
            (
                f"https://x/list.json?bgn_de=1&crtfc_key={SECRET}",
                "https://x/list.json?bgn_de=1&crtfc_key=***",
            ),
            (f"https://x/?crtfc_key={SECRET}#frag", "https://x/?crtfc_key=***#frag"),
            (f'GET "https://x/?crtfc_key={SECRET}" 200', 'GET "https://x/?crtfc_key=***" 200'),
            (f"crtfc_key={SECRET} then crtfc_key=other", "crtfc_key=*** then crtfc_key=***"),
            ("https://x/?crtfc_key=ab%2Fcd&x=1", "https://x/?crtfc_key=***&x=1"),
            ("crtfc_key=***", "crtfc_key=***"),
            ("https://x/?crtfc_key=&x=1", "https://x/?crtfc_key=&x=1"),  # 값이 없으면 그대로
            ("", ""),
        ],
    )
    def test_mask_secrets(self, raw, masked):
        assert mask_secrets(raw) == masked


class TestScrubExceptionEdges:
    def test_masks_message_keeps_type_and_identity(self):
        exc = httpx.ConnectError(f"boom https://x/?crtfc_key={SECRET}&a=1")
        assert scrub_exception(exc) is exc
        assert type(exc) is httpx.ConnectError
        assert str(exc) == "boom https://x/?crtfc_key=***&a=1"

    def test_non_string_args_are_kept(self):
        exc = ValueError(f"crtfc_key={SECRET}", 42)
        scrub_exception(exc)
        assert exc.args == ("crtfc_key=***", 42)

    def test_exception_without_key_is_untouched(self):
        exc = ValueError("plain", 1)
        scrub_exception(exc)
        assert exc.args == ("plain", 1)

    def test_follows_cause(self):
        outer = RuntimeError("outer")
        outer.__cause__ = KeyError(f"inner crtfc_key={SECRET}")
        scrub_exception(outer)
        assert SECRET not in str(outer.__cause__)

    def test_cyclic_context_chain_terminates(self):
        first = ValueError(f"a crtfc_key={SECRET}")
        second = RuntimeError(f"b crtfc_key={SECRET}")
        first.__context__ = second
        second.__context__ = first  # redact.py:64 의 seen 집합이 무한 루프를 막는다
        assert scrub_exception(first) is first
        assert SECRET not in str(first) and SECRET not in str(second)


def _record(msg, args=None, exc_info=None) -> logging.LogRecord:
    return logging.LogRecord("krxtest.edge", logging.INFO, __file__, 1, msg, args, exc_info)


class _Unprintable:
    def __str__(self) -> str:
        raise RuntimeError("no str")


class TestSecretMaskingFilterEdges:
    def test_mapping_args(self):
        record = _record("GET %(url)s", ({"url": f"https://x/?crtfc_key={SECRET}"},))
        assert SecretMaskingFilter().filter(record) is True
        assert record.getMessage() == "GET https://x/?crtfc_key=***"

    def test_non_string_arg_that_prints_a_key(self):
        record = _record("GET %s", (httpx.URL(f"https://x/list.json?crtfc_key={SECRET}"),))
        SecretMaskingFilter().filter(record)
        assert record.args == ("https://x/list.json?crtfc_key=***",)

    def test_unprintable_arg_is_left_alone(self):
        obj = _Unprintable()
        record = _record("%r", (obj,))
        # redact.py:51 -- 문자열화가 실패해도 로깅을 깨지 않고 인자를 그대로 둔다.
        assert SecretMaskingFilter().filter(record) is True
        assert record.args[0] is obj

    def test_message_exception_and_exc_text(self):
        exc = ValueError(f"bad crtfc_key={SECRET}")
        record = _record(f"failed crtfc_key={SECRET}", None, (ValueError, exc, None))
        record.exc_text = f"Traceback ... crtfc_key={SECRET}"
        SecretMaskingFilter().filter(record)
        assert record.msg == "failed crtfc_key=***"
        assert record.exc_text == "Traceback ... crtfc_key=***"
        assert SECRET not in str(exc)

    def test_non_string_message_is_kept(self):
        record = _record(123)
        assert SecretMaskingFilter().filter(record) is True
        assert record.msg == 123

    def test_install_covers_existing_children_once(self):
        logging.getLogger("krxtest.edgecases.parent.child")
        install_log_masking(["krxtest.edgecases.parent"])
        install_log_masking(["krxtest.edgecases.parent"])
        for name in ("krxtest.edgecases.parent", "krxtest.edgecases.parent.child"):
            target = logging.getLogger(name)
            installed = [f for f in target.filters if isinstance(f, SecretMaskingFilter)]
            assert len(installed) == 1, name


# --- companies ---------------------------------------------------------------


class TestTickerShape:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            ("A0068Y0", True),  # A + 새 영숫자 코드는 벗겨서 본다
            (" 005930 ", True),
            ("0193K0", True),
            ("SIMPAC", False),  # 숫자로 시작해야 한다
            ("A00593", False),  # 6자리면 A 를 벗기지 않는다
            ("", False),
            (None, False),
            ("00593", False),
            ("0059301", False),
            ("００５９３０", False),  # 전각 숫자는 ASCII 가 아니다
            (5930, False),
        ],
    )
    def test_looks_like_code(self, value, expected):
        assert looks_like_code(value) is expected

    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            ("A0068Y0", "0068Y0"),
            (" 005930 ", "005930"),
            ("SIMPAC", "SIMPAC"),
            ("  삼성전자 ", "삼성전자"),
        ],
    )
    def test_check_ticker_normalizes(self, value, expected):
        assert check_ticker(value) == expected

    @pytest.mark.parametrize("value", ["", "   ", None, "12345", "1234567", "００５９３０", 5930])
    def test_check_ticker_rejects_blank_and_digit_only(self, value):
        with pytest.raises(ValueError, match="6-character KRX code"):
            check_ticker(value)


class TestCompanyDirectoryEdges:
    def test_empty_directory(self):
        directory = CompanyDirectory([])
        assert len(directory) == 0
        with pytest.raises(ValueError, match="Use the formal name as DART lists it"):
            directory.resolve("삼성전자")
        with pytest.raises(ValueError, match="is not in DART's company list"):
            directory.resolve("005930")

    def test_prefixed_code_is_normalized_before_lookup(self):
        directory = CompanyDirectory.from_corp_code_xml(corp_code_zip())
        with pytest.raises(ValueError, match="^0068Y0 is not in DART's company list"):
            directory.resolve("A0068Y0")
        listed = CompanyDirectory.from_corp_code_xml(
            corp_code_zip(rows=[("00999999", "신코드", "", "0068Y0", "20260101")])
        )
        assert listed.resolve("A0068Y0").corp_code == "00999999"

    def test_unknown_name_lists_close_matches_with_codes(self):
        directory = CompanyDirectory.from_corp_code_xml(corp_code_zip())
        with pytest.raises(ValueError, match="Did you mean") as info:
            directory.resolve("삼성")
        assert "삼성전자 (005930)" in str(info.value)

    def test_unzipped_xml_keeps_listed_only(self):
        xml = (
            '<?xml version="1.0" encoding="UTF-8"?><result>'
            "<list><corp_code>00126380</corp_code><corp_name>삼성전자</corp_name>"
            "<stock_code>005930</stock_code><modify_date>20260101</modify_date></list>"
            "<list><corp_code>00434003</corp_code><corp_name>다코</corp_name>"
            "<stock_code> </stock_code></list>"
            "<list><corp_code>00000001</corp_code><corp_name>코드없음</corp_name></list>"
            "</result>"
        ).encode()
        directory = CompanyDirectory.from_corp_code_xml(xml)
        assert [c.stock_code for c in directory.companies] == ["005930"]
        assert directory.companies[0].eng_name == ""


class TestLoadCompaniesCache:
    async def test_expires_exactly_after_cache_seconds(self, monkeypatch):
        now = [1000.0]
        # companies 모듈이 보는 time 만 바꾼다 -- 전역 time.monotonic 은 이벤트 루프가 쓴다.
        monkeypatch.setattr(companies, "time", SimpleNamespace(monotonic=lambda: now[0]))
        dart = FakeDart(listed=COMPANIES)
        first = await load_companies(dart)
        now[0] += CACHE_SECONDS - 1
        assert await load_companies(dart) is first
        now[0] += 1  # companies.py:117 은 '<' 라 정확히 CACHE_SECONDS 면 다시 받는다
        assert await load_companies(dart) is not first
        assert dart.company_fetches == 2

    async def test_clear_cache_forces_download(self):
        dart = FakeDart(listed=COMPANIES)
        await load_companies(dart)
        clear_cache()
        await load_companies(dart)
        assert dart.company_fetches == 2


# --- queries -----------------------------------------------------------------


class TestStockCode:
    @pytest.mark.parametrize(
        ("raw", "expected"), [(" 005930 ", "005930"), ("A0068Y0", "0068Y0")]
    )
    def test_normalizes(self, raw, expected):
        assert stock_code(raw) == expected

    @pytest.mark.parametrize("bad", ["", "12345", "1234567", "005 930", "00-930"])
    def test_rejects(self, bad):
        with pytest.raises(ValueError, match="ticker must be a 6-character KRX code"):
            stock_code(bad)


class TestTickerCodes:
    async def test_codes_only_need_no_directory(self):
        got = await ticker_codes(["A005930", "005930", " 000660 "], None)
        assert got == ["005930", "000660"]
        assert await ticker_codes([], None) == []

    async def test_names_without_dart_explain_the_key(self):
        with pytest.raises(ValueError, match="DART_API_KEY"):
            await ticker_codes(["005930", "삼성전자"], None)

    async def test_names_resolve_in_input_order_without_duplicates(self):
        dart = FakeDart(listed=CompanyDirectory.from_corp_code_xml(corp_code_zip()).companies)
        got = await ticker_codes(["SK하이닉스", "005930", "삼성전자"], dart)
        assert got == ["000660", "005930"]


class TestRecentDisclosuresBounds:
    async def test_whole_market_accepts_exactly_max_days(self):
        dart = FakeDart()
        assert await recent_disclosures(dart, days=MAX_DAYS) == []
        [call] = dart.calls
        assert _span_days(call) == MAX_DAYS
        assert "corp_code" not in call and call["corp_cls"] is None

    async def test_per_company_accepts_max_company_days_and_rejects_one_more(self):
        dart = FakeDart(listed=COMPANIES)
        await recent_disclosures(dart, tickers=["000001"], days=MAX_COMPANY_DAYS)
        [call] = dart.calls
        assert _span_days(call) == MAX_COMPANY_DAYS
        assert call["corp_code"] == "00000001"
        with pytest.raises(ValueError, match=rf"between 0 and {MAX_COMPANY_DAYS} \(per-company"):
            await recent_disclosures(dart, tickers=["000001"], days=MAX_COMPANY_DAYS + 1)
        assert len(dart.calls) == 1

    async def test_ten_tickers_still_search_per_company(self):
        picked = COMPANIES[:MAX_TICKERS_PER_COMPANY_SEARCH]
        dart = FakeDart(listed=COMPANIES)
        await recent_disclosures(dart, tickers=[c.stock_code for c in picked], days=30)
        assert [call["corp_code"] for call in dart.calls] == [c.corp_code for c in picked]

    async def test_eleven_tickers_fall_back_to_whole_market_limit(self):
        codes = [c.stock_code for c in COMPANIES[: MAX_TICKERS_PER_COMPANY_SEARCH + 1]]
        dart = FakeDart(listed=COMPANIES)
        with pytest.raises(ValueError, match="whole-market search; pass up to 10 tickers"):
            await recent_disclosures(dart, tickers=codes, days=MAX_DAYS + 1)
        assert dart.calls == [] and dart.company_fetches == 0
        await recent_disclosures(dart, tickers=codes, days=MAX_DAYS)
        [call] = dart.calls
        assert "corp_code" not in call
        assert dart.company_fetches == 0  # 6자리 코드만이면 회사 목록이 필요 없다

    async def test_duplicate_tickers_search_each_company_once(self):
        dart = FakeDart(listed=COMPANIES)
        await recent_disclosures(dart, tickers=["000001", "A000001", " 000001 "])
        assert [call["corp_code"] for call in dart.calls] == ["00000001"]

    async def test_per_company_results_merge_by_rcept_no_newest_first(self):
        rows = [
            _filing("20261204000001", "000001"),
            _filing("20261204000003", "000002"),
            _filing("20261204000002", "000009"),  # 고르지 않은 종목
        ]
        dart = FakeDart(listed=COMPANIES, rows=rows)
        got = await recent_disclosures(dart, tickers=["000001", "000002"], limit=None)
        assert len(dart.calls) == 2  # 회사마다 같은 행이 와도 접수번호로 한 번만
        assert [d.rcept_no for d in got] == ["20261204000003", "20261204000001"]

    async def test_limit_cuts_after_sorting(self):
        rows = [
            _filing("20261204000001"),
            _filing("20261204000003"),
            _filing("20261204000002"),
        ]
        got = await recent_disclosures(FakeDart(rows=rows), limit=1)
        assert [d.rcept_no for d in got] == ["20261204000003"]

    async def test_negative_limit_rejected_before_request(self):
        dart = FakeDart()
        with pytest.raises(ValueError, match="limit must be positive, got -1"):
            await recent_disclosures(dart, limit=-1)
        assert dart.calls == []

    @pytest.mark.parametrize(
        ("market", "code"),
        [("KOSPI", "Y"), ("konex", "N"), ("etc", "E"), ("k", "K"), ("Y", "Y"), ("", None),
         (None, None)],
    )
    async def test_market_names_and_codes(self, market, code):
        dart = FakeDart()
        await recent_disclosures(dart, market=market)
        assert dart.calls[0]["corp_cls"] == code


class TestDisclosureTextAndRow:
    async def test_truncation_boundary_is_exclusive(self):
        doc = DisclosureDocument(
            rcept_no="20261204000001", filename="a.xml", html="", text="본문" * 5
        )
        dart = FakeDart(documents=[doc])
        full = await disclosure_text(dart, "20261204000001")
        assert full == "## a.xml\n\n" + "본문" * 5
        assert await disclosure_text(dart, "20261204000001", max_chars=len(full)) == full
        cut = await disclosure_text(dart, "20261204000001", max_chars=len(full) - 1)
        assert cut.startswith(f"{full[:-1]}\n\n[... 1자 생략 -- max_chars 를 늘리거나 https://dart")

    async def test_joins_every_file(self):
        docs = [
            DisclosureDocument(rcept_no="20261204000001", filename="a.xml", html="", text="A"),
            DisclosureDocument(rcept_no="20261204000001", filename="b.xml", html="", text="B"),
        ]
        text = await disclosure_text(FakeDart(documents=docs), "20261204000001")
        assert text == "## a.xml\n\nA\n\n## b.xml\n\nB"

    async def test_zero_max_chars_rejected_before_request(self):
        dart = FakeDart()
        with pytest.raises(ValueError, match="max_chars must be positive"):
            await disclosure_text(dart, "20261204000001", max_chars=0)
        assert dart.document_fetches == 0

    def test_row_collapses_whitespace(self):
        filing = Disclosure(
            id="dart:1", source=NewsSource.DART, title="보고서\t(유상증자)\n  (정정)",
            url="https://dart.example/1", company="A", ticker="000001",
            published_at=datetime(2026, 12, 4, tzinfo=KST), rcept_no="20261204000001",
            corp_cls="K",
        )
        assert disclosure_row(filing) == {
            "rcept_no": "20261204000001",
            "date": "2026-12-04",
            "company": "A",
            "ticker": "000001",
            "title": "보고서 (유상증자) (정정)",
            "market": "K",
            "is_correction": False,
            "url": "https://dart.example/1",
        }


# --- frame -------------------------------------------------------------------


@pytest.fixture
def pd():
    return pytest.importorskip("pandas")


class TestDataFrameColumns:
    def test_company_rows_keep_model_field_order(self, pd):
        company = Company(corp_code="00126380", name="삼성전자", stock_code="005930")
        df = to_dataframe([company])
        # Company 에는 LEAD_COLUMNS 가 하나도 없다 -- 모델 필드 순서 그대로.
        assert list(df.columns) == ["corp_code", "name", "stock_code", "eng_name", "modify_date"]

    def test_news_rows_lead_then_model_order(self, pd):
        df = to_dataframe([_article()])
        assert list(df.columns) == [
            "published_at", "source", "tickers", "title", "url",
            "id", "category", "content", "summary", "author", "collected_at",
            "news_id", "news_type", "nation", "sentiment", "original_url",
        ]
        assert df.loc[0, "category"] == "market"

    def test_empty_input_has_exactly_common_columns(self, pd):
        df = to_dataframe([])
        assert list(df.columns) == list(EMPTY_COLUMNS)
        assert len(df) == 0

    def test_generator_input_keeps_order(self, pd):
        rows = (
            Company(corp_code=c, name=n, stock_code=s)
            for c, n, s in [("1", "A", "005930"), ("2", "B", "000660")]
        )
        assert list(to_dataframe(rows)["stock_code"]) == ["005930", "000660"]


# --- schemas -----------------------------------------------------------------


class TestSchemaEdges:
    @pytest.mark.parametrize(
        ("title", "expected"),
        [
            ("  [정정]주요사항보고서", True),  # 앞 공백은 걷는다(schemas.py:31)
            ("\n[첨부추가]사업보고서", True),
            ("주요사항보고서[정정]", False),  # 표시는 맨 앞에 있어야 한다
            (None, False),
        ],
    )
    def test_is_correction_reads_leading_marker(self, title, expected):
        assert is_correction(title) is expected

    def test_collected_at_defaults_to_kst_aware_now(self):
        for item in (_article(), _filing()):
            assert item.collected_at.utcoffset() == KST_OFFSET

    def test_disclosure_defaults(self):
        filing = _filing()
        assert filing.rcept_no == filing.corp_code == filing.corp_cls == filing.rm == ""
        assert filing.is_correction is False

    def test_strings_are_coerced_to_enums_and_datetimes(self):
        article = NewsArticle(
            id="x", source="yonhap", category="market", title="t", url="u",
            published_at="2026-12-04T09:00:00+09:00",
        )
        assert article.source is NewsSource.YONHAP
        assert article.category is NewsCategory.MARKET
        assert article.published_at.utcoffset() == KST_OFFSET

    @pytest.mark.parametrize(
        "override",
        [
            {"source": "reuters"},
            {"category": "sports"},
            {"tickers": "005930"},
            {"tickers": None},
            {"published_at": "not a date"},
        ],
    )
    def test_wrong_types_are_rejected(self, override):
        fields = {
            "id": "x", "source": "yonhap", "category": "market", "title": "t", "url": "u",
            "published_at": datetime(2026, 12, 4, tzinfo=KST),
        }
        with pytest.raises(ValidationError):
            NewsArticle(**{**fields, **override})

    def test_disclosure_requires_ticker(self):
        with pytest.raises(ValidationError):
            Disclosure(
                id="x", source="dart", title="t", url="u", company="c",
                published_at=datetime(2026, 12, 4, tzinfo=KST),
            )

    def test_company_is_frozen_and_hashable(self):
        first = Company(corp_code="1", name="A", stock_code="000001")
        same = Company(corp_code="1", name="A", stock_code="000001")
        assert first == same and len({first, same}) == 1
        with pytest.raises(ValidationError):
            first.name = "B"
