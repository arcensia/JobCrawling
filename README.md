# JobBot - 채용공고 수집 및 AI 추천 봇

원티드, 사람인, 잡코리아, 점핏 4개 사이트에서 백엔드/풀스택 주니어(1~3년차) 채용공고를 수집하고, 이력서를 기준으로 LLM(Claude Code CLI 또는 로컬 Ollama)이 적합도 순위를 매겨 Discord로 보내는 개인용 도구입니다.

직접 실행하며 누적 **공고 1,232건**을 수집했습니다(2026.12 기준). 수집 데이터는 저장소에 포함하지 않습니다.

Domain / UseCase / Adapter를 나눈 Clean Architecture (Ports & Adapters) 구조이며, 기존 스크립트를 6단계로 나눠 점진적으로 옮겼습니다([리팩터링 계획](docs/REFACTOR_PLAN.md)).

## 🚀 주요 기능

- **4개 사이트 수집**: 원티드·점핏(JSON API), 사람인·잡코리아(HTML 파싱). 일시 오류(연결 실패·429·5xx)는 재시도하고, 켜 둔 사이트가 0건이면 로그로 알립니다
- **LLM 적합도 순위**: 이력서/경력기술서와 공고를 비교해 Top N 선정
  - 기본: Claude Code CLI (`claude -p`)
  - 선택: Ollama 로컬 LLM (`--ranker ollama`, 기본 모델 `gemma3:4b`)
- **Fallback 랭커**: LLM 호출이 실패하거나 5분 안에 끝나지 않거나 응답을 해석할 수 없으면 키워드 규칙 점수로 자동 전환
- **Discord 연동**:
  - 추천 공고 Discord 웹훅 발송 (Top N 개별 메시지)
  - 공고 리액션(지원함, 관심있음, 거절) 실시간 동기화
- **이력서 갭 분석**: 수집된 공고들을 분석하여 현재 이력서에서 보완해야 할 기술 스택 도출
- **맞춤 이력서 자동 생성**: 🎯 리액션을 단 공고에 맞춰 이력서를 재구성한 뒤 Discord로 첨부 발송 (수집 실행 끝에 이어서 처리)
- **Clean Architecture**: 비즈니스 로직과 외부 라이브러리/프레임워크가 엄격히 분리된 구조

## 🛠 설치 및 설정

### 1. 환경 준비 (Python 3.10+)

```bash
# 저장소 복제
git clone <repository_url>
cd JobCrawling

# 가상환경 설정 (권장)
python3 -m venv venv
source venv/bin/activate

# 의존성 설치
pip install -r requirements.txt

# Discord 봇 기능을 사용하려면 추가 설치
pip install discord.py
```

### 2. 설정 파일 작성

`config.example.json`을 복사하여 `config.json`을 생성하고 환경에 맞게 수정합니다.

```json
{
  "keywords": ["백엔드", "서버"],
  "years_min": 1,
  "years_max": 3,
  "locations": ["서울", "경기"],
  "sites": { "wanted": true, "saramin": true, "jobkorea": true, "jumpit": true },
  "discord": {
    "webhook_url": "YOUR_DISCORD_WEBHOOK_URL",
    "bot_token": "YOUR_BOT_TOKEN",
    "channel_id": "YOUR_CHANNEL_ID",
    "top_n": 10
  }
}
```

### 3. 이력서 파일 준비

LLM 순위 기능을 사용하려면 `resume/` 디렉토리에 다음 파일들이 필요합니다. 이력서가 없으면 키워드 점수로 순위를 매깁니다.
- `resume/이력서.txt`
- `resume/경력기술서.txt`

`config.json`, `.env`, `resume/`, `data/`, `logs/`는 `.gitignore`에 있어 커밋되지 않습니다.

## 📖 사용법

### 주요 실행 명령

```bash
# 오늘 신규 공고 추천
python3 -m cli.main

# 로컬 Ollama 모델로 순위 산출 (ollama serve 실행 필요)
python3 -m cli.main --ranker ollama

# LLM 없이 키워드 점수만 사용
python3 -m cli.main --no-rank

# 지금까지 수집된 모든 공고 중 추천
python3 -m cli.main --mode cumulative

# 이력서 기술 스택 갭 분석 (최근 7일 기준)
python3 -m cli.resume_gap --send

# 맞춤 이력서 생성 생략하고 수집만
python3 -m cli.main --no-tailor

# 관심(🎯) 공고 전체에 대해 맞춤 이력서 일괄 생성
python3 -m cli.tailor

# Discord 리액션 동기화 봇 실행 (실시간)
python3 -m cli.bot

# 테스트 실행
python -m pytest
```

### 예약 실행 (선택)

기본은 직접 실행입니다. 매일 오전 9시에 돌리고 싶다면 cron에 다음과 같이 등록합니다:
```bash
0 9 * * * /path/to/JobCrawling/cron.sh >> /path/to/JobCrawling/logs/cron.log 2>&1
```

## 🏗 프로젝트 구조

Clean Architecture를 따르며 의존성은 바깥(cli, adapters)에서 안쪽(domain)으로 흐릅니다.

- **cli/**: 프로그램 진입점 및 의존성 주입(Composition Root)
- **adapters/**: 외부 시스템(크롤러, LLM 랭커, Discord, JSON 저장소 등) 구현체
- **usecase/**: 비즈니스 시나리오 (포트 인터페이스 정의)
- **domain/**: 핵심 도메인 모델 및 순수 비즈니스 로직
- **data/**: 공고 풀, 발송 기록, 스냅샷 등 로컬 데이터

## 📄 라이선스

MIT License
