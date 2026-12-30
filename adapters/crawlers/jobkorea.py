import re

from urllib.parse import quote
from bs4 import BeautifulSoup

from adapters.crawlers import http
from core.config import AppConfig

_BASE = "https://www.jobkorea.co.kr"
_GI_READ = re.compile(r"/Recruit/GI_Read/(\d+)")
_EXPERIENCE = re.compile(r"^(신입|경력)")


def _text(el) -> str:
    return el.get_text(strip=True) if el else ""


def parse_jobkorea_html(html: str, limit: int, keyword: str = "") -> list[dict]:
    """Next.js 검색 결과 페이지에서 CardJob 컴포넌트를 파싱한다.

    JSON-LD에는 BreadcrumbList만 있어 JobPosting 정보가 없으므로 카드 DOM을 사용한다.
    """
    soup = BeautifulSoup(html, "html.parser")
    results = []
    for card in soup.select('[data-sentry-component="CardJob"]'):
        if len(results) >= limit:
            break
        title_a = card.select_one('a[data-sentry-component="Title"]')
        title = _text(title_a)
        m = _GI_READ.search(title_a.get("href", "")) if title_a else None
        if not title or not m:
            continue

        # 회사명: 제목 링크 바로 아래 span, 없으면 로고 alt("{회사} 로고")
        company = _text(card.select_one("span.text-typo-b2-16"))
        if not company:
            logo = card.select_one('[data-sentry-component="CompanyLogo"] img')
            company = (logo.get("alt", "") if logo else "").removesuffix(" 로고").strip()

        chips = [_text(c) for c in card.select('[data-sentry-component="GrayChip"]')]
        experience = next(
            # "신입 지원 가능" 배지(text-pink)와 구분하기 위해 회색 경력 span만 본다
            (t for t in map(_text, card.select("span.text-gray700.text-typo-c1-13"))
             if _EXPERIENCE.match(t)),
            "",
        )
        results.append({
            "site": "잡코리아",
            "title": title,
            "company": company,
            "location": " / ".join(c for c in chips if c),
            "experience": experience or "1~3년",
            "url": f"{_BASE}/Recruit/GI_Read/{m.group(1)}",
            "tags": keyword,
        })
    return results


def fetch_jobkorea(keyword: str, cfg: AppConfig) -> list[dict]:
    results = []
    limit = int(cfg.max_per_site)
    try:
        # careerType/careerMin/careerMax는 신규(Next.js) 사이트에서도 경력 필터로 동작한다.
        # local=I000은 무시되는 것으로 보인다(결과에 경기/부산/대전 등이 섞여 나옴) —
        # 지역 필터링은 matches_filter의 cfg.locations에 의존한다.
        url = f"{_BASE}/Search/?stext={quote(keyword)}&careerType=1&careerMin=1&careerMax=3&local=I000"
        r = http.get(url)
        results = parse_jobkorea_html(r.text, limit, keyword)
    except Exception as e:
        print(f"[jobkorea] {keyword} 오류: {e}")
    return results
