import argparse
import datetime
import json
import logging

from core.config import AppConfig, load_config
from core.path import APPLIED_PATH, TAILORED_DIR

from adapters.crawlers.composite import CompositeCrawler
from adapters.repository.json_pool import JsonJobRepository
from adapters.snapshot.markdown_store import MarkdownSnapshotStore
from adapters.ranker.keyword import KeywordRanker
from adapters.ranker.agent_with_fallback import AgentWithFallbackRanker
from adapters.ranker.ollama_ranker import OllamaRanker
from adapters.notifier.discord_webhook import DiscordWebhookNotifier
from adapters.resume.claude_tailor import ClaudeTailor
from adapters.resume.keyword_gap import KeywordGapAnalyzer
from adapters.resume.tailor_source import FileTailorSource
from usecase.recommend_today import RecommendJobs
from usecase.tailor_new_interested import TailorNewInterested
from usecase.tailor_resume import TailorResume


def _load_applied_companies() -> list[str]:
    if not APPLIED_PATH.exists():
        return []
    applied = json.loads(APPLIED_PATH.read_text(encoding="utf-8"))
    return list({a["company"] for a in applied if a.get("status") == "applied"})


def _sync_reactions_safely() -> None:
    try:
        from adapters.sync.reaction import sync_once
        sync_once()
    except Exception:
        logging.getLogger(__name__).exception("[sync] 리액션 동기화 실패 (계속 진행)")


def _tailor_new_interested_safely(cfg: AppConfig, notifier: DiscordWebhookNotifier) -> None:
    """신규 🎯 공고 맞춤 이력서 생성 — 실패해도 추천 발송 결과를 망치지 않는다."""
    try:
        use_case = TailorNewInterested(
            source=FileTailorSource(applied_path=APPLIED_PATH, tailored_dir=TAILORED_DIR),
            gap_analyzer=KeywordGapAnalyzer(),
            tailor_resume=TailorResume(
                tailor=ClaudeTailor(timeout=cfg.tailor.timeout),
                output_dir=TAILORED_DIR,
            ),
            notifier=notifier,
            lookback_days=cfg.tailor.lookback_days,
            max_per_run=cfg.tailor.max_per_run,
        )
        use_case.execute(today=datetime.date.today().isoformat())
    except Exception:
        logging.getLogger(__name__).exception("[tailor] 맞춤 이력서 생성 실패 (계속 진행)")


def main(
    mode: str = "today",
    no_rank: bool = False,
    ranker_type: str = "claude",
    no_tailor: bool = False,
):
    cfg = load_config()

    _sync_reactions_safely()

    applied = _load_applied_companies()
    if no_rank:
        ranker = KeywordRanker()
    elif ranker_type == "ollama":
        ranker = OllamaRanker(mode=mode, applied_companies=applied)
    else:
        ranker = AgentWithFallbackRanker(mode=mode, applied_companies=applied)

    notifier = DiscordWebhookNotifier(
        webhook_url=cfg.discord.webhook_url,
        top_n=cfg.discord.top_n,
        spotlight_n=cfg.discord.spotlight_n,
        send_rest=cfg.discord.send_rest,
        carry_over_days=cfg.discord.carry_over_days,
    )

    usecase = RecommendJobs(
        crawler=CompositeCrawler(cfg),
        repo=JsonJobRepository(exclude_keywords=cfg.exclude_keywords, carry_over_days=cfg.discord.carry_over_days),
        snapshot_store=MarkdownSnapshotStore(delay=1.2),
        ranker=ranker,
        notifier=notifier,
        top_n=cfg.discord.top_n,
    )
    usecase.execute(mode=mode)

    if cfg.tailor.enabled and not no_tailor:
        _tailor_new_interested_safely(cfg, notifier)


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["today", "cumulative", "review"], default="today")
    parser.add_argument("--no-rank", action="store_true")
    parser.add_argument("--ranker", choices=["claude", "ollama"], default="claude")
    parser.add_argument("--no-tailor", action="store_true", help="신규 관심 공고 맞춤 이력서 생성 생략")
    args = parser.parse_args()
    main(
        mode=args.mode,
        no_rank=args.no_rank,
        ranker_type=args.ranker,
        no_tailor=args.no_tailor,
    )
