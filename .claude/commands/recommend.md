오늘 채용공고를 수집하고 랭킹 후 Discord로 발송합니다.

인수가 있으면 그대로 전달하세요 (예: `--ranker ollama`, `--mode cumulative`, `--no-rank`).
인수가 없으면 기본값(`--mode today`, Claude 랭킹)으로 실행하세요.

다음 명령을 실행하세요:

```bash
./venv/bin/python3 -m cli.main $ARGUMENTS
```

실행 후 로그에서 다음을 확인하고 요약해주세요:
- 수집된 공고 수 (`[crawl]`)
- 랭킹 방식 및 Top N 선정 결과 (`[agent]` or `[ollama]` or `[keyword]`)
- Discord 발송 완료 여부 (`[history]`)
- 오류가 있으면 원인과 해결 방법 안내
