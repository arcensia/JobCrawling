#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Discord 웹훅 발송 + jobs_history.json 기록
- 헤더 요약 메시지 1개 (리액션 안내는 여기 한 번만)
- Top N 공고는 각각 개별 메시지 (리액션 추적 가능)
  · 상위 spotlight_n 건은 이유·강점·경고까지 상세
  · 나머지는 제목·회사·이유 한 줄로 압축
- "참고 공고" 묶음은 send_rest=True 일 때만 (기본 꺼짐 — 하루 100건을 읽는 비용이 더 컸다)
"""

import json
import time
from datetime import date
from pathlib import Path
from typing import List, Dict

import requests

from core.path import HISTORY_PATH
from domain.job import Job

SITE_COLORS = {
    "원티드":   0x258BF5,
    "사람인":   0xE8380D,
    "잡코리아": 0x00C08B,
}

REACTION_GUIDE = "🎯 관심  |  ✅ 지원함  |  ❌ 패스"


def build_header_description(
    total: int, top_n: int, carried: int, spotlight_n: int, carry_over_days: int,
) -> str:
    """헤더 임베드 본문. 안내 문구의 숫자는 설정값을 그대로 따른다."""
    breakdown = f"새 공고 {total - carried}건 + 못 본 지난 추천 {carried}건" if carried else f"후보 {total}건"
    if spotlight_n < 1:
        detail = "모두 짧게 표시."
    elif spotlight_n >= top_n:
        detail = "모두 상세."
    else:
        detail = f"상위 {spotlight_n}건은 상세, 나머지는 짧게."
    lines = [f"{breakdown} → 프로필 매칭 **Top {top_n}건**. {detail}", "", REACTION_GUIDE]
    if carry_over_days > 0:
        lines.append(f"못 본 추천은 {carry_over_days}일간 다시 후보에 올라옴 (↩ 표시). 안 볼 거면 ❌")
    return "\n".join(lines)


def build_description(job: dict, spotlight: bool, has_snapshot: bool) -> str:
    """공고 1건의 임베드 본문. spotlight=False 면 한눈에 읽히는 2~3줄로 줄인다.

    순수 함수 — 테스트에서 네트워크 없이 검증한다.
    """
    company = job.get("company", "—")
    location = job.get("location", "—")
    reason = job.get("_reason", "")
    fit_points = job.get("_fit_points", [])
    red_flags = job.get("_red_flags", [])
    tags = job.get("tags", "")

    carried = job.get("_carried_from", "")
    carried_line = f"↩ {carried[5:]} 추천, 아직 리액션 없음" if carried else ""

    if not spotlight:
        lines = [f"🏢 **{company}** · 📍 {location}" + (f" · {carried_line}" if carried_line else "")]
        if reason:
            lines.append(f"💡 {reason[:120]}")
        if red_flags:
            lines.append(f"⚠️ {red_flags[0][:80]}")
        return "\n".join(lines)

    lines = [f"🏢 **{company}**", f"📍 {location}"]
    if carried_line:
        lines.append(carried_line)
    if reason:
        lines.append(f"\n💡 {reason}")
    if fit_points:
        lines.append("✅ " + " / ".join(fit_points[:3]))
    if red_flags:
        lines.append("⚠️ " + " / ".join(red_flags[:2]))
    if tags and not fit_points:
        lines.append(f"🏷 {tags[:100]}")
    if has_snapshot:
        lines.append("💾 스냅샷 저장됨")
    return "\n".join(lines)


class DiscordWebhookNotifier:
    def __init__(self, webhook_url: str, top_n: int, spotlight_n: int = 3, send_rest: bool = False,
                 carry_over_days: int = 7):
        self._webhook_url = webhook_url
        self._top_n = top_n
        self._spotlight_n = spotlight_n
        self._send_rest = send_rest
        self._carry_over_days = carry_over_days

    def notify_recommendations(
        self,
        top_jobs: List[Job],
        rest_jobs: List[Job],
        snapshots: Dict[str, Job],
        mode_label: str
    ) -> None:
        today = date.today().isoformat()
        total = len(top_jobs) + len(rest_jobs)

        top_dicts = list(top_jobs)
        rest_dicts = list(rest_jobs)
        carried = sum(1 for j in top_dicts + rest_dicts if j.get("_carried_from"))

        self._send_header(self._webhook_url, total, self._top_n, today, mode_label, carried=carried,
                          spotlight_n=self._spotlight_n, carry_over_days=self._carry_over_days)
        records = self._send_top_jobs(
            self._webhook_url, top_dicts, snapshots, today, spotlight_n=self._spotlight_n,
        )
        if self._send_rest:
            _send_rest_jobs(self._webhook_url, rest_dicts, today)
        _save_records(records, today)

    def notify_tailored(self, job: dict, path: Path) -> None:
        """맞춤 이력서 요약 임베드 + .md 파일 첨부 발송."""
        if not self._webhook_url:
            return

        embed = {
            "title": f"📝 맞춤 이력서 생성 — {job.get('company', '')}",
            "description": f"**{job.get('title', '')}**\n{job.get('url', '')}",
            "color": 0x8B5CF6,
            "footer": {"text": f"{path.name}  •  {job.get('reacted_at', '')}"},
        }
        payload = {"embeds": [embed]}

        r = requests.post(
            self._webhook_url,
            data={"payload_json": json.dumps(payload, ensure_ascii=False)},
            files={"files[0]": (path.name, path.read_bytes(), "text/markdown")},
            timeout=20,
        )
        r.raise_for_status()
        time.sleep(0.5)

    @staticmethod
    def _send_header(webhook_url: str, total: int, top_n: int, today: str,
                     mode_label: str = "오늘 신규", carried: int = 0,
                     spotlight_n: int = 3, carry_over_days: int = 7):
        payload = {
            "embeds": [{
                "title": f"📋 채용공고 추천 [{mode_label}] — {today}",
                "description": build_header_description(
                    total, top_n, carried, spotlight_n, carry_over_days,
                ),
                "color": 0x5865F2,
            }]
        }
        _post(webhook_url, payload)
        time.sleep(0.5)

    @staticmethod
    def _send_top_jobs(
            webhook_url: str,
            jobs: list,
            job_snapshots: dict,
            today: str | None = None,
            spotlight_n: int = 3,
    ) -> list[dict]:
        """
        Top N 공고를 각각 개별 메시지로 발송. 상위 spotlight_n 건만 상세.
        반환: [{job_id, message_id, company, title, url, snapshot_path}, ...]
        """
        today = today or date.today().isoformat()
        records = []

        for i, job in enumerate(jobs, 1):
            from domain.job import make_job_id
            jid = make_job_id(job)
            site = job.get("site", "")
            color = SITE_COLORS.get(site, 0x95A5A6)

            title = job.get("title", "(제목없음)")
            company = job.get("company", "—")
            url = job.get("url", "")
            snap_path = job_snapshots.get(jid)

            rank_emoji = ["🥇", "🥈", "🥉"] + ["🔹"] * 97
            description = build_description(job, spotlight=i <= spotlight_n, has_snapshot=bool(snap_path))

            payload = {
                "embeds": [{
                    "title": f"{rank_emoji[i - 1]} [{site}] {title}",
                    "url": url or None,
                    "description": description,
                    "color": color,
                    "footer": {"text": f"#{i}  •  {today}"},
                }]
            }

            msg_id = _post(webhook_url, payload)
            records.append({
                "job_id": jid,
                "message_id": msg_id,
                "site": site,
                "company": company,
                "title": title,
                "url": url,
                "snapshot_path": snap_path,
            })
            time.sleep(0.5)

        return records

def _load_history() -> dict:
    if HISTORY_PATH.exists():
        return json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
    return {}


def _save_history(history: dict):
    HISTORY_PATH.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")


def _post(webhook_url: str, payload: dict) -> str | None:
    """웹훅 POST → 메시지 ID 반환 (wait=true 사용)"""
    r = requests.post(
        webhook_url,
        params={"wait": "true"},
        json=payload,
        timeout=10,
    )
    r.raise_for_status()
    return r.json().get("id")


def _send_rest_jobs(webhook_url: str, jobs: list, today: str | None = None):
    """Top N 이후 나머지 공고 — 사이트별 묶음 임베드 (참고용)"""
    today = today or date.today().isoformat()
    if not jobs:
        return

    by_site: dict[str, list] = {}
    for j in jobs:
        by_site.setdefault(j["site"], []).append(j)

    CHUNK = 10  # 임베드당 공고 수 (6000자 제한 여유있게)
    for site, items in by_site.items():
        color = SITE_COLORS.get(site, 0x95A5A6)
        for chunk_start in range(0, len(items), CHUNK):
            chunk = items[chunk_start:chunk_start + CHUNK]
            fields = []
            for j in chunk:
                url = j.get("url", "")
                title = (j.get("title", "") or "(제목없음)")[:80]
                company = (j.get("company", "") or "—")[:40]
                location = (j.get("location", "") or "—")[:50]
                value = f"🏢 {company}  📍 {location}"
                if url:
                    value += f"\n[공고 보기]({url})"
                fields.append({"name": title, "value": value, "inline": False})

            label = f"{chunk_start+1}~{chunk_start+len(chunk)}"
            payload = {
                "embeds": [{
                    "title": f"{site} 참고 공고 ({label}/{len(items)}건)",
                    "color": color,
                    "fields": fields,
                    "footer": {"text": f"참고용 • {today}"},
                }]
            }
            _post(webhook_url, payload)
            time.sleep(0.5)


def _save_records(records: list, today: str | None = None):
    """jobs_history.json 에 오늘 발송 기록 저장"""
    today = today or date.today().isoformat()
    history = _load_history()
    history[today] = merge_records(history.get(today, []), records)
    _save_history(history)
    print(f"[history] {len(records)}건 기록 (오늘 누적 {len(history[today])}건) → {HISTORY_PATH}")


def merge_records(existing: list, new: list) -> list:
    """같은 날 두 번 발송해도 앞선 발송의 message_id 를 잃지 않는다.

    예전엔 history[today] 를 통째로 덮어써서, 하루에 두 번 돌리면 첫 발송 10건의
    리액션을 동기화가 못 보게 됐다. 같은 공고를 다시 보내도 메시지는 서로 다르므로
    message_id 기준으로만 중복을 제거한다 (ID 가 없는 기록은 job_id 기준).
    """
    merged = {}
    for r in [*existing, *new]:
        if r.get("job_id"):
            merged[r.get("message_id") or ("no-message", r["job_id"])] = r
    return list(merged.values())
