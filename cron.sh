#!/bin/bash
# cron 실행용 스크립트
# crontab 등록 예시 (매일 09:00):
#   0 9 * * * /path/to/JobCrawling/cron.sh >> /path/to/JobCrawling/logs/cron.log 2>&1
# claude CLI 는 cron 의 최소 PATH 에서 찾지 못할 수 있어 경로를 명시한다.

cd "$(dirname "$0")" || exit 1
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
mkdir -p logs
exec ./venv/bin/python3 -m cli.main --mode today
