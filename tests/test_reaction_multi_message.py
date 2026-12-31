"""공고 1건이 여러 메시지를 가질 때(이월·같은 날 재발송)의 리액션 동기화."""

import importlib
import json
import sys
from types import SimpleNamespace

import pytest

import adapters.repository.json_pool as json_pool
import adapters.sync.reaction as reaction
from adapters.notifier.discord_webhook import merge_records

JOB = {"site": "원티드", "company": "에이회사", "title": "백엔드 개발자", "url": "https://example.com/1"}
JID = "job1"


def _rec(message_id):
    return {"job_id": JID, "message_id": message_id, **JOB, "snapshot_path": None}


CARRIED = {"2026-12-29": [_rec("A")], "2026-12-30": [_rec("B")]}
RESENT = {"2026-12-30": merge_records([_rec("A")], [_rec("B")])}


@pytest.fixture
def env(tmp_path, monkeypatch):
    """history·applied·메시지 상태를 받아 sync_once() 를 돌리고 결과를 돌려준다."""
    paths = {n: tmp_path / f"{n}.json" for n in ("history", "applied", "pool")}
    monkeypatch.setattr(reaction, "HISTORY_PATH", paths["history"])
    monkeypatch.setattr(reaction, "APPLIED_PATH", paths["applied"])
    monkeypatch.setattr(json_pool, "HISTORY_PATH", paths["history"])
    monkeypatch.setattr(json_pool, "POOL_PATH", paths["pool"])
    monkeypatch.setattr(reaction, "_load_config",
                        lambda: {"discord": {"bot_token": "t", "channel_id": "1"}})
    monkeypatch.setattr(reaction.time, "sleep", lambda s: None)

    def run(history, messages, status=None, pool_reaction=None):
        # 실시간 봇은 applied 에만 기록하므로 pool 의 reaction 은 기본이 None 이다
        applied = [{"job_id": JID, **JOB, "status": status, "reacted_at": "2026-12-30"}] if status else []
        pool = {JID: {"first_seen": "2026-12-29", "last_seen": "2026-12-31", "status": "open",
                      "reaction": pool_reaction, "reaction_at": None, "miss_count": 0, "job": JOB}}
        for name, data in (("history", history), ("applied", applied), ("pool", pool)):
            paths[name].write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

        def fake_get_message(token, channel_id, message_id):
            state = messages[message_id]
            if isinstance(state, Exception):
                raise state
            if state is None:
                return None
            return {"reactions": [{"emoji": {"name": e}, "count": 1} for e in state]}

        monkeypatch.setattr(reaction, "_get_message", fake_get_message)
        reaction.sync_once()
        applied = json.loads(paths["applied"].read_text(encoding="utf-8"))
        pool = json.loads(paths["pool"].read_text(encoding="utf-8"))
        return (applied[0]["status"] if applied else None), pool[JID]["reaction"]

    return run


@pytest.mark.parametrize("history", [CARRIED, RESENT], ids=["이월", "같은날_재발송"])
@pytest.mark.parametrize("before", ["interested", None], ids=["봇이_기록함", "봇_꺼짐"])
def test_reaction_on_earlier_message_is_kept(env, history, before):
    assert env(history, {"A": "🎯", "B": ""}, before) == ("interested", "interested")

    # 반응한 공고는 다음 날 다시 이월되지 않는다
    repo = json_pool.JsonJobRepository(carry_over_days=7)
    assert repo.candidates(repo.load(), "today", "2026-12-31") == []


def test_without_reaction_job_is_still_carried(env):
    assert env(CARRIED, {"A": "", "B": ""}) == (None, None)
    repo = json_pool.JsonJobRepository(carry_over_days=7)
    assert len(repo.candidates(repo.load(), "today", "2026-12-31")) == 1


@pytest.mark.parametrize("a,b", [("❌", "✅"), ("✅", "❌")])
def test_priority_applies_across_messages(env, a, b):
    assert env(CARRIED, {"A": a, "B": b}) == ("applied", "applied")


def test_removed_only_when_every_message_is_empty(env):
    assert env(CARRIED, {"A": "", "B": ""}, "interested", "interested") == (None, None)


ERROR = RuntimeError("조회 실패")


@pytest.mark.parametrize("a,b,before,after", [
    (ERROR, "", "interested", "interested"),   # 못 읽은 메시지에 있을 수 있다
    ("", ERROR, "interested", "interested"),
    (None, "", "interested", "interested"),    # 삭제된 메시지도 '제거'로 보지 않는다
    (None, None, "interested", "interested"),
    (ERROR, "❌", "applied", "applied"),        # 조회 실패 중에는 낮은 우선순위로 내리지 않는다
    (ERROR, "✅", "interested", "applied"),     # 더 높은 우선순위는 바로 반영
    (None, "❌", "interested", "rejected"),     # 삭제는 영구적 — 남은 메시지를 따른다
    (ERROR, "🎯", None, "interested"),
])
def test_unreadable_message_does_not_erase_reaction(env, a, b, before, after):
    assert env(CARRIED, {"A": a, "B": b}, before) == (after, after)


@pytest.fixture
def bot(tmp_path, monkeypatch):
    """discord 패키지 없이 cli.bot 을 불러온다."""
    client = SimpleNamespace(event=lambda f: f, user=SimpleNamespace(id=0))
    fake = SimpleNamespace(
        Intents=SimpleNamespace(default=lambda: SimpleNamespace()),
        Client=lambda intents: client, RawReactionActionEvent=object,
    )
    monkeypatch.setitem(sys.modules, "discord", fake)
    monkeypatch.setattr("core.config.load_config",
                        lambda: SimpleNamespace(discord=SimpleNamespace(channel_id="1", bot_token="t")))
    monkeypatch.delitem(sys.modules, "cli.bot", raising=False)
    mod = importlib.import_module("cli.bot")
    monkeypatch.setattr(mod, "HISTORY_PATH", tmp_path / "history.json")
    monkeypatch.setattr(mod, "APPLIED_PATH", tmp_path / "applied.json")
    yield mod
    sys.modules.pop("cli.bot", None)


@pytest.mark.parametrize("history,left", [
    (CARRIED, 1),                          # 다른 메시지가 있으면 동기화에 맡긴다
    ({"2026-12-29": [_rec("A")]}, 0),      # 메시지가 하나면 지금처럼 바로 지운다
])
def test_bot_reaction_remove(bot, history, left):
    bot.HISTORY_PATH.write_text(json.dumps(history), encoding="utf-8")
    bot.save_applied([{"job_id": JID, **JOB, "status": "interested"}])
    bot.client._job_index = bot.load_history()
    payload = SimpleNamespace(user_id=5, channel_id=1, emoji="🎯", message_id="A")

    coro = bot.on_raw_reaction_remove(payload)
    with pytest.raises(StopIteration):
        coro.send(None)

    assert len(bot.load_applied()) == left
