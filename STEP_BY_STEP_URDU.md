# Step by Step - Bot ko LIVE karna

Bot ban gaya hai (@theenglishpk_bot). Ab ye steps order mein karein. Koi step skip na karein.

## Step 1 - Token save karein (30 second)
1. BotFather wali chat kholein
2. Orange token ko copy karein
3. Apne mobile ke Notes mein paste karke save karein
4. Token ka screenshot kisi ko share NA karein

## Step 2 - Bot ko group mein add karein (2 minute)
1. Apna Telegram group kholein
2. Upar group ka naam dabayein
3. Add Members dabayein
4. `theenglishpk_bot` likhein, bot ko select karke Add karein
5. Wapas group naam > Administrators > Add Admin > bot ko select karein
6. Ye permissions ON karein: Delete Messages, Ban Users, Pin Messages
7. Save karein

## Step 3 - Code GitHub par upload karein (5 minute)
1. github.com kholein, Sign Up / Login karein
2. Upar + dabayein > New repository
3. Repository name likhein: `theenglishpk-bot`
4. Public select karein, Create repository dabayein
5. `uploading an existing file` par click karein
6. `theenglishpk-bot.zip` ko unzip karke uski files (bot.py, requirements.txt, render.yaml, README.md, DEPLOY_FREE.md) upload karein
7. Commit changes dabayein

## Step 4 - Render par free live karein (5 minute)
1. render.com kholein, Sign Up with GitHub karein
2. Dashboard par New dabayein > Web Service select karein
3. GitHub repo `theenglishpk-bot` select karein, Connect dabayein
4. Name: `theenglishpk-bot`
5. Build Command: `pip install -r requirements.txt`
6. Start Command: `python bot.py`
7. Plan: Free select karein
8. Environment Variables mein Add karein:
   - Key: TELEGRAM_BOT_TOKEN, Value: BotFather wala token
   - Key: GROUP_CHAT_ID, Value: group ID (optional, Step 5 mein tareeqa hai)
9. Create Web Service dabayein, deploy hone ka wait karein (2-3 minute)
10. Upar jo URL milega, jaise `https://theenglishpk-bot.onrender.com`, usko copy karein

## Step 5 - Webhook URL lagayein (2 minute)
1. Render mein apni service kholein > Environment
2. Add Environment Variable dabayein
3. Key: WEBHOOK_URL, Value: Step 4 wala URL (https://theenglishpk-bot.onrender.com)
4. Save Changes dabayein, dobara Deploy hoga

## Step 6 - Group ID nikalein (daily word ke liye, optional)
1. @getmyid_bot ko group mein add karein
2. Woh group ID bhej dega, jaise -1001234567890
3. Us bot ko group se hata dein
4. Render > Environment mein GROUP_CHAT_ID mein ye ID daal dein

## Step 7 - Test karein
1. Group mein likhein: `/start`
2. Pehli baar jawab aane mein 1 minute lag sakta hai (free Render so jata hai)
3. Phir test karein: `/word`, `/quiz`, `/rules`, `/lesson`

## Agar bot jawab na de to
1. Render kholein > apni service > Logs dekhein, wahan error likha hoga
2. Check karein: token sahi hai? Bot group mein Admin hai?
3. Render mein Manual Deploy dabayein
4. Screenshot mujhe bhej dein, main bata dunga kya ghalat hai
