"""맞춤 이력서 생성 입력 조회 — TailorSource 포트 구현 (파일 시스템)."""

import json
from pathlib import Path


class FileTailorSource:
    """applied.json + resume/tailored/ + 스냅샷 파일을 읽는다."""

    def __init__(self, applied_path: Path, tailored_dir: Path):
        self._applied_path = applied_path
        self._tailored_dir = tailored_dir

    def interested_jobs(self) -> list[dict]:
        if not self._applied_path.exists():
            return []
        try:
            data = json.loads(self._applied_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return []
        return [j for j in data if j.get("status") == "interested"]

    def tailored_job_ids(self) -> set[str]:
        """이미 생성된 파일명(`{company}_{job_id}.md`)에서 job_id를 역추출."""
        if not self._tailored_dir.exists():
            return set()
        return {p.stem.rsplit("_", 1)[-1] for p in self._tailored_dir.glob("*.md")}

    def read_snapshot(self, path: str) -> str | None:
        if not path:
            return None
        p = Path(path)
        if not p.exists():
            return None
        try:
            return p.read_text(encoding="utf-8")
        except OSError:
            return None
