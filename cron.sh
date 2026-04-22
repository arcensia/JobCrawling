#!/bin/bash
# cron 실행용 스크립트 (매일 아침 9 시)
# crontab 에 등록: 0 9 * * * /path/to/JobCrawling/cron.sh >> /path/to/JobCrawling/logs/cron.log 2>&1

cd /path/to/JobCrawling
source venv/bin/activate
exec python3 job_bot_main.py >> logs/cron.log 2>&1
