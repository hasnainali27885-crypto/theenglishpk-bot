"""
The English Pk - Telegram Group Manager Bot
Free, single-file bot. Runs with python-telegram-bot v21+.

Features:
- Welcome new members + group rules
- /rules /help /word /quiz /lesson
- /ask <question> - AI English teacher (Gemini, free)
- Auto reply to EVERY message in the group (Muhammad's choice):
  question / English topic -> AI answers it in simple English;
  any other message -> bot asks in English what help is needed
  ("Hello! How can I help you learn English today?")
- Anti-link / anti-spam for non-admins (delete + warn)
- Warn system: 3 warns = mute 1 hour
- Flood control: 6+ messages in 10 sec = warn + mute 10 min
- Daily word at 9:00 AM PKT (needs GROUP_CHAT_ID set)
- Admin commands: /warn, /mute, /unmute, /ban, /unban

Setup:
1. Telegram -> @BotFather -> /newbot -> name + username ending in bot -> copy token
2. Add bot to your group, make it Admin (needs: Delete Messages, Ban Users, Pin Messages)
3. Set env: TELEGRAM_BOT_TOKEN=...  GROUP_CHAT_ID=-100xxxxxxxxxx  (optional, for daily word)
   For AI replies also set: GEMINI_API_KEY=... (free from Google AI Studio)
4. pip install -r requirements.txt
5. python bot.py
Free hosting: Railway (polling) or Render Web Service (webhook, WEBHOOK_URL)
"""
import os, json, re, random, logging, asyncio, urllib.request, urllib.error
from datetime import datetime, timedelta, time as dtime
from zoneinfo import ZoneInfo
from collections import defaultdict, deque

from telegram import Update, ChatPermissions
from telegram.ext import (
    ApplicationBuilder, CommandHandler, MessageHandler,
    CallbackQueryHandler, ContextTypes, filters,
)
from telegram.constants import ParseMode

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
GROUP_CHAT_ID = os.environ.get("GROUP_CHAT_ID", "")  # e.g. -1001234567890
# Webhook mode (for free Render web service): set WEBHOOK_URL to your Render URL,
# e.g. https://theenglishpk-bot.onrender.com  -- then the bot wakes on each message.
# If WEBHOOK_URL is empty, the bot uses polling (best on your own computer / paid worker).
WEBHOOK_URL = os.environ.get("WEBHOOK_URL", "").rstrip("/")
PORT = int(os.environ.get("PORT", "10000"))
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
PKT = ZoneInfo("Asia/Karachi")
WARN_FILE = os.path.join(os.path.dirname(__file__), "warnings.json")

RULES = (
    "📋 *Group Rules - The English Pk*\n\n"
    "1️⃣ English only in this group. Practice English here.\n"
    "2️⃣ No spam, no links, no ads, no forwarded messages.\n"
    "3️⃣ Be polite. No bad words, no personal attacks.\n"
    "4️⃣ No personal chats - keep it about learning English.\n"
    "5️⃣ Admins can mute / remove anyone who breaks the rules.\n\n"
    "Commands: /help /word /quiz /lesson /rules"
)

DAILY_WORDS = [
    ("Sincere", "honest and true", "She gave a sincere apology."),
    ("Resilient", "able to recover quickly", "He is resilient and never gives up."),
    ("Empathy", "understanding others' feelings", "Show empathy to your friends."),
    ("Integrity", "being honest and strong in morals", "Integrity builds trust."),
    ("Generous", "willing to give and share", "He is generous with his time."),
    ("Humble", "not proud or arrogant", "Stay humble and keep learning."),
    ("Meticulous", "very careful and precise", "She is meticulous in her work."),
]

QUIZ = [
    {"q": "Choose the correct sentence:", "opts": ["She go to school.", "She goes to school.", "She going to school."], "a": 1},
    {"q": "What is the meaning of 'Generous'?", "opts": ["Selfish", "Willing to give", "Angry"], "a": 1},
    {"q": "Fill in: I ___ learning English.", "opts": ["am", "is", "are"], "a": 0},
    {"q": "Past tense of 'go'?", "opts": ["Goed", "Went", "Gone to"], "a": 1},
    {"q": "Which word is a verb?", "opts": ["Happy", "Quickly", "Run"], "a": 2},
]

BAD_WORDS = ["spam", "earn money", "click here", "free money", "crypto double"]
ALLOWED_DOMAINS = ["theenglishpk.com", "youtube.com", "youtu.be"]

# --- warn storage ---
def load_warns():
    try:
        with open(WARN_FILE) as f:
            return defaultdict(int, {k: int(v) for k, v in json.load(f).items()})
    except Exception:
        return defaultdict(int)

def save_warns(w):
    try:
        with open(WARN_FILE, "w") as f:
            json.dump(dict(w), f)
    except Exception as e:
        log.warning("warn save failed: %s", e)

warns = load_warns()
flood = defaultdict(lambda: deque(maxlen=10))
last_ai = {}  # user_id -> datetime of last AI reply (10 sec limit)

AI_SYSTEM = (
    "You are a friendly English teacher for The English Pk group in Pakistan. "
    "Students are beginners. Answer in simple, easy, British English only. "
    "Keep the answer short, 2-4 lines. "
    "If it is a vocabulary word, give its simple meaning and one example sentence. "
    "If it is grammar, explain simply and give one example. "
    "If it is not about learning English, reply: I can only help with English learning here. "
    "Try /word, /quiz or /lesson."
)

def _ask_gemini_sync(question: str) -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
    payload = json.dumps({
        "contents": [{"parts": [{"text": AI_SYSTEM + "\n\nStudent question: " + question}]}],
        "generationConfig": {"temperature": 0.4, "maxOutputTokens": 300},
    }).encode()
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode())
    return data["candidates"][0]["content"]["parts"][0]["text"].strip()

async def ask_ai(question: str) -> str:
    return await asyncio.to_thread(_ask_gemini_sync, question)

def ai_trigger(text: str, msg) -> str | None:
    """Return the question to answer, or None if bot should stay silent."""
    t = (text or "").strip()
    if not t or len(t) > 300:
        return None
    low = t.lower()
    if low.startswith("/ask"):
        q = t[4:].strip()
        return q if q else None
    if "theenglishpk_bot" in low or "@theenglishpk_bot" in low:
        q = re.sub(r"@theenglishpk_bot", "", t, flags=re.I).strip(" ?")
        return q if q else "Hello, how can I help you learn English?"
    if msg.reply_to_message and msg.reply_to_message.from_user and msg.reply_to_message.from_user.is_bot:
        return t
    if t.endswith("?"):
        return t
    for kw in ("meaning of", "what is", "what does", "how to say", "translate",
               "grammar", "vocabulary", "difference between", "correct sentence", "plural of"):
        if kw in low:
            return t
    return None

async def is_admin(update: Update, user_id: int) -> bool:
    try:
        m = await update.effective_chat.get_member(user_id)
        return m.status in ("administrator", "creator")
    except Exception:
        return False

async def add_warn(update: Update, context: ContextTypes.DEFAULT_TYPE, user_id: int, name: str, reason: str):
    key = f"{update.effective_chat.id}:{user_id}"
    warns[key] += 1
    save_warns(warns)
    n = warns[key]
    if n >= 3:
        try:
            until = datetime.now(PKT) + timedelta(hours=1)
            await update.effective_chat.restrict_member(
                user_id, ChatPermissions(can_send_messages=False), until_date=until)
            warns[key] = 0
            save_warns(warns)
            await update.effective_message.reply_text(
                f"🔇 {name} muted for 1 hour (3 warnings). Reason: {reason}")
        except Exception as e:
            await update.effective_message.reply_text(f"⚠️ {name} has 3 warnings. I could not mute (check my admin rights). {e}")
    else:
        await update.effective_message.reply_text(
            f"⚠️ Warning {n}/3 for {name}\nReason: {reason}\nNext warning = mute.")

# --- commands ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 Hello! I am the manager bot for *The English Pk* group.\n"
        "I welcome new members, share a daily word and quiz, keep the group clean, "
        "and answer your English questions.\n\n"
        "Ask me anything about English: just type your question, mention me, "
        "or use /ask. Try /help, /word, /quiz, /lesson, /rules", parse_mode=ParseMode.MARKDOWN)

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🤖 *Bot Commands*\n\n"
        "/ask <question> - Ask anything about English\n"
        "/word - Today's English word\n"
        "/quiz - Quick English quiz\n"
        "/lesson - Today's lesson link\n"
        "/rules - Group rules\n\n"
        "You can also just type a question in the group, mention @theenglishpk_bot, "
        "or reply to my message - I will answer.\n\n"
        "*Admins:* /warn, /mute, /unmute, /ban, /unban (reply to a message)",
        parse_mode=ParseMode.MARKDOWN)

async def ask_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = " ".join(context.args).strip() if context.args else ""
    if not q:
        await update.message.reply_text("Please ask like this: /ask What is the meaning of sincere?")
        return
    if not GEMINI_API_KEY:
        await update.message.reply_text("AI is not set up yet. Admin, please add GEMINI_API_KEY in Railway Variables.")
        return
    await update.message.chat.send_action("typing")
    try:
        ans = await ask_ai(q)
        await update.message.reply_text(ans)
    except Exception as e:
        log.warning("ask failed: %s", e)
        await update.message.reply_text("Sorry, I could not answer right now. Please try again in a minute.")

async def rules_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(RULES, parse_mode=ParseMode.MARKDOWN)

async def word_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    day = datetime.now(PKT).weekday()
    w, meaning, ex = DAILY_WORDS[day % len(DAILY_WORDS)]
    await update.message.reply_text(
        f"📖 *Word of the Day: {w}*\n\nMeaning: {meaning}\nExample: _{ex}_",
        parse_mode=ParseMode.MARKDOWN)

async def lesson_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📚 Today's lesson:\nhttps://theenglishpk.com/\n\nLearn step by step, every day.",
        parse_mode=ParseMode.MARKDOWN)

async def quiz_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = random.choice(QUIZ)
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    kb = [[InlineKeyboardButton(o, callback_data=f"quiz:{i}:{q['a']}")] for i, o in enumerate(q["opts"])]
    await update.message.reply_text(f"❓ *Quiz*\n\n{q['q']}",
        reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.MARKDOWN)

async def quiz_answer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    _, picked, correct = query.data.split(":")
    if picked == correct:
        await query.edit_message_text("✅ Correct! Well done! 🎉")
    else:
        await query.edit_message_text("❌ Wrong answer. Try again with /quiz")

async def welcome(update: Update, context: ContextTypes.DEFAULT_TYPE):
    for member in update.message.new_chat_members:
        if member.is_bot:
            continue
        name = member.first_name or "friend"
        await update.message.reply_text(
            f"👋 Welcome, {name}!\nWelcome to *The English Pk* group. Learn English every day.\n\n{RULES}",
            parse_mode=ParseMode.MARKDOWN)

# --- moderation + AI reply (groups only) ---
async def moderate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    if not msg or not msg.text or msg.from_user is None:
        return
    if update.effective_chat.type not in ("group", "supergroup"):
        return
    user = msg.from_user
    text = msg.text or ""
    low = text.lower()
    name = user.first_name or "member"
    admin = await is_admin(update, user.id)

    if not admin:
        # flood: 6 messages in 10 seconds
        now = datetime.now(PKT)
        dq = flood[user.id]
        dq.append(now)
        recent = [t for t in dq if (now - t).total_seconds() < 10]
        if len(recent) >= 6:
            try: await msg.delete()
            except Exception: pass
            await add_warn(update, context, user.id, name, "sending too many messages too fast")
            flood[user.id].clear()
            return

        # links from non-admins
        if re.search(r"https?://|www\.|t\.me/", low):
            if not any(d in low for d in ALLOWED_DOMAINS):
                try: await msg.delete()
                except Exception: pass
                await add_warn(update, context, user.id, name, "sending links is not allowed")
                return

        # bad words / spam phrases
        if any(b in low for b in BAD_WORDS):
            try: await msg.delete()
            except Exception: pass
            await add_warn(update, context, user.id, name, "spam / bad words")
            return

    # AI reply: EVERY message gets a reply (Muhammad's choice, 2026-12-02)
    # - If it is a question / English topic -> AI answers it
    # - Otherwise -> bot asks in English what help is needed
    q = ai_trigger(text, msg)
    now = datetime.now(PKT)
    if user.id in last_ai and (now - last_ai[user.id]).total_seconds() < 10:
        return
    last_ai[user.id] = now
    if not q:
        await msg.reply_text(
            "Welcome back to The English Pk!\n\n"
            f"Hello {name}! What help can I do for you related to English?\n"
            "You can ask me vocabulary, grammar, a quiz, or the meaning of a word.\n"
            "Just ask me, or try /word, /quiz, /lesson.")
        return
    if not GEMINI_API_KEY:
        await msg.reply_text("AI is not set up yet. Admin, please add GEMINI_API_KEY in Railway Variables.")
        return
    try:
        await msg.chat.send_action("typing")
        ans = await ask_ai(q)
        await msg.reply_text(ans)
    except Exception as e:
        log.warning("AI reply failed: %s", e)
        await msg.reply_text("Sorry, I could not answer right now. Please try again in a minute.")

# --- admin commands (reply to a message) ---
async def _target(update: Update):
    if update.message.reply_to_message and update.message.reply_to_message.from_user:
        u = update.message.reply_to_message.from_user
        return u.id, u.first_name or "member"
    return None, None

async def warn_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_admin(update, update.effective_user.id):
        return
    tid, name = await _target(update)
    if not tid:
        await update.message.reply_text("Reply to a message to warn that person. Example: reply + /warn")
        return
    await add_warn(update, context, tid, name, "warned by admin")

async def mute_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_admin(update, update.effective_user.id):
        return
    tid, name = await _target(update)
    if not tid:
        await update.message.reply_text("Reply to a message to mute that person.")
        return
    until = datetime.now(PKT) + timedelta(hours=1)
    await update.effective_chat.restrict_member(tid, ChatPermissions(can_send_messages=False), until_date=until)
    await update.message.reply_text(f"🔇 {name} muted for 1 hour.")

async def unmute_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_admin(update, update.effective_user.id):
        return
    tid, name = await _target(update)
    if not tid:
        await update.message.reply_text("Reply to a message to unmute that person.")
        return
    await update.effective_chat.restrict_member(tid, ChatPermissions(can_send_messages=True, can_send_media_messages=True, can_send_other_messages=True, can_add_web_page_previews=True))
    await update.message.reply_text(f"🔊 {name} unmuted.")

async def ban_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_admin(update, update.effective_user.id):
        return
    tid, name = await _target(update)
    if not tid:
        await update.message.reply_text("Reply to a message to ban that person.")
        return
    await update.effective_chat.ban_member(tid)
    await update.message.reply_text(f"🚫 {name} removed from the group.")

async def unban_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_admin(update, update.effective_user.id):
        return
    tid, name = await _target(update)
    if not tid:
        await update.message.reply_text("Reply to a message to unban that person.")
        return
    await update.effective_chat.unban_member(tid)
    await update.message.reply_text(f"✅ {name} unbanned.")

async def daily_word_job(context: ContextTypes.DEFAULT_TYPE):
    if not GROUP_CHAT_ID:
        return
    day = datetime.now(PKT).weekday()
    w, meaning, ex = DAILY_WORDS[day % len(DAILY_WORDS)]
    try:
        await context.bot.send_message(int(GROUP_CHAT_ID),
            f"📖 *Word of the Day: {w}*\n\nMeaning: {meaning}\nExample: _{ex}_\n\nPractice it in a sentence below 👇",
            parse_mode=ParseMode.MARKDOWN)
    except Exception as e:
        log.warning("daily word failed: %s", e)

def main():
    if not TOKEN:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN env var first. See README.md")
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("rules", rules_cmd))
    app.add_handler(CommandHandler("ask", ask_cmd))
    app.add_handler(CommandHandler("word", word_cmd))
    app.add_handler(CommandHandler("quiz", quiz_cmd))
    app.add_handler(CommandHandler("lesson", lesson_cmd))
    app.add_handler(CommandHandler("warn", warn_cmd))
    app.add_handler(CommandHandler("mute", mute_cmd))
    app.add_handler(CommandHandler("unmute", unmute_cmd))
    app.add_handler(CommandHandler("ban", ban_cmd))
    app.add_handler(CommandHandler("unban", unban_cmd))
    app.add_handler(CallbackQueryHandler(quiz_answer, pattern=r"^quiz:"))
    app.add_handler(MessageHandler(filters.StatusUpdate.NEW_CHAT_MEMBERS, welcome))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND & filters.ChatType.GROUPS, moderate))
    if GROUP_CHAT_ID and app.job_queue:
        app.job_queue.run_daily(daily_word_job, time=dtime(hour=9, minute=0, tzinfo=PKT), name="daily-word")
        log.info("Daily word scheduled 9:00 AM PKT for %s", GROUP_CHAT_ID)
    log.info("Bot running... add it to your group as Admin.")
    if WEBHOOK_URL:
        log.info("Webhook mode: %s", WEBHOOK_URL)
        app.run_webhook(listen="0.0.0.0", port=PORT, webhook_url=WEBHOOK_URL,
                        url_path=TOKEN, secret_token=None)
    else:
        app.run_polling()

if __name__ == "__main__":
    main()
