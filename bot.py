import os, asyncio, requests, time
from datetime import datetime
from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes
from pyquotex.stable_api import Quotex

load_dotenv()

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")
EMAIL = os.getenv("QUOTEX_EMAIL")
PASSWORD = os.getenv("QUOTEX_PASSWORD")

REAL_PAIRS = ["USD/EGP", "EUR/USD", "GBP/USD", "USD/JPY", "AUD/USD", "USD/CAD", "EUR/GBP", "USD/CHF"]
bot_on = True

if not EMAIL or not PASSWORD:
    print("❌ EMAIL / PASSWORD পাই নাই")
    exit()

q = Quotex(EMAIL, PASSWORD)

async def do_login():
    check, reason = await q.connect()
    if not check:
        print(f"❌ লগিন হয় নাই: {reason}")
        exit()
    print("✅ Quotex এ লগিন হয়ে গেছে")
    await q.change_account("PRACTICE")

asyncio.run(do_login())

async def get_quotex_candles(pair, timeframe="1m", count=100):
    seconds = {"1m": 60, "5m": 300, "15m": 900}[timeframe]
    candles = await q.get_candles(pair, seconds, count, time.time())
    out = []
    for c in candles:
        one = {}
        one["open"] = c["open"]
        one["high"] = c["max"]
        one["low"] = c["min"]
        one["close"] = c["close"]
        one["volume"] = c.get("volume", 100)
        out.append(one)
    return out

def get_spread(pair):
    try:
        return q.get_spread(pair)
    except:
        return 0.0005

def get_ema(candles, period=14):
    if len(candles) < period:
        return 0
    return sum
