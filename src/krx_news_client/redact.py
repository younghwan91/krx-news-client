"""로그·예외 메시지에서 DART API 키를 가린다.

DART OpenAPI 는 키(``crtfc_key``)를 URL 쿼리로만 받는다. 그래서 요청 URL 이 찍히는
곳 -- httpx 의 ``HTTP Request: GET …`` INFO 로그, ``raise_for_status`` 가 만드는
``HTTPStatusError`` 메시지(``for url '…'``), 그걸 받아 적는 ``logger.exception`` --
마다 키가 그대로 남는다(2026-10-18 ``scripts/make_hero.py`` 에서 터미널 노출).

전역 로그 레벨을 낮추는 식으로 숨기지 않는다 -- 사용자 로깅 설정은 그대로 두고,
레코드와 예외의 문자열에서 ``crtfc_key=…`` 값만 ``***`` 로 바꾼다.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable, Mapping

_KEY_PATTERN = re.compile(r"(crtfc_key=)[^&\s\"'#]+")
_MASK = r"\1***"

#: ``DartScraper`` 가 만들어질 때 필터를 거는 로거. httpx 는 요청 URL 을 INFO 로
#: 찍고, httpcore 는 DEBUG 트레이스(지금은 URL 이 없지만 형식이 바뀔 수 있다),
#: 나머지는 이 라이브러리가 예외·URL 을 로그에 쓰는 모듈이다.
MASKED_LOGGERS: tuple[str, ...] = (
    "httpx",
    "httpcore",
    # httpcore 는 아래 하위 로거로만 찍는다. http2·socks 처럼 늦게 import 되는 모듈의
    # 로거는 등록 시점에 아직 없으므로 이름으로 미리 만들어 둔다 -- 나중에 httpcore 가
    # 같은 이름으로 getLogger 하면 필터가 걸린 같은 객체를 받는다.
    "httpcore.connection",
    "httpcore.http11",
    "httpcore.http2",
    "httpcore.proxy",
    "httpcore.socks",
    "krx_news_client.scrapers.base",
    "krx_news_client.scrapers.dart",
)


def mask_secrets(text: str) -> str:
    """``crtfc_key=<값>`` 을 ``crtfc_key=***`` 로 바꾼 문자열을 돌려준다.

    Args:
        text: 가릴 문자열(URL·로그 메시지·예외 메시지 등).

    Returns:
        키 값만 ``***`` 로 바꾼 문자열. 키가 없으면 그대로.
    """
    return _KEY_PATTERN.sub(_MASK, text)


def _mask_arg(value: object) -> object:
    """문자열이거나(예: ``httpx.URL``) 문자열화했을 때 키가 보이는 인자만 가린다.

    Args:
        value: 로그 레코드나 예외의 인자 하나.

    Returns:
        문자열이면 가린 문자열. 문자열이 아니면 ``str()`` 에 키가 보일 때만 가린 문자열,
        아니면(또는 ``str()`` 이 실패하면) 원래 객체 그대로.
    """
    if isinstance(value, str):
        return mask_secrets(value)
    try:
        text = str(value)
    except Exception:  # noqa: BLE001 - 로그 필터가 로깅을 깨뜨리면 안 된다
        return value
    return mask_secrets(text) if _KEY_PATTERN.search(text) else value


def scrub_exception(exc: BaseException) -> BaseException:
    """예외(와 ``__cause__``/``__context__`` 사슬)의 문자열 인자에서 키를 가린다.

    ``httpx.HTTPStatusError`` 는 ``str(e)`` 가 요청 URL 을 품는다. 타입·``request``·
    ``response`` 속성은 그대로 두고 메시지만 바꾸므로 호출부의 ``except`` 는 그대로다.

    Args:
        exc: 가릴 예외. 제자리에서 바꾼다(``args`` 를 새 튜플로).

    Returns:
        같은 예외 객체(``exc``). 순환 사슬은 한 번씩만 돈다.
    """
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if any(isinstance(a, str) and _KEY_PATTERN.search(a) for a in current.args):
            current.args = tuple(_mask_arg(a) for a in current.args)
        current = current.__cause__ or current.__context__
    return exc


class SecretMaskingFilter(logging.Filter):
    """``LogRecord`` 의 메시지·인자·예외에서 키를 가린다. 레코드를 버리지는 않는다."""

    def filter(self, record: logging.LogRecord) -> bool:
        """레코드의 ``msg``·``args``·``exc_info``·``exc_text`` 를 제자리에서 가린다.

        Args:
            record: 로거가 만든 레코드.

        Returns:
            항상 True(레코드를 통과시킨다).
        """
        if isinstance(record.msg, str):
            record.msg = mask_secrets(record.msg)
        args = record.args
        if isinstance(args, Mapping):
            record.args = {k: _mask_arg(v) for k, v in args.items()}
        elif isinstance(args, tuple):
            record.args = tuple(_mask_arg(a) for a in args)
        if record.exc_info and isinstance(record.exc_info, tuple) and record.exc_info[1]:
            scrub_exception(record.exc_info[1])
        if record.exc_text:
            record.exc_text = mask_secrets(record.exc_text)
        return True


def _with_children(names: Iterable[str]) -> list[str]:
    """이름과, 지금 존재하는 그 하위 로거(``name.*``)를 모두 돌려준다.

    로거 필터는 그 로거에서 만든 레코드에만 걸리고 하위 로거 레코드는 지나친다.
    httpcore 는 ``httpcore.http11``·``httpcore.connection`` 같은 하위 로거로만 찍으므로
    부모에 거는 것으로는 막히지 않는다. 이름을 박아 두면 버전이 바뀔 때 다시 새므로,
    등록 시점에 있는 하위 로거를 찾아 건다(httpx 를 import 하면 httpcore 모듈이 함께 올라와
    ``DartScraper`` 생성 시점에는 하위 로거가 이미 있다).

    Args:
        names: 부모 로거 이름들.

    Returns:
        각 이름 뒤에 그 하위 로거 이름을 붙인 목록(중복 제거하지 않음).
    """
    existing = list(logging.root.manager.loggerDict)
    out: list[str] = []
    for name in names:
        out.append(name)
        out.extend(n for n in existing if n.startswith(name + "."))
    return out


def install_log_masking(logger_names: Iterable[str] = MASKED_LOGGERS) -> None:
    """로거와 그 하위 로거마다 ``SecretMaskingFilter`` 를 한 번만 건다(중복되지 않는다).

    사용자 로그 레벨·핸들러는 건드리지 않는다. ``DartScraper`` 를 만들 때 불린다.

    Args:
        logger_names: 필터를 걸 로거 이름들(기본 ``MASKED_LOGGERS``).
    """
    for name in _with_children(logger_names):
        target = logging.getLogger(name)
        if not any(isinstance(f, SecretMaskingFilter) for f in target.filters):
            target.addFilter(SecretMaskingFilter())
