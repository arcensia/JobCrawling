"""Discord 리액션 폴링 → applied.json + jobs_pool.json 동기화."""

import json
import os
import tempfile
import time
from datetime import datetime, timezone

import requests

from core.path import HISTORY_PATH, APPLIED_PATH, CONFIG_PATH

REACTION_MAP = {
    "✅": "applied",
    "🎯": "interested",
    "❌": "rejected",
}
PRIORITY = ["✅", "🎯", "❌"]


def _load_config() -> dict:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def _load_history() -> dict:
    if not HISTORY_PATH.exists():
        return {}
    return json.loads(HISTORY_PATH.read_text(encoding="utf-8"))


def _load_applied() -> list:
    if not APPLIED_PATH.exists():
        return []
    return json.loads(APPLIED_PATH.read_text(encoding="utf-8"))


def _save_applied(data: list):
    text = json.dumps(data, ensure_ascii=False, indent=2)
    APPLIED_PATH.parent.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8",
        dir=APPLIED_PATH.parent, suffix=".tmp", delete=False,
    ) as f:
        f.write(text)
        tmp = f.name
    os.replace(tmp, APPLIED_PATH)


def _get_message(token: str, channel_id: str, message_id: str) -> dict | None:
    url = f"https://discord.com/api/v10/channels/{channel_id}/messages/{message_id}"
    headers = {"Authorization": f"Bot {token}"}
    r = requests.get(url, headers=headers, timeout=10)
    if r.status_code == 404:
        return None
    if r.status_code == 429:
        retry_after = r.json().get("retry_after", 2)
        time.sleep(retry_after + 0.5)
        r = requests.get(url, headers=headers, timeout=10)
    r.raise_for_status()
    return r.json()


def _parse_reaction(message: dict) -> str | None:
    """최우선 리액션 1개 반환. 없으면 None."""
    existing = {
        react["emoji"]["name"]: react.get("count", 0)
        for react in message.get("reactions", [])
        if react["emoji"]["name"] in REACTION_MAP and react.get("count", 0) > 0
    }
    chosen = next((e for e in PRIORITY if e in existing), None)
    return REACTION_MAP[chosen] if chosen else None


def _group_by_job(records: list) -> dict[str, list]:
    """job_id → 발송 기록 목록 (발송 순서 유지).

    이월·같은 날 재발송 때문에 공고 1건이 메시지 여러 개를 가질 수 있다.
    """
    by_job: dict[str, list] = {}
    for r in records:
        by_job.setdefault(r["job_id"], []).append(r)
    return by_job


def _collect_reaction(token: str, channel_id: str, message_ids: list) -> tuple[str | None, int, int]:
    """공고의 모든 메시지를 조회해 (최우선 리액션, 삭제된 메시지 수, 조회 실패 수) 반환."""
    found = set()
    missing = failed = 0
    for message_id in message_ids:
        try:
            msg = _get_message(token, channel_id, message_id)
            time.sleep(0.5)
        except Exception as e:
            print(f"  [sync] 메시지 조회 실패 (msg={message_id}): {e}")
            failed += 1
            continue
        if msg is None:
            missing += 1
            continue
        found.add(_parse_reaction(msg))
    reaction = next((REACTION_MAP[e] for e in PRIORITY if REACTION_MAP[e] in found), None)
    return reaction, missing, failed


def _is_uncertain(reaction: str | None, existing: dict | None, missing: int, failed: int) -> bool:
    """못 읽은 메시지 때문에 기존 기록을 바꾸면 안 되는 상황인지 판단.

    - 리액션을 못 찾음: 못 읽은 메시지(삭제·조회 실패)에 있을 수 있으므로 '제거'로 보지 않는다.
    - 기존보다 낮은 우선순위만 찾음: 조회 실패가 있으면 다음 동기화로 미룬다.
      삭제된 메시지는 다시 읽을 수 없으므로 남은 메시지의 리액션을 따른다.
    """
    if reaction is None:
        return bool(missing or failed)
    if not failed or not existing:
        return False
    rank = [REACTION_MAP[e] for e in PRIORITY]
    return rank.index(reaction) > rank.index(existing["status"])


def sync_once(dry_run: bool = False) -> int:
    """
    Discord 메시지 폴링 → applied.json + pool reaction 동기화.
    공고 1건의 메시지가 여러 개면 모두 확인해 합산하고,
    모든 메시지를 읽었는데 리액션이 없을 때만 제거로 보고 null로 복원.
    반환: 변경된 건수
    """
    from adapters.repository.json_pool import load_pool, save_pool, set_reaction

    cfg = _load_config()
    dc = cfg.get("discord", {})
    token = dc.get("bot_token", "")
    channel_id = dc.get("channel_id", "")

    if not token or not channel_id:
        print("[sync] bot_token 또는 channel_id 미설정 — 건너뜀")
        return 0

    history = _load_history()
    pool = load_pool()
    applied = _load_applied()
    applied_index = {a["job_id"]: a for a in applied}

    all_records = [r for records in history.values() for r in records]
    updated = 0
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    for job_id, records in _group_by_job(all_records).items():
        record = records[-1]  # 회사·제목 등은 가장 최근 발송 기록을 쓴다
        message_ids = list(dict.fromkeys(r["message_id"] for r in records if r.get("message_id")))
        if not message_ids:
            continue

        reaction, missing, failed = _collect_reaction(token, channel_id, message_ids)
        existing = applied_index.get(job_id)
        if _is_uncertain(reaction, existing, missing, failed):
            if existing:  # 유지하기로 한 기록은 pool 에도 맞춰 둔다 (반응한 공고가 다시 이월되지 않게)
                set_reaction(pool, job_id, existing["status"], now)
            continue

        changed = set_reaction(pool, job_id, reaction, now)

        if reaction:
            if existing:
                if existing["status"] != reaction:
                    print(f"  📝 변경: {record['company']} [{existing['status']} → {reaction}]")
                    if not dry_run:
                        existing["status"] = reaction
                        existing["reacted_at"] = now
                    updated += 1
            else:
                entry = {
                    "job_id":        job_id,
                    "company":       record.get("company", ""),
                    "title":         record.get("title", ""),
                    "url":           record.get("url", ""),
                    "site":          record.get("site", ""),
                    "status":        reaction,
                    "reacted_at":    now,
                    "snapshot_path": record.get("snapshot_path"),
                }
                print(f"  ➕ 신규: {entry['company']} / {entry['title'][:30]} [{reaction}]")
                if not dry_run:
                    applied.append(entry)
                    applied_index[job_id] = entry
                updated += 1
        else:
            if existing:
                print(f"  ➖ 리액션 제거: {existing['company']} / {existing['title'][:30]}")
                if not dry_run:
                    applied = [a for a in applied if a["job_id"] != job_id]
                    applied_index.pop(job_id, None)
                updated += 1
            elif changed:
                updated += 1

    if not dry_run:
        _save_applied(applied)
        save_pool(pool)
        if updated:
            print(f"[sync] {updated}건 반영 완료")
        else:
            print("[sync] 새로운 리액션 없음")
    else:
        print(f"[sync] dry-run — {updated}건 변경 예정")

    return updated
