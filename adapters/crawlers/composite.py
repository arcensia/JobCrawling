"""모든 크롤러를 묶어 한 번에 fetch — JobCrawler 포트 구현."""
import time

SITE_LABELS = {"wanted": "원티드", "saramin": "사람인", "jobkorea": "잡코리아", "jumpit": "점핏"}


class CompositeCrawler:
    def __init__(self, config):
        self._cfg = config
        # 직전 fetch 의 사이트별 원본 건수 (필터 전). 켜진 사이트만 들어간다.
        self.last_counts: dict[str, int] = {}

    def fetch(self) -> list[dict]:
        from adapters.crawlers.wanted import fetch_wanted
        from adapters.crawlers.saramin import fetch_saramin
        from adapters.crawlers.jobkorea import fetch_jobkorea
        from adapters.crawlers.jumpit import fetch_jumpit
        from adapters.crawlers.filters import matches_filter, dedupe

        cfg = self._cfg
        counts = {site: 0 for site in SITE_LABELS if cfg.sites.get(site)}
        all_jobs = []

        def add(site: str, jobs: list[dict]) -> None:
            counts[site] += len(jobs)
            all_jobs.extend(jobs)
            time.sleep(0.8)

        if cfg.sites.get("wanted"):
            add("wanted", fetch_wanted(cfg, limit=50))
        if cfg.sites.get("jumpit"):
            add("jumpit", fetch_jumpit(cfg, limit=50))

        for kw in cfg.keywords:
            if cfg.sites.get("saramin"):
                add("saramin", fetch_saramin(kw, cfg))
            if cfg.sites.get("jobkorea"):
                add("jobkorea", fetch_jobkorea(kw, cfg))

        self.last_counts = counts
        for warning in self.zero_count_warnings():
            print(f"[crawl] {warning}")
        return dedupe([j for j in all_jobs if matches_filter(j, cfg)])

    def zero_count_warnings(self) -> list[str]:
        """켜져 있는데 직전 fetch 에서 0건이었던 사이트 — 셀렉터 변경·차단 신호."""
        return [f"⚠️ {SITE_LABELS[s]} 0건" for s, n in self.last_counts.items() if n == 0]
