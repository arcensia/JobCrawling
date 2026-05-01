"""맞춤 이력서 생성 유스케이스."""

from pathlib import Path

from usecase.ports import ResumeTailor


class TailorResume:
    def __init__(self, tailor: ResumeTailor, output_dir: Path):
        self._tailor = tailor
        self._output_dir = output_dir

    def execute(self, job: dict, snapshot_text: str, gap_result: dict) -> Path | None:
        """맞춤 이력서 생성 후 저장 경로 반환. 실패 시 None."""
        content = self._tailor.tailor(job, snapshot_text, gap_result)
        if not content:
            return None

        self._output_dir.mkdir(parents=True, exist_ok=True)

        company = job.get("company", "unknown")[:20]
        company_slug = "".join(c if c.isalnum() or c in "-_" else "_" for c in company)
        job_id = job.get("job_id", "unknown")
        path = self._output_dir / f"{company_slug}_{job_id}.md"

        header = (
            f"# 맞춤 이력서 — {job.get('company', '')} / {job.get('title', '')}\n\n"
            f"> URL: {job.get('url', '')}\n"
            f"> 생성일: {job.get('reacted_at', '')}\n\n"
            f"---\n\n"
        )
        path.write_text(header + content, encoding="utf-8")
        print(f"[tailor] 저장: {path.name}")
        return path
