import asyncio, os, logging, threading, time
from datetime import datetime
import pytz
from flask import Flask
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ApplicationBuilder, CommandHandler, CallbackQueryHandler, ContextTypes
import yfinance as yf
import pandas as pd
import numpy as np

app = Flask(__name__)
@app.route('/')
def home(): return "Bot is running..."
def run_web():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
threading.Thread(target=run_web, daemon=True).start()

TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "0") or 0)
logging.basicConfig(level=logging.INFO)

STATE = {"on": True, "auto": True, "last_signal_min": "", "last_dir": "", "last_signal_time": 0, "wins": 0, "losses": 0, "consecutive_loss": 0, "stopped_today": False}
MARKETS = {"EUR/USD":"EURUSD=X","GBP/USD":"GBPUSD=X","USD/JPY":"USDJPY=X","AUD/USD":"AUDUSD=X","USD/CAD":"USDCAD=X","GBP/JPY":"GBPJPY=X","EUR/GBP":"EURGBP=X","USD/CHF":"USDCHF=X"}
NEWS_HOURS = [(13,30),(14,30),(18,30),(19,30)]

def analyze(symbol):
    try:
        df = yf.download(symbol, period="1d", interval="1m", progress=False)
        if df is None or len(df) < 100: return None
        close = df['Close'].flatten()
        high = df['High'].flatten()
        low = df['Low'].flatten()
        ema9 = close.ewm(span=9).mean()
        ema21 = close.ewm(span=21).mean()
        ema50 = close.ewm(span=50).mean()
        delta = close.diff()
        gain = delta.clip(lower=0).rolling(14).mean()
        loss = -delta.clip(upper=0).rolling(14).mean()
        rs = gain / (loss + 0.000001)
        rsi = 100 - (100/(1+rs))
        exp1 = close.ewm(span=12).mean()
        exp2 = close.ewm(span=26).mean()
        macd = exp1 - exp2
        macd_sig = macd.ewm(span=9).mean()
        last = float(close.iloc[-1])
        prev_high = float(high.iloc[-11:-1].max())
        prev_low = float(low.iloc[-11:-1].min())
        resistance = float(high.iloc[-100:].max())
        support = float(low.iloc[-100:].min())

        # ডায়নামিক % - ৩০ থেকে শুরু, ফিক্সড ৫২ নাই
        score = 30
        rsi_val = float(rsi.iloc[-1])
        macd_val = float(macd.iloc[-1])
        macd_sig_val = float(macd_sig.iloc[-1])
        macd_diff = abs(macd_val - macd_sig_val)

        # ট্রেন্ড
        if ema9.iloc[-1] > ema21.iloc[-1] > ema50.iloc[-1]:
            direction = "up"
            score += 15
        elif ema9.iloc[-1] < ema21.iloc[-1] < ema50.iloc[-1]:
            direction = "down"
            score += 15
        else:
            direction = "up" if close.iloc[-1] > close.iloc[-2] else "down"
            score += 2

        # ডাবল কনফার্মেশন - লাস্ট ২ ক্যান্ডেল একই দিকে
        last2_up = close.iloc[-1] > close.iloc[-2] > close.iloc[-3]
        last2_down = close.iloc[-1] < close.iloc[-2] < close.iloc[-3]
        if direction == "up" and last2_up: score += 5
        if direction == "down" and last2_down: score += 5

        # RSI + MACD + ব্রেক
        if direction == "up":
            if 55 < rsi_val < 68: score += 12
            elif 50 < rsi_val <= 55: score += 5
            elif rsi_val >= 70: score += 2
            else: score -= 5
            if macd_val > macd_sig_val: score += 10 + min(8, int(macd_diff * 1000))
            else: score -= 8
            if last > prev_high: score += 12
            if float(close.iloc[-1] - close.iloc[-2]) > 0: score += 5
        else:
            if 32 < rsi_val < 45: score += 12
            elif 45 <= rsi_val < 50: score += 5
            elif rsi_val <= 30: score += 2
            else: score -= 5
            if macd_val < macd_sig_val: score += 10 + min(8, int(macd_diff * 1000))
            else: score -= 8
            if last < prev_low: score += 12
            if float(close.iloc[-2] - close.iloc[-1]) > 0: score += 5

        # সাইডওয়ে - যত ছোট রেঞ্জ তত বেশি কাটা
        atr_range = float((high.iloc[-20:].max() - low.iloc[-20:].min()) / last * 100)
        if atr_range < 0.03: score -= 15
        elif atr_range < 0.05: score -= 8
        elif atr_range > 0.12: score += 5

        score = max(25, min(95, int(score)))
        return {"direction": direction, "score": score, "price": last, "support": support, "resistance": resistance, "sideways": atr_range < 0.05}
    except Exception as e:
        logging.error(e)
        return None

def find_best():
    best = None
    best_name = ""
    for name, sym in MARKETS.items():
        r = analyze(sym)
        if r and (best is None or r["score"] > best["score"]):
            best = r; best_name = name
    return best_name, best

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    kb = [[InlineKeyboardButton("✅ বট চালু", callback_data="on"), InlineKeyboardButton("❌ বট বন্ধ", callback_data="off")]]
    await update.message.reply_text(f"👋 মনস্টার বট চালু আছে\nস্ট্যাটাস: {'চালু' if STATE['on'] else 'বন্ধ'}", reply_markup=InlineKeyboardMarkup(kb))

async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    if q.data == "on": STATE["on"] = True; STATE["stopped_today"] = False
    if q.data == "off": STATE["on"] = False
    await q.edit_message_text(f"হইছে ভাই। বট এখন: {'চালু' if STATE['on'] else 'বন্ধ'}")

async def auto_loop(app):
    while True:
        try:
            await asyncio.sleep(10)
            now = datetime.now(pytz.timezone('Asia/Dhaka'))
            if any(now.hour==h and now.minute==m for h,m in NEWS_HOURS):
                continue
            if now.hour==23 and now.minute==59 and STATE["wins"]+STATE["losses"]>0:
                if ADMIN_ID:
                    await app.bot.send_message(ADMIN_ID, f"📊 আজকের রিপোর্ট\nজিতছে: {STATE['wins']}টা\nহারছে: {STATE['losses']}টা")
                    STATE["wins"]=0; STATE["losses"]=0
                await asyncio.sleep(60); continue
            if not STATE["on"] or STATE["stopped_today"] or not STATE["auto"] or ADMIN_ID==0:
                continue
            # ৫ মিনিট পর পর সিগন্যাল, প্রতি মিনিটে না
            now_ts = time.time()
            if now_ts - STATE["last_signal_time"] < 300:
                continue
            minute_key = now.strftime("%H:%M")
            if minute_key == STATE["last_signal_min"]: continue
            name, res = find_best()
            if not res: continue
            # উল্টা সিগন্যাল ব্লক - ৭৮% এর কম হইলে উল্টা দিবে না
            if STATE["last_dir"] and STATE["last_dir"] != res["direction"]:
                if res["score"] < 78:
                    continue
            direction_bangla = "উপরে ⬆️" if res["direction"]=="up" else "নিচে ⬇️"
            STATE["last_signal_min"]=minute_key; STATE["last_dir"]=res["direction"]; STATE["last_signal_time"]=now_ts
            # ১ম মেসেজ - রেডি
            await app.bot.send_message(ADMIN_ID, f"⚠️ রেডি থাকো ভাই\nমার্কেট: {name}\n{direction_bangla} যাবে\nপ্রফিটের সম্ভাবনা: {res['score']}%")
            await asyncio.sleep(10)
            # ২য় মেসেজ - এখন ট্রেড নিন
            await app.bot.send_message(ADMIN_ID, f"✅ এখন ট্রেড নিন\nমার্কেট: {name}\n{direction_bangla} চাপ দিন\n১ মিনিটের ট্রেড")
            entry = res["price"]
            await asyncio.sleep(60)
            df = yf.download(MARKETS[name], period="1d", interval="1m", progress=False)
            if df is not None and len(df)>0:
                exit_price = float(df['Close'].iloc[-1])
                win = (exit_price > entry) if res["direction"]=="up" else (exit_price < entry)
                if win:
                    STATE["wins"]+=1; STATE["consecutive_loss"]=0
                    await app.bot.send_message(ADMIN_ID, f"🎉 জিতছো ভাই\nমার্কেট: {name}\nরেজাল্ট: WIN ✅")
                else:
                    STATE["losses"]+=1; STATE["consecutive_loss"]+=1
                    await app.bot.send_message(ADMIN_ID, f"😔 হারছো ভাই\nমার্কেট: {name}\nরেজাল্ট: LOSS ❌")
                    if STATE["consecutive_loss"]>=3:
                        STATE["stopped_today"]=True
                        await app.bot.send_message(ADMIN_ID, "⛔ ভাই আজকে আর ট্রেড নিও না, পরপর ৩টা হারছো। বট নিজে বন্ধ হয়ে গেলো।")
        except Exception as e:
            logging.error(e); await asyncio.sleep(10)

async def post_init(app):
    asyncio.create_task(auto_loop(app))

async def main():
    if not TOKEN: 
        print("BOT_TOKEN নাই")
        return
    print("Bot is running...")
    application = ApplicationBuilder().token(TOKEN).post_init(post_init).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CallbackQueryHandler(button))
    await application.run_polling()

if __name__ == "__main__":
    asyncio.run(main())
    if not TOKEN: print("BOT_TOKEN নাই"); return
    print("Bot is running...")
    application = ApplicationBuilder().token(TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CallbackQueryHandler(button))
    asyncio.create_task(auto_loop(application))
    await application.run_polling()

if __name__ == "__main__":
    asyncio.run(main())
