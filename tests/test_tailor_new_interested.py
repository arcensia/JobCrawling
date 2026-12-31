"""use case 단위 테스트 — fake 객체만 사용. monkeypatch 없음."""

from pathlib import Path

from usecase.tailor_new_interested import TailorNewInterested

TODAY = "2026-08-04"


def _job(job_id, reacted_at=TODAY):
    return {
        "job_id": job_id,
        "company": f"회사{job_id}",
        "title": "백엔드 개발자",
        "url": f"https://example.com/{job_id}",
        "status": "interested",
        "reacted_at": reacted_at,
        "snapshot_path": f"/tmp/{job_id}.md",
    }


class FakeSource:
    def __init__(self, jobs=None, tailored=None, snapshots=None):
        self._jobs = jobs or []
        self._tailored = tailored or set()
        self._snapshots = snapshots
        self.read_paths = []

    def interested_jobs(self):
        return list(self._jobs)

    def tailored_job_ids(self):
        return set(self._tailored)

    def read_snapshot(self, path):
        self.read_paths.append(path)
        if self._snapshots is None:
            return "공고 원문 — python, kafka"
        return self._snapshots.get(path)


class FakeGapAnalyzer:
    def analyze(self, snapshot_text):
        return {"gaps": ["kafka"], "have": ["python"]}


class FakeTailorResume:
    """usecase.TailorResume 대역 — 생성 성공/실패를 흉내낸다."""

    def __init__(self, fail_for=None):
        self._fail_for = fail_for or set()
        self.calls = []

    def execute(self, job, snapshot_text, gap_result):
        self.calls.append((job["job_id"], gap_result))
        if job["job_id"] in self._fail_for:
            return None
        return Path(f"/tmp/tailored/{job['company']}_{job['job_id']}.md")


class FakeNotifier:
    def __init__(self, raises=False):
        self.sent = []
        self._raises = raises

    def notify_tailored(self, job, path):
        if self._raises:
            raise RuntimeError("discord down")
        self.sent.append((job["job_id"], path))


def _make(**overrides):
    defaults = dict(
        source=FakeSource(),
        gap_analyzer=FakeGapAnalyzer(),
        tailor_resume=FakeTailorResume(),
        notifier=FakeNotifier(),
    )
    defaults.update(overrides)
    return TailorNewInterested(**defaults), defaults


def test_no_targets_skips_everything():
    tailor = FakeTailorResume()
    notifier = FakeNotifier()
    use_case, _ = _make(source=FakeSource(jobs=[]), tailor_resume=tailor, notifier=notifier)

    assert use_case.execute(today=TODAY) == []
    assert tailor.calls == []
    assert notifier.sent == []


def test_generates_and_notifies():
    source = FakeSource(jobs=[_job("a")])
    notifier = FakeNotifier()
    use_case, deps = _make(source=source, notifier=notifier)

    created = use_case.execute(today=TODAY)

    assert len(created) == 1
    assert deps["tailor_resume"].calls[0][0] == "a"
    assert notifier.sent[0][0] == "a"


def test_gap_result_is_passed_to_tailor():
    use_case, deps = _make(source=FakeSource(jobs=[_job("a")]))
    use_case.execute(today=TODAY)
    _, gap = deps["tailor_resume"].calls[0]
    assert gap == {"gaps": ["kafka"], "have": ["python"]}


def test_missing_snapshot_is_skipped_not_fatal():
    source = FakeSource(jobs=[_job("a"), _job("b")], snapshots={"/tmp/b.md": "본문"})
    tailor = FakeTailorResume()
    use_case, _ = _make(source=source, tailor_resume=tailor)

    created = use_case.execute(today=TODAY)

    assert len(created) == 1
    assert [c[0] for c in tailor.calls] == ["b"]


def test_generation_failure_does_not_notify():
    notifier = FakeNotifier()
    use_case, _ = _make(
        source=FakeSource(jobs=[_job("a")]),
        tailor_resume=FakeTailorResume(fail_for={"a"}),
        notifier=notifier,
    )

    assert use_case.execute(today=TODAY) == []
    assert notifier.sent == []


def test_notify_failure_still_counts_as_created():
    """Discord가 죽어도 생성된 파일은 유실로 보고하지 않는다."""
    use_case, _ = _make(source=FakeSource(jobs=[_job("a")]), notifier=FakeNotifier(raises=True))
    assert len(use_case.execute(today=TODAY)) == 1


def test_works_without_notifier():
    use_case, _ = _make(source=FakeSource(jobs=[_job("a")]), notifier=None)
    assert len(use_case.execute(today=TODAY)) == 1


def test_respects_max_per_run():
    jobs = [_job(str(i)) for i in range(5)]
    tailor = FakeTailorResume()
    use_case = TailorNewInterested(
        source=FakeSource(jobs=jobs),
        gap_analyzer=FakeGapAnalyzer(),
        tailor_resume=tailor,
        notifier=FakeNotifier(),
        max_per_run=2,
    )

    assert len(use_case.execute(today=TODAY)) == 2
    assert len(tailor.calls) == 2


def test_already_tailored_are_not_regenerated():
    source = FakeSource(jobs=[_job("a"), _job("b")], tailored={"a"})
    tailor = FakeTailorResume()
    use_case, _ = _make(source=source, tailor_resume=tailor)

    use_case.execute(today=TODAY)

    assert [c[0] for c in tailor.calls] == ["b"]


def test_failed_jobs_do_not_consume_the_limit():
    """스냅샷이 없거나 생성에 실패한 공고가 앞에 있어도 상한만큼은 만들어진다."""
    jobs = [_job(str(i)) for i in range(5)]
    snapshots = {f"/tmp/{i}.md": "본문" for i in range(1, 5)}  # 0번은 스냅샷 없음
    tailor = FakeTailorResume(fail_for={"1"})
    use_case, _ = _make(source=FakeSource(jobs=jobs, snapshots=snapshots), tailor_resume=tailor)
    use_case._max_per_run = 2

    created = use_case.execute(today=TODAY)

    assert [p.stem[-1] for p in created] == ["2", "3"]
    assert [c[0] for c in tailor.calls] == ["1", "2", "3"]
