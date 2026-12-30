"""점핏(jumpit.saramin.co.kr) — 사람인 계열 개발자 전용 채용. 공개 JSON 목록 API 사용.

목록: GET jumpit-api.saramin.co.kr/api/positions (페이지당 16건, 인증 없음)
본문: 스냅샷 단계에서 /api/position/{id} 가 주요업무·자격요건·우대사항·복지를 필드로 준다.
"""

import time

from adapters.crawlers import http
from core.config import AppConfig

API = "https://jumpit-api.saramin.co.kr/api/positions"
POSITION_URL = "https://jumpit.saramin.co.kr/position/{id}"
JOB_CATEGORIES = ("1", "3")  # 1 서버/백엔드, 3 웹 풀스택
LOCATIONS = ("서울", "경기", "인천")
MAX_PAGES = 12


def parse_jumpit_positions(positions: list[dict]) -> list[dict]:
    """목록 API 의 positions → 공고 dict (1~3년 지원 가능·수도권만)."""
    results = []
    for p in positions:
        lo, hi = p.get("minCareer", 0) or 0, p.get("maxCareer", 0) or 0
        if lo > 3 or (lo >= 3 and hi > 5):
            continue
        locs = p.get("locations") or []
        if locs and not any(any(l in loc for l in LOCATIONS) for loc in locs):
            continue
        pid = p.get("id")
        results.append({
            "site": "점핏",
            "title": p.get("title", ""),
            "company": p.get("companyName", ""),
            "location": " / ".join(locs),
            "experience": f"{'신입' if p.get('newcomer') and lo == 0 else lo}~{hi}년",
            "url": POSITION_URL.format(id=pid) if pid else "",
            "tags": ", ".join(p.get("techStacks") or []),
        })
    return results


def fetch_jumpit(cfg: AppConfig, limit: int = 50) -> list[dict]:
    raw: list[dict] = []
    try:
        for page in range(1, MAX_PAGES + 1):
            params = [("jobCategory", c) for c in JOB_CATEGORIES] + [("sort", "reg_dt"), ("page", str(page))]
            r = http.get(API, params=params)
            if r.status_code != 200:
                break
            positions = (r.json().get("result") or {}).get("positions") or []
            if not positions:
                break
            raw.extend(positions)
            time.sleep(0.5)
    except Exception as e:
        print(f"[jumpit] 오류: {e}")
    results = parse_jumpit_positions(raw)
    print(f"[jumpit] {len(results)}건 수집 (목록 {len(raw)}건)")
    return results[:limit]
