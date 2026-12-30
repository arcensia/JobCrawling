from bs4 import BeautifulSoup

from adapters.crawlers import http
from core.config import AppConfig


def parse_saramin_html(html: str, limit: int) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    results = []
    for it in soup.select(".item_recruit")[:limit]:
        title_a = it.select_one(".area_job .job_tit a")
        company_a = it.select_one(".area_corp .corp_name a")
        cond = it.select_one(".job_condition")
        sector = it.select_one(".job_sector")
        title = title_a.get("title", "").strip() if title_a else ""
        href = title_a.get("href", "") if title_a else ""
        url_full = "https://www.saramin.co.kr" + href if href else ""
        company = company_a.get_text(strip=True) if company_a else ""
        cond_text = cond.get_text(" / ", strip=True) if cond else ""
        sector_text = sector.get_text(" / ", strip=True) if sector else ""
        results.append({
            "site": "사람인",
            "title": title,
            "company": company,
            "location": cond_text,
            "experience": "1~3년",
            "url": url_full,
            "tags": sector_text,
        })
    return results


def fetch_saramin(keyword: str, cfg: AppConfig) -> list[dict]:
    results = []
    limit = int(cfg.max_per_site)
    try:
        url = "https://www.saramin.co.kr/zf_user/search/recruit"
        params = {
            "searchType": "search",
            "searchword": keyword,
            "loc_mcd": "101000,102000,108000",
            "exp_cd": "1,2,3",
            "recruitPage": "1",
            "recruitSort": "reg_dt",
        }
        r = http.get(url, params=params)
        results = parse_saramin_html(r.text, limit)
    except Exception as e:
        print(f"[saramin] {keyword} 오류: {e}")
    return results
