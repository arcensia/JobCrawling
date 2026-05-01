#!/usr/bin/env python3
"""
맞춤 이력서 생성 CLI

실행:
  python3 -m cli.tailor                  # interested 공고 전체 맞춤 이력서 생성
  python3 -m cli.tailor --job-id XXX     # 특정 공고 단건 생성
  python3 -m cli.tailor --dry-run        # 대상 목록만 확인 (실제 생성 안 함)
"""

import argparse
import json
import sys
from pathlib import Path

from adapters.resume.claude_tailor import ClaudeTailor
from core.path import APPLIED_PATH, TAILORED_DIR
from cli.resume_gap import analyze_job
from usecase.tailor_resume import TailorResume


def load_applied() -> list[dict]:
    if not APPLIED_PATH.exists():
        return []
    return json.loads(APPLIED_PATH.read_text(encoding="utf-8"))


def run(job: dict, use_case: TailorResume) -> Path | None:
    sp = job.get("snapshot_path")
    if not sp or not Path(sp).exists():
        print(f"[tailor] 스냅샷 없음: {job['company']} — 건너뜀")
        return None

    snapshot_text = Path(sp).read_text(encoding="utf-8")
    gap_result = analyze_job(snapshot_text)
    return use_case.execute(job, snapshot_text, gap_result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--job-id", type=str, default="", help="특정 공고 단건 생성")
    parser.add_argument("--dry-run", action="store_true", help="대상 목록만 출력")
    args = parser.parse_args()

    tailor = ClaudeTailor(timeout=300)
    use_case = TailorResume(tailor=tailor, output_dir=TAILORED_DIR)
    applied = load_applied()

    if args.job_id:
        job = next((a for a in applied if a["job_id"] == args.job_id), None)
        if not job:
            print(f"[tailor] job_id={args.job_id} 를 applied.json에서 찾을 수 없습니다.")
            sys.exit(1)
        targets = [job]
    else:
        targets = [a for a in applied if a.get("status") == "interested"]

    if not targets:
        print("[tailor] 관심 공고(🎯)가 없습니다.")
        sys.exit(0)

    print(f"[tailor] 대상 {len(targets)}건:")
    for t in targets:
        print(f"  - [{t['company']}] {t['title'][:40]}")

    if args.dry_run:
        sys.exit(0)

    print()
    success, fail = 0, 0
    for job in targets:
        result = run(job, use_case)
        if result:
            success += 1
        else:
            fail += 1

    print(f"\n[tailor] 완료 — 성공 {success}건 / 실패 {fail}건")
    print(f"[tailor] 저장 위치: {TAILORED_DIR}")
