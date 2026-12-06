"""krx-news-client — 한국 주식시장 뉴스/공시 수집 클라이언트 라이브러리.

토스증권·연합뉴스 RSS·네이버 검색 API 뉴스와 DART 공시를 ``NewsArticle``·
``Disclosure`` 로 정규화해 돌려준다. 시각에는 KST tz(``KST``)를 붙인다.
서버가 아니다 -- 저장·스케줄링은 호출자 몫이고, 폴링 중복 제거는
``Deduplicator`` 로 한다.

공개 API 는 이 모듈에서 다시 내보내는 이름(``__all__``)이다:

- 쉬운 함수: ``get_news``·``search_news``·``get_disclosures``·
  ``read_disclosure``·``find_company``·``to_dataframe``(``pandas`` extra).
- 스크레이퍼: ``TossScraper``·``YonhapScraper``·``NaverNewsScraper``·
  ``DartScraper``(공통 바탕 ``BaseScraper``).
- 모델: ``NewsArticle``·``Disclosure``·``DisclosureDocument``·``Company``·
  ``CompanyDirectory`` 등.
- 예외: ``DartAPIError``·``DartQuotaExceededError``·``NaverAPIError``·
  ``NaverKeyMissingError``·``TossBlockedError``·``TossResponseError``·
  ``YonhapFeedError``.
"""

from krx_news_client.companies import CompanyDirectory
from krx_news_client.dedup import Deduplicator
from krx_news_client.easy import (
    find_company,
    get_disclosures,
    get_news,
    read_disclosure,
    search_news,
)
from krx_news_client.frame import to_dataframe
from krx_news_client.models.payloads import DisclosureRow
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
from krx_news_client.redact import SecretMaskingFilter, mask_secrets
from krx_news_client.scrapers.base import BaseScraper
from krx_news_client.scrapers.dart import (
    DartAPIError,
    DartQuotaExceededError,
    DartScraper,
    quarter_ranges,
)
from krx_news_client.scrapers.naver import (
    NaverAPIError,
    NaverKeyMissingError,
    NaverNewsScraper,
)
from krx_news_client.scrapers.toss import (
    TossBlockedError,
    TossResponseError,
    TossScraper,
    news_id_from_url,
    normalize_stock_code,
)
from krx_news_client.scrapers.yonhap import YonhapFeedError, YonhapScraper
from krx_news_client.settings import Settings

__all__ = [
    "KST",
    "BaseScraper",
    "Company",
    "CompanyDirectory",
    "DartAPIError",
    "DartQuotaExceededError",
    "DartScraper",
    "Deduplicator",
    "Disclosure",
    "DisclosureDocument",
    "DisclosureRow",
    "NewsArticle",
    "NewsCategory",
    "NewsSource",
    "NaverAPIError",
    "NaverKeyMissingError",
    "NaverNewsScraper",
    "SecretMaskingFilter",
    "Settings",
    "TossBlockedError",
    "TossResponseError",
    "TossScraper",
    "is_correction",
    "mask_secrets",
    "news_id_from_url",
    "normalize_stock_code",
    "quarter_ranges",
    "YonhapFeedError",
    "YonhapScraper",
    "find_company",
    "get_disclosures",
    "get_news",
    "read_disclosure",
    "search_news",
    "to_dataframe",
]
