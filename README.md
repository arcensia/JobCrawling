# JobBot - 채용공고 수집 및 AI 추천 봇

원티드, 사람인, 잡코리아에서 백엔드/풀스택 주니어(1~3년차) 채용공고를 수집하여, 사용자의 이력서 기반으로 AI(Claude)가 랭킹을 매긴 후 Discord로 발송해주는 자동화 도구입니다.

Clean Architecture (Ports & Adapters) 패턴으로 설계되어 확장성과 테스트 용이성이 높습니다.

## 🚀 주요 기능

- **다중 사이트 수집**: 원티드(Wanted), 사람인(Saramin), 잡코리아(JobKorea) 지원
- **AI 랭킹 & 추천**: `claude -p` CLI를 활용하여 실제 이력서/경력기술서와 공고의 적합도 분석
- **Discord 연동**:
  - 추천 공고 Discord 웹훅 발송 (Top N 개별 메시지)
  - 공고 리액션(지원함, 관심있음, 거절) 실시간 동기화
- **이력서 갭 분석**: 수집된 공고들을 분석하여 현재 이력서에서 보완해야 할 기술 스택 도출
- **맞춤 이력서 자동 생성**: 🎯 리액션을 단 공고에 맞춰 이력서를 재구성한 뒤 Discord로 첨부 발송 (매일 수집 파이프라인에 연결)
- **Clean Architecture**: 비즈니스 로직과 외부 라이브러리/프레임워크가 엄격히 분리된 구조

## 🛠 설치 및 설정

### 1. 환경 준비 (Python 3.10+)

```bash
# 저장소 복제
git clone <repository_url>
cd job_crowling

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
  "sites": { "wanted": true, "saramin": true, "jobkorea": true },
  "discord": {
    "webhook_url": "YOUR_DISCORD_WEBHOOK_URL",
    "bot_token": "YOUR_BOT_TOKEN",
    "channel_id": "YOUR_CHANNEL_ID",
    "top_n": 10
  }
}
```

### 3. 이력서 파일 준비

AI 랭킹 기능을 사용하려면 `resume/` 디렉토리에 다음 파일들이 필요합니다.
- `resume/이력서.txt`
- `resume/경력기술서.txt`

## 📖 사용법

### 주요 실행 명령

```bash
# 오늘 신규 공고 추천 (매일 자동화용)
python3 -m cli.main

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

### 자동화 (cron)

매일 오전 9시에 실행되도록 설정하는 예시:
```bash
0 9 * * * /Users/kim-yeonghyeon/workplace/job_crowling/cron.sh >> /Users/kim-yeonghyeon/workplace/job_crowling/logs/cron.log 2>&1
```

## 🏗 프로젝트 구조

Clean Architecture를 따르며 의존성은 **바깥(adapters) → 안쪽(domain)**으로 흐릅니다.

- **cli/**: 프로그램 진입점 및 의존성 주입(Composition Root)
- **adapters/**: 외부 시스템(크롤러, Discord, DB 등) 구현체
- **usecase/**: 비즈니스 시나리오 (포트 인터페이스 정의)
- **domain/**: 핵심 도메인 모델 및 순수 비즈니스 로직
- **data/**: 공고 풀, 발송 기록, 스냅샷 등 로컬 데이터

## 📄 라이선스

MIT License
