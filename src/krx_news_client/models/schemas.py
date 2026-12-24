"""라이브러리가 돌려주는 데이터 모델(``NewsArticle``·``Disclosure`` 등)과 KST 시간대.

모든 시각은 KST tz 가 붙은 ``datetime`` 이다. naive 로 두면 소비자의 ``timestamptz``
컬럼에서 9시간 밀린다(``_now_kst`` 참고).
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import AfterValidator, AwareDatetime, BaseModel, Field

KST = ZoneInfo("Asia/Seoul")

#: DART ``report_nm`` 앞에 붙는 정정·첨부 표시. 원 공시의 재탕이라 신선도가 낮다.
CORRECTION_MARKERS = ("[기재정정]", "[첨부정정]", "[첨부추가]", "[정정]")


def _now_kst() -> datetime:
    """수집 시각. **tz 를 붙여서** 돌려준다.

    ``datetime.now()`` 는 naive 라, 소비자가 ``timestamptz`` 컬럼(세션 TZ=UTC)에
    넣으면 KST 벽시계가 UTC 로 읽혀 9시간 미래로 밀린다(2026-09-13 실제 사고 —
    ``scrapers/toss.py`` 의 ``KST`` 주석 참고).

    Returns:
        지금 시각(KST tz-aware).
    """
    return datetime.now(tz=KST)


def _to_kst(moment: datetime) -> datetime:
    """tz 있는 시각을 같은 순간의 KST 로 바꾼다.

    Args:
        moment: tz 있는 시각.

    Returns:
        ``KST`` tz 가 붙은 시각.
    """
    return moment.astimezone(KST)


#: 모델의 시각 필드. tz 없는 값은 검증 오류로 거부한다 -- KST 인지 UTC 인지 알 수 없어, 받아들이면
#: 9시간 밀린 시각이 조용히 섞인다. tz 가 있으면 KST 로 통일한다(JSON 에서 되읽은 고정 오프셋과
#: 섞여도 DataFrame 시각 열이 한 dtype 이 된다).
KstDatetime = Annotated[AwareDatetime, AfterValidator(_to_kst)]


def is_correction(report_nm: str) -> bool:
    """정정·첨부 공시인가(``[기재정정]``·``[첨부정정]``·``[첨부추가]``·``[정정]``).

    DART 제목 형식 규칙일 뿐 전략 판단이 아니라서 수집 라이브러리에 둔다
    (scalp-it ``dart/classify.py`` 에서 옮김). 표시 목록(``CORRECTION_MARKERS``)이
    바뀌면 scalp-it 테스트가 일부러 실패한다.

    Args:
        report_nm: DART 공시 제목(``report_nm``). None·앞뒤 공백을 견딘다.

    Returns:
        제목이 정정·첨부 표시로 시작하면 True.
    """
    text = str(report_nm or "").strip()
    return any(text.startswith(marker) for marker in CORRECTION_MARKERS)


class NewsSource(StrEnum):
    """기사·공시를 가져온 곳. 값은 소문자 문자열(``"dart"``)이고 ``id`` 접두로도 쓴다.

    Attributes:
        DART: 금융감독원 DART OpenAPI(공시).
        NAVER: 네이버 검색 API(뉴스).
        TOSS: 토스증권 비공식 내부 API(뉴스).
        YONHAP: 연합뉴스 RSS(뉴스).
    """

    DART = "dart"
    NAVER = "naver"
    TOSS = "toss"
    YONHAP = "yonhap"


class NewsCategory(StrEnum):
    """기사 분류. 값은 소문자 문자열이다.

    Attributes:
        DISCLOSURE: 공시.
        MARKET: 시장 전체(증시) 기사.
        STOCK: 종목 기사.
        ECONOMY: 경제·산업 기사.
        ANALYSIS: 분석 기사.
        BREAKING: 속보·전 섹션 최신 기사.
    """

    DISCLOSURE = "disclosure"
    MARKET = "market"
    STOCK = "stock"
    ECONOMY = "economy"
    ANALYSIS = "analysis"
    BREAKING = "breaking"


class NewsArticle(BaseModel):
    """소스와 상관없이 같은 모양으로 정규화한 뉴스 기사 한 건.

    Attributes:
        id: 고유 ID(``source:URL 의 md5 앞 12자``). 폴링 중복 제거 키.
        source: 가져온 곳.
        category: 기사 분류.
        title: 제목.
        url: 기사 링크.
        content: 본문. RSS·검색 API 처럼 본문이 없는 소스는 빈 문자열.
        summary: 소스가 준 요약.
        tickers: 관련 종목코드. 한국 종목은 6자리(예: 005930), 해외 종목은 소스 원본 코드.
        author: 기자·작성자. 모르면 빈 문자열.
        published_at: 발행 시각(KST tz-aware).
        collected_at: 수집 시각(KST tz-aware, 기본 지금).
        news_id: 소스 고유 기사 ID(토스 newsId, 연합뉴스 AKR…).
        news_type: 소스 기사 유형(토스 newsType).
        nation: 기사 대상 시장(토스: KR/US).
        sentiment: 소스가 붙인 감성 라벨(토스 상세: POSITIVE 등).
        original_url: 언론사 원문 URL(연합뉴스·네이버, 토스는 상세).
    """

    id: str = Field(description="고유 ID (source:hash)")
    source: NewsSource
    category: NewsCategory
    title: str
    url: str
    content: str = ""
    summary: str = ""
    tickers: list[str] = Field(
        default_factory=list,
        description="관련 종목코드. 한국 종목은 6자리(e.g. 005930), 해외 종목은 소스 원본 코드",
    )
    author: str = ""
    published_at: KstDatetime
    collected_at: KstDatetime = Field(default_factory=_now_kst)
    news_id: str = Field(default="", description="소스 고유 기사 ID (토스 newsId, 연합뉴스 AKR…)")
    news_type: str = Field(default="", description="소스 기사 유형 (토스 newsType)")
    nation: str = Field(default="", description="기사 대상 시장 (토스: KR/US)")
    sentiment: str = Field(default="", description="소스가 붙인 감성 라벨 (토스 상세: POSITIVE 등)")
    original_url: str = Field(
        default="", description="언론사 원문 URL (연합뉴스·네이버, 토스는 상세)"
    )


class Disclosure(BaseModel):
    """DART 공시 한 건.

    Attributes:
        id: 고유 ID(``source:URL 의 md5 앞 12자``). 중복 제거는 ``rcept_no`` 를 먼저 쓴다.
        source: 가져온 곳(보통 ``NewsSource.DART``).
        title: 공시 제목(DART ``report_nm``, 앞뒤 공백 제거).
        url: DART 공시 뷰어 링크.
        company: 회사명.
        ticker: 종목코드(6자리). 비상장사는 빈 문자열일 수 있다.
        disclosure_type: 공시 유형(지금은 제목과 같다).
        published_at: 접수일 00:00 KST(tz-aware). DART 는 접수 시각을 주지 않는다
            (접수일을 못 읽으면 수집 시각).
        collected_at: 수집 시각(KST tz-aware, 기본 지금).
        rcept_no: DART 접수번호. 같은 날 공시의 순서·중복 제거 키.
        corp_code: DART 고유번호(8자리).
        corp_cls: 법인구분 Y=유가 K=코스닥 N=코넥스 E=기타.
        rm: DART 비고(유=유가증권시장본부 소관, 정=정정 등).
        is_correction: 제목이 정정·첨부 표시로 시작하는가.
    """

    id: str
    source: NewsSource
    title: str
    url: str
    company: str
    ticker: str
    disclosure_type: str = ""
    published_at: KstDatetime
    collected_at: KstDatetime = Field(default_factory=_now_kst)
    rcept_no: str = Field(default="", description="DART 접수번호. 같은 날 공시의 순서·중복 제거 키")
    corp_code: str = Field(default="", description="DART 고유번호(8자리)")
    corp_cls: str = Field(default="", description="법인구분 Y=유가 K=코스닥 N=코넥스 E=기타")
    rm: str = Field(default="", description="DART 비고(유=유가증권시장본부 소관, 정=정정 등)")
    is_correction: bool = Field(default=False, description="제목이 정정·첨부 표시로 시작하는가")


class DisclosureDocument(BaseModel):
    """DART ``document.xml`` 로 받은 공시 원문 한 파일.

    Attributes:
        rcept_no: 이 파일이 속한 DART 접수번호.
        filename: zip 안의 파일 이름.
        html: 원문 마크업(DART HTML/XML) 그대로.
        text: 태그·스타일을 걷어낸 본문 텍스트.
    """

    rcept_no: str
    filename: str
    html: str = Field(description="원문 마크업(DART HTML/XML) 그대로")
    text: str = Field(description="태그·스타일을 걷어낸 본문 텍스트")


class Company(BaseModel):
    """DART 고유번호 목록(``corpCode.xml``)의 상장사 한 곳.

    불변(frozen)이라 해시할 수 있다 -- ``set``·``dict.fromkeys`` 로 중복을 뺄 수 있다.

    Attributes:
        corp_code: DART 고유번호(8자리). 회사별 공시 검색 키.
        name: DART 회사명(정식 이름, 예: 현대자동차).
        stock_code: 종목코드(6자리).
        eng_name: 영문 회사명.
        modify_date: DART 최종 변경일(YYYYMMDD). 같은 이름이 여럿일 때 최신을 고르는 기준.
    """

    model_config = {"frozen": True}

    corp_code: str = Field(description="DART 고유번호(8자리). 회사별 공시 검색 키")
    name: str = Field(description="DART 회사명(정식 이름, 예: 현대자동차)")
    stock_code: str = Field(description="종목코드(6자리)")
    eng_name: str = Field(default="", description="영문 회사명")
    modify_date: str = Field(default="", description="DART 최종 변경일(YYYYMMDD)")
