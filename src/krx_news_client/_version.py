"""설치된 패키지 버전.

다른 내부 모듈을 import 하지 않는 잎 모듈이다 -- 버전 하나 때문에 진입점끼리 서로를
import 하지 않게 한다.
"""

from __future__ import annotations

from importlib import metadata


def package_version() -> str:
    """설치된 ``krx-news-client`` 패키지 버전.

    Returns:
        패키지 메타데이터의 버전 문자열. 설치하지 않고 소스 트리에서
        바로 돌리면 ``"0+unknown"``.
    """
    try:
        return metadata.version("krx-news-client")
    except metadata.PackageNotFoundError:  # 소스 트리에서 바로 돌릴 때
        return "0+unknown"
