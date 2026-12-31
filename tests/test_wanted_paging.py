"""원티드 목록 페이지 요청 — 한 번에 많이 요청하면 200 응답에 빈 목록이 오는 동작을 흉내 낸다."""

from types import SimpleNamespace

import pytest

import adapters.crawlers.wanted as wanted

SERVER_MAX_LIMIT = 20


def _item(i):
    return {
        "id": i, "position": f"백엔드 개발자 {i}", "company": {"name": f"회사{i}"},
        "category_tag": {"parent_id": wanted.WANTED_DEV_PARENT_ID},
        "annual_from": 1, "annual_to": 3, "address": {"location": "서울"},
    }


def _patch(monkeypatch, total):
    requested = []

    def fake_get(url, params=None, headers=None, **kw):
        limit, offset = int(params["limit"]), int(params["offset"])
        requested.append((limit, offset))
        data = [] if limit > SERVER_MAX_LIMIT else [_item(i) for i in range(total)][offset:offset + limit]
        return SimpleNamespace(status_code=200, json=lambda: {"data": data})

    monkeypatch.setattr(wanted.http, "get", fake_get)
    monkeypatch.setattr(wanted.time, "sleep", lambda s: None)
    return requested


def test_collects_every_page_within_server_limit(monkeypatch):
    requested = _patch(monkeypatch, total=45)

    jobs = wanted.fetch_wanted(SimpleNamespace(), limit=100)

    assert len(jobs) == 45
    assert len({j["url"] for j in jobs}) == 45
    assert requested == [(20, 0), (20, 20), (20, 40), (20, 60)]


def test_stops_at_max_items(monkeypatch):
    requested = _patch(monkeypatch, total=1000)

    wanted.fetch_wanted(SimpleNamespace(), limit=1000)

    assert len(requested) == wanted.MAX_ITEMS // wanted.PAGE_SIZE


def _patch_pages(monkeypatch, pages):
    """pages: 요청 순서대로 돌려줄 (status, 항목 수) 또는 예외."""
    queue = list(pages)

    def fake_get(url, params=None, headers=None, **kw):
        page = queue.pop(0)
        if isinstance(page, Exception):
            raise page
        status, count = page
        offset = int(params["offset"])
        data = [_item(offset + i) for i in range(count)]
        return SimpleNamespace(status_code=status, json=lambda: {"data": data})

    monkeypatch.setattr(wanted.http, "get", fake_get)
    monkeypatch.setattr(wanted.time, "sleep", lambda s: None)
    return queue


@pytest.mark.parametrize("broken_page", [(200, 0), (503, 0), ConnectionError("끊김")])
def test_broken_middle_page_keeps_earlier_pages(monkeypatch, broken_page):
    remaining = _patch_pages(monkeypatch, [(200, 20), (200, 20), broken_page, (200, 20)])

    jobs = wanted.fetch_wanted(SimpleNamespace(), limit=100)

    assert len(jobs) == 40
    assert len(remaining) == 1  # 중단 뒤에는 더 요청하지 않는다
