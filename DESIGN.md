# 채용공고 자동 수집 봇 — 설계서 v3

작성일: 2026-04-28 (2026-12 갱신: 점핏 수집 추가)

---

## 0. 요구사항 요약

- **직군**: 백엔드 / 풀스택 개발자 (Python, Java, Node.js, Spring 등)
- **경력**: 주니어 (1~3년, 신입 포함 선택 가능)
- **지역**: 서울 / 수도권 (경기, 인천)
- **사이트**: 원티드, 사람인, 잡코리아, 점핏
- **실행 방식**: 직접 실행 (필요하면 cron으로 매일 오전 9시 예약)
- **전달 방식**: Discord 웹훅 — Top N 공고를 개별 메시지로 발송
- **AI 랭킹**: `claude -p` CLI 또는 로컬 Ollama로 이력서 기반 Top N 추출 (실패 시 키워드 점수 fallback)

---

## 1. 실행 환경과 트리거

로컬에서 `python3 -m cli.main`으로 직접 실행한다. 예약 실행이 필요하면 cron에 등록한다.

```
# crontab -e (예시)
0 9 * * * /path/to/JobCrawling/cron.sh >> /path/to/JobCrawling/logs/cron.log 2>&1
```

`cron.sh`는 venv의 Python으로 `cli.main --mode today`를 실행한다.

---

## 2. 아키텍처

Clean Architecture (Ports & Adapters). 의존성은 **바깥 → 안쪽** 방향으로만 흐른다.

```
cli/          — 진입점 + Composition Root (어댑터 조립)
  ↓
adapters/     — 외부 시스템 어댑터 (포트 구현체)
  ↓
usecase/      — 시나리오 (포트 Protocol만 의존)
  ↓
domain/       — 순수 비즈니스 규칙 (외부 의존 0개)
```

**핵심 규칙:** `domain/`, `usecase/` 안에서는 `requests`, `bs4`, `discord`, 파일 I/O 등을 import하지 않는다. 그런 코드는 `adapters/`에만 둔다.

---

## 3. 프로젝트 구조

```
JobCrawling/
├── cli/
│   ├── main.py             # 메인 진입점 — 어댑터 조립 + RecommendJobs 실행
│   ├── resume_gap.py       # 이력서 갭 분석 진입점
│   └── bot.py              # Discord 이벤트 봇 진입점 (실시간 리액션)
│
├── domain/
│   ├── job.py              # Job 모델 (pydantic)
│   ├── filter.py           # 4년+ 차단, 경력 범위 등 순수 필터 함수
│   └── ranking.py          # keyword_score() — 키워드 기반 점수 계산
│
├── usecase/
│   ├── ports.py            # 5개 포트 Protocol 정의
│   └── recommend_today.py  # RecommendJobs 유스케이스
│
├── adapters/
│   ├── crawlers/
│   │   ├── composite.py    # CompositeCrawler — 4개 사이트 수집·필터·중복 제거
│   │   ├── wanted.py       # 원티드 어댑터
│   │   ├── saramin.py      # 사람인 어댑터
│   │   ├── jobkorea.py     # 잡코리아 어댑터
│   │   ├── jumpit.py       # 점핏 어댑터
│   │   ├── http.py         # 재시도하는 공용 GET
│   │   └── filters.py      # 크롤러 공통 필터 유틸
│   ├── repository/
│   │   └── json_pool.py    # JsonJobRepository — 신규/열림/닫힘 추적
│   ├── snapshot/
│   │   └── markdown_store.py # MarkdownSnapshotStore — 공고 원문 저장
│   ├── ranker/
│   │   ├── keyword.py      # KeywordRanker — domain 함수만 사용
│   │   ├── agent_with_fallback.py # AgentWithFallbackRanker — claude CLI + fallback
│   │   └── ollama_ranker.py # OllamaRanker — 로컬 LLM + fallback
│   └── notifier/
│       └── discord_webhook.py # DiscordWebhookNotifier — 웹훅 발송 + 기록
│
├── core/
│   ├── config.py           # AppConfig (pydantic) + load_config()
│   └── path.py             # 경로 상수
│
├── data/
│   ├── jobs_pool.json      # 전체 공고 풀 (first_seen/last_seen/status)
│   ├── closed_jobs.json    # 마감 확정 공고 아카이브
│   ├── jobs_history.json   # Discord 발송 기록 (날짜 → 메시지 ID)
│   ├── applied.json        # 리액션 상태 (applied/interested/rejected)
│   └── snapshots/{date}/   # 공고 원문 Markdown
│
├── resume/
│   ├── 이력서.txt          # 랭커가 읽는 파일 (커밋하지 않음)
│   └── 경력기술서.txt
│
├── config.json             # 키워드/경력/사이트/Discord 설정
├── config.example.json     # 설정 템플릿
│
# 루트 스크립트
├── job_bot.py              # 초기 단독 실행 크롤러 (현재 파이프라인은 쓰지 않음)
├── reaction_sync.py        # Discord API 폴링으로 리액션 동기화
└── status.py               # 구직 현황 요약
```

---

## 4. 데이터 흐름

```
직접 실행 또는 cron
  ↓
cli/main.py — 어댑터 조립 (Composition Root)
  ↓
reaction_sync.sync_once()   ← 리액션 동기화 (applied.json 갱신)
  ↓
RecommendJobs.execute(mode)
  1. snapshot_store.cleanup(retain_days=30)
  2. crawler.fetch()         → CompositeCrawler → 사이트별 어댑터 4개
  3. repo.load/update/       → JsonJobRepository
     flush_closed/save
  4. repo.candidates(mode)   → 후보 공고 선정
  5. ranker.rank(top_n)      → AgentWithFallbackRanker 또는 OllamaRanker
     └─ LLM (이력서 기반) → 실패 시 keyword_score fallback
  6. snapshot_store.fetch_batch(top) → Markdown 저장
  7. notifier.notify_recommendations() → Discord 웹훅 발송
  ↓
TailorNewInterested.execute()   ← cfg.tailor.enabled 이고 --no-tailor 아닐 때
  8. eligible_tailor_targets()   → 최근 🎯 표시 + 미생성 공고만 (domain, 순수)
  9. gap_analyzer.analyze()      → 공고 vs 이력서 키워드 갭
 10. tailor_resume.execute()     → claude -p → resume/tailored/{회사}_{job_id}.md
 11. notifier.notify_tailored()  → Discord에 .md 첨부 발송
```

8~11단계는 추천 발송이 끝난 뒤 이어서 돌며, 실패해도 추천 결과에 영향을 주지 않는다
(`_tailor_new_interested_safely`가 예외를 흡수). 누적된 관심 공고 전체를 다시 만들지 않고
**최근 리액션분만** 처리하는 것이 핵심 — 전량 배치는 `cli/tailor.py`로 따로 실행한다.

### 실행 모드

| 모드 | 설명 |
|------|------|
| `today` | 오늘 신규 공고 + 최근 `discord.carry_over_days`일 안에 추천했지만 리액션이 없는 공고 (기본) |
| `cumulative` | 지금까지 열린 공고 전체 중 추천 |
| `review` | 관심 공고(`interested` 리액션) 리뷰 |

---

## 5. 포트 (usecase/ports.py)

| 포트 | 메서드 | 구현체 |
|------|--------|--------|
| `JobCrawler` | `fetch() → list[dict]` | `CompositeCrawler` |
| `JobRepository` | `load/save/update/flush_closed/candidates/summary` | `JsonJobRepository` |
| `SnapshotStore` | `cleanup/fetch_batch` | `MarkdownSnapshotStore` |
| `Ranker` | `rank(jobs, top_n) → (top, rest)` | `AgentWithFallbackRanker`, `OllamaRanker`, `KeywordRanker` |
| `Notifier` | `notify_recommendations(top, rest, snapshots, label)` | `DiscordWebhookNotifier` |
| `ResumeTailor` | `tailor(job, snapshot_text, gap_result) → str \| None` | `ClaudeTailor` |
| `TailorSource` | `interested_jobs/tailored_job_ids/read_snapshot` | `FileTailorSource` |
| `GapAnalyzer` | `analyze(snapshot_text) → dict` | `KeywordGapAnalyzer` |
| `TailoredNotifier` | `notify_tailored(job, path)` | `DiscordWebhookNotifier` |

---

## 6. 사이트별 수집 전략

### 원티드
- 엔드포인트: `/api/chaos/navigation/v1/results` (공개 JSON API)
- 경력/지역 필터링은 클라이언트에서 수행

### 점핏
- 공개 JSON 목록 API (`/api/positions`), 서버/백엔드·웹 풀스택 직군
- 경력/지역 필터링은 클라이언트에서 수행

### 사람인 / 잡코리아
- HTML 파싱 (BeautifulSoup)
- 셀렉터 변경 시 `adapters/crawlers/{saramin,jobkorea}.py`만 수정

### 공통
- User-Agent는 실제 브라우저처럼 설정
- 사이트 요청 사이 0.8초 대기
- 연결 실패·429·5xx는 최대 3회 시도, 타임아웃 15초, collector별 독립 try/except (한 사이트 실패 시 전체 중단 없음)

---

## 7. AI 랭킹 (adapters/ranker/)

기본 랭커는 `claude -p` CLI를 subprocess로 호출. `resume/이력서.txt`와 `resume/경력기술서.txt`를 Read 툴로 읽게 한 뒤 JSON 형식으로 Top N 공고를 반환받는다.

- 타임아웃: 5분
- Claude CLI가 없거나 실패·타임아웃·응답 해석 실패 시 → `keyword_score`로 자동 fallback (`AgentWithFallbackRanker`)
- `--ranker ollama`는 이력서 본문을 프롬프트에 넣어 로컬 Ollama를 호출하며, 연결 실패·타임아웃·응답 해석 실패 시 같은 방식으로 fallback (`OllamaRanker`)

---

## 8. 상태 파일

| 파일 | 내용 |
|------|------|
| `data/jobs_pool.json` | 전체 공고 풀. first_seen / last_seen / status / miss_count |
| `data/closed_jobs.json` | 2회 연속 누락 시 이동하는 마감 아카이브 |
| `data/jobs_history.json` | Discord 발송 기록 (날짜 → 메시지 ID 포함) |
| `data/applied.json` | 리액션 상태 (`applied` / `interested` / `rejected`) |
| `data/snapshots/{date}/` | 공고 URL 원문 Markdown (30일 보관) |

---

## 9. 설정 (config.json)

```json
{
  "keywords": ["백엔드", "서버"],
  "exclude_keywords": ["시니어", "리드"],
  "years_min": 1,
  "years_max": 3,
  "include_newbie": false,
  "locations": ["서울", "경기", "인천"],
  "sites": { "wanted": true, "saramin": true, "jobkorea": true, "jumpit": true },
  "max_per_site": 0,
  "discord": {
    "webhook_url": "...",
    "bot_token": "...",
    "channel_id": "...",
    "top_n": 10
  },
  "tailor": {
    "enabled": true,
    "lookback_days": 2,
    "max_per_run": 3,
    "timeout": 300
  }
}
```

`tailor.lookback_days`가 1이 아닌 이유: 리액션 동기화는 `reacted_at`을 UTC로 기록하는데
파이프라인은 KST 날짜를 넘긴다. 자정~09시 실행 시 UTC 날짜가 하루 뒤처져 당일 리액션을
놓치므로 하루치 여유를 둔다.

---

## 10. Discord 연동

| 기능 | 방식 |
|------|------|
| 공고 발송 | 웹훅 (`discord.webhook_url`) — Top N 개별 메시지 |
| 리액션 동기화 | `reaction_sync.py` (폴링, 1회성) 또는 `cli/bot.py` (실시간 이벤트). 이월·재발송으로 한 공고의 메시지가 여러 개면 모두 확인해 합산 |
| 이력서 갭 분석 | `cli/resume_gap.py --send` 로 Discord 발송 |

---

## 11. 테스트

`tests/test_recommend_today.py` — fake 어댑터 5개를 주입, monkeypatch 0개.
크롤러 파서·재시도·fallback 랭커 테스트는 가상 데이터만 쓰며 네트워크에 접속하지 않는다.

```bash
source venv/bin/activate && python -m pytest -q
```

새 use case 추가 시 같은 패턴으로 fake adapter를 만들어 테스트한다.

---

## 12. 확장 패턴

### 새 알림 채널 (예: Slack)
1. `adapters/notifier/slack.py`에 `SlackNotifier` 작성 (`notify_recommendations` 구현)
2. `cli/main.py`에서 `DiscordWebhookNotifier` → `SlackNotifier` 교체
3. domain/usecase 0줄 변경

### 새 크롤러
1. `adapters/crawlers/{site}.py`에 `fetch_{site}(...) → list[dict]` 작성 (예: `jumpit.py`)
2. `CompositeCrawler`의 `SITE_LABELS`와 `fetch()`에 추가
3. `config.json`의 `sites.*`에 토글 추가

### 새 랭킹 전략
- 순수 점수 규칙 → `domain/ranking.py`
- 외부 호출 포함 → `adapters/ranker/`에 새 클래스

### 새 use case (예: 주간 리포트)
1. `usecase/weekly_report.py`에 클래스 작성 — 필요한 포트만 생성자로 주입
2. `cli/weekly.py`에 진입점 추가

---

*자세한 설치/실행 명령은 CLAUDE.md, 장기 로드맵은 docs/ROADMAP.md 참고.*
