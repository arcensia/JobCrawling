"""신규 관심(🎯) 공고 맞춤 이력서 자동 생성 유스케이스 — 포트에만 의존."""

import logging
from pathlib import Path

from domain.tailor_target import eligible_tailor_targets
from usecase.ports import GapAnalyzer, TailoredNotifier, TailorSource
from usecase.tailor_resume import TailorResume

log = logging.getLogger(__name__)


class TailorNewInterested:
    """관심 표시 → 대상 선정 → 갭 분석 → 맞춤 이력서 생성 → 알림."""

    def __init__(
        self,
        source: TailorSource,
        gap_analyzer: GapAnalyzer,
        tailor_resume: TailorResume,
        notifier: TailoredNotifier | None = None,
        lookback_days: int = 2,
        max_per_run: int = 3,
    ):
        self._source = source
        self._gap = gap_analyzer
        self._tailor = tailor_resume
        self._notifier = notifier
        self._lookback_days = lookback_days
        self._max_per_run = max_per_run

    def execute(self, today: str) -> list[Path]:
        eligible = eligible_tailor_targets(
            self._source.interested_jobs(),
            today=today,
            already_tailored=self._source.tailored_job_ids(),
            lookback_days=self._lookback_days,
        )
        if not eligible or self._max_per_run < 1:
            log.info("[tailor] 신규 관심 공고 없음 — 생략")
            return []

        log.info("[tailor] 대상 %d건 (1회 상한 %d건)", len(eligible), self._max_per_run)
        created: list[Path] = []
        attempted = 0

        # 상한은 '생성 성공' 기준으로 소진한다. 스냅샷이 사라진 공고가 슬롯을 잡아먹고
        # 정작 만들 수 있는 공고를 밀어내지 않도록.
        for job in eligible:
            if len(created) >= self._max_per_run:
                break
            attempted += 1
            label = f"{job.get('company', '')} / {job.get('title', '')[:30]}"

            snapshot_text = self._source.read_snapshot(job.get("snapshot_path", ""))
            if not snapshot_text:
                log.warning("[tailor] 스냅샷 없음 — 건너뜀: %s", label)
                continue

            path = self._tailor.execute(job, snapshot_text, self._gap.analyze(snapshot_text))
            if not path:
                log.warning("[tailor] 생성 실패: %s", label)
                continue

            created.append(path)
            if self._notifier:
                try:
                    self._notifier.notify_tailored(job, path)
                except Exception:
                    log.exception("[tailor] 발송 실패 (파일은 저장됨): %s", label)

        log.info("[tailor] 완료 — %d/%d건 생성", len(created), attempted)

        # 조회 창(lookback_days)을 벗어나면 영구히 대상에서 빠지므로 남은 건수를 알린다.
        remaining = len(eligible) - attempted
        if remaining:
            log.warning(
                "[tailor] 상한 초과로 %d건 미처리 — 조회 창(%d일)을 벗어나기 전에 "
                "`python3 -m cli.tailor` 로 일괄 생성하세요",
                remaining, self._lookback_days,
            )

        return created
