# YouTube 요약 Agent

유튜브 영상 URL을 넣으면 자막을 추출해서 Claude로 요약해주는 도구. 웹앱(Streamlit)과 텔레그램 봇 두 가지 형태로 사용 가능.

## 배경 / 의도

긴 유튜브 영상을 다 보지 않고 핵심만 빠르게 파악하고 싶어서 만든 개인용 요약 도구.

## 현재 상태

- 핵심 로직(`summarizer.py`) — yt-dlp로 자막 추출 + Claude로 카테고리 자동 감지 및 요약, 완성
- Streamlit 웹앱(`web_app.py`) — 동작함
- 텔레그램 봇(`telegram_bot.py`) — 동작함, 인라인 키보드로 요약 모드(짧게/보통/상세) 선택 가능

## 실행 방법

```bash
pip install -r requirements.txt
cp .env.example .env   # ANTHROPIC_API_KEY, TELEGRAM_BOT_TOKEN 입력

# 웹앱
streamlit run web_app.py

# 텔레그램 봇
python3 telegram_bot.py
```

유튜브 로그인이 필요한 영상(자막 비공개 등)은 프로젝트 루트에 `cookies.txt`를 두면 인식 (`YOUTUBE_COOKIES` 환경변수로 경로 변경 가능).

## 사용 기술

- Python, yt-dlp (자막 추출)
- Anthropic Claude API (요약)
- Streamlit (웹앱) / python-telegram-bot (텔레그램 봇)

## TODO

- [ ] 자막 없는 영상 처리 (음성 STT fallback)
- [ ] 요약 결과 저장/히스토리 기능
