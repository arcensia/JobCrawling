"""LLM 랭커가 실패·타임아웃하면 키워드 점수로 넘어가는지 확인 (실제 LLM 호출 없음)."""

import json
import subprocess
import urllib.error

import pytest

import adapters.ranker.agent_with_fallback as claude_ranker
import adapters.ranker.ollama_ranker as ollama_ranker
from domain.job import make_job_id
from domain.ranking import keyword_score


@pytest.fixture
def resume_dir(tmp_path, monkeypatch):
    (tmp_path / "이력서.txt").write_text("가상 이력서 본문", encoding="utf-8")
    monkeypatch.setattr(claude_ranker, "RESUME_DIR", tmp_path)
    monkeypatch.setattr(ollama_ranker, "RESUME_DIR", tmp_path)
    return tmp_path


def _raise(exc):
    def f(*args, **kwargs):
        raise exc
    return f


def _ollama():
    return ollama_ranker.OllamaRanker(mode="today", applied_companies=[])


@pytest.mark.parametrize("exc", [
    urllib.error.URLError("connection refused"),
    TimeoutError(),
])
def test_ollama_연결실패_타임아웃이면_키워드_점수(resume_dir, monkeypatch, sample_jobs, exc):
    monkeypatch.setattr(ollama_ranker.urllib.request, "urlopen", _raise(exc))
    assert _ollama().rank(sample_jobs, 2) == keyword_score(sample_jobs, 2)


@pytest.mark.parametrize("reply", ["JSON 아님", "{깨진 json}", '{"top": []}', '{"top": [{"rank": 1}]}'])
def test_ollama_응답_해석_실패면_키워드_점수(resume_dir, monkeypatch, sample_jobs, reply):
    monkeypatch.setattr(ollama_ranker, "_call_ollama", lambda *a: reply)
    assert _ollama().rank(sample_jobs, 2) == keyword_score(sample_jobs, 2)


def test_ollama_이력서_없으면_호출하지_않고_키워드_점수(tmp_path, monkeypatch, sample_jobs):
    monkeypatch.setattr(ollama_ranker, "RESUME_DIR", tmp_path)
    monkeypatch.setattr(ollama_ranker, "_call_ollama", _raise(AssertionError("호출되면 안 됨")))
    assert _ollama().rank(sample_jobs, 2) == keyword_score(sample_jobs, 2)


def test_ollama_정상_응답은_그대로_사용(resume_dir, monkeypatch, sample_jobs):
    picked = sample_jobs[2]
    reply = json.dumps({"top": [{"job_id": make_job_id(picked), "rank": 1, "reason": "적합"}]})
    prompts = []
    monkeypatch.setattr(ollama_ranker, "_call_ollama", lambda prompt, *a: prompts.append(prompt) or reply)

    top, rest = _ollama().rank(sample_jobs, 1)

    assert [j["title"] for j in top] == [picked["title"]] and top[0]["_reason"] == "적합"
    assert len(rest) == len(sample_jobs) - 1
    assert "가상 이력서 본문" in prompts[0]


@pytest.mark.parametrize("exc", [
    subprocess.TimeoutExpired(cmd="claude", timeout=300),
    FileNotFoundError(),
])
def test_claude_타임아웃_CLI없음이면_키워드_점수(resume_dir, monkeypatch, sample_jobs, exc):
    monkeypatch.setattr(claude_ranker.subprocess, "run", _raise(exc))
    ranker = claude_ranker.AgentWithFallbackRanker(mode="today", applied_companies=[])
    assert ranker.rank(sample_jobs, 2) == keyword_score(sample_jobs, 2)
