"""공고 원문 vs 이력서 키워드 갭 분석 — GapAnalyzer 포트 구현.

이력서 파일을 읽으므로 어댑터 계층에 둔다. cli/resume_gap.py도 여기서 가져다 쓴다.
"""

from core.path import RESUME_DIR

# 분석 대상 기술 키워드 목록
TECH_KEYWORDS = [
    # 언어
    "python", "java", "kotlin", "node.js", "nodejs", "typescript", "go", "golang", "rust", "c#",
    # 프레임워크
    "fastapi", "spring", "spring boot", "django", "flask", "express", "nestjs", "nest.js",
    # 데이터베이스
    "postgresql", "mysql", "mongodb", "redis", "elasticsearch", "cassandra", "dynamodb",
    "mssql", "oracle", "sqlite",
    # 메시징
    "kafka", "rabbitmq", "sqs", "pubsub",
    # 인프라
    "docker", "kubernetes", "k8s", "aws", "gcp", "azure", "terraform", "ansible",
    "nginx", "linux",
    # CI/CD
    "gitlab", "github actions", "jenkins", "ci/cd", "cicd",
    # 패턴/개념
    "msa", "microservice", "rest api", "restful", "grpc", "graphql",
    "비동기", "async", "celery", "event driven",
    # 모니터링
    "grafana", "prometheus", "datadog", "sentry",
]


def load_resume_text() -> str:
    parts = []
    for fname in ["이력서.txt", "경력기술서.txt"]:
        p = RESUME_DIR / fname
        if p.exists():
            parts.append(p.read_text(encoding="utf-8").lower())
    return " ".join(parts)


def analyze_job(snapshot_text: str) -> dict:
    """단일 공고 스냅샷 vs 이력서 — 키워드 갭 분석"""
    resume_text = load_resume_text()
    text = snapshot_text.lower()
    gaps, have = [], []
    for kw in TECH_KEYWORDS:
        if kw not in text:
            continue
        (have if kw in resume_text else gaps).append(kw)
    return {"gaps": gaps, "have": have}


class KeywordGapAnalyzer:
    def analyze(self, snapshot_text: str) -> dict:
        return analyze_job(snapshot_text)
