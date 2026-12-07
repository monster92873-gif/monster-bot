import asyncio
import os
import logging
import threading
import time
from datetime import datetime
import pytz
from flask import Flask
from telegram import InlineKeyboardButton
from telegram import InlineKeyboardMarkup
from telegram import Update
from telegram.ext import ApplicationBuilder
from telegram.ext import CommandHandler
from telegram.ext import CallbackQueryHandler
from telegram.ext import ContextTypes
import yfinance as yf

app = Flask(__name__)

@app.route('/')
def home():
    return "Bot is running..."

def run_web():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

threading.Thread(
    target=run_web,
    daemon=True
).start()

TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "0") or 0)
logging.basicConfig(level=logging.INFO)

STATE = {}
STATE["on"] = True
STATE["auto"] = True
STATE["last_signal_min"] = ""
STATE["last_dir"] = ""
STATE["last_signal_time"] = 0
STATE["wins"] = 0
STATE["losses"] = 0
STATE["consecutive_loss"] = 0
STATE["stopped_today"] = False
STATE["chat_id"] = 0

MARKETS = {}
MARKETS["EUR/USD"] = "EURUSD=X"
MARKETS["GBP/USD"] = "GBPUSD=X"
MARKETS["USD/JPY"] = "USDJPY=X"
MARKETS["AUD/USD"] = "AUDUSD=X"
MARKETS["USD/CAD"] = "USDCAD=X"
MARKETS["GBP/JPY"] = "GBPJPY=X"
MARKETS["EUR/GBP"] = "EURGBP=X"
MARKETS["USD/CHF"] = "USDCHF=X"

NEWS_HOURS = []
NEWS_HOURS.append((13, 30))
NEWS_HOURS.append((14, 30))
NEWS_HOURS.append((18, 30))
NEWS_HOURS.append((19, 30))

def get_chat():
    if STATE["chat_id"] != 0:
        return STATE["chat_id"]
    return ADMIN_ID

def analyze(symbol):
    try:
        df = yf.download(
            symbol,
            period="1d",
            interval="1m",
            progress=False
        )
        if df is None:
            return None
        if len(df) < 100:
            return None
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
        rsi = 100 - (100 / (1 + rs))
        exp1 = close.ewm(span=12).mean()
        exp2 = close.ewm(span=26).mean()
        macd = exp1 - exp2
        macd_sig = macd.ewm(span=9).mean()
        last = float(close.iloc[-1])
        prev_high = float(high.iloc[-11:-1].max())
        prev_low = float(low.iloc[-11:-1].min())
        score = 30
        rsi_val = float(rsi.iloc[-1])
        macd_val = float(macd.iloc[-1])
        macd_sig_val = float(macd_sig.iloc[-1])
        macd_diff = abs(macd_val - macd_sig_val)
        if ema9.iloc[-1] > ema21.iloc[-1] > ema50.iloc[-1]:
            direction = "up"
            score = score + 15
        elif ema9.iloc[-1] < ema21.iloc[-1] < ema50.iloc[-1]:
            direction = "down"
            score = score + 15
        else:
            if close.iloc[-1] > close.iloc[-2]:
                direction = "up"
            else:
                direction = "down"
            score = score + 2
        if direction == "up":
            if 55 < rsi_val < 68:
                score = score + 12
            elif 50 < rsi_val <= 55:
                score = score + 5
            elif rsi_val >= 70:
                score = score + 2
            else:
                score = score - 5
            if macd_val > macd_sig_val:
                score = score + 10
                score = score + min(8, int(macd_diff * 1000))
            else:
                score = score - 8
            if last > prev_high:
                score = score + 12
        else:
            if 32 < rsi_val < 45:
                score = score + 12
            elif 45 <= rsi_val < 50:
                score = score + 5
            elif rsi_val <= 30:
                score = score + 2
            else:
                score = score - 5
            if macd_val < macd_sig_val:
                score = score + 10
                score = score + min(8, int(macd_diff * 1000))
            else:
                score = score - 8
            if last < prev_low:
                score = score + 12
        hi20 = float(high.iloc[-20:].max())
        lo20 = float(low.iloc[-20:].min())
        atr_range = (hi20 - lo20) / last * 100
        if atr_range < 0.03:
            score = score - 15
        elif atr_range < 0.05:
            score = score - 8
        elif atr_range > 0.12:
            score = score + 5
        if score < 25:
            score = 25
        if score > 95:
            score = 95
        score = int(score)
        out = {}
        out["direction"] = direction
        out["score"] = score
        out["price"] = last
        return out
    except Exception as e:
        logging.error(e)
        return None

def find_best():
    best = None
    best_name = ""
    for name in MARKETS:
        sym = MARKETS[name]
        r = analyze(sym)
        if r is None:
            continue
        if best is None:
            best = r
            best_name = name
        elif r["score"] > best["score"]:
            best = r
            best_name = name
    return best_name, best

async def start(update, context):
    STATE["chat_id"] = update.effective_chat.id
    STATE["on"] = True
    STATE["stopped_today"] = False
    kb = []
    row = []
    row.append(
        InlineKeyboardButton(
            "✅ বট চালু",
            callback_data="on"
        )
    )
    row.append(
        InlineKeyboardButton(
            "❌ বট বন্ধ",
            callback_data="off"
        )
    )
    kb.append(row)
    txt = "👋 মনস্টার বট চালু আছে\n"
    txt = txt + "এখন থেকে সিগন্যাল এইখানেই আসবে"
    await update.message.reply_text(
        txt,
        reply_markup=InlineKeyboardMarkup(kb)
    )

async def test_cmd(update, context):
    STATE["chat_id"] = update.effective_chat.id
    await update.message.reply_text(
        "টেস্ট করতেছি ভাই, ২০ সেকেন্ড ওয়েট করো..."
    )
    name, res = find_best()
    if not res:
        await update.message.reply_text(
            "মার্কেট ডাটা পাই নাই, আবার /test দাও"
        )
        return
    if res["direction"] == "up":
        d = "উপরে ⬆️"
    else:
        d = "নিচে ⬇️"
    msg = "⚠️ রেডি থাকো ভাই\n"
    msg = msg + "মার্কেট: " + name + "\n"
    msg = msg + d + " যাবে\n"
    msg = msg + "প্রফিটের সম্ভাবনা: "
    msg = msg + str(res["score"]) + "%"
    await update.message.reply_text(msg)

async def button(update, context):
    q = update.callback_query
    await q.answer()
    STATE["chat_id"] = q.message.chat.id
    if q.data == "on":
        STATE["on"] = True
        STATE["stopped_today"] = False
    if q.data == "off":
        STATE["on"] = False
    if STATE["on"]:
        st = "চালু"
    else:
        st = "বন্ধ"
    await q.edit_message_text(
        "হইছে ভাই। বট এখন: " + st
    )

async def auto_loop(app):
    while True:
        try:
            await asyncio.sleep(10)
            now = datetime.now(
                pytz.timezone('Asia/Dhaka')
            )
            is_news = False
            for h, m in NEWS_HOURS:
                if now.hour == h and now.minute == m:
                    is_news = True
            if is_news:
                continue
            chat = get_chat()
            if chat == 0:
                continue
            if now.hour == 23 and now.minute == 59:
                if STATE["wins"] + STATE["losses"] > 0:
                    msg = "📊 আজকের রিপোর্ট\n"
                    msg = msg + "জিতছে: " + str(STATE["wins"]) + "টা\n"
                    msg = msg + "হারছে: " + str(STATE["losses"]) + "টা"
                    await app.bot.send_message(chat, msg)
                    STATE["wins"] = 0
                    STATE["losses"] = 0
                await asyncio.sleep(60)
                continue
            if not STATE["on"]:
                continue
            if STATE["stopped_today"]:
                continue
            if not STATE["auto"]:
                continue
            now_ts = time.time()
            if now_ts - STATE["last_signal_time"] < 180:
                continue
            minute_key = now.strftime("%H:%M")
            if minute_key == STATE["last_signal_min"]:
                continue
            name, res = find_best()
            if not res:
                continue
            if res["score"] < 30:
                continue
            if res["direction"] == "up":
                direction_bangla = "উপরে ⬆️"
            else:
                direction_bangla = "নিচে ⬇️"
            STATE["last_signal_min"] = minute_key
            STATE["last_dir"] = res["direction"]
            STATE["last_signal_time"] = now_ts
            msg1 = "⚠️ রেডি থাকো ভাই\n"
            msg1 = msg1 + "মার্কেট: " + name + "\n"
            msg1 = msg1 + direction_bangla + " যাবে\n"
            msg1 = msg1 + "প্রফিটের সম্ভাবনা: "
            msg1 = msg1 + str(res["score"]) + "%"
            await app.bot.send_message(chat, msg1)
            await asyncio.sleep(10)
            msg2 = "✅ এখন ট্রেড নিন\n"
            msg2 = msg2 + "মার্কেট: " + name + "\n"
            msg2 = msg2 + direction_bangla + " চাপ দিন\n"
            msg2 = msg2 + "১ মিনিটের ট্রেড"
            await app.bot.send_message(chat, msg2)
            entry = res["price"]
            await asyncio.sleep(60)
            df2 = yf.download(
                MARKETS[name],
                period="1d",
                interval="1m",
                progress=False
            )
            if df2 is not None and len(df2) > 0:
                exit_price = float(df2['Close'].iloc[-1])
                if res["direction"] == "up":
                    win = exit_price > entry
                else:
                    win = exit_price < entry
                if win:
                    STATE["wins"] = STATE["wins"] + 1
                    STATE["consecutive_loss"] = 0
                    msgw = "🎉 জিতছো ভাই\n"
                    msgw = msgw + "মার্কেট: " + name + "\n"
                    msgw = msgw + "রেজাল্ট: WIN ✅"
                    await app.bot.send_message(chat, msgw)
                else:
                    STATE["losses"] = STATE["losses"] + 1
                    STATE["consecutive_loss"] = STATE["consecutive_loss"] + 1
                    msgl = "😔 হারছো ভাই\n"
                    msgl = msgl + "মার্কেট: " + name + "\n"
                    msgl = msgl + "রেজাল্ট: LOSS ❌"
                    await app.bot.send_message(chat, msgl)
                    if STATE["consecutive_loss"] >= 3:
                        STATE["stopped_today"] = True
                        msgstop = "⛔ ভাই আজকে আর ট্রেড নিও না, "
                        msgstop = msgstop + "পরপর ৩টা হারছো। "
                        msgstop = msgstop + "বট নিজে বন্ধ হয়ে গেলো।"
                        await app.bot.send_message(chat, msgstop)
        except Exception as e:
            logging.error(e)
            await asyncio.sleep(10)

async def post_init(app):
    asyncio.create_task(auto_loop(app))

def main():
    if not TOKEN:
        print("BOT_TOKEN নাই")
        return
    print("Bot is running...")
    application = ApplicationBuilder()
    application = application.token(TOKEN)
    application = application.post_init(post_init)
    application = application.build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("test", test_cmd))
    application.add_handler(CallbackQueryHandler(button))
    application.run_polling()

if __name__ == "__main__":
    main()
