"""크롤러·스냅샷 공용 HTTP GET — 일시 오류(연결 실패·5xx·429)만 재시도한다."""

import time

import requests

from adapters.crawlers.filters import HEADERS

_RETRY_STATUS = {429, 500, 502, 503, 504}


def get(url: str, retries: int = 3, backoff: float = 1.5, timeout: float = 15,
        headers: dict | None = None, **kwargs) -> requests.Response:
    """최대 retries 번 시도. 대기는 backoff, backoff², ... 초.

    마지막 시도의 응답을 그대로 돌려준다 (4xx 는 재시도 없이 즉시 반환 — 판단은 호출자 몫).
    마지막 시도까지 연결 자체가 실패하면 그 예외를 올린다.
    """
    merged = {**HEADERS, **(headers or {})}
    for attempt in range(1, retries + 1):
        try:
            r = requests.get(url, headers=merged, timeout=timeout, **kwargs)
            if r.status_code not in _RETRY_STATUS or attempt == retries:
                return r
            reason = f"HTTP {r.status_code}"
        except requests.RequestException as e:
            if attempt == retries:
                raise
            reason = str(e)
        wait = backoff ** attempt
        print(f"[http] 재시도 {attempt}/{retries - 1} ({reason}) {wait:.1f}초 후: {url[:80]}")
        time.sleep(wait)
    raise AssertionError("unreachable")
