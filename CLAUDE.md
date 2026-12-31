# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

채용공고 수집 봇 — 원티드/사람인/잡코리아/점핏에서 백엔드/풀스택 주니어(1~3년차) 공고를 수집하여 이력서 기반으로 AI 랭킹 후 Discord로 발송합니다.

Clean Architecture (Ports & Adapters) 패턴으로 리팩토링되어 있습니다 — 자세한 구조는 [Architecture](#architecture) 참고.

장기 비전·로드맵·검토 중인 확장 아이디어는 [docs/ROADMAP.md](docs/ROADMAP.md) 참고.

## Setup

```bash
# venv 권장
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
# bot.py(Discord 봇)는 별도 패키지 필요
pip install discord.py
```

`config.json`에 Discord webhook/bot 설정이 필요합니다. `config.example.json` 참고.

## 자연어 명령 매핑

사용자가 아래와 같이 요청하면 해당 명령을 즉시 실행하세요. 추가 확인 없이 바로 실행합니다.

| 사용자 요청 예시 | 실행 명령 |
|----------------|----------|
| "오늘 공고 추천해줘", "오늘 나온 거 추천해줘" | `./venv/bin/python3 -m cli.main --mode today` |
| "전체 공고 추천해줘", "지금까지 나온 것 중에 추천해줘", "누적 공고" | `./venv/bin/python3 -m cli.main --mode cumulative` |
| "관심 공고 리뷰해줘", "🎯 표시한 것 추천해줘", "저장한 것 중에서 추천해줘" | `./venv/bin/python3 -m cli.main --mode review` |
| "랭킹 없이 수집해줘", "빠르게 수집만 해줘" | `./venv/bin/python3 -m cli.main --no-rank` |
| "이력서 갭 분석해줘" | `./venv/bin/python3 -m cli.resume_gap` |
| "갭 분석 디스코드로 보내줘" | `./venv/bin/python3 -m cli.resume_gap --send` |
| "관심 공고 갭 분석해줘", "🎯 공고 갭" | `./venv/bin/python3 -m cli.resume_gap --interested` |
| "맞춤 이력서 만들어줘", "이력서 맞춰줘" | `./venv/bin/python3 -m cli.tailor` |
| "맞춤 이력서 빼고 수집해줘" | `./venv/bin/python3 -m cli.main --no-tailor` |
| "지원 현황 보여줘", "상태 알려줘" | `./venv/bin/python3 status.py` |
| "지원 현황 디스코드로 보내줘" | `./venv/bin/python3 status.py --send` |
| "리액션 동기화해줘" | `./venv/bin/python3 reaction_sync.py` |

## 실행 환경 주의사항

이 프로젝트의 모든 Python 실행은 반드시 venv를 사용해야 합니다.

- ✅ `./venv/bin/python3 -m cli.main`
- ❌ `python3 -m cli.main` — pydantic 등 패키지가 없어 즉시 실패

bash, subprocess, MCP python_repl 등 어떤 경로로든 Python을 실행할 때 항상 `./venv/bin/python3`를 사용하세요.

## Common Commands

```bash
# 오늘 신규 공고 추천 (default)
python3 -m cli.main
python3 -m cli.main --mode today

# 지금까지 열린 공고 전체 중 추천
python3 -m cli.main --mode cumulative

# Claude 랭킹 없이 키워드 점수만으로 실행
python3 -m cli.main --no-rank

# 이력서 갭 분석 (지난 7일 스냅샷 기준)
python3 -m cli.resume_gap
python3 -m cli.resume_gap --send       # Discord 발송 포함
python3 -m cli.resume_gap --days 14    # 기간 조정

# Discord 리액션 동기화 (applied.json 갱신)
python3 reaction_sync.py               # 폴링 방식 (1회성)
python3 -m cli.bot                     # 이벤트 방식 (실시간 상주)

# 테스트 실행
source venv/bin/activate && python -m pytest -q
python -m pytest tests/test_recommend_today.py -v

# 환경 및 패키지 확인
./test.sh

# cron 예약 실행 (선택, 매일 09:00 예시)
# crontab -e → 아래 줄 추가:
# 0 9 * * * /path/to/JobCrawling/cron.sh >> /path/to/JobCrawling/logs/cron.log 2>&1
```

## Architecture

Clean Architecture (Ports & Adapters). 의존성은 항상 **바깥 → 안쪽**으로만 흐릅니다.

```
cli/             — 진입점 + Composition Root (의존성 조립)
  ↓ depends on
adapters/        — 외부 시스템 어댑터 (포트 구현체)
  ↓ depends on
usecase/         — 시나리오 (포트만 의존, 외부 라이브러리 모름)
  ↓ depends on
domain/          — 순수 비즈니스 규칙 (외부 의존 0개)
```

**핵심 규칙:** `domain/`, `usecase/` 안에서는 `requests`, `bs4`, `discord`, 파일 I/O 등 외부 의존을 **절대 import하지 않습니다**. 그런 코드는 `adapters/`에 둡니다.

### 데이터 흐름 (today 모드)

```
cli/main.py (Composition Root)
  ├─ 어댑터 인스턴스 생성 (CompositeCrawler, JsonJobRepository, ...)
  └─ RecommendJobs(...).execute(mode)
       ↓
       usecase/recommend_today.py
        1. snapshot_store.cleanup(retain_days=30)
        2. crawler.fetch()                    → adapters/crawlers/composite.py → 사이트별 어댑터
        3. repo.load/update/flush_closed/save → adapters/repository/json_pool.py
        4. repo.candidates(mode)              → 후보 선정
        5. ranker.rank(candidates, top_n)     → adapters/ranker/* (agent + fallback)
        6. snapshot_store.fetch_batch(top)    → adapters/snapshot/markdown_store.py
        7. notifier.notify_recommendations()  → adapters/notifier/discord_webhook.py
       ↓
       usecase/tailor_new_interested.py  (cfg.tailor.enabled 이고 --no-tailor 아닐 때)
        8. eligible_tailor_targets()          → domain/tailor_target.py (신규 🎯만 선별)
        9. gap_analyzer.analyze()             → adapters/resume/keyword_gap.py
       10. tailor_resume.execute()            → adapters/resume/claude_tailor.py → resume/tailored/
       11. notifier.notify_tailored()         → Discord에 .md 첨부 발송
```

**맞춤 이력서 자동 생성**은 추천 발송이 끝난 뒤 이어서 돕니다. 실행 시작 시점의 리액션
동기화로 갱신된 `applied.json`에서 **최근 🎯 표시된 공고만** 골라 처리하며,
누적된 관심 공고 전체를 다시 만들지 않습니다. 실패해도 추천 결과에는 영향이 없습니다
(`cli/main.py`의 `_tailor_new_interested_safely`가 예외를 삼킴).

기존에 쌓인 관심 공고를 일괄 생성하려면 `cli.tailor`를 직접 실행하세요.

### 디렉터리 구조

| 경로 | 역할 |
|------|------|
| `domain/job.py` | `Job` 모델 (pydantic) |
| `domain/filter.py` | 4년+ 차단, 경력 범위 등 순수 필터 함수 |
| `domain/ranking.py` | 키워드 점수 기반 랭킹 (`keyword_score`) |
| `domain/tailor_target.py` | 맞춤 이력서 생성 대상 선별 (`select_tailor_targets`) — 순수 규칙 |
| `usecase/ports.py` | 5개 포트 (`JobCrawler`, `JobRepository`, `SnapshotStore`, `Ranker`, `Notifier`) — Protocol 정의 |
| `usecase/recommend_today.py` | `RecommendJobs` 유스케이스 — 포트만 의존, 외부 import 0개 |
| `usecase/tailor_new_interested.py` | `TailorNewInterested` — 신규 🎯 공고 맞춤 이력서 생성 + 알림 |
| `adapters/resume/tailor_source.py` | `FileTailorSource` — applied.json / tailored 디렉터리 / 스냅샷 조회 |
| `adapters/resume/keyword_gap.py` | `KeywordGapAnalyzer` + `TECH_KEYWORDS` — 공고 vs 이력서 갭 (cli/resume_gap.py도 재사용) |
| `adapters/crawlers/composite.py` | `CompositeCrawler` — 4개 사이트 수집·필터·중복 제거, 사이트별 건수와 0건 경고 |
| `adapters/crawlers/{wanted,saramin,jobkorea,jumpit}.py` | 사이트별 수집 함수와 파서 |
| `adapters/crawlers/http.py` | 연결 실패·429·5xx 재시도 GET |
| `adapters/repository/json_pool.py` | `JsonJobRepository` — 공고 풀 관리 (신규/열림/닫힘) |
| `adapters/snapshot/markdown_store.py` | `MarkdownSnapshotStore` — 공고 원문 저장 |
| `adapters/ranker/keyword.py` | `KeywordRanker` — 도메인 함수만 사용 |
| `adapters/ranker/agent_with_fallback.py` | `AgentWithFallbackRanker` — `claude -p` + keyword fallback |
| `adapters/ranker/ollama_ranker.py` | `OllamaRanker` — 로컬 Ollama + keyword fallback (`--ranker ollama`) |
| `adapters/notifier/discord_webhook.py` | `DiscordWebhookNotifier` — Discord 웹훅 발송 + 기록 |
| `cli/main.py` | 메인 CLI 진입점 — 어댑터 조립 + use case 실행 |
| `cli/resume_gap.py` | 이력서 갭 분석 진입점 |
| `cli/bot.py` | Discord 이벤트 봇 진입점 |

### 루트 스크립트와 공용 모듈

| 파일 | 역할 |
|------|------|
| `job_bot.py` | 초기 단독 실행 크롤러 + 리포트 (현재 파이프라인은 쓰지 않음) |
| `reaction_sync.py` | Discord API 폴링으로 리액션 동기화 |
| `core/config.py`, `core/path.py` | 설정 로딩 + 경로 상수 |

새 기능은 `adapters/`에 새 어댑터로 추가합니다.

### 상태 파일

- `data/jobs_pool.json` — 모든 공고 풀 (first_seen/last_seen/status, miss_count)
- `data/closed_jobs.json` — 마감 확정 공고 아카이브 (2회 연속 누락 시 이동)
- `data/jobs_history.json` — Discord 발송 기록 (날짜 → 메시지 ID 포함)
- `data/applied.json` — 리액션 상태 (`applied`/`interested`/`rejected`)
- `data/snapshots/{date}/` — 공고 원문 Markdown
- `reports/` — Excel/HTML 리포트

### 설정 (`config.json`)

- `keywords` / `exclude_keywords` — 크롤링 필터
- `years_min` / `years_max` — 경력 범위 (기본 1~3년)
- `sites.wanted/saramin/jobkorea/jumpit` — 사이트별 활성화 여부
- `discord.webhook_url` — 웹훅 발송 URL (필수)
- `discord.bot_token` / `channel_id` — bot.py, reaction_sync.py에 필요
- `discord.top_n` — 개별 발송할 Top N 수 (기본 10)
- `discord.spotlight_n` — 이유·강점·경고까지 상세로 보낼 상위 건수 (기본 3). 나머지는 짧게
- `discord.send_rest` — Top N 밖 "참고 공고" 묶음 발송 (기본 false)
- `discord.carry_over_days` — 리액션 없는 지난 추천을 며칠간 today 후보에 다시 올릴지 (기본 7). 이월 공고는 `_carried_from` 으로 표시되고 Discord 에 ↩ 로 나온다
- `tailor.enabled` — 파이프라인 끝의 맞춤 이력서 자동 생성 on/off (기본 true)
- `tailor.lookback_days` — 며칠 내 🎯 리액션까지 대상에 포함할지 (기본 2)
- `tailor.max_per_run` — 1회 실행당 생성 상한 (기본 3, claude 호출당 최대 5분)

`lookback_days` 기본값이 1이 아닌 이유: `adapters/sync/reaction.py`가 `reacted_at`을
**UTC**로 기록하는데 파이프라인은 KST `date.today()`를 넘깁니다. 자정~09시 사이에 실행하면
UTC 날짜가 하루 뒤처져 당일 리액션을 통째로 놓치므로 하루치 여유를 둡니다.

### LLM 랭커 동작 방식

`claude -p` CLI를 subprocess로 호출하여 `resume/이력서.txt`와 `resume/경력기술서.txt`를 Read 툴로 읽게 한 뒤 JSON 형식으로 Top N 공고를 반환받습니다. Claude CLI가 없거나 타임아웃(5분)이 나면 `domain/ranking.py`의 `keyword_score()`로 fallback합니다 (`AgentWithFallbackRanker`가 분기 책임). `OllamaRanker`도 연결 실패·타임아웃·응답 해석 실패 시 같은 점수로 fallback합니다.

### 크롤러 특이사항

- 원티드: `/api/chaos/navigation/v1/results` JSON API 사용, 클라이언트에서 경력/지역 필터링
- 사람인/잡코리아: HTML 파싱 (BeautifulSoup), 각 사이트 구조 변경 시 `adapters/crawlers/`의 해당 파일만 수정
- 점핏: `/api/positions` 공개 JSON API 사용, 클라이언트에서 경력/지역 필터링
- 각 collector는 독립 try/except — 한 사이트 실패가 전체 실행에 영향 없음
- 사이트 요청 사이 0.8초 대기, 연결 실패·429·5xx는 재시도

## Extension Patterns

리팩토링된 구조 덕분에 다음 작업은 **use case와 domain을 건드리지 않고** 가능합니다:

### 새 알림 채널 추가 (예: Slack)
1. `adapters/notifier/slack.py`에 `SlackNotifier` 클래스 작성 — `Notifier` Protocol의 `notify_recommendations` 구현
2. `cli/main.py`에서 `DiscordWebhookNotifier(...)` 줄을 `SlackNotifier(...)`로 교체
3. 끝. domain/usecase 0줄 변경.

### 새 크롤러 추가
1. `adapters/crawlers/{site}.py`에 `fetch_{site}(...) -> list[dict]` 작성 (예: `jumpit.py`)
2. `CompositeCrawler`의 `SITE_LABELS`와 `fetch()`에 추가
3. 사이트 토글은 `config.json`의 `sites.*`에 추가

### 새 랭킹 전략 추가
1. `adapters/ranker/`에 새 클래스 작성 (`rank(jobs, top_n) -> (top, rest)`)
2. `cli/main.py`의 분기에 추가 (`--ranker xxx` 플래그 등)
3. **순수 점수 규칙은 `domain/ranking.py`에**, **외부 호출이 들어가면 `adapters/ranker/`에**

### 새 use case 추가 (예: 주간 리포트)
1. `usecase/weekly_report.py`에 클래스 작성 — 필요한 포트만 생성자로 받음
2. 새 포트가 필요하면 `usecase/ports.py`에 추가
3. `cli/`에 새 진입점 (`cli/weekly.py`) 추가

## Testing

`tests/test_recommend_today.py`가 use case 단위 테스트의 모범 — fake 객체 5개를 주입하고 monkeypatch는 0개입니다. 새 use case를 추가하면 같은 패턴으로 fake adapter를 만들어 테스트하세요.

```bash
source venv/bin/activate && python -m pytest -q
```

## Resume Files

`resume/이력서.txt`, `resume/경력기술서.txt` — 랭커가 지원자 정보로 읽는 로컬 파일입니다. `.gitignore`에 있으며 커밋하지 않습니다. 연차·주력 기술 같은 개인 사실은 프롬프트에 하드코딩하지 말고 이 파일에만 둡니다.
