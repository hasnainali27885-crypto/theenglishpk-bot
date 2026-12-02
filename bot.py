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
    ("Brave", "not afraid, courageous", "She is brave and speaks English every day."),
    ("Patient", "able to wait calmly", "Be patient and keep practising."),
    ("Honest", "truthful, not lying", "Always be honest with your teacher."),
    ("Curious", "wanting to learn new things", "Curious students learn fast."),
    ("Confident", "believing in yourself", "Speak with confidence."),
    ("Creative", "using imagination to make new ideas", "She has a creative mind."),
    ("Grateful", "thankful for something", "I am grateful for my teacher."),
]

QUIZ = [
    {"q": "Choose the correct sentence:", "opts": ["She go to school.", "She goes to school.", "She going to school."], "a": 1,
     "explain": "She is third person singular (he / she / it), so the verb takes -s / -es. Correct: She goes to school."},
    {"q": "What is the meaning of 'Generous'?", "opts": ["Selfish", "Willing to give", "Angry"], "a": 1,
     "explain": "Generous means willing to give and share. Selfish is the opposite."},
    {"q": "Fill in: I ___ learning English.", "opts": ["am", "is", "are"], "a": 0,
     "explain": "With 'I' we always use 'am'. Correct: I am learning English."},
    {"q": "Past tense of 'go'?", "opts": ["Goed", "Went", "Gone to"], "a": 1,
     "explain": "'Go' is irregular. Its past tense is 'went', not 'goed'."},
    {"q": "Which word is a verb?", "opts": ["Happy", "Quickly", "Run"], "a": 2,
     "explain": "'Run' is an action, so it is a verb. 'Happy' is an adjective, 'Quickly' is an adverb."},
    {"q": "Choose the correct sentence:", "opts": ["They is happy.", "They are happy.", "They am happy."], "a": 1,
     "explain": "With 'they' we use 'are'. Correct: They are happy."},
    {"q": "What is the opposite of 'Brave'?", "opts": ["Fearless", "Coward", "Strong"], "a": 1,
     "explain": "Brave means not afraid. Its opposite is coward - a person who is afraid."},
    {"q": "Fill in: She ___ a book every day.", "opts": ["read", "reads", "reading"], "a": 1,
     "explain": "She is third person singular, so the verb takes -s. Correct: She reads a book every day."},
]

# Social links - ONLY put real links here. Unknown ones stay empty and are hidden.
# YouTube is known: https://www.youtube.com/@theenglishpk
# Facebook / Instagram / TikTok / LinkedIn / Pinterest: ask Muhammad for the real links,
# do NOT guess them - an empty value means that link is not shown.
SOCIAL_LINKS = {
    "Website": "https://theenglishpk.com/",
    "YouTube": "https://www.youtube.com/@theenglishpk",
    "Facebook": "",
    "Instagram": "",
    "TikTok": "",
    "LinkedIn": "",
    "Pinterest": "",
}

last_word = {}  # chat_id -> last word index shown (avoid immediate repeat)
last_quiz = {}  # chat_id -> last quiz index shown
last_grammar = {}
last_idiom = {}
last_ielts = {}

CAPABILITIES_TEXT = (
    "I can help you with:\n"
    "📖 Vocabulary - /word (Beginner to Advanced words)\n"
    "✏️ Grammar - /grammar (Beginner, Intermediate, Advanced)\n"
    "🎯 IELTS - /ielts (Beginner, Intermediate, Advanced)\n"
    "❓ Quiz - /quiz (English quiz with explanation)\n"
    "📚 Lesson - /lesson (today's lesson + live class)\n"
    "Just ask me any English question, or tap a command above."
)

GRAMMAR_LEVELS = {
    "Beginner": [
        ("Present Simple", "Use for daily habits. I eat. She eats. Add -s with he/she/it.", "I speak English every day. She speaks English every day."),
        ("Past Simple", "Use for finished past. Add -ed, or use went, saw, ate.", "I went to school yesterday. She watched a movie."),
        ("Articles a / an / the", "Use 'a' before consonant, 'an' before vowel, 'the' for a specific thing.", "a book, an apple, the book on the table."),
        ("Pronouns", "I, you, he, she, it, we, they. Use 'he' for a man, 'she' for a woman.", "He is my friend. She is my teacher."),
        ("Plurals", "Add -s or -es. book-books, watch-watches, baby-babies.", "I have two books and three watches."),
        ("Prepositions in / on / at", "in a city, on a table, at 9 o'clock.", "I live in Lahore. The book is on the table. Class starts at 9 o'clock."),
    ],
    "Intermediate": [
        ("Present Perfect", "Use have/has + past participle for experience. I have visited Lahore.", "I have learned English for 2 years. She has finished her work."),
        ("Past Continuous", "Use was/were + -ing for an action in progress in the past.", "I was studying at 9 o'clock. They were playing football."),
        ("Comparatives", "Add -er / more. big-bigger, beautiful-more beautiful.", "This book is bigger than that book. She is more beautiful than her sister."),
        ("Modal Verbs", "can, could, should, must. Use for ability, advice, duty.", "You should practise daily. You must respect your teacher."),
        ("Conditionals Type 1", "If + present, will + verb. For real future.", "If you study, you will pass. If it rains, we will stay at home."),
        ("Passive Voice", "Use be + past participle when the action matters, not who did it.", "English is spoken here. The book was written in 2020."),
    ],
    "Advanced": [
        ("Conditionals Type 2 & 3", "Type 2: If + past, would + verb (unreal present). Type 3: If + had + past participle, would have + past participle (unreal past).", "If I had money, I would travel. If I had studied, I would have passed."),
        ("Reported Speech", "Change tense back. He said, 'I am happy' -> He said he was happy.", "She said she was learning English. He told me he had finished."),
        ("Relative Clauses", "Use who, which, that, whose to join sentences.", "This is the teacher who taught me. This is the book that I read."),
        ("Perfect Tenses", "Present perfect continuous: have been + -ing. Past perfect: had + past participle.", "I have been learning for 2 years. She had finished before I arrived."),
        ("Advanced Linking Words", "Furthermore, Nevertheless, Consequently, In contrast, On the other hand.", "Furthermore, practice improves speaking. Nevertheless, many students give up."),
        ("Inversion & Emphasis", "Use Never, Rarely, Not only at the start for emphasis.", "Never have I seen such a beautiful place. Not only did he pass, he topped."),
    ],
}

IELTS_LEVELS = {
    "Beginner": [
        ("Basic IELTS Vocabulary", "Learn 10 new words daily. Start with common words: important, beautiful, difficult.", "Important means zaroori. Example: English is important."),
        ("Simple Sentences", "Write short, correct sentences. Subject + verb + object.", "I like English. She reads a book every day."),
        ("Listening Basics", "Listen to slow English daily. Write 3 words you hear.", "Listen, pause, repeat. Write the new words in your notebook."),
        ("Speaking Part 1", "Answer in 2-3 sentences. Give a reason.", "Q: Do you like reading? A: Yes, I like reading because it improves my English."),
    ],
    "Intermediate": [
        ("Band 6-7 Vocabulary", "Use significant, furthermore, consequently, acquire.", "Furthermore, reading improves vocabulary."),
        ("Writing Task 1", "Describe a graph in 150 words. Introduction, overview, main points.", "The graph shows an increase from 2020 to 2025."),
        ("Writing Task 2 - Essay", "Plan 5 minutes. Introduction, 2 body paragraphs, conclusion. 250 words.", "In my opinion, learning English is important because..."),
        ("Reading Strategies", "Skim first, then scan. 20 minutes per passage.", "Read the questions first, then find the answers in the passage."),
    ],
    "Advanced": [
        ("Band 7-8 Vocabulary", "Use controversial, phenomenon, fluctuate, nevertheless.", "Nevertheless, many students fail because they do not practise."),
        ("Writing Task 2 - Advanced", "Use complex sentences, linking words, and a clear opinion.", "While some people believe..., others argue that... In conclusion..."),
        ("Speaking Part 2 & 3", "Speak 1-2 minutes on a topic. Give examples, use past, present, future.", "I would like to talk about a teacher who changed my life..."),
        ("Listening Advanced", "Listen for synonyms, not the same words. Check spelling.", "The speaker says 'a significant rise' - the answer is 'increase'."),
    ],
}

GRAMMAR_BRANCHES = {
    "Parts of Speech": [
        ("Noun - Proper", "Khaas naam. Lahore, Hasnain, Pakistan.", "I am from Lahore. My name is Hasnain."),
        ("Noun - Common", "Aam naam. boy, book, city.", "The boy reads a book."),
        ("Noun - Collective", "Group ka naam. team, family, class.", "My family is big. Our team won."),
        ("Noun - Abstract", "Jo dikhai na de. happiness, love, honesty.", "Honesty is the best policy."),
        ("Verb - Main", "Asal kaam. eat, go, speak.", "I eat food. She speaks English."),
        ("Verb - Helping", "Madad karne wala. am, is, are, have, will.", "I am learning. She has finished."),
        ("Verb - Regular / Irregular", "Regular: play-played. Irregular: go-went.", "I played yesterday. I went to school."),
        ("Pronoun - Personal", "I, you, he, she, we, they.", "He is my friend. She is my teacher."),
        ("Pronoun - Possessive", "my, your, his, her, our, their.", "This is my book. That is his car."),
        ("Adjective - Descriptive", "Khaasiyat. good, big, beautiful.", "She is a good teacher. It is a big house."),
    ],
    "Tenses": [
        ("Present Simple", "Rozana ki aadat. I speak. She speaks.", "I use my laptop every day."),
        ("Present Continuous", "Abhi ho raha hai. am/is/are + -ing.", "I am sitting on the sofa now."),
        ("Present Perfect", "have/has + past participle. Experience.", "I have learned English for 2 years."),
        ("Past Simple", "Guzra hua kaam. went, saw, ate.", "I slept yesterday. She watched a movie."),
        ("Past Continuous", "was/were + -ing. Past mein jaari kaam.", "I was studying at 9 o'clock."),
        ("Future Simple", "will + verb. Aane wala kaam.", "I will learn English. She will come tomorrow."),
    ],
    "Sentence Types": [
        ("Affirmative", "Haan wala jumla.", "I am happy. She speaks English."),
        ("Negative", "Nahi wala jumla. not lagta hai.", "I am not happy. She does not speak Urdu."),
        ("Interrogative", "Sawal wala jumla.", "Are you happy? Do you speak English?"),
        ("Imperative", "Hukam wala jumla.", "Sit down. Please open the book."),
        ("Simple Sentence", "Aik hissa.", "I speak English."),
        ("Compound Sentence", "Do hisse and/but se.", "I speak English and I learn daily."),
    ],
    "Voice & Narration": [
        ("Active Voice", "Main kaam karta hun.", "I write a book."),
        ("Passive Voice", "Kaam mujh par hota hai.", "A book is written by me."),
        ("Direct Speech", "Uske apne alfaz.", "He said, 'I am happy.'"),
        ("Indirect Speech", "Apne alfaz mein.", "He said that he was happy."),
    ],
}

IELTS_WORDS = [
    ("Significant", "important, large", "There was a significant improvement in his score."),
    ("Furthermore", "in addition, moreover", "Furthermore, practice improves your speaking."),
    ("Nevertheless", "however, despite that", "It was difficult; nevertheless, she passed."),
    ("Consequently", "as a result", "He practised daily; consequently, his band improved."),
    ("Fluctuate", "to go up and down", "Prices fluctuate every year."),
    ("Controversial", "causing disagreement", "This is a controversial topic in IELTS Writing."),
    ("Phenomenon", "something that happens, a fact", "Climate change is a global phenomenon."),
    ("Acquire", "to get, to learn", "You can acquire new vocabulary by reading."),
]

IELTS_TIPS = {
    "Listening": "Listening: Listen for keywords, not every word. Read the questions BEFORE the audio starts. Write answers quickly, check spelling at the end.",
    "Reading": "Reading: Skim first for the main idea, then scan for answers. Do not spend more than 20 minutes on one passage. True / False / Not Given - read carefully.",
    "Writing": "Writing Task 2: Plan for 5 minutes. Introduction, 2 body paragraphs, conclusion. Use linking words: Firstly, Furthermore, Nevertheless, In conclusion. Minimum 250 words.",
    "Speaking": "Speaking: Speak fluently, do not stop for a long time. Give reasons and examples. Part 2: speak for 1-2 minutes, use past, present and future.",
}

IELTS_QUIZ = [
    {"q": "IELTS: Choose the correct sentence:", "opts": ["The graph show an increase.", "The graph shows an increase.", "The graph showing an increase."], "a": 1,
     "explain": "The graph is singular, so use 'shows'. Correct: The graph shows an increase."},
    {"q": "IELTS Writing: Which linking word means 'in addition'?", "opts": ["However", "Furthermore", "Nevertheless"], "a": 1,
     "explain": "Furthermore means in addition. However and Nevertheless mean 'but'."},
    {"q": "IELTS: What is the past tense of 'write'?", "opts": ["Writed", "Wrote", "Written"], "a": 1,
     "explain": "Past tense of write is wrote. Written is the past participle."},
]

GRAMMAR_TIPS = [
    ("Use 'a' / 'an' correctly", "Use 'a' before a consonant sound: a book. Use 'an' before a vowel sound: an apple."),
    ("He / She / It + -s", "With he, she, it, add -s to the verb. He speaks. She reads. It works."),
    ("Past tense: yesterday", "Use past tense with yesterday, last week, ago. I went to school yesterday."),
    ("'Much' vs 'Many'", "Use 'much' for uncountable: much water. Use 'many' for countable: many books."),
    ("Capital letter", "Start every sentence with a capital letter. Always write 'I' in capital."),
    ("'There is' vs 'There are'", "There is a book. There are many books."),
    ("Use 'am / is / are' correctly", "I am happy. He is happy. They are happy."),
]

IDIOMS = [
    ("Break the ice", "To start a conversation. Example: He told a joke to break the ice."),
    ("Learn by heart", "To memorise something. Example: Learn this poem by heart."),
    ("Piece of cake", "Something very easy. Example: This quiz is a piece of cake."),
    ("Once in a blue moon", "Very rarely. Example: I eat fast food once in a blue moon."),
    ("Hit the books", "To start studying. Example: It is exam time, hit the books!"),
    ("Under the weather", "Feeling sick. Example: I am under the weather today."),
    ("The best of both worlds", "The advantages of two things. Example: This course gives you the best of both worlds."),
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

HELP_TEXT = (
    "🤖 *Bot Commands*\n\n"
    "/ask <question> - Ask anything about English\n"
    "/word - See the full word list, tap a word for its meaning\n"
    "/words - Full vocabulary list\n"
    "/grammar - Grammar Beginner to Advanced, tap a level and topic\n"
    "/quiz - See the full quiz list, tap one to start\n"
    "/ielts - IELTS Beginner to Advanced, vocabulary, quiz and tips\n"
    "/lesson - Today's lesson + all The English Pk links\n"
    "/rules - Group rules\n\n"
    "You can also just type a question in the group, mention @theenglishpk_bot, "
    "or reply to my message - I will answer.\n\n"
    "*Admins:* /warn, /mute, /unmute, /ban, /unban (reply to a message)"
)

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(HELP_TEXT, parse_mode=ParseMode.MARKDOWN)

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

async def grammar_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    kb = [[InlineKeyboardButton(f"✏️ {level} Grammar", callback_data=f"grammar:{level}")]
          for level in ("Beginner", "Intermediate", "Advanced")]
    kb.append([InlineKeyboardButton("📚 Grammar Types & Branches", callback_data="grammar_branches:all")])
    await update.message.reply_text(
        "✏️ *Grammar - Beginner to Advanced*\n\nTap your level, or tap Types & Branches for all sub-types with examples:",
        reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.MARKDOWN)

async def ielts_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    kb = [
        [InlineKeyboardButton("🎯 Beginner IELTS", callback_data="ielts_level:Beginner")],
        [InlineKeyboardButton("🎯 Intermediate IELTS", callback_data="ielts_level:Intermediate")],
        [InlineKeyboardButton("🎯 Advanced IELTS", callback_data="ielts_level:Advanced")],
        [InlineKeyboardButton("📖 IELTS Vocabulary", callback_data="ielts:vocab")],
        [InlineKeyboardButton("❓ IELTS Quiz", callback_data="ielts:quiz")],
        [InlineKeyboardButton("🎧 Listening Tip", callback_data="ielts:Listening")],
        [InlineKeyboardButton("📖 Reading Tip", callback_data="ielts:Reading")],
        [InlineKeyboardButton("✏️ Writing Tip", callback_data="ielts:Writing")],
        [InlineKeyboardButton("🗣️ Speaking Tip", callback_data="ielts:Speaking")],
    ]
    await update.message.reply_text(
        "🎯 *IELTS - Beginner to Advanced*\n\nTap your level, or a topic below:",
        reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.MARKDOWN)

async def rules_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(RULES, parse_mode=ParseMode.MARKDOWN)

async def word_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Full list, tap a word to see its meaning - never the same single word only
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    kb = []
    row = []
    for i, (w, _, _) in enumerate(DAILY_WORDS):
        row.append(InlineKeyboardButton(w, callback_data=f"word:{i}"))
        if len(row) == 2:
            kb.append(row); row = []
    if row:
        kb.append(row)
    await update.message.reply_text(
        "📖 *Vocabulary List - tap a word:*\n\nTap any word below to see its meaning and example.",
        reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.MARKDOWN)

async def words_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await word_cmd(update, context)

def _pick_new(last_dict, chat_id, n):
    choices = [i for i in range(n) if last_dict.get(chat_id) != i]
    pick = random.choice(choices)
    last_dict[chat_id] = pick
    return pick

async def lesson_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    lines = ["📚 *Today's lesson - The English Pk*\n", "Learn step by step, every day.\n",
             "📚 Live Classes on Google Meet (Paid):\n"
             "Beginner / Basic: Rs. 3,000\nIntermediate: Rs. 4,000\nAdvanced: Rs. 5,000\n"
             "Contact the admin to join.\n"]
    for name, url in SOCIAL_LINKS.items():
        if url:
            lines.append(f"{name}: {url}")
    lines.append("\nAsk me anything about English, or try /word, /quiz, /help.")
    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.MARKDOWN)

async def quiz_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Full quiz list, tap one to start - each tap starts a different quiz
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    kb = [[InlineKeyboardButton(f"Quiz {i+1}: {q['q'][:40]}", callback_data=f"quiz_start:{i}")]
          for i, q in enumerate(QUIZ)]
    kb.append([InlineKeyboardButton("🎲 Random Quiz", callback_data="quiz_start:random")])
    await update.message.reply_text(
        "❓ *Quiz List - tap one to start:*",
        reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.MARKDOWN)

async def _send_quiz(message, chat_id, qi):
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    q = QUIZ[qi]
    last_quiz[chat_id] = qi
    kb = [[InlineKeyboardButton(o, callback_data=f"quiz:{i}:{q['a']}:{qi}")] for i, o in enumerate(q["opts"])]
    await message.reply_text(f"❓ *Quiz {qi+1}*\n\n{q['q']}",
        reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.MARKDOWN)

async def quiz_answer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    if data.startswith("grammar_branches:"):
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup
        kb = [[InlineKeyboardButton(k, callback_data=f"grammar_branch:{k}")]
              for k in GRAMMAR_BRANCHES.keys()]
        await query.edit_message_text(
            "📚 *Grammar Types & Branches - tap one:*",
            reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.MARKDOWN)
        return
    if data.startswith("grammar_branch:"):
        key = data.split(":", 1)[1]
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup
        items = GRAMMAR_BRANCHES.get(key, [])
        kb = [[InlineKeyboardButton(t, callback_data=f"grammar_branch_topic:{key}:{i}")]
              for i, (t, _, _) in enumerate(items)]
        await query.edit_message_text(
            f"📚 *{key} - tap a sub-type for example:*",
            reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.MARKDOWN)
        return
    if data.startswith("grammar_branch_topic:"):
        _, key, idx = data.split(":")
        t, exp, ex = GRAMMAR_BRANCHES[key][int(idx)]
        await query.edit_message_text(
            f"📚 *{t}*\n\n{exp}\nExample: _{ex}_\n\nTap /grammar for more.",
            parse_mode=ParseMode.MARKDOWN)
        return
    if data.startswith("grammar:"):
        level = data.split(":", 1)[1]
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup
        topics = GRAMMAR_LEVELS.get(level, [])
        kb = [[InlineKeyboardButton(t, callback_data=f"grammar_topic:{level}:{i}")]
              for i, (t, _, _) in enumerate(topics)]
        await query.edit_message_text(
            f"✏️ *{level} Grammar - tap a topic:*",
            reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.MARKDOWN)
        return
    if data.startswith("grammar_topic:"):
        _, level, idx = data.split(":")
        t, exp, ex = GRAMMAR_LEVELS[level][int(idx)]
        await query.edit_message_text(
            f"✏️ *{level} Grammar: {t}*\n\n{exp}\nExample: _{ex}_\n\nTap /grammar for more topics.",
            parse_mode=ParseMode.MARKDOWN)
        return
    if data.startswith("ielts_level:"):
        level = data.split(":", 1)[1]
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup
        topics = IELTS_LEVELS.get(level, [])
        kb = [[InlineKeyboardButton(t, callback_data=f"ielts_topic:{level}:{i}")]
              for i, (t, _, _) in enumerate(topics)]
        await query.edit_message_text(
            f"🎯 *{level} IELTS - tap a topic:*",
            reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.MARKDOWN)
        return
    if data.startswith("ielts_topic:"):
        _, level, idx = data.split(":")
        t, exp, ex = IELTS_LEVELS[level][int(idx)]
        await query.edit_message_text(
            f"🎯 *{level} IELTS: {t}*\n\n{exp}\nExample: _{ex}_\n\nTap /ielts for more topics.",
            parse_mode=ParseMode.MARKDOWN)
        return
    if data.startswith("ielts:"):
        part = data.split(":", 1)[1]
        if part == "vocab":
            lines = ["📖 *IELTS Vocabulary:*\n"]
            for w, m, ex in IELTS_WORDS:
                lines.append(f"• *{w}* - {m}\n  _{ex}_")
            lines.append("\nAsk me the meaning of any word, or try /ask.")
            await query.edit_message_text("\n".join(lines), parse_mode=ParseMode.MARKDOWN)
            return
        if part == "quiz":
            from telegram import InlineKeyboardButton, InlineKeyboardMarkup
            q = IELTS_QUIZ[0]
            kb = [[InlineKeyboardButton(o, callback_data=f"ieltsq:{i}:{q['a']}:0")] for i, o in enumerate(q["opts"])]
            await query.edit_message_text(f"❓ *IELTS Quiz 1*\n\n{q['q']}",
                reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.MARKDOWN)
            return
        if part in IELTS_TIPS:
            await query.edit_message_text(f"🎯 *IELTS {part}*\n\n{IELTS_TIPS[part]}",
                parse_mode=ParseMode.MARKDOWN)
            return
        return
    if data.startswith("ieltsq:"):
        _, picked, correct, qi = data.split(":")
        qi = int(qi); correct = int(correct); picked = int(picked)
        q = IELTS_QUIZ[qi]
        if picked == correct:
            await query.edit_message_text(
                f"✅ Correct! Well done! 🎉\n\nCorrect answer: {q['opts'][correct]}\n{q.get('explain','')}\n\nTap /ielts for more.")
        else:
            await query.edit_message_text(
                f"❌ Wrong answer.\n\nYour answer: {q['opts'][picked]}\n"
                f"Correct answer: {q['opts'][correct]}\n\nLearn it: {q.get('explain','')}\n\nTap /ielts to try again.")
        return
    if data.startswith("word:"):
        i = int(data.split(":")[1])
        w, meaning, ex = DAILY_WORDS[i]
        last_word[query.message.chat_id] = i
        await query.edit_message_text(
            f"📖 *{w}*\n\nMeaning: {meaning}\nExample: _{ex}_\n\nTap /word to see the full list again.",
            parse_mode=ParseMode.MARKDOWN)
        return
    if data.startswith("quiz_start:"):
        part = data.split(":")[1]
        if part == "random":
            qi = _pick_new(last_quiz, query.message.chat_id, len(QUIZ))
        else:
            qi = int(part)
        # send as a new message (cannot edit list into a quiz cleanly)
        await _send_quiz(query.message, query.message.chat_id, qi)
        return
    # quiz:<picked>:<correct>:<qi>
    _, picked, correct, qi = data.split(":")
    qi = int(qi); correct = int(correct); picked = int(picked)
    q = QUIZ[qi]
    correct_text = q["opts"][correct]
    explain = q.get("explain", "")
    if picked == correct:
        await query.edit_message_text(
            f"✅ Correct! Well done! 🎉\n\nCorrect answer: {correct_text}\n{explain}\n\nTap /quiz for the next one.")
    else:
        your_text = q["opts"][picked]
        await query.edit_message_text(
            f"❌ Wrong answer.\n\nYour answer: {your_text}\n"
            f"Correct answer: {correct_text}\n\n"
            f"Learn it: {explain}\n\nTry again with /quiz.")

async def welcome(update: Update, context: ContextTypes.DEFAULT_TYPE):
    for member in update.message.new_chat_members:
        if member.is_bot:
            continue
        name = member.first_name or "friend"
        await update.message.reply_text(
            f"👋 Welcome, {name}!\nWelcome to *The English Pk* group. Learn English every day.\n\n"
            "📚 *Live Classes on Google Meet (Paid):*\n"
            "Beginner / Basic: Rs. 3,000\n"
            "Intermediate: Rs. 4,000\n"
            "Advanced: Rs. 5,000\n"
            "Contact the admin to join the live class.\n\n"
            f"{RULES}",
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

    # Plain "help" (without /) also shows the help list - /help was not replying for some users
    if low.strip() in ("help", "help me", "help please", "madad"):
        await msg.reply_text(HELP_TEXT, parse_mode=ParseMode.MARKDOWN)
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
            f"Hello {name}! What help can I do for you related to English?\n\n"
            "I can help you with:\n"
            "📖 Vocabulary - /word (Beginner to Advanced)\n"
            "✏️ Grammar - /grammar (Beginner, Intermediate, Advanced)\n"
            "🎯 IELTS - /ielts (Beginner, Intermediate, Advanced)\n"
            "❓ Quiz - /quiz\n"
            "📚 Lesson - /lesson\n\n"
            "Just ask me, or tap a command above.")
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
    i = _pick_new(last_word, int(GROUP_CHAT_ID), len(DAILY_WORDS))
    w, meaning, ex = DAILY_WORDS[i]
    try:
        await context.bot.send_message(int(GROUP_CHAT_ID),
            f"📖 *Word of the Day: {w}*\n\nMeaning: {meaning}\nExample: _{ex}_\n\nPractice it in a sentence below 👇",
            parse_mode=ParseMode.MARKDOWN)
    except Exception as e:
        log.warning("daily word failed: %s", e)

async def daily_grammar_job(context: ContextTypes.DEFAULT_TYPE):
    if not GROUP_CHAT_ID:
        return
    i = _pick_new(last_grammar, int(GROUP_CHAT_ID), len(GRAMMAR_TIPS))
    title, tip = GRAMMAR_TIPS[i]
    try:
        await context.bot.send_message(int(GROUP_CHAT_ID),
            f"✏️ *Grammar Tip: {title}*\n\n{tip}\n\nTry it in a sentence below 👇",
            parse_mode=ParseMode.MARKDOWN)
    except Exception as e:
        log.warning("daily grammar failed: %s", e)

async def daily_quiz_job(context: ContextTypes.DEFAULT_TYPE):
    if not GROUP_CHAT_ID:
        return
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    qi = _pick_new(last_quiz, int(GROUP_CHAT_ID), len(QUIZ))
    q = QUIZ[qi]
    kb = [[InlineKeyboardButton(o, callback_data=f"quiz:{i}:{q['a']}:{qi}")] for i, o in enumerate(q["opts"])]
    try:
        await context.bot.send_message(int(GROUP_CHAT_ID),
            f"❓ *Daily Quiz {qi+1}*\n\n{q['q']}\nTap the correct answer:",
            reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.MARKDOWN)
    except Exception as e:
        log.warning("daily quiz failed: %s", e)

async def daily_idiom_job(context: ContextTypes.DEFAULT_TYPE):
    if not GROUP_CHAT_ID:
        return
    i = _pick_new(last_idiom, int(GROUP_CHAT_ID), len(IDIOMS))
    phrase, meaning = IDIOMS[i]
    try:
        await context.bot.send_message(int(GROUP_CHAT_ID),
            f"💡 *Idiom of the Day: {phrase}*\n\n{meaning}",
            parse_mode=ParseMode.MARKDOWN)
    except Exception as e:
        log.warning("daily idiom failed: %s", e)

async def daily_ielts_job(context: ContextTypes.DEFAULT_TYPE):
    if not GROUP_CHAT_ID:
        return
    i = _pick_new(last_ielts, int(GROUP_CHAT_ID), len(IELTS_WORDS))
    w, meaning, ex = IELTS_WORDS[i]
    try:
        await context.bot.send_message(int(GROUP_CHAT_ID),
            f"🎯 *IELTS Word of the Day: {w}*\n\nMeaning: {meaning}\nExample: _{ex}_\n\nTap /ielts for vocabulary, quiz and tips.",
            parse_mode=ParseMode.MARKDOWN)
    except Exception as e:
        log.warning("daily ielts failed: %s", e)

async def daily_lesson_job(context: ContextTypes.DEFAULT_TYPE):
    if not GROUP_CHAT_ID:
        return
    lines = ["📚 *Today's Lesson - The English Pk*\n", "Learn step by step, every day.\n",
             "📚 Live Classes on Google Meet (Paid):\n"
             "Beginner / Basic: Rs. 3,000\nIntermediate: Rs. 4,000\nAdvanced: Rs. 5,000\n"
             "Contact the admin to join.\n"]
    for name, url in SOCIAL_LINKS.items():
        if url:
            lines.append(f"{name}: {url}")
    try:
        await context.bot.send_message(int(GROUP_CHAT_ID), "\n".join(lines), parse_mode=ParseMode.MARKDOWN)
    except Exception as e:
        log.warning("daily lesson failed: %s", e)

def main():
    if not TOKEN:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN env var first. See README.md")
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("rules", rules_cmd))
    app.add_handler(CommandHandler("ask", ask_cmd))
    app.add_handler(CommandHandler("word", word_cmd))
    app.add_handler(CommandHandler("words", words_cmd))
    app.add_handler(CommandHandler("quiz", quiz_cmd))
    app.add_handler(CommandHandler("grammar", grammar_cmd))
    app.add_handler(CommandHandler("ielts", ielts_cmd))
    app.add_handler(CommandHandler("lesson", lesson_cmd))
    app.add_handler(CommandHandler("warn", warn_cmd))
    app.add_handler(CommandHandler("mute", mute_cmd))
    app.add_handler(CommandHandler("unmute", unmute_cmd))
    app.add_handler(CommandHandler("ban", ban_cmd))
    app.add_handler(CommandHandler("unban", unban_cmd))
    app.add_handler(CallbackQueryHandler(quiz_answer, pattern=r"^(quiz|word|ielts|ieltsq|grammar|ielts_level|ielts_topic|grammar_topic|grammar_branches|grammar_branch)"))
    app.add_handler(MessageHandler(filters.StatusUpdate.NEW_CHAT_MEMBERS, welcome))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND & filters.ChatType.GROUPS, moderate))
    if GROUP_CHAT_ID and app.job_queue:
        app.job_queue.run_daily(daily_word_job, time=dtime(hour=9, minute=0, tzinfo=PKT), name="daily-word")
        app.job_queue.run_daily(daily_grammar_job, time=dtime(hour=12, minute=0, tzinfo=PKT), name="daily-grammar")
        app.job_queue.run_daily(daily_quiz_job, time=dtime(hour=15, minute=0, tzinfo=PKT), name="daily-quiz")
        app.job_queue.run_daily(daily_ielts_job, time=dtime(hour=16, minute=0, tzinfo=PKT), name="daily-ielts")
        app.job_queue.run_daily(daily_idiom_job, time=dtime(hour=18, minute=0, tzinfo=PKT), name="daily-idiom")
        app.job_queue.run_daily(daily_lesson_job, time=dtime(hour=19, minute=30, tzinfo=PKT), name="daily-lesson")
        log.info("Daily posts scheduled for %s: word 9:00, grammar 12:00, quiz 15:00, idiom 18:00, lesson 19:30 PKT", GROUP_CHAT_ID)
    log.info("Bot running... add it to your group as Admin.")
    if WEBHOOK_URL:
        log.info("Webhook mode: %s", WEBHOOK_URL)
        app.run_webhook(listen="0.0.0.0", port=PORT, webhook_url=WEBHOOK_URL,
                        url_path=TOKEN, secret_token=None)
    else:
        app.run_polling()

if __name__ == "__main__":
    main()
