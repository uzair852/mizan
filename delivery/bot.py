"""Mizan Telegram bot for the pilot.

Worker side:
  /start        choose language (Hindi or Urdu); the bot then sends this week's card and voice note
  buttons       DONE, different minutes (then type the number), or a problem (pick a reason)
Admin side (all admin only, except /whoami):
  /whoami       shows your chat ID (put it in MIZAN_ADMIN_ID)
  /newweek      works out next week's plan once, saves it, and sends you the owner report
  /approve      the owner approved: the worker gets the new minutes
  /keep         the owner said no change: the worker keeps last week's minutes
  /sendall      sends the current approved (or kept) week's cards and voice notes to every worker
  /report       sends you the owner's report for the newest saved week, Arabic then English

The bot never recomputes a plan when it sends: it always sends the saved, decided week, so every
worker gets the same numbers whatever day he presses /start.

The farm comes from a profile file: MIZAN_FARM (default farms/demo_liwa.json).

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

from datetime import date

from core.farm import load_farm
from core.ledger import REPLIES_FILE as LOG_FILE
from core.store import decide, latest_sendable, make_week, sent_view
from delivery.card import make_card
from delivery.voice import make_voice
from reports.owner_ar import report_for_latest

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
STATE_FILE = DATA_DIR / "bot_state.json"

FARM_FILE = os.environ.get("MIZAN_FARM", "farms/demo_liwa.json")

TEXT = {
    "hi": {
        "done": "✓ हो गया", "diff": "⏱ अलग मिनट", "prob": "⚠ समस्या",
        "thanks": "शुक्रिया! दर्ज हो गया।",
        "ask_min": "कितने मिनट पानी दिया? सिर्फ़ नंबर लिखें।",
        "bad_min": "सिर्फ़ नंबर लिखें, जैसे 150",
        "ask_why": "क्या हुआ?",
        "pump": "पंप खराब", "pressure": "पानी का प्रेशर कम", "power": "बिजली नहीं", "owner": "मालिक ने कहा", "other": "कुछ और",
        "soon": "इस हफ़्ते का कार्ड जल्द आएगा।",
    },
    "ur": {
        "done": "✓ ہو گیا", "diff": "⏱ مختلف منٹ", "prob": "⚠ مسئلہ",
        "thanks": "شکریہ! درج ہو گیا۔",
        "ask_min": "کتنے منٹ پانی دیا؟ صرف نمبر لکھیں۔",
        "bad_min": "صرف نمبر لکھیں، جیسے 150",
        "ask_why": "کیا ہوا؟",
        "pump": "پمپ خراب", "pressure": "پانی کا پریشر کم", "power": "بجلی نہیں", "owner": "مالک نے کہا", "other": "کچھ اور",
        "soon": "اس ہفتے کا کارڈ جلد آئے گا۔",
    },
}
REASONS = ("pump", "pressure", "power", "owner", "other")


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


async def send_plan(context: ContextTypes.DEFAULT_TYPE, chat_id: int, lang: str) -> bool:
    """Send the saved, decided week: one card, one voice note and reply buttons per zone.
    Returns False (and tells the worker the card is coming) if no week has been approved or kept yet."""
    farm = load_farm(FARM_FILE)
    week = latest_sendable(farm.farm_id)
    if week is None:
        await context.bot.send_message(chat_id=chat_id, text=TEXT[lang]["soon"])
        return False
    start = date.fromisoformat(week["week_start"])
    for fz in farm.zones:
        if fz.zone.name not in week["zones"]:
            continue
        plan = sent_view(week, fz.zone.name)
        card = make_card(fz.zone, plan, start)
        voice = make_voice(fz.zone, plan, lang, start)
        with card.open("rb") as f:
            await context.bot.send_photo(chat_id=chat_id, photo=f)
        with voice.open("rb") as f:
            await context.bot.send_audio(chat_id=chat_id, audio=f, title=f"Mizan zone {fz.zone.name}")
        await context.bot.send_message(chat_id=chat_id, text=f"{fz.zone.name}: {plan['card_min']} min",
                                       reply_markup=reply_buttons(lang, fz.zone.name))
    return True


# ---------- commands ----------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    buttons = InlineKeyboardMarkup([[InlineKeyboardButton("हिन्दी", callback_data="lang|hi"),
                                     InlineKeyboardButton("اردو", callback_data="lang|ur")]])
    await update.message.reply_text("Mizan", reply_markup=buttons)


async def whoami(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(f"Your chat ID: {update.effective_chat.id}")


def is_admin(update: Update) -> bool:
    admin = os.environ.get("MIZAN_ADMIN_ID")
    return bool(admin) and str(update.effective_chat.id) == admin


async def sendall(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update):
        await update.message.reply_text("Admin only.")
        return
    farm = load_farm(FARM_FILE)
    week = latest_sendable(farm.farm_id)
    if week is None:
        await update.message.reply_text("No approved or kept week yet: /newweek, then /approve or /keep.")
        return
    state = load_state()
    for chat_id, info in state["workers"].items():
        await send_plan(context, int(chat_id), info["lang"])
    await update.message.reply_text(f"Week {week['week']} ({week['status']}) sent to "
                                    f"{len(state['workers'])} worker(s).")


async def send_report(update: Update) -> None:
    farm = load_farm(FARM_FILE)
    await update.message.reply_text(report_for_latest(farm, "ar"))
    await update.message.reply_text(report_for_latest(farm, "en"))


async def newweek(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update):
        await update.message.reply_text("Admin only.")
        return
    week, created = make_week(load_farm(FARM_FILE))
    await update.message.reply_text(("New plan saved" if created else "This week's plan already exists")
                                    + f": week {week['week']}, status {week['status']}.")
    await send_report(update)
    if week["status"] == "proposed":
        await update.message.reply_text("Send the Arabic report to the owner, then /approve or /keep.")


async def decide_cmd(update: Update, approve: bool) -> None:
    if not is_admin(update):
        await update.message.reply_text("Admin only.")
        return
    try:
        week = decide(load_farm(FARM_FILE).farm_id, approve=approve)
    except ValueError as err:
        await update.message.reply_text(str(err))
        return
    await update.message.reply_text(f"Week {week['week']}: {week['status']}. Now /sendall.")


async def approve(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await decide_cmd(update, approve=True)


async def keep(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await decide_cmd(update, approve=False)


async def report(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update):
        await update.message.reply_text("Admin only.")
        return
    try:
        await send_report(update)
    except ValueError as err:
        await update.message.reply_text(str(err))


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
    app.add_handler(CommandHandler("newweek", newweek))
    app.add_handler(CommandHandler("approve", approve))
    app.add_handler(CommandHandler("keep", keep))
    app.add_handler(CommandHandler("sendall", sendall))
    app.add_handler(CommandHandler("report", report))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    load_farm(FARM_FILE)   # fail early if the profile has a problem
    print(f"Mizan bot running for {FARM_FILE}. Press Ctrl+C to stop.")
    app.run_polling()


if __name__ == "__main__":
    main()