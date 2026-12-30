"""공용 http.get 재시도 + CompositeCrawler 사이트별 건수·0건 경보."""

import requests
from types import SimpleNamespace

import adapters.crawlers.http as http
from adapters.crawlers.composite import CompositeCrawler


class FakeResp:
    def __init__(self, status):
        self.status_code = status


def _patch(monkeypatch, outcomes):
    calls = []

    def fake_get(url, headers=None, timeout=None, **kw):
        calls.append(headers)
        out = outcomes[len(calls) - 1]
        if isinstance(out, Exception):
            raise out
        return FakeResp(out)

    monkeypatch.setattr(http.requests, "get", fake_get)
    monkeypatch.setattr(http.time, "sleep", lambda s: None)
    return calls


def test_retries_5xx_then_succeeds(monkeypatch):
    calls = _patch(monkeypatch, [503, 200])
    assert http.get("u").status_code == 200
    assert len(calls) == 2


def test_retries_connection_error_and_reraises_last(monkeypatch):
    calls = _patch(monkeypatch, [requests.ConnectionError("x")] * 3)
    try:
        http.get("u", retries=3)
        assert False, "should raise"
    except requests.ConnectionError:
        pass
    assert len(calls) == 3


def test_4xx_is_returned_without_retry_and_headers_merged(monkeypatch):
    calls = _patch(monkeypatch, [404])
    assert http.get("u", headers={"Referer": "r"}).status_code == 404
    assert calls[0]["Referer"] == "r" and "User-Agent" in calls[0]


def test_composite_counts_and_zero_warnings(monkeypatch):
    import adapters.crawlers.composite as composite
    import adapters.crawlers.jobkorea as jk
    import adapters.crawlers.jumpit as jp
    import adapters.crawlers.saramin as sr
    import adapters.crawlers.wanted as wd

    job = lambda site, i: {"site": site, "title": f"t{i}", "company": "c", "location": "서울"}
    monkeypatch.setattr(wd, "fetch_wanted", lambda cfg, limit=50: [job("원티드", 1)])
    monkeypatch.setattr(jp, "fetch_jumpit", lambda cfg, limit=50: [job("점핏", 2)])
    monkeypatch.setattr(sr, "fetch_saramin", lambda kw, cfg: [job("사람인", kw)])
    monkeypatch.setattr(jk, "fetch_jobkorea", lambda kw, cfg: [])
    monkeypatch.setattr(composite.time, "sleep", lambda s: None)
    cfg = SimpleNamespace(
        keywords=["a", "b"], exclude_keywords=[], locations=["서울"],
        sites={"wanted": True, "saramin": True, "jobkorea": True, "jumpit": True},
    )
    crawler = CompositeCrawler(cfg)

    jobs = crawler.fetch()

    assert len(jobs) == 4
    assert crawler.last_counts == {"wanted": 1, "saramin": 2, "jobkorea": 0, "jumpit": 1}
    assert crawler.zero_count_warnings() == ["⚠️ 잡코리아 0건"]


def test_disabled_site_is_not_reported(monkeypatch):
    import adapters.crawlers.composite as composite
    monkeypatch.setattr(composite.time, "sleep", lambda s: None)
    cfg = SimpleNamespace(keywords=[], exclude_keywords=[], locations=[], sites={"jobkorea": False})
    crawler = CompositeCrawler(cfg)

    crawler.fetch()

    assert crawler.last_counts == {} and crawler.zero_count_warnings() == []
