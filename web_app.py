"""
YouTube 요약 Agent — Streamlit 웹앱
Run: streamlit run web_app.py
"""
import os
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

st.set_page_config(
    page_title="YouTube 요약 Agent",
    page_icon="🎬",
    layout="centered",
)

st.title("🎬 YouTube 요약 Agent")
st.caption("긴 영상, 핵심만 빠르게 파악하세요")

if not os.environ.get("ANTHROPIC_API_KEY"):
    st.error("⚠️ ANTHROPIC_API_KEY가 설정되지 않았습니다.")
    st.stop()

from summarizer import summarize, SUMMARY_MODES

# ── 입력 폼 ───────────────────────────────────────────────────

url = st.text_input(
    "유튜브 URL",
    placeholder="https://www.youtube.com/watch?v=...",
    label_visibility="collapsed",
)

mode_labels = list(SUMMARY_MODES.values())
mode_keys = list(SUMMARY_MODES.keys())

col1, col2 = st.columns([3, 1])
with col1:
    selected_label = st.radio(
        "요약 형식",
        mode_labels,
        horizontal=True,
        index=1,
    )
with col2:
    run_btn = st.button("요약 시작 →", type="primary", use_container_width=True)

selected_mode = mode_keys[mode_labels.index(selected_label)]

# ── 요약 실행 ─────────────────────────────────────────────────

if run_btn:
    if not url.strip():
        st.warning("URL을 입력해주세요.")
    else:
        with st.spinner("자막 추출 중..."):
            try:
                from summarizer import extract_video_id, get_transcript_duration
                video_id = extract_video_id(url)
                if not video_id:
                    st.error("올바른 유튜브 URL이 아닙니다.")
                    st.stop()
                duration = get_transcript_duration(video_id)
            except Exception as e:
                st.error(f"오류: {e}")
                st.stop()

        # 영상 미리보기
        st.image(
            f"https://img.youtube.com/vi/{video_id}/maxresdefault.jpg",
            use_container_width=True,
        )
        if duration:
            st.caption(f"⏱ 영상 길이: 약 {duration}분")

        with st.spinner("Claude가 요약 중입니다..."):
            try:
                result = summarize(url, mode=selected_mode)
            except Exception as e:
                st.error(f"요약 실패: {e}")
                st.stop()

        # ── 결과 출력 ──
        st.divider()

        col_a, col_b = st.columns(2)
        with col_a:
            st.metric("카테고리", result.category)
        with col_b:
            st.metric("요약 형식", result.mode)

        st.divider()
        st.markdown(result.summary)

        # 복사 버튼 대용 (텍스트 영역)
        with st.expander("📋 텍스트로 복사"):
            st.text_area("", value=result.summary, height=300, label_visibility="collapsed")

# ── 사용법 안내 ───────────────────────────────────────────────
with st.expander("사용법"):
    st.markdown("""
**지원하는 URL 형식:**
- `https://www.youtube.com/watch?v=VIDEO_ID`
- `https://youtu.be/VIDEO_ID`
- `https://www.youtube.com/shorts/VIDEO_ID`

**요약 형식 선택:**
- ⚡ **한줄 요약** — 영상이 뭔지 1분 안에 파악
- 📋 **핵심 정리** — 핵심 포인트 5개 + 결론 (기본 추천)
- 📖 **상세 요약** — 흐름별 정리 + 인용 + 액션 아이템

**카테고리:** Claude가 영상 내용을 보고 자동으로 결정합니다.
""")
