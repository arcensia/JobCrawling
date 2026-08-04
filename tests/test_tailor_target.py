"""domain/tailor_target.py 순수 규칙 테스트 — I/O 없음."""

from domain.tailor_target import select_tailor_targets

TODAY = "2026-08-04"


def _job(job_id, status="interested", reacted_at=TODAY, snapshot=True):
    return {
        "job_id": job_id,
        "company": f"회사{job_id}",
        "title": f"백엔드 {job_id}",
        "status": status,
        "reacted_at": reacted_at,
        "snapshot_path": f"/tmp/{job_id}.md" if snapshot else None,
    }


def test_picks_only_interested():
    applied = [_job("a"), _job("b", status="applied"), _job("c", status="rejected")]
    result = select_tailor_targets(applied, TODAY, already_tailored=set())
    assert [j["job_id"] for j in result] == ["a"]


def test_skips_already_tailored():
    applied = [_job("a"), _job("b")]
    result = select_tailor_targets(applied, TODAY, already_tailored={"a"})
    assert [j["job_id"] for j in result] == ["b"]


def test_skips_jobs_without_snapshot():
    applied = [_job("a", snapshot=False), _job("b")]
    result = select_tailor_targets(applied, TODAY, already_tailored=set())
    assert [j["job_id"] for j in result] == ["b"]


def test_excludes_old_reactions():
    applied = [_job("old", reacted_at="2026-07-01"), _job("new")]
    result = select_tailor_targets(applied, TODAY, already_tailored=set(), lookback_days=1)
    assert [j["job_id"] for j in result] == ["new"]


def test_default_lookback_covers_utc_kst_skew():
    """리액션 동기화는 reacted_at을 UTC로 쓰므로 KST 기준 어제 날짜도 포함돼야 한다."""
    applied = [_job("utc_yesterday", reacted_at="2026-08-03")]
    result = select_tailor_targets(applied, TODAY, already_tailored=set())
    assert [j["job_id"] for j in result] == ["utc_yesterday"]


def test_caps_at_max_per_run_newest_first():
    applied = [
        _job("old", reacted_at="2026-08-03"),
        _job("newest", reacted_at="2026-08-04"),
        _job("mid", reacted_at="2026-08-04"),
    ]
    result = select_tailor_targets(applied, TODAY, already_tailored=set(), max_per_run=2)
    assert len(result) == 2
    assert "old" not in [j["job_id"] for j in result]


def test_zero_limits_return_empty():
    applied = [_job("a")]
    assert select_tailor_targets(applied, TODAY, set(), max_per_run=0) == []
    assert select_tailor_targets(applied, TODAY, set(), lookback_days=0) == []


def test_empty_input():
    assert select_tailor_targets([], TODAY, set()) == []
