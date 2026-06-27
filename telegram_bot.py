"""
YouTube 요약 Agent — Telegram 봇
Run: python3 telegram_bot.py
"""
import os
import logging
from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    filters,
    ContextTypes,
)

load_dotenv()

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# 대기 중인 URL 저장 (user_id → url)
pending_url: dict[int, str] = {}


def mode_keyboard(url: str):
    """요약 형식 선택 인라인 키보드."""
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("⚡ 한줄 요약", callback_data=f"sum|short|{url}"),
            InlineKeyboardButton("📋 핵심 정리", callback_data=f"sum|medium|{url}"),
        ],
        [
            InlineKeyboardButton("📖 상세 요약", callback_data=f"sum|detailed|{url}"),
        ],
    ])


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 안녕하세요! YouTube 요약 봇입니다.\n\n"
        "유튜브 URL을 보내주시면 요약해드릴게요.\n\n"
        "지원 형식:\n"
        "• youtube.com/watch?v=...\n"
        "• youtu.be/...\n"
        "• youtube.com/shorts/..."
    )


async def handle_url(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """URL 메시지 수신 → 요약 형식 선택 키보드 제시."""
    text = update.message.text.strip()

    # URL 여부 간단 체크
    if "youtube.com" not in text and "youtu.be" not in text:
        await update.message.reply_text(
            "유튜브 URL을 보내주세요.\n"
            "예: https://youtu.be/dQw4w9WgXcQ"
        )
        return

    await update.message.reply_text(
        f"🎬 URL을 받았습니다!\n요약 형식을 선택해주세요:",
        reply_markup=mode_keyboard(text),
    )


async def handle_mode_selection(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """요약 형식 버튼 클릭 → 요약 실행."""
    query = update.callback_query
    await query.answer()

    _, mode, url = query.data.split("|", 2)

    mode_names = {"short": "⚡ 한줄 요약", "medium": "📋 핵심 정리", "detailed": "📖 상세 요약"}
    await query.edit_message_text(f"🔄 {mode_names[mode]}로 요약 중입니다...\n잠시만 기다려주세요.")

    from summarizer import summarize

    try:
        result = summarize(url, mode=mode)
    except Exception as e:
        await query.edit_message_text(f"❌ 오류가 발생했습니다:\n{str(e)[:300]}")
        logger.error(f"Summary error: {e}")
        return

    # 헤더
    header = (
        f"🎬 요약 완료\n"
        f"📌 카테고리: {result.category}\n"
        f"⏱ 영상 길이: 약 {result.duration_minutes}분\n"
        f"📄 형식: {result.mode}\n"
        f"{'─' * 30}\n\n"
    )

    full_text = header + result.summary

    # Telegram 메시지 4096자 제한 처리
    await query.edit_message_text(header + "요약 결과를 전송합니다...")

    chunks = [full_text[i:i+4000] for i in range(0, len(full_text), 4000)]
    for i, chunk in enumerate(chunks):
        if i == 0:
            await query.edit_message_text(chunk, parse_mode="Markdown")
        else:
            await query.message.reply_text(chunk, parse_mode="Markdown")

    # 다시 시도 버튼
    await query.message.reply_text(
        "다른 영상을 요약하려면 URL을 보내주세요! 🎬",
    )


def main():
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        raise ValueError("TELEGRAM_BOT_TOKEN이 설정되지 않았습니다.")

    app = Application.builder().token(token).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(handle_mode_selection, pattern=r"^sum\|"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_url))

    logger.info("🤖 YouTube 요약 봇 시작!")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
