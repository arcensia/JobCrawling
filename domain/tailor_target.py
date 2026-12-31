"""맞춤 이력서 생성 대상 선정 — 순수 규칙 (외부 의존 0개)."""

import datetime


def eligible_tailor_targets(
    applied: list[dict],
    today: str,
    already_tailored: set[str],
    lookback_days: int = 2,
) -> list[dict]:
    """최근 관심(🎯) 표시된 공고 중 아직 맞춤 이력서가 없는 것 **전체**를 최신순으로 반환.

    lookback_days 기본값이 2인 이유: 리액션 동기화는 reacted_at을 UTC로 기록하는데
    파이프라인은 KST 기준 날짜를 넘긴다. 자정~09시 사이 실행 시 UTC 날짜가 하루
    뒤처져 당일 리액션을 통째로 놓치므로 하루치 여유를 둔다.

    1회 실행당 상한은 여기서 자르지 않는다. 스냅샷이 실제로 읽히는지는 파일 I/O라
    도메인에서 판단할 수 없어, 상한은 '생성에 성공한 건수' 기준으로 호출자가 적용해야
    조회 창을 벗어나 영구히 누락되는 공고가 생기지 않는다.
    """
    if lookback_days < 1:
        return []

    since = (
        datetime.date.fromisoformat(today) - datetime.timedelta(days=lookback_days - 1)
    ).isoformat()

    targets = [
        job
        for job in applied
        if job.get("status") == "interested"
        and job.get("job_id") not in already_tailored
        and job.get("snapshot_path")
        and (job.get("reacted_at") or "") >= since
    ]
    targets.sort(key=lambda j: j.get("reacted_at") or "", reverse=True)
    return targets


def select_tailor_targets(
    applied: list[dict],
    today: str,
    already_tailored: set[str],
    lookback_days: int = 2,
    max_per_run: int = 3,
) -> list[dict]:
    """eligible_tailor_targets()에 1회 실행 상한만 적용한 것."""
    if max_per_run < 1:
        return []
    return eligible_tailor_targets(applied, today, already_tailored, lookback_days)[:max_per_run]
