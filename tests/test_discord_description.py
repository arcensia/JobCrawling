"""Discord 임베드 본문 — 상세/압축 포맷 (네트워크 없음)."""

from adapters.notifier.discord_webhook import build_description

JOB = {
    "company": "에이회사", "location": "서울 강남", "tags": "python, kafka",
    "_reason": "Kafka 소비자 최적화 경험이 공고 핵심 요구와 겹친다",
    "_fit_points": ["Kafka", "FastAPI", "MongoDB", "Docker"],
    "_red_flags": ["잦은 출장", "야근 언급"],
}


def test_spotlight_has_reason_fit_flags_snapshot():
    d = build_description(JOB, spotlight=True, has_snapshot=True)
    assert "💡" in d and "✅ Kafka / FastAPI / MongoDB" in d
    assert "⚠️ 잦은 출장 / 야근 언급" in d and "💾" in d
    assert "Docker" not in d  # 강점은 3개까지


def test_compact_is_three_lines_max_and_single_flag():
    d = build_description(JOB, spotlight=False, has_snapshot=True)
    lines = d.split("\n")
    assert len(lines) == 3
    assert lines[0].startswith("🏢 **에이회사** · 📍 서울 강남")
    assert "✅" not in d and "💾" not in d
    assert "야근 언급" not in d  # 경고는 첫 번째만


def test_compact_without_reason_is_one_line():
    d = build_description({"company": "비", "location": "경기"}, spotlight=False, has_snapshot=False)
    assert d == "🏢 **비** · 📍 경기"


def test_carried_marker_in_both_formats():
    job = {**JOB, "_carried_from": "2026-10-05"}
    full = build_description(job, spotlight=True, has_snapshot=False)
    compact = build_description(job, spotlight=False, has_snapshot=False)
    assert "↩ 10-05 추천, 아직 리액션 없음" in full
    assert compact.split("\n")[0].endswith("↩ 10-05 추천, 아직 리액션 없음")


def test_same_day_second_send_keeps_earlier_records():
    from adapters.notifier.discord_webhook import merge_records
    first = [{"job_id": "a", "message_id": "1"}, {"job_id": "b", "message_id": "2"}]
    second = [{"job_id": "b", "message_id": "3"}, {"job_id": "c", "message_id": "4"}]
    merged = [(r["job_id"], r["message_id"]) for r in merge_records(first, second)]
    # b 는 두 번 발송됐으므로 두 메시지 모두 남아야 한다
    assert merged == [("a", "1"), ("b", "2"), ("b", "3"), ("c", "4")]
    assert merge_records(first, first) == first


def test_header_numbers_follow_settings():
    from adapters.notifier.discord_webhook import build_header_description
    d = build_header_description(total=20, top_n=10, carried=4, spotlight_n=5, carry_over_days=3)
    assert "새 공고 16건 + 못 본 지난 추천 4건" in d
    assert "상위 5건은 상세" in d and "3일간" in d


def test_header_omits_disabled_features():
    from adapters.notifier.discord_webhook import build_header_description
    d = build_header_description(total=20, top_n=10, carried=0, spotlight_n=0, carry_over_days=0)
    assert "상위" not in d and "다시 후보" not in d
    assert "❌ 패스" in d
