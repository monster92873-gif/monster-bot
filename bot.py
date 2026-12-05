import os, asyncio, requests
from datetime import datetime
from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes
# Patch
try:
    import httpx
    httpx.Response.reason_phrase = property(lambda self: getattr(self, "reason", "") or "")
except Exception:
    pass
try:
    import requests
    requests.models.Response.reason_phrase = property(lambda self: getattr(self, "reason", "") or "")
except Exception:
    pass
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")
EMAIL = os.getenv("QUOTEX_EMAIL")
PASSWORD = os.getenv("QUOTEX_PASSWORD")
REAL_PAIRS = ["USD/EGP", "EUR/USD", "GBP/USD", "USD/JPY", "AUD/USD", "USD/CAD", "EUR/GBP", "USD/CHF"]
bot_on = True
if not EMAIL or not PASSWORD:
    print("❌ .env ফাইলে EMAIL / PASSWORD পাই নাই ভাই")
    exit()
q = Quotex(EMAIL, PASSWORD)
check, reason = asyncio.run(q.connect())
if not check:
    print(f"❌ লগিন হয় নাই: {reason}")
    exit()
print("✅ Quotex এ সেফভাবে লগিন হয়ে গেছে")
q.change_account("PRACTICE")
def get_quotex_candles(pair, timeframe="1m", count=100):
    seconds = {"1m": 60, "5m": 300, "15m": 900}[timeframe]
    candles = q.get_candles(pair, seconds, count)
    out = []
    for c in candles:
        out.append({'open': c['open'], 'high': c['max'], 'low': c['min'], 'close': c['close'], 'volume': c.get('volume', 100)})
    return out
def get_spread(pair):
    try:
        return q.get_spread(pair)
    except:
        return 0.0005
def get_ema(candles, period=14):
    if len(candles) < period:
        return 0
    return sum(c['close'] for c in candles[-period:]) / period
def get_rsi(candles, period=14):
    if len(candles) < period + 1:
        return 50
    gains = 0
    losses = 0
    for i in range(-period, 0):
        d = candles[i]['close'] - candles[i-1]['close']
        if d > 0:
            gains += d
        else:
            losses += -d
    if losses == 0:
        return 70
    return 100 - (100 / (1 + gains / losses))
def analyze_market(pair):
    c1 = get_quotex_candles(pair, "1m", 100)
    c5 = get_quotex_candles(pair, "5m", 50)
    c15 = get_quotex_candles(pair, "15m", 50)
    if len(c1) < 20:
        return None
    last = c1[-1]
    prev = c1[-2]
    candle_up = last['close'] > last['open']
    ema = get_ema(c1)
    rsi = get_rsi(c1)
    ema_up = last['close'] > ema
    break_high = last['close'] > prev['high']
    high = max(c['high'] for c in c1[-5:])

    if not good_session:
        score -= 6
    now_str = datetime.now().strftime("%H:%M")
    if now_str in ["18:30", "20:30", "14:30"]:
        score -= 12
    if candle_up and not trend_up:
        score -= 12
    if (not candle_up) and trend_up:
        score -= 12
    if score >= 50:
        direction = "উপরে"
        arrow = "⬆️"
    else:
        direction = "নিচে"
        arrow = "⬇️"
        score = 100 - score
    if score < 52:
        return None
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
    if not bot_on:
        return
    best = find_best_market()
    if not best:
        return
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
