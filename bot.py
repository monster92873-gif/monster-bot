import os, asyncio, requests
from datetime import datetime
from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler
from pyquotex.stable_api import Quotex

# Patch for pyquotex - reason_phrase fix
try:
    import httpx
    httpx.Response.reason_phrase = property(lambda self: getattr(self, "reason", "") or "")
except Exception:
    pass
try:
    import requests as _req
    _req.models.Response.reason_phrase = property(lambda self: getattr(self, "reason", "") or "")
except Exception:
    pass

load_dotenv()

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")
EMAIL = os.getenv("QUOTEX_EMAIL")
PASSWORD = os.getenv("QUOTEX_PASSWORD")

REAL_PAIRS = ["USD/EGP", "EUR/USD", "GBP/USD", "USD/JPY", "AUD/USD", "EUR/JPY", "USD/CHF", "GBP/JPY", "EUR/GBP", "USD/CAD", "AUD/JPY", "NZD/USD"]

bot_on = True
q = None

if not EMAIL or not PASSWORD:
    print("EMAIL / PASSWORD missing in .env")
    exit()

def get_ema(prices, period=10):
    if len(prices) < period:
        return None
    k = 2 / (period + 1)
    ema = prices[0]
    for p in prices[1:]:
        ema = p * k + ema * (1 - k)
    return ema

def get_rsi(prices, period=14):
    if len(prices) < period + 1:
        return 50
    gains = 0
    losses = 0
    for i in range(1, period + 1):
        diff = prices[i] - prices[i - 1]
        if diff >= 0:
            gains += diff
        else:
            losses += -diff
    avg_gain = gains / period
    avg_loss = losses / period
    if avg_loss == 0:
        return 100
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))

async def connect_quotex():
    global q
    q = Quotex(email=EMAIL, password=PASSWORD)
    check, reason = await q.connect()
    print("Quotex connect:", check, reason)
    return check

async def get_quotex_candles(asset):
    global q
    try:
        if not q or not q.is_connected():
            await connect_quotex()
        candles = await q.get_candles(asset, 60, 30, 1)
        if not candles:
            return None
        return candles
    except Exception as e:
        print("Candle error:", asset, e)
        return None

def analyze_market(candles):
    if not candles or len(candles) < 20:
        return None, 0, "NO DATA"
    closes = [c["close"] for c in candles]
    ema10 = get_ema(closes, 10)
    ema20 = get_ema(closes, 20)
    rsi = get_rsi(closes, 14)
    last = candles[-1]
    prev = candles[-2]
    score = 50
    trend_up = closes[-1] > closes[-5]
    hour = datetime.now().hour
    good_session = hour >= 8 and hour <= 22
    if ema10 and ema20:
        if ema10 > ema20:
            score += 10
        else:
            score -= 10
    if rsi < 30:
        score += 15
    elif rsi > 70:
        score -= 15
    if last["close"] > prev["close"]:
        score += 5
    else:
        score -= 5
    if good_session:
        score += 5
    if score >= 65:
        signal = "CALL"
    elif score <= 35:
        signal = "PUT"
    else:
        signal = "WAIT"
    return signal, score, f"RSI {round(rsi,1)}"

async def find_best_market():
    best = None
    best_score = 0
    for pair in REAL_PAIRS:
        candles = await get_quotex_candles(pair)
        if not candles:
            continue
        signal, score, info = analyze_market(candles)
        if signal in ["CALL", "PUT"]:
            strength = abs(score - 50)
            if strength > best_score:
                best_score = strength
                best = (pair, signal, score, info)
    return best

async def send_msg(app, text, reply_markup=None):
    try:
        await app.bot.send_message(chat_id=CHAT_ID, text=text, reply_markup=reply_markup, parse_mode="HTML")
    except Exception as e:
        print("Send error:", e)

async def start(update, context):
    global bot_on
    bot_on = True
    keyboard = [[InlineKeyboardButton("Stop", callback_data="stop")]]
    await update.message.reply_text(
        "Monster Bot Started\nConnecting to Quotex...",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    check = await connect_quotex()
    if check:
        balance = await q.get_balance()
        await update.message.reply_text(f"Quotex Login Success\nBalance: {balance}")
    else:
        await update.message.reply_text("Quotex Login Failed, check Render Logs")

async def button(update, context):
    global bot_on
    query = update.callback_query
    await query.answer()
    if query.data == "stop":
        bot_on = False
        await query.message.reply_text("Bot Stopped")

async def background_loop(app):
    await asyncio.sleep(10)
    while True:
        try:
            if bot_on:
                best = await find_best_market()
                if best:
                    pair, signal, score, info = best
                    now = datetime.now().strftime("%H:%M:%S")
                    msg = f"MONSTER SIGNAL\n\nPair: {pair}\nSignal: {signal}\nScore: {score}\nInfo: {info}\nTime: {now}"
                    await send_msg(app, msg)
        except Exception as e:
            print("Loop error:", e)
        await asyncio.sleep(60)

def main():
    if not TELEGRAM_TOKEN:
        print("TELEGRAM_TOKEN missing")
        return
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button))

    async def post_init(app):
        asyncio.create_task(background_loop(app))

    app.post_init = post_init
    print("Bot Running...")
    app.run_polling()

if __name__ == "__main__":
    main()
