#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
앱 설정 — pydantic 모델 + config.json 로더
"""

import json
from typing import Dict, List

from pydantic import BaseModel

from core.path import CONFIG_PATH


class DiscordConfig(BaseModel):
    webhook_url: str = ""
    bot_token: str = ""
    channel_id: str = ""
    top_n: int = 10
    spotlight_n: int = 3     # 상세(이유·강점·경고)로 보낼 상위 건수. 나머지 Top N 은 한 줄
    send_rest: bool = False  # Top N 밖 "참고 공고" 묶음 발송 여부 (하루 100건 — 읽는 비용이 더 컸다)
    carry_over_days: int = 7  # 리액션 없는 지난 추천을 며칠간 다시 후보에 올릴지 (무반응 = 못 본 것)


class TailorConfig(BaseModel):
    """신규 관심(🎯) 공고 맞춤 이력서 자동 생성 설정."""
    enabled: bool = True
    lookback_days: int = 2   # UTC/KST 날짜 어긋남 흡수를 위해 기본 2일
    max_per_run: int = 3     # 1회 실행당 생성 상한 (claude 호출당 최대 5분)
    timeout: int = 300


class AppConfig(BaseModel):
    keywords: List[str]
    exclude_keywords: List[str] = []
    years_min: int = 0
    years_max: int = 0
    include_newbie: bool = False
    locations: List[str] = []
    sites: Dict[str, bool]
    max_per_site: int = 0
    discord: DiscordConfig = DiscordConfig()
    tailor: TailorConfig = TailorConfig()


def load_config() -> AppConfig:
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(f"config.json이 없습니다: {CONFIG_PATH}")
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    return AppConfig(**cfg)
