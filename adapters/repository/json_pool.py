"""JSON 파일 기반 풀 저장소 — JobRepository 포트 구현."""

import datetime
import json
import os
import tempfile
from pathlib import Path

from core.path import POOL_PATH, CLOSED_PATH, HISTORY_PATH
from domain.job import make_job_id
from domain.filter import is_candidate

MISS_THRESHOLD = 2


def _atomic_write(path: Path, data: str):
    path.parent.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8",
        dir=path.parent, suffix=".tmp", delete=False,
    ) as f:
        f.write(data)
        tmp = f.name
    os.replace(tmp, path)


def load_pool() -> dict:
    if POOL_PATH.exists():
        return json.loads(POOL_PATH.read_text(encoding="utf-8"))
    return {}


def save_pool(pool: dict):
    _atomic_write(POOL_PATH, json.dumps(pool, ensure_ascii=False, indent=2))


def load_closed() -> dict:
    if CLOSED_PATH.exists():
        return json.loads(CLOSED_PATH.read_text(encoding="utf-8"))
    return {}


def save_closed(closed: dict):
    _atomic_write(CLOSED_PATH, json.dumps(closed, ensure_ascii=False, indent=2))


def update_pool(pool: dict, fresh_jobs: list, today: str) -> dict:
    fresh_ids = {make_job_id(j): j for j in fresh_jobs}

    for jid, entry in pool.items():
        if entry["status"] != "open":
            continue
        if jid not in fresh_ids:
            entry["miss_count"] += 1
            if entry["miss_count"] >= MISS_THRESHOLD:
                entry["status"] = "closed"
                entry["closed_at"] = today

    for jid, job in fresh_ids.items():
        if jid in pool:
            entry = pool[jid]
            if entry["status"] == "open":
                entry["last_seen"]  = today
                entry["miss_count"] = 0
                entry["job"]        = job
        else:
            pool[jid] = {
                "first_seen":  today,
                "last_seen":   today,
                "status":      "open",
                "reaction":    None,
                "reaction_at": None,
                "miss_count":  0,
                "job":         job,
            }

    return pool


def set_reaction(pool: dict, job_id: str, reaction: str | None, reaction_at: str) -> bool:
    if job_id not in pool:
        return False
    entry = pool[job_id]
    old = entry.get("reaction")
    if old == reaction:
        return False
    entry["reaction"]    = reaction
    entry["reaction_at"] = reaction_at if reaction else None
    return True


def flush_closed(pool: dict) -> dict:
    closed = load_closed()
    to_remove = []
    for jid, entry in pool.items():
        if entry["status"] == "closed":
            closed[jid] = entry
            to_remove.append(jid)
    for jid in to_remove:
        del pool[jid]
    if to_remove:
        save_closed(closed)
        print(f"[pool] {len(to_remove)}건 마감 처리 → closed_jobs.json")
    return pool


def get_candidates(
    pool: dict,
    mode: str,
    today: str,
    max_days: int = 30,
    exclude_keywords: list | None = None,
    recently_sent: dict | None = None,
) -> list:
    """후보 선정.

    today 모드는 오늘 처음 본 공고에 더해, **이전에 추천했지만 리액션이 없는 공고**
    (`recently_sent`: job_id → 마지막 추천일)도 포함한다. 사용자가 그날 못 본 추천이
    조용히 사라지지 않고 새 공고와 함께 다시 랭킹되도록. 그런 공고에는
    `_carried_from` 에 지난 추천일을 적어 랭커·알림이 구분할 수 있게 한다.
    """
    cutoff = (
        datetime.date.fromisoformat(today) - datetime.timedelta(days=max_days)
    ).isoformat()
    recently_sent = recently_sent or {}

    result = []
    for jid, entry in pool.items():
        if entry["status"] != "open":
            continue
        if mode == "review":
            if entry.get("reaction") == "interested":
                result.append(entry["job"])
            continue
        if entry.get("reaction"):
            continue
        if exclude_keywords and not is_candidate(entry["job"], exclude_keywords):
            continue
        if mode == "today":
            if entry["first_seen"] == today:
                result.append(entry["job"])
            elif jid in recently_sent:
                result.append({**entry["job"], "_carried_from": recently_sent[jid]})
        else:
            if entry["last_seen"] >= cutoff:
                result.append(entry["job"])

    return result


def recently_sent_ids(history: dict, today: str, days: int) -> dict:
    """jobs_history.json 에서 최근 N일(오늘 제외) 추천된 job_id → 가장 최근 추천일."""
    if days < 1:
        return {}
    since = (datetime.date.fromisoformat(today) - datetime.timedelta(days=days)).isoformat()
    out: dict = {}
    for day in sorted(history):
        if not (since <= day < today):
            continue
        records = history[day] if isinstance(history[day], list) else history[day].get("jobs", [])
        for r in records:
            jid = r.get("job_id")
            if jid:
                out[jid] = day
    return out


def pool_summary(pool: dict) -> dict:
    counts = {"open": 0, "closed": 0, "applied": 0, "interested": 0, "rejected": 0}
    for entry in pool.values():
        counts[entry.get("status", "open")] += 1
        r = entry.get("reaction")
        if r:
            counts[r] = counts.get(r, 0) + 1
    return counts


class JsonJobRepository:
    def __init__(self, exclude_keywords: list[str] | None = None, carry_over_days: int = 7):
        self._exclude_keywords = exclude_keywords or []
        self._carry_over_days = carry_over_days

    def load(self) -> dict:
        return load_pool()

    def save(self, pool: dict) -> None:
        save_pool(pool)

    def update(self, pool: dict, jobs: list[dict], today: str) -> dict:
        return update_pool(pool, jobs, today)

    def flush_closed(self, pool: dict) -> dict:
        return flush_closed(pool)

    def candidates(self, pool: dict, mode: str, today: str) -> list[dict]:
        recently = {}
        if mode == "today" and HISTORY_PATH.exists():
            try:
                history = json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
                recently = recently_sent_ids(history, today, self._carry_over_days)
            except (OSError, ValueError):
                recently = {}
        return get_candidates(
            pool, mode=mode, today=today,
            exclude_keywords=self._exclude_keywords, recently_sent=recently,
        )

    def summary(self, pool: dict) -> dict:
        return pool_summary(pool)
