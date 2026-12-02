# Bot ko LIVE karna - Free tareeqa (Render Webhook)

Sahi baat: bot abhi live nahi hai kyunki woh kahin chal hi nahi raha.
BotFather se sirf naam + token banta hai, bot ko chalane ke liye ek server chahiye.

## Correction: Render free par polling bot 24/7 nahi chalega
Render ke free plan par Background Worker free nahi hai, aur free Web Service
15 minute baad so jata hai. Is liye is bot mein ab Webhook mode add kar diya
gaya hai - Telegram ka message aate hi Render jaag jata hai, pehla jawab
lagbhag 1 minute mein aata hai, uske baad normal.

## Option A - 2 minute test (apne computer par, abhi live karein)
1. Computer par ye folder kholein
2. `pip install -r requirements.txt`
3. Windows: `set TELEGRAM_BOT_TOKEN=apna_token` / Mac/Linux: `export TELEGRAM_BOT_TOKEN=apna_token`
4. `python bot.py`
5. Telegram group mein `/start` likhein - bot jawab dega.
Jab tak computer on aur ye window khuli hai, bot live hai.

## Option B - Free 24/7 (Render Web Service + Webhook)
1. Is folder ko GitHub par upload karein (naya repo, naam: theenglishpk-bot)
2. render.com kholein, Sign Up karein, New > Web Service > GitHub repo choose karein
3. Build Command: `pip install -r requirements.txt`
4. Start Command: `python bot.py`
5. Plan: Free choose karein
6. Environment Variables mein add karein:
   - TELEGRAM_BOT_TOKEN = BotFather wala token (kisi ko na dein)
   - GROUP_CHAT_ID = group ID (daily word ke liye, optional)
   - WEBHOOK_URL = Render jo URL dega, jaise https://theenglishpk-bot.onrender.com
     Pehle deploy hone dein, URL milne par ye variable add karein aur dobara Deploy karein.
7. Deploy karein. Group mein `/start` test karein - pehli baar 1 minute lag sakta hai.

## Option C - Paid, bilkul 24/7 bina delay
Render Starter $7/month ya Railway Hobby $5/month par Background Worker
banayein, WEBHOOK_URL khaali chhodein (polling mode), bot foran jawab dega.
