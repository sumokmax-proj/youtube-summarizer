# YouTube 요약 Agent — 프로젝트 설계문서

## 프로젝트 개요

유튜브 URL을 입력하면 자동으로 자막을 추출해서 Claude가 핵심 내용을 요약해주는 Agent.
경제, AI 뉴스, 자기개발 등 긴 영상을 빠르게 파악하기 위한 도구.

---

## 핵심 기능 (MVP)

1. **URL 입력** → 자막 자동 추출 (한국어 우선, 없으면 영어)
2. **요약 생성** → 3가지 형식 선택 가능
3. **Telegram + 웹** 두 가지 인터페이스

### 요약 형식 3종

| 형식 | 설명 | 길이 |
|------|------|------|
| ⚡ 한줄 요약 | 이 영상이 뭔지 딱 한 문장 | 1~2줄 |
| 📋 핵심 정리 | 주요 포인트 5개 + 결론 | 10~15줄 |
| 📖 상세 요약 | 챕터별 요약 + 인상적인 인용구 | 30~50줄 |

---

## 아키텍처

```
[사용자]
   │
   ├─ Telegram Bot ──────┐
   └─ Streamlit 웹앱 ────┤
                         │
                    [summarizer.py]  ← 핵심 로직
                         │
              ┌──────────┴──────────┐
              │                     │
   [youtube-transcript-api]    [Claude API]
   자막 추출 (무료, API 불필요)   요약 생성
```

---

## 파일 구조

```
youtube-summarizer/
├── CLAUDE.md              ← 이 파일 (설계 문서)
├── summarizer.py          ← 핵심: 자막 추출 + Claude 요약
├── telegram_bot.py        ← Telegram 인터페이스
├── web_app.py             ← Streamlit 웹 인터페이스
├── requirements.txt
└── .env.example
```

---

## 기술 스택

| 역할 | 라이브러리 |
|------|-----------|
| 자막 추출 | `youtube-transcript-api` |
| AI 요약 | `anthropic` (claude-opus-4-6) |
| 웹 UI | `streamlit` |
| 텔레그램 봇 | `python-telegram-bot` |
| 환경변수 | `python-dotenv` |

### youtube-transcript-api 선택 이유
- 무료, YouTube API 키 불필요
- 한국어 자막 지원
- 자동 생성 자막(auto-caption)도 추출 가능
- 타임스탬프 포함

---

## Claude 요약 전략

### 자막이 긴 경우 (토큰 초과 방지)
- 영상 1시간 이상 → 자막을 섹션으로 나눠서 처리
- 각 섹션 요약 → 최종 통합 요약 (Map-Reduce 패턴)

### 프롬프트 설계 방향
- 한국어로 출력
- **카테고리 자동 감지**: 사전 정의 없이 Claude가 영상 내용을 분석해서 직접 카테고리 결정
  - 예) "거시경제 분석", "스타트업 인터뷰", "파이썬 튜토리얼", "명상/마음챙김", "역사 다큐" 등 제한 없음
- 감지된 카테고리에 맞게 요약 포커스 자동 조정
  - 수치/데이터 중심 영상 → 핵심 지표 강조
  - 인터뷰/대담 → 발언자별 핵심 주장
  - 튜토리얼 → 단계별 정리 + 핵심 명령어/코드
  - 동기부여/자기개발 → 실천 가능한 액션 아이템

---

## 향후 확장 아이디어 (MVP 이후)

- [ ] 플레이리스트 일괄 요약
- [ ] 채널 구독 → 새 영상 알림 + 자동 요약
- [ ] 요약 히스토리 저장 (SQLite)
- [ ] 특정 주제 검색 ("AI 관련 영상 찾아줘")

---

## 환경변수

```env
ANTHROPIC_API_KEY=sk-ant-...
TELEGRAM_BOT_TOKEN=...
```

---

## 실행 방법

```bash
# 설치
pip install -r requirements.txt

# 웹앱
streamlit run web_app.py

# 텔레그램 봇
python3 telegram_bot.py
```
