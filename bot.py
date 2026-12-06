import asyncio, os, logging, threading
from datetime import datetime
import pytz
from flask import Flask
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ApplicationBuilder, CommandHandler, CallbackQueryHandler, ContextTypes
import yfinance as yf
import pandas as pd
import numpy as np

# --- Render ফ্রিতে চলার জন্য ---
app = Flask(__name__)
@app.route('/')
def home():
    return "Bot is running..."
def run_web():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
threading.Thread(target=run_web, daemon=True).start()

TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "0") or 0)
logging.basicConfig(level=logging.INFO)

STATE = {"on": True, "auto": True, "last_min": "", "wins": 0, "losses": 0, "consec_loss": 0, "stopped": False}
LAST_MARKETS = []

MARKETS = {
    "EUR/USD": "EURUSD=X",
    "GBP/USD": "GBPUSD=X",
    "USD/JPY": "USDJPY=X",
    "AUD/USD": "AUDUSD=X",
    "USD/CAD": "USDCAD=X",
    "GBP/JPY": "GBPJPY=X",
    "EUR/GBP": "EURGBP=X",
    "USD/CHF": "USDCHF=X",
}

def analyze(symbol):
    try:
        df = yf.download(symbol, period="1d", interval="1m", progress=False)
        if df is None or len(df) < 100:
            return None
        # মার্কেট বন্ধ থাকলে সিগন্যাল দিবে না - লাস্ট ক্যান্ডেল ৫ মিনিটের বেশি পুরান হলে বাদ
        try:
            last_time = df.index[-1]
            now_utc = pd.Timestamp.now(tz='UTC')
            if last_time.tzinfo is None:
                last_time = last_time.tz_localize('UTC')
            if (now_utc - last_time).total_seconds() > 300:
                return None
        except:
            pass

        close = df['Close'].flatten()
        high = df['High'].flatten()
        low = df['Low'].flatten()
        if len(close) < 100:
            return None

        # EMA + RSI + MACD - পুরা চার্ট, লাস্ট ১০০ ক্যান্ডেল
        ema9 = close.ewm(span=9).mean()
        ema21 = close.ewm(span=21).mean()
        ema50 = close.ewm(span=50).mean()
        delta = close.diff()
        gain = delta.clip(lower=0).rolling(14).mean()
        loss = -delta.clip(upper=0).rolling(14).mean()
        rsi = 100 - (100 / (1 + (gain / (loss + 0.000001))))
        macd = close.ewm(span=12).mean() - close.ewm(span=26).mean()
        macd_sig = macd.ewm(span=9).mean()

        last = float(close.iloc[-1])
        prev_high = float(high.iloc[-11:-1].max())
        prev_low = float(low.iloc[-11:-1].min())

        uptrend = float(ema9.iloc[-1]) > float(ema21.iloc[-1]) > float(ema50.iloc[-1])
        downtrend = float(ema9.iloc[-1]) < float(ema21.iloc[-1]) < float(ema50.iloc[-1])

        # সাইডওয়ে চেক
        atr_range = float((high.iloc[-20:].max() - low.iloc[-20:].min()) / last * 100)
        sideways = atr_range < 0.05

        # ডাবল কনফার্মেশন - লাস্ট ২ ক্যান্ডেল একই দিকে
        last2_up = close.iloc[-1] > close.iloc[-2] > close.iloc[-3]
        last2_down = close.iloc[-1] < close.iloc[-2] < close.iloc[-3]

        # স্প্রেড চেক - খুব বেশি নড়লে বাদ
        if atr_range > 0.5:
            return None

        rsi_val = float(rsi.iloc[-1])
        macd_val = float(macd.iloc[-1])
        macd_sig_val = float(macd_sig.iloc[-1])

        score = 52
        direction = None
        # ট্রেন্ডের সাথে ট্রেড - ট্রেন্ডের উল্টা সিগন্যাল দিবে না
        if uptrend and last2_up and rsi_val > 50 and macd_val > macd_sig_val:
            direction = "up"
            score += 18
            if last > prev_high:
                score += 10  # হাই ব্রেক
            if 50 < rsi_val < 70:
                score += 5
        elif downtrend and last2_down and rsi_val < 50 and macd_val < macd_sig_val:
            direction = "down"
            score += 18
            if last < prev_low:
                score += 10  # লো ব্রেক
            if 30 < rsi_val < 50:
                score += 5
        else:
            return None

        if sideways:
            score -= 12  # সাইডওয়ে হলে % কম

        score = max(52, min(92, int(score)))
        return {"direction": direction, "score": score, "price": last}
    except Exception as e:
        logging.error(f"Analyze error {symbol}: {e}")
        return None

def find_best():
    scored = []
    for name, sym in MARKETS.items():
        r = analyze(sym)
        if r:
            # বার বার একই মার্কেট যাতে না আসে - আগের ২টা মার্কেট হলে ১৫ পয়েন্ট কম
            if name in LAST_MARKETS:
                r["score"] -= 15
            scored.append((name, r))
    if not scored:
        return "", None
    scored.sort(key=lambda x: x[1]["score"], reverse=True)
    best_name, best = scored[0]
    LAST_MARKETS.append(best_name)
    if len(LAST_MARKETS) > 2:
        LAST_MARKETS.pop(0)
    return best_name, best

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    kb = [[InlineKeyboardButton("✅ বট চালু", callback_data="on"), InlineKeyboardButton("❌ বট বন্ধ", callback_data="off")]]
    await update.message.reply_text(f"👋 মনস্টার বট চালু\nস্ট্যাটাস: {'চালু' if STATE['on'] else 'বন্ধ'}", reply_markup=InlineKeyboardMarkup(kb))

async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if q.data == "on":
        STATE["on"] = True
        STATE["stopped"] = False
    if q.data == "off":
        STATE["on"] = False
    await q.edit_message_text(f"হইছে ভাই। বট এখন: {'চালু' if STATE['on'] else 'বন্ধ'}")

async def auto_loop(app):
    while True:
        try:
            await asyncio.sleep(10)
            now = datetime.now(pytz.timezone('Asia/Dhaka'))
            # নিউজ টাইম ফিল্টার - বড় নিউজের সময় সিগন্যাল নাই
            if (now.hour == 18 and now.minute == 30) or (now.hour == 19 and now.minute == 30):
                continue
            # ডেইলি রিপোর্ট - রাত ১১:৫৯
            if now.hour == 23 and now.minute == 59 and (STATE["wins"] + STATE["losses"]) > 0:
                if ADMIN_ID:
                    await app.bot.send_message(ADMIN_ID, f"📊 আজকের রিপোর্ট\nজিতছে: {STATE['wins']}টা\nহারছে: {STATE['losses']}টা")
                STATE["wins"] = 0
                STATE["losses"] = 0
                await asyncio.sleep(60)
                continue
            if not STATE["on"] or STATE["stopped"] or not STATE["auto"] or ADMIN_ID == 0:
                continue
            # ১ মিনিটের ক্যান্ডেলের ঠিক ১০ সেকেন্ড আগে
            if now.second != 50:
                continue
            minute_key = now.strftime("%H:%M")
            if minute_key == STATE["last_min"]:
                continue
            name, res = find_best()
            if not res:
                continue
            STATE["last_min"] = minute_key
            up = res["direction"] == "up"
            dir_bangla = "উপরে ⬆️" if up else "নিচে ⬇️"

            # ১ম মেসেজ - ১০ সেকেন্ড আগে রেডি
            await app.bot.send_message(ADMIN_ID, f"⚠️ রেডি থাকো ভাই\nমার্কেট: {name}\n{dir_bangla} যাবে\nপ্রফিটের সম্ভাবনা: {res['score']}%")
            await asyncio.sleep(10)
            # ২য় মেসেজ - পারফেক্ট টাইমে এখন ট্রেড নিন
            await app.bot.send_message(ADMIN_ID, f"✅ এখন ট্রেড নিন\nমার্কেট: {name}\n{dir_bangla} চাপ দিন\n১ মিনিটের ট্রেড")

            # রেজাল্ট চেক - ১ মিনিট পর
            entry = res["price"]
            await asyncio.sleep(60)
            df2 = yf.download(MARKETS[name], period="1d", interval="1m", progress=False)
            if df2 is not None and len(df2) > 0:
                exit_price = float(df2['Close'].iloc[-1])
                win = (exit_price > entry) if up else (exit_price < entry)
                if win:
                    STATE["wins"] += 1
                    STATE["consec_loss"] = 0
                    await app.bot.send_message(ADMIN_ID, f"🎉 জিতছো ভাই\nমার্কেট: {name}\nরেজাল্ট: WIN ✅")
                else:
                    STATE["losses"] += 1
                    STATE["consec_loss"] += 1
                    await app.bot.send_message(ADMIN_ID, f"😔 হারছো ভাই\nমার্কেট: {name}\nরেজাল্ট: LOSS ❌")
                    if STATE["consec_loss"] >= 3:
                        STATE["stopped"] = True
                        await app.bot.send_message(ADMIN_ID, "⛔ ভাই আজকে আর ট্রেড নিও না, পরপর ৩টা হারছো। বট নিজে বন্ধ হয়ে গেলো।")
        except Exception as e:
            logging.error(f"Loop error: {e}")
            await asyncio.sleep(10)

OKasync def post_init(app):
    asyncio.create_task(auto_loop(app))

def main():
    if not TOKEN:
        print("BOT_TOKEN নাই")
        return
    print("Bot is running...")
    application = ApplicationBuilder().token(TOKEN).post_init(post_init).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CallbackQueryHandler(button))
    application.run_polling()

if __name__ == "__main__":
    main()
