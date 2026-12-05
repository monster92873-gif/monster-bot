import os, asyncio, requests
from datetime import datetime
from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes

load_dotenv()
from flask import Flask
import threading
app = Flask(__name__)
@app.route("/")
def home():
    return "Bot is alive"
def run_web():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
threading.Thread(target=run_web, daemon=True).start()
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")

REAL_PAIRS = ["USD/EGP", "EUR/USD", "GBP/USD", "USD/JPY", "AUD/USD", "USD/CAD", "EUR/GBP", "USD/CHF"]
bot_on = True

# লগইন পাসওয়ার্ড কাটা - এখানে আর EMAIL / PASSWORD / Quotex / connect নাই

YAHOO_MAP = {
    "USD/EGP": "EGP=X",
    "EUR/USD": "EURUSD=X",
    "GBP/USD": "GBPUSD=X",
    "USD/JPY": "JPY=X",
    "AUD/USD": "AUDUSD=X",
    "USD/CAD": "USDCAD=X",
    "EUR/GBP": "EURGBP=X",
    "USD/CHF": "USDCHF=X",
}

def get_quotex_candles(pair, timeframe="1m", count=100):
    symbol = YAHOO_MAP.get(pair, "EURUSD=X")
    interval = {"1m": "1m", "5m": "5m", "15m": "15m"}[timeframe]
    rng = "1d" if timeframe == "1m" else "5d"
    try:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range={rng}&interval={interval}"
        r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
        data = r.json()["chart"]["result"][0]
        quotes = data["indicators"]["quote"][0]
        out = []
        for i in range(len(quotes["open"])):
            if quotes["open"][i] is None: continue
            out.append({'open': quotes["open"][i], 'high': quotes["high"][i], 'low': quotes["low"][i], 'close': quotes["close"][i], 'volume': quotes["volume"][i] if quotes["volume"][i] else 100})
        return out[-count:]
    except:
        return []

def get_spread(pair):
    try:
        return 0.0005
    except:
        return 0.0005

def get_ema(candles, period=14):
    if len(candles) < period: return 0
    return sum(c['close'] for c in candles[-period:]) / period

def get_rsi(candles, period=14):
    if len(candles) < period + 1: return 50
    gains = 0
    losses = 0
    for i in range(-period, 0):
        d = candles[i]['close'] - candles[i-1]['close']
        if d > 0: gains += d
        else: losses += -d
    if losses == 0: return 70
    return 100 - (100 / (1 + gains / losses))

def analyze_market(pair):
    c1 = get_quotex_candles(pair, "1m", 100)
    c5 = get_quotex_candles(pair, "5m", 50)
    c15 = get_quotex_candles(pair, "15m", 50)
    if len(c1) < 20: return None
    last = c1[-1]
    prev = c1[-2]
    candle_up = last['close'] > last['open']
    ema = get_ema(c1)
    rsi = get_rsi(c1)
    ema_up = last['close'] > ema
    break_high = last['close'] > prev['high']
    high = max(c['high'] for c in c1[-5:])
    low = min(c['low'] for c in c1[-5:])
    is_sideways = (high - low) < 0.001
    trend_5_up = c5[-1]['close'] > c5[-5]['close'] if len(c5) > 5 else True
    trend_15_up = c15[-1]['close'] > c15[-5]['close'] if len(c15) > 5 else True
    trend_up = trend_5_up and trend_15_up
    vol = last.get('volume', 100)
    avg_vol = sum(c.get('volume', 100) for c in c1[-10:]) / 10
    vol_good = vol > avg_vol
    hour = datetime.now().hour
    good_session = 17 <= hour <= 22
    candle_size = abs(last['close'] - last['open'])
    avg_size = sum(abs(c['close'] - c['open']) for c in c1[-10:]) / 10
    big_candle = candle_size > avg_size * 2.5
    double_up = candle_up and prev['close'] > prev['open']
    double_down = (not candle_up) and prev['close'] < prev['open']
    double_confirm = double_up or double_down
    score = 50
    if ema_up: score += 8
    if candle_up: score += 8
    if 50 < rsi < 70: score += 7
    if break_high: score += 7
    if trend_up: score += 10
    if vol_good: score += 8
    if good_session: score += 6
    if double_confirm: score += 8
    else: score -= 12
    if is_sideways: score -= 15
    if get_spread(pair) > 0.002: score -= 15
    if not vol_good: score -= 10
    if big_candle: score -= 10
    if not good_session: score -= 6
    now_str = datetime.now().strftime("%H:%M")
    if now_str in ["18:30", "20:30", "14:30"]: score -= 12
    if candle_up and not trend_up: score -= 12
    if (not candle_up) and trend_up: score -= 12
    if score >= 50:
        direction = "উপরে"
        arrow = "⬆️"
    else:
        direction = "নিচে"
        arrow = "⬇️"
        score = 100 - score
    if score < 52: return None
    return direction, arrow, int(score)

def find_best_market():
    best = None
    best_score = 0
    for pair in REAL_PAIRS:
        r = analyze_market(pair)
        if r:
            d, a, s = r
            if s > best_score:
                best_score = s
                best = (pair, d, a, s)
    return best

async def send_msg(text):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(url, data={"chat_id": CHAT_ID, "text": text})

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    kb = [[InlineKeyboardButton("✅ বট চালু", callback_data="on"), InlineKeyboardButton("⛔ বট বন্ধ", callback_data="off")]]
    await update.message.reply_text("বট রেডি ভাই।", reply_markup=InlineKeyboardMarkup(kb))

async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global bot_on
    qq = update.callback_query
    await qq.answer()
    if qq.data == "on":
        bot_on = True
        await qq.edit_message_text("✅ বট চালু হয়ে গেছে ভাই।")
    else:
        bot_on = False
        await qq.edit_message_text("⛔ বট বন্ধ হয়ে গেছে ভাই।")

async def check_and_send(context: ContextTypes.DEFAULT_TYPE):
    global bot_on
    if not bot_on: return
    best = find_best_market()
    if not best: return
    pair, direction, arrow, score = best
    now = datetime.now().strftime("%H:%M:%S")
    await send_msg(f"⚠️ রেডি থাকো ভাই\nমার্কেট: {pair}\n{direction} যাবে {arrow}\nপ্রফিটের সম্ভাবনা: {score}%\n🕐 টাইম: {now}")
    await asyncio.sleep(10)
    now2 = datetime.now().strftime("%H:%M:%S")
    await send_msg(f"✅ এখন ট্রেড নিন\nমার্কেট: {pair}\n{direction} {arrow} চাপ দিন\n১ মিনিটের ট্রেড\n🕐 টাইম: {now2}")
    await asyncio.sleep(60)
    candles = get_quotex_candles(pair, "1m", 5)
    if len(candles) >= 2:
        last_c = candles[-1]
        win = (last_c['close'] > last_c['open'] and direction == "উপরে") or (last_c['close'] < last_c['open'] and direction == "নিচে")
        now3 = datetime.now().strftime("%H:%M:%S")
        if win:
            await send_msg(f"✅ জিতছো ভাই! {pair} {direction} {arrow}\n🕐 টাইম: {now3}")
        else:
            await send_msg(f"❌ হারছো ভাই! {pair} {direction} {arrow}\n🕐 টাইম: {now3}")

if __name__ == "__main__":
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button))
    app.job_queue.run_repeating(check_and_send, interval=120, first=10)
    print("বট চালু...")
    app.run_polling()
