"""
YouTube 요약 Agent — 핵심 로직
- YouTube 자막 추출 (yt-dlp, cookies.txt 지원)
- Claude로 카테고리 자동 감지 + 요약 생성
"""
import os
import re
import json
import urllib.request
from dataclasses import dataclass
from typing import Optional

import anthropic
import yt_dlp

# cookies.txt 경로: 프로젝트 루트 또는 환경변수로 지정
COOKIES_FILE = os.environ.get(
    "YOUTUBE_COOKIES",
    os.path.join(os.path.dirname(__file__), "cookies.txt")
)

client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))

# 요약 형식
SUMMARY_MODES = {
    "short":    "⚡ 한줄 요약",
    "medium":   "📋 핵심 정리",
    "detailed": "📖 상세 요약",
}

# 자막 글자 수 기준으로 분할 (약 100K 토큰 안전선)
MAX_TRANSCRIPT_CHARS = 80_000


@dataclass
class SummaryResult:
    title: str
    video_id: str
    category: str
    mode: str
    summary: str
    duration_minutes: int


# ── URL 파싱 ──────────────────────────────────────────────────

def extract_video_id(url: str) -> Optional[str]:
    """유튜브 URL에서 video ID 추출."""
    patterns = [
        r"(?:v=|youtu\.be/|embed/|shorts/)([A-Za-z0-9_-]{11})",
    ]
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    return None


# ── 자막 추출 (yt-dlp) ────────────────────────────────────────

def _parse_json3(content: str) -> str:
    """YouTube json3 자막 형식 파싱."""
    data = json.loads(content)
    texts = []
    for event in data.get("events", []):
        for seg in event.get("segs", []):
            t = seg.get("utf8", "").strip()
            if t and t != "\n":
                texts.append(t)
    return " ".join(texts)


def _parse_vtt(content: str) -> str:
    """WebVTT 자막 형식 파싱 (HTML 태그 제거)."""
    texts = []
    for line in content.split("\n"):
        line = line.strip()
        if not line or line.startswith("WEBVTT") or "-->" in line or line.isdigit():
            continue
        line = re.sub(r"<[^>]+>", "", line)
        if line:
            texts.append(line)
    return " ".join(texts)


def get_transcript(video_id: str) -> tuple[str, str]:
    """
    yt-dlp로 자막 추출. cookies.txt 있으면 클라우드에서도 동작.
    반환: (자막 텍스트, 언어 코드)
    """
    url = f"https://www.youtube.com/watch?v={video_id}"
    ydl_opts = {"skip_download": True, "quiet": True, "no_warnings": True}
    if os.path.exists(COOKIES_FILE):
        ydl_opts["cookiefile"] = COOKIES_FILE

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except yt_dlp.utils.DownloadError as e:
        msg = str(e)
        if "Sign in" in msg or "cookie" in msg.lower() or "blocked" in msg.lower():
            raise ValueError(
                "YouTube 접근이 차단됐습니다.\n"
                "cookies.txt 파일을 프로젝트 폴더에 넣어주세요.\n"
                "(아래 '쿠키 설정 방법' 참고)"
            )
        raise ValueError(f"영상을 불러올 수 없습니다: {msg[:150]}")

    subtitles = info.get("subtitles", {})
    auto_caps = info.get("automatic_captions", {})

    # 우선순위: 한국어 수동 → 영어 수동 → 한국어 자동 → 영어 자동 → 아무거나
    priority = [
        ("ko", subtitles), ("en", subtitles),
        ("ko", auto_caps),  ("en", auto_caps),
    ]
    for lang, src in list(subtitles.items()) + list(auto_caps.items()):
        priority.append((lang, subtitles if lang in subtitles else auto_caps))

    for lang, source in priority:
        if lang not in source:
            continue
        formats = source[lang]
        # json3 우선, 없으면 vtt
        target = next((f["url"] for f in formats if f.get("ext") == "json3"), None)
        parser = _parse_json3
        if not target:
            target = next((f["url"] for f in formats if f.get("ext") == "vtt"), None)
            parser = _parse_vtt
        if not target:
            continue
        try:
            with urllib.request.urlopen(target) as resp:
                content = resp.read().decode("utf-8")
            text = parser(content)
            if text.strip():
                return text, lang
        except Exception:
            continue

    raise ValueError("자막을 찾을 수 없습니다. 자막이 없는 영상일 수 있습니다.")


def get_transcript_duration(video_id: str) -> int:
    """영상 길이를 분 단위로 반환."""
    url = f"https://www.youtube.com/watch?v={video_id}"
    ydl_opts = {"skip_download": True, "quiet": True, "no_warnings": True}
    if os.path.exists(COOKIES_FILE):
        ydl_opts["cookiefile"] = COOKIES_FILE
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
        return int(info.get("duration", 0) / 60)
    except Exception:
        return 0


# ── 긴 자막 분할 처리 (Map-Reduce) ────────────────────────────

def split_transcript(text: str, chunk_size: int = MAX_TRANSCRIPT_CHARS) -> list[str]:
    """자막이 너무 길면 청크로 분할."""
    if len(text) <= chunk_size:
        return [text]
    chunks = []
    for i in range(0, len(text), chunk_size):
        chunks.append(text[i:i + chunk_size])
    return chunks


def summarize_chunk(chunk: str, chunk_index: int, total_chunks: int) -> str:
    """긴 영상의 각 섹션을 요약 (Map 단계)."""
    position = f"(전체 {total_chunks}개 구간 중 {chunk_index + 1}번째)"
    response = client.messages.create(
        model="claude-opus-4-6",
        max_tokens=2048,
        thinking={"type": "adaptive"},
        messages=[{
            "role": "user",
            "content": (
                f"다음은 유튜브 영상 자막의 일부입니다 {position}.\n"
                f"이 구간의 핵심 내용을 한국어로 간략히 요약해주세요.\n\n"
                f"[자막]\n{chunk}"
            )
        }]
    )
    return next(b.text for b in response.content if b.type == "text")


# ── 메인 요약 ─────────────────────────────────────────────────

SUMMARY_PROMPT = {
    "short": """
다음 유튜브 영상 자막을 분석해서 아래 형식으로 응답하세요.

**카테고리**: (영상 내용을 보고 가장 적합한 카테고리를 직접 정하세요. 예: 거시경제 분석, AI 기술 뉴스, 파이썬 튜토리얼, 창업 인터뷰, 명상/마음챙김, 역사 다큐멘터리 등 — 제한 없음)

**한줄 요약**: (이 영상이 무엇에 관한 것인지 핵심만 1~2문장으로)

**핵심 메시지**: (이 영상에서 가장 중요한 단 하나의 메시지)
""",

    "medium": """
다음 유튜브 영상 자막을 분석해서 아래 형식으로 응답하세요.

**카테고리**: (영상 내용을 보고 가장 적합한 카테고리를 직접 정하세요)

**한줄 요약**: (1~2문장)

**핵심 포인트** (5개):
1.
2.
3.
4.
5.

**결론 및 시사점**: (이 영상을 보고 나서 무엇을 가져가야 하는지)

**이런 분께 추천**: (어떤 사람이 보면 좋을지 한 줄)
""",

    "detailed": """
다음 유튜브 영상 자막을 분석해서 아래 형식으로 응답하세요.

**카테고리**: (영상 내용을 보고 가장 적합한 카테고리를 직접 정하세요)

**한줄 요약**: (1~2문장)

**주요 내용** (흐름 순서대로):
- 도입부에서 다루는 것
- 중반부 핵심 논점
- 결론부의 메시지

**핵심 포인트** (상세):
1.
2.
3.
4.
5.

**주목할 발언/인용**:
> (영상에서 인상적인 발언이나 핵심 문장)

**실천 가능한 액션** (해당되는 경우):
-

**결론 및 시사점**:

**이런 분께 추천**:
"""
}


def summarize(url: str, mode: str = "medium") -> SummaryResult:
    """
    메인 함수: URL + 요약 모드 → SummaryResult 반환.
    """
    if mode not in SUMMARY_MODES:
        raise ValueError(f"mode는 {list(SUMMARY_MODES.keys())} 중 하나여야 합니다.")

    # 1. Video ID 추출
    video_id = extract_video_id(url)
    if not video_id:
        raise ValueError("올바른 유튜브 URL이 아닙니다.")

    # 2. 자막 추출
    transcript_text, lang = get_transcript(video_id)
    duration = get_transcript_duration(video_id)

    # 3. 긴 영상이면 분할 요약 후 합치기
    chunks = split_transcript(transcript_text)

    if len(chunks) > 1:
        # Map: 각 청크 요약
        chunk_summaries = []
        for i, chunk in enumerate(chunks):
            chunk_summaries.append(summarize_chunk(chunk, i, len(chunks)))
        # Reduce: 청크 요약들을 합쳐서 최종 요약
        combined = "\n\n---\n\n".join(chunk_summaries)
        prompt_text = (
            f"다음은 긴 유튜브 영상을 구간별로 요약한 내용입니다.\n"
            f"이를 바탕으로 전체 영상의 최종 요약을 작성하세요.\n\n{combined}"
        )
    else:
        prompt_text = transcript_text

    # 4. 최종 요약 생성
    system_prompt = (
        "당신은 유튜브 영상 요약 전문가입니다. "
        "영상 내용을 정확하게 파악하고 한국어로 명확하게 요약합니다. "
        "카테고리는 사전에 정해진 목록 없이 영상 내용을 보고 가장 정확한 카테고리를 직접 판단합니다."
    )

    response = client.messages.create(
        model="claude-opus-4-6",
        max_tokens=4096,
        thinking={"type": "adaptive"},
        system=system_prompt,
        messages=[{
            "role": "user",
            "content": (
                f"{SUMMARY_PROMPT[mode]}\n\n"
                f"[자막 언어: {lang}]\n\n"
                f"[자막]\n{prompt_text}"
            )
        }]
    )

    summary_text = next(b.text for b in response.content if b.type == "text")

    # 카테고리 파싱
    category = "기타"
    for line in summary_text.splitlines():
        if line.startswith("**카테고리**"):
            category = line.split(":", 1)[-1].strip().strip("*").strip()
            break

    return SummaryResult(
        title=f"[{video_id}]",
        video_id=video_id,
        category=category,
        mode=SUMMARY_MODES[mode],
        summary=summary_text,
        duration_minutes=duration,
    )
