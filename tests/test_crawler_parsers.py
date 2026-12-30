"""4개 사이트 파서 테스트 — 모두 가상 회사·가상 공고. 네트워크를 쓰지 않는다."""

from types import SimpleNamespace

import adapters.crawlers.jumpit as jumpit
from adapters.crawlers.jobkorea import parse_jobkorea_html
from adapters.crawlers.jumpit import parse_jumpit_positions
from adapters.crawlers.saramin import parse_saramin_html
from adapters.crawlers.wanted import parse_wanted_items


def _position(**over):
    base = {
        "id": 1, "title": "가상 백엔드 개발자", "companyName": "가상회사A",
        "minCareer": 1, "maxCareer": 3, "newcomer": False,
        "locations": ["서울 가상구"], "techStacks": ["Python", "Redis"],
    }
    return {**base, **over}


class TestJumpit:
    def test_필드_변환(self):
        assert parse_jumpit_positions([_position()]) == [{
            "site": "점핏",
            "title": "가상 백엔드 개발자",
            "company": "가상회사A",
            "location": "서울 가상구",
            "experience": "1~3년",
            "url": "https://jumpit.saramin.co.kr/position/1",
            "tags": "Python, Redis",
        }]

    def test_신입_표기(self):
        [job] = parse_jumpit_positions([_position(newcomer=True, minCareer=0)])
        assert job["experience"] == "신입~3년"

    def test_고경력과_수도권_밖_제외(self):
        positions = [
            _position(minCareer=4, maxCareer=8),
            _position(minCareer=3, maxCareer=10),
            _position(locations=["부산 가상구"]),
        ]
        assert parse_jumpit_positions(positions) == []

    def test_빈_필드_허용(self):
        [job] = parse_jumpit_positions([{"title": "가상 공고"}])
        assert job["url"] == "" and job["location"] == "" and job["tags"] == ""

    def _patch_pages(self, monkeypatch, pages):
        calls = []

        def fake_get(url, params=None, **kw):
            calls.append(dict(params)["page"])
            page = pages[len(calls) - 1]
            if isinstance(page, Exception):
                raise page
            return SimpleNamespace(status_code=200, json=lambda: {"result": {"positions": page}})

        monkeypatch.setattr(jumpit.http, "get", fake_get)
        monkeypatch.setattr(jumpit.time, "sleep", lambda s: None)
        return calls

    def test_빈_페이지까지_수집하고_limit_적용(self, monkeypatch):
        calls = self._patch_pages(monkeypatch, [[_position(id=1), _position(id=2)], [_position(id=3)], []])
        assert len(jumpit.fetch_jumpit(cfg=None, limit=2)) == 2
        assert calls == ["1", "2", "3"]

    def test_중간_오류면_이미_받은_공고는_유지(self, monkeypatch):
        self._patch_pages(monkeypatch, [[_position()], ConnectionError("x")])
        assert len(jumpit.fetch_jumpit(cfg=None)) == 1


def test_원티드_개발_직군_수도권만():
    item = {
        "id": 7, "position": "가상 서버 개발자", "company": {"name": "가상회사B"},
        "category_tag": {"parent_id": 518}, "annual_from": 1, "annual_to": 3,
        "address": {"location": "서울"}, "skill_tags": [{"title": "Java"}],
    }
    raw = [
        item,
        {**item, "category_tag": {"parent_id": 1}},
        {**item, "annual_from": 5},
        {**item, "address": {"location": "부산"}},
    ]
    [job] = parse_wanted_items(raw)
    assert job["site"] == "원티드" and job["company"] == "가상회사B"
    assert job["url"].endswith("/wd/7") and job["experience"] == "1~3년" and job["tags"] == "Java"


def test_사람인_카드_파싱():
    html = """
    <div class="item_recruit">
      <div class="area_job">
        <h2 class="job_tit"><a title="가상 API 개발자" href="/view?rec_idx=1">x</a></h2>
        <div class="job_condition"><span>서울</span><span>경력 1~3년</span></div>
        <div class="job_sector"><a>백엔드</a></div>
      </div>
      <div class="area_corp"><strong class="corp_name"><a>가상회사C</a></strong></div>
    </div>"""
    assert len(parse_saramin_html(html * 2, limit=1)) == 1
    [job] = parse_saramin_html(html, limit=10)
    assert job["title"] == "가상 API 개발자" and job["company"] == "가상회사C"
    assert job["location"] == "서울 / 경력 1~3년" and job["url"].endswith("/view?rec_idx=1")


def test_잡코리아_카드_파싱과_로고_회사명():
    def card(company_html):
        return f"""
        <div data-sentry-component="CardJob">
          <div data-sentry-component="CompanyLogo"><img alt="가상회사D 로고"></div>
          <a data-sentry-component="Title" href="https://www.jobkorea.co.kr/Recruit/GI_Read/99?x=1">가상 풀스택 개발자</a>
          {company_html}
          <span class="text-gray700 text-typo-c1-13">경력 1~3년</span>
          <span data-sentry-component="GrayChip">서울 가상구</span>
        </div>"""

    html = card('<span class="text-typo-b2-16">가상회사E</span>') + card("")
    html += '<div data-sentry-component="CardJob">제목 없는 카드</div>'
    first, second = parse_jobkorea_html(html, limit=10, keyword="백엔드")
    assert first["company"] == "가상회사E" and second["company"] == "가상회사D"
    assert first["url"] == "https://www.jobkorea.co.kr/Recruit/GI_Read/99"
    assert first["experience"] == "경력 1~3년" and first["location"] == "서울 가상구"
