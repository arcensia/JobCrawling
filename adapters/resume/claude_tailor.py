"""Claude -p CLI로 공고 맞춤 이력서 생성 — ResumeTailor 포트 구현."""

import json
import subprocess

from core.path import PROJECT_ROOT as BASE_DIR, RESUME_DIR

PROMPT_TEMPLATE = """\
너는 취업 지원서 맞춤화 전문가야.
아래 채용공고에 맞춰 지원자의 이력서를 최적화된 맞춤 이력서로 작성해줘.

이력서 파일을 Read 툴로 읽어서 내용을 파악해:
- {resume_path}
- {career_path}

---
[채용공고 원문]
{snapshot_text}

---
[갭 분석 결과]
- 공고엔 있는데 이력서엔 없는 기술(갭): {gaps}
- 이력서에도 있고 공고에도 있는 강점: {have}

---
[작성 지침]
1. 기술 스택 섹션에서 공고와 일치하는 기술을 앞쪽에 배치해
2. 프로젝트·경력 설명을 이 공고의 핵심 요구사항에 맞게 강조점을 재구성해
3. 갭 키워드는 억지로 추가하지 말고, 유사 경험이 있으면 연결해서 서술해
4. 없는 경험을 지어내지 마. 사실에 기반한 강조만 해
5. 마크다운 형식으로 작성해 (A4 2페이지 분량 목표)

반드시 아래 JSON 형식으로만 응답해. 다른 텍스트 없이 JSON 블록만:
{{
  "tailored_resume": "마크다운 형식의 맞춤 이력서 전체 내용"
}}
"""


class ClaudeTailor:
    def __init__(self, timeout: int = 300):
        self._timeout = timeout

    def tailor(self, job: dict, snapshot_text: str, gap_result: dict) -> str | None:
        resume_path = RESUME_DIR / "이력서.txt"
        career_path = RESUME_DIR / "경력기술서.txt"

        if not resume_path.exists():
            print("[tailor] 이력서 없음 → 건너뜀")
            return None

        gaps_str = ", ".join(gap_result.get("gaps", [])) or "없음"
        have_str = ", ".join(gap_result.get("have", [])) or "없음"

        prompt = PROMPT_TEMPLATE.format(
            resume_path=resume_path,
            career_path=career_path,
            snapshot_text=snapshot_text[:3000],
            gaps=gaps_str,
            have=have_str,
        )

        company = job.get("company", "")
        title = job.get("title", "")
        print(f"[tailor] Claude 호출 중 — {company} / {title[:30]} ...")

        try:
            result = subprocess.run(
                ["claude", "-p", "--output-format", "json", "--allowed-tools", "Read"],
                input=prompt,
                capture_output=True,
                text=True,
                timeout=self._timeout,
                cwd=str(BASE_DIR),
            )

            if result.returncode != 0:
                print(f"[tailor] 오류 (exit {result.returncode}): {result.stderr[:200]}")
                return None

            outer = json.loads(result.stdout)
            raw_text = outer.get("result", "")

            start = raw_text.find("{")
            end = raw_text.rfind("}") + 1
            if start == -1 or end == 0:
                print("[tailor] JSON 파싱 실패")
                return None

            data = json.loads(raw_text[start:end])
            tailored = data.get("tailored_resume", "")
            if not tailored:
                print("[tailor] tailored_resume 필드 없음")
                return None

            return tailored

        except subprocess.TimeoutExpired:
            print("[tailor] 타임아웃 (5분)")
            return None
        except (json.JSONDecodeError, KeyError) as e:
            print(f"[tailor] 파싱 오류: {e}")
            return None
        except FileNotFoundError:
            print("[tailor] claude CLI 없음")
            return None
