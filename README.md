# The English Pk - Telegram Group Manager Bot

Free bot that handles your Telegram group automatically.

## What it does
- Welcome new members + group rules
- /word - word of the day, /quiz - English quiz, /lesson - theenglishpk.com link, /rules, /help
- Daily word automatically at 9:00 AM PKT (if GROUP_CHAT_ID is set)
- Deletes links from non-admins (theenglishpk.com / YouTube allowed), deletes spam / bad words
- Warn system: 3 warnings = mute 1 hour
- Flood control: 6 messages in 10 seconds = warn
- Admins (reply to a message): /warn /mute /unmute /ban /unban

## Step 1 - Create the bot (2 min, free)
1. Telegram open karein, @BotFather search karein (verified tick wala)
2. /newbot bhejein
3. Name dein: `The English Pk Group Bot`
4. Username dein, jo `bot` par khatam ho: `theenglishpk_group_bot`
5. Token copy karein - ye kisi ko na dein

## Step 2 - Group mein add karein
1. Apne Telegram group mein bot ko add karein
2. Group Settings > Administrators > bot ko Admin banayein
3. Ye permissions ON karein: Delete Messages, Ban Users, Pin Messages

## Step 3 - Group ID nikalein (daily word ke liye, optional)
1. @userinfobot ya @getmyid_bot ko group mein add karein, woh group ID bhej dega, jaise `-1001234567890`
2. Phir us bot ko group se hata dein

## Step 4 - Free hosting par chalyein (Render, free)
1. Is folder ko GitHub par upload karein, ya Render mein zip upload karein
2. Render.com > New > Background Worker > repo connect karein
3. Build Command: `pip install -r requirements.txt`
4. Start Command: `python bot.py`
5. Environment Variables mein add karein:
   - `TELEGRAM_BOT_TOKEN` = BotFather wala token
   - `GROUP_CHAT_ID` = group ID (optional)
6. Deploy karein. Bot 24/7 chalega.

Apne computer par test karne ke liye:
```
pip install -r requirements.txt
TELEGRAM_BOT_TOKEN=apna_token python bot.py
```

## Change karna ho to
- Daily words: bot.py mein DAILY_WORDS list badlein
- Quiz: QUIZ list badlein
- Allowed links: ALLOWED_DOMAINS badlein
- Bad words: BAD_WORDS list badlein
- Daily time: bot.py mein `hour=9` badlein
