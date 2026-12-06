import asyncio, random, requests, pytz
from datetime import datetime, timedelta, timezone
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ApplicationBuilder, CommandHandler, CallbackQueryHandler, ContextTypes, JobQueue
import yfinance as yf
import pandas as pd
import numpy as np
import os, json, logging

TOKEN = os.getenv("BOT_TOKEN", "8416152318:AAH7W2f2cL2cL7Qq4lP4G6N8H6K6Q6R6S6T6U6")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
BIN_ID = "7540392851"

logging.basicConfig(level=logging.INFO)
STATE = {"on": True, "auto": True}
DATA_FILE = "bot_state.json"
try:
    if os.path.exists(DATA_FILE):
        STATE.update(json.load(open(DATA_FILE)))
except: pass

def save():
    try: json.dump(STATE, open(DATA_FILE, "w"))
    except: pass

# ========= 1. MARKET CLOSE - বন্ধের দিনে সিগন্যাল না =========
def is_market_open():
    now=datetime.now(timezone(timedelta(hours=6)))
    wd=now.weekday()
    if wd==5: return False # শনিবার বন্ধ
    if wd==6: return False # রবিবার বন্ধ
    if wd==0 and now.hour<4: return False # সোমবার ভোর ৪টা পর্যন্ত বন্ধ
    if wd==4 and now.hour>=23: return False # শুক্রবার রাত ১১টার পর বন্ধ
    return True

def get_tz(): return pytz.timezone("Asia/Dhaka")
def now_dhaka(): return datetime.now(get_tz())

# ========= 2. PRO: NEWS CHECK =========
def is_news_time():
    t = now_dhaka()
    news_times = [(18,30), (20,0), (14,30), (18,0)]
    for h,m in news_times:
        diff = abs((t.hour*60+t.minute) - (h*60+m))
        if diff <= 10:
            return True
    return False

# ========= 3. PRO: SESSION =========
def get_session_score():
    t = now_dhaka()
    h = t.hour
    if 18 <= h < 21:
        return 20, "London + New York Overlap 🔥"
    if 13 <= h < 18:
        return 10, "London Session"
    if 21 <= h or h < 2:
        return 5, "New York Session"
    return -10, "Asia Session 😴"

ASSETS = {
    "EUR/USD": "EURUSD=X", "GBP/USD": "GBPUSD=X", "USD/JPY": "USDJPY=X",
    "AUD/USD": "AUDUSD=X", "USD/CAD": "USDCAD=X", "EUR/GBP": "EURGBP=X",
    "EUR/JPY": "EURJPY=X", "GBP/JPY": "GBPJPY=X", "AUD/JPY": "AUDJPY=X",
    "EUR/AUD": "EURAUD=X", "USD/CHF": "USDCHF=X", "NZD/USD": "NZDUSD=X",
    "BTC/USD": "BTC-USD", "ETH/USD": "ETH-USD",
}

PAIR_EMOJI = {"EUR/USD":"🇪🇺/🇺🇸","GBP/USD":"🇬🇧/🇺🇸","USD/JPY":"🇺🇸/🇯🇵","AUD/USD":"🇦🇺/🇺🇸","USD/CAD":"🇺🇸/🇨🇦","EUR/GBP":"🇪🇺/🇬🇧","EUR/JPY":"🇪🇺/🇯🇵","GBP/JPY":"🇬🇧/🇯🇵","AUD/JPY":"🇦🇺/🇯🇵","EUR/AUD":"🇪🇺/🇦🇺","USD/CHF":"🇺🇸/🇨🇭","NZD/USD":"🇳🇿/🇺🇸","BTC/USD":"₿/🇺🇸","ETH/USD":"Ξ/🇺🇸"}

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    kb = [[InlineKeyboardButton("✅ বট চালু", callback_data="on")],[InlineKeyboardButton("⛔ বট বন্ধ", callback_data="off")]]
    await update.message.reply_text("🔥 𝐐𝐔𝐎𝐓𝐄𝐗 𝐏𝐑𝐎 𝐒𝐈𝐆𝐍𝐀𝐋 𝐁𝐎𝐓\n\nপ্রো ট্রেডারদের মতো সব দেখে সিগন্যাল দিবে।\nবন্ধের দিনে সিগন্যাল না। দুর্বল মার্কেটে কম % এ সিগন্যাল দিবে।", reply_markup=InlineKeyboardMarkup(kb))

async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    if q.data == "on": STATE["on"]=True; save(); await q.edit_message_text("✅ বট চালু হয়ে গেছে। প্রো নিয়মে সিগন্যাল আসবে।")
    else: STATE["on"]=False; save(); await q.edit_message_text("⛔ বট বন্ধ হয়ে গেছে।")

def fetch_df(ticker, period="1d", interval="1m"):
    try:
        df = yf.download(ticker, period=period, interval=interval, progress=False, auto_adjust=False)
        if df is None or df.empty: return None
        if isinstance(df.columns, pd.MultiIndex): df.columns = df.columns.get_level_values(0)
        return df
    except: return None

def analyze(df):
    close = df["Close"].dropna(); vol = df["Volume"].fillna(0) if "Volume" in df else pd.Series([0]*len(df))
    if len(close) < 50: return None
    ma20 = close.rolling(20).mean().iloc[-1]; ma50 = close.rolling(50).mean().iloc[-1]
    price = close.iloc[-1]
    rsi = 100 - (100/(1+ (close.diff().clip(lower=0).rolling(14).mean().iloc[-1] / (abs(close.diff().clip(upper=0).rolling(14).mean().iloc[-1])+1e-9))))
    vol_avg = vol.tail(20).mean(); vol_now = vol.iloc[-1]
    vol_score = min(100, (vol_now/(vol_avg+1e-9))*100) if vol_avg>0 else 50
    trend = "CALL" if price > ma20 > ma50 else "PUT" if price < ma20 < ma50 else None
    if trend is None:
        # Trend না থাকলে দুর্বল সিগন্যাল হিসেবে দিবে, আটকাবে না
        trend = "CALL" if price > ma20 else "PUT"
        trend_score = 40
    else:
        trend_score = 80 if (trend=="CALL" and rsi>50 and rsi<70) or (trend=="PUT" and rsi<50 and rsi>30) else 55

    pattern_score = 70 if abs(price-ma20)/price > 0.0005 else 45

    # PRO: Support / Resistance - আটকাবে না, শুধু % কমায় দিবে
    res_level = close.tail(50).max()
    sup_level = close.tail(50).min()
    sr_penalty = 0
    sr_note = ""
    if abs(price - res_level)/price < 0.0003 or abs(price - sup_level)/price < 0.0003:
        sr_penalty = -15
        sr_note = "⚠️ Support/Resistance এর কাছে"

    # PRO: News - আটকাবে না, শুধু % কমায় দিবে
    news_penalty = -10 if is_news_time() else 0

    # PRO: Session
    sess_bonus, sess_name = get_session_score()

    # PRO: Flat Market - আটকাবে না, % কমায় দিবে
    flat_penalty = -10 if abs(price-ma20)/price < 0.0002 else 0

    base = int((pattern_score*0.4 + trend_score*0.35 + vol_score*0.25))
    final = base + sess_bonus + sr_penalty + news_penalty + flat_penalty
    final = max(30, min(95, final)) # ৩০% থেকে ৯৫% এর মধ্যে থাকবে
    return {"dir": trend, "score": final, "rsi": round(float(rsi),1), "vol": int(vol_score), "session": sess_name, "sr_note": sr_note}

async def job(context: ContextTypes.DEFAULT_TYPE):
    if not STATE.get("on"): return
    if not is_market_open(): return # বন্ধের দিনে সিগন্যাল না, এটাই একমাত্র ব্লক

    best=None
    for name, ticker in ASSETS.items():
        df = fetch_df(ticker)
        if df is None: continue
        res = analyze(df)
        if res is None: continue
        if res["score"] < 30: continue # ৩০% এর নিচে হলে দিবে না, ৩০% হলেই দুর্বল সিগন্যাল দিবে
        if best is None or res["score"] > best[1]["score"]:
            best = (name, res)
    if not best: return
    last = context.bot_data.get("last", {})
    if last.get(best[0]) and (datetime.now()-last[best[0]]).total_seconds() < 600: return
    context.bot_data["last"] = {**last, best[0]: datetime.now()}
    name, res = best
    emoji = PAIR_EMOJI.get(name, "💱")
    arrow = "🟢 CALL ⬆️" if res["dir"]=="CALL" else "🔴 PUT ⬇️"
    t = now_dhaka()
    # দুর্বল হলে লেখা দেখাবে
    strength = "🔥 শক্তিশালী - প্রফিটের চান্স বেশি" if res["score"] >= 70 else "⚠️ দুর্বল - রিস্ক বেশি, কম Amount এ নিন" if res["score"] < 50 else "✅ মোটামুটি ভালো"
    msg = f"🏆 𝐐𝐔𝐎𝐓𝐄𝐗 𝐏𝐑𝐎 𝐒𝐈𝐆𝐍𝐀𝐋 🏆\n\n{emoji} 𝐏𝐀𝐈𝐑: {name}\n{arrow}\n\n⏰ 𝐄𝐗𝐏𝐈𝐑𝐘: 1 𝐌𝐈𝐍𝐔𝐓𝐄\n📊 𝐀𝐂𝐂𝐔𝐑𝐀𝐂𝐘: {res['score']}%\n{strength}\n📈 𝐑𝐒𝐈: {res['rsi']} | 𝐕𝐎𝐋: {res['vol']}%\n🕐 𝐒𝐄𝐒𝐒𝐈𝐎𝐍: {res['session']}\n{res['sr_note']}\n🕐 𝐓𝐈𝐌𝐄: {t.strftime('%I:%M %p')} (Dhaka)\n\n⚠️ প্রো এনালাইসিস অনুযায়ী, পরের ১ মিনিটের ক্যান্ডেলে ট্রেড নিন।"
    try: await context.bot.send_message(chat_id=BIN_ID, text=msg)
    except Exception as e: print(e)

async def main():
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button))
    jq = app.job_queue; jq.run_repeating(job, interval=120, first=10)
    await app.run_polling()

if __name__=="__main__":
    asyncio.run(main())
