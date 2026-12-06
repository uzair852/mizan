"""Mizan Telegram bot for the pilot.

Worker side:
  /start        choose language (Hindi or Urdu); the bot then sends this week's card and voice note
  buttons       DONE, different minutes (then type the number), or a problem (pick a reason)
Admin side:
  /whoami       shows your chat ID (put it in MIZAN_ADMIN_ID)
  /sendall      sends this week's card and voice note to every registered worker (admin only)

Every reply is logged to data/replies.csv with an anonymous worker ID (W1, W2, ...), never a name.
Set the bot token in the environment variable MIZAN_BOT_TOKEN before running.
"""
import csv
import json
import os
from datetime import datetime
from pathlib import Path

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (Application, CallbackQueryHandler, CommandHandler, ContextTypes,
                          MessageHandler, filters)

from core.mizan_core import Water, Zone
from core.plan import weekly_plan
from delivery.card import make_card
from delivery.voice import make_voice

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
STATE_FILE = DATA_DIR / "bot_state.json"
LOG_FILE = DATA_DIR / "replies.csv"

# Pilot farm (demo values until a real farm profile is set up).
ZONE = Zone("Z1", palms=40, row_spacing_m=8, palm_spacing_m=8, method="drip",
            emitters=80, q_lph=60, waterings_per_week=7)
WATER = Water(ec_sampled=6.0, nitrate_mgl=90, nitrate_as="NO3", well_share=1.0)
SITE = "liwa"
MINUTES_THIS_WEEK = 180 * 7

TEXT = {
    "hi": {
        "done": "✓ हो गया", "diff": "⏱ अलग मिनट", "prob": "⚠ समस्या",
        "thanks": "शुक्रिया! दर्ज हो गया।",
        "ask_min": "कितने मिनट पानी दिया? सिर्फ़ नंबर लिखें।",
        "bad_min": "सिर्फ़ नंबर लिखें, जैसे 150",
        "ask_why": "क्या हुआ?",
        "pump": "पंप खराब", "power": "बिजली नहीं", "owner": "मालिक ने कहा", "other": "कुछ और",
    },
    "ur": {
        "done": "✓ ہو گیا", "diff": "⏱ مختلف منٹ", "prob": "⚠ مسئلہ",
        "thanks": "شکریہ! درج ہو گیا۔",
        "ask_min": "کتنے منٹ پانی دیا؟ صرف نمبر لکھیں۔",
        "bad_min": "صرف نمبر لکھیں، جیسے 150",
        "ask_why": "کیا ہوا؟",
        "pump": "پمپ خراب", "power": "بجلی نہیں", "owner": "مالک نے کہا", "other": "کچھ اور",
    },
}
REASONS = ("pump", "power", "owner", "other")


# ---------- state and log ----------

def load_state() -> dict:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {"workers": {}, "awaiting_minutes": {}}


def save_state(state: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def log_reply(worker_id: str, zone: str, action: str, detail: str = "") -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    new_file = not LOG_FILE.exists()
    with LOG_FILE.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new_file:
            w.writerow(["timestamp", "worker_id", "zone", "action", "detail"])
        w.writerow([datetime.now().isoformat(timespec="seconds"), worker_id, zone, action, detail])


def worker(state: dict, chat_id: int):
    return state["workers"].get(str(chat_id))


# ---------- sending the week's plan ----------

def reply_buttons(lang: str, zone: str) -> InlineKeyboardMarkup:
    t = TEXT[lang]
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(t["done"], callback_data=f"done|{zone}")],
        [InlineKeyboardButton(t["diff"], callback_data=f"diff|{zone}"),
         InlineKeyboardButton(t["prob"], callback_data=f"prob|{zone}")],
    ])


async def send_plan(context: ContextTypes.DEFAULT_TYPE, chat_id: int, lang: str) -> None:
    plan = weekly_plan(ZONE, WATER, MINUTES_THIS_WEEK, SITE)
    card = make_card(ZONE, plan)
    voice = make_voice(ZONE, plan, lang)
    with card.open("rb") as f:
        await context.bot.send_photo(chat_id=chat_id, photo=f)
    with voice.open("rb") as f:
        await context.bot.send_audio(chat_id=chat_id, audio=f, title=f"Mizan zone {ZONE.name}")
    await context.bot.send_message(chat_id=chat_id, text=f"{plan['card_min']} min",
                                   reply_markup=reply_buttons(lang, ZONE.name))


# ---------- commands ----------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    buttons = InlineKeyboardMarkup([[InlineKeyboardButton("हिन्दी", callback_data="lang|hi"),
                                     InlineKeyboardButton("اردو", callback_data="lang|ur")]])
    await update.message.reply_text("Mizan", reply_markup=buttons)


async def whoami(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(f"Your chat ID: {update.effective_chat.id}")


async def sendall(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    admin = os.environ.get("MIZAN_ADMIN_ID")
    if not admin or str(update.effective_chat.id) != admin:
        await update.message.reply_text("Admin only.")
        return
    state = load_state()
    for chat_id, info in state["workers"].items():
        await send_plan(context, int(chat_id), info["lang"])
    await update.message.reply_text(f"Sent to {len(state['workers'])} worker(s).")


# ---------- buttons ----------

async def on_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    chat_id = query.message.chat.id
    parts = query.data.split("|")
    state = load_state()

    if parts[0] == "lang":
        lang = parts[1]
        if str(chat_id) not in state["workers"]:
            state["workers"][str(chat_id)] = {"id": f"W{len(state['workers']) + 1}", "lang": lang}
        else:
            state["workers"][str(chat_id)]["lang"] = lang
        save_state(state)
        await send_plan(context, chat_id, lang)
        return

    w = worker(state, chat_id)
    if w is None:
        await query.message.reply_text("Please send /start first.")
        return
    t = TEXT[w["lang"]]
    action, zone = parts[0], parts[1]

    if action == "done":
        log_reply(w["id"], zone, "done")
        await query.message.reply_text(t["thanks"])
    elif action == "diff":
        state["awaiting_minutes"][str(chat_id)] = zone
        save_state(state)
        await query.message.reply_text(t["ask_min"])
    elif action == "prob":
        buttons = InlineKeyboardMarkup([[InlineKeyboardButton(t[r], callback_data=f"why|{zone}|{r}")]
                                        for r in REASONS])
        await query.message.reply_text(t["ask_why"], reply_markup=buttons)
    elif action == "why":
        log_reply(w["id"], zone, "problem", parts[2])
        await query.message.reply_text(t["thanks"])


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    state = load_state()
    w = worker(state, chat_id)
    zone = state["awaiting_minutes"].get(str(chat_id))
    if w is None or zone is None:
        return
    t = TEXT[w["lang"]]
    digits = update.message.text.strip().translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩०१२३४५६७८९", "012345678901234567890123456789"))
    if not digits.isdigit():
        await update.message.reply_text(t["bad_min"])
        return
    log_reply(w["id"], zone, "minutes", digits)
    del state["awaiting_minutes"][str(chat_id)]
    save_state(state)
    await update.message.reply_text(t["thanks"])


def main() -> None:
    token = os.environ.get("MIZAN_BOT_TOKEN")
    if not token:
        raise SystemExit("Set MIZAN_BOT_TOKEN first.")
    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("whoami", whoami))
    app.add_handler(CommandHandler("sendall", sendall))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    print("Mizan bot running. Press Ctrl+C to stop.")
    app.run_polling()


if __name__ == "__main__":
    main()