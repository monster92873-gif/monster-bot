import os, asyncio, requests
from datetime import datetime
from dotenv import load_dotenv
from flask import Flask
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes
from quotexapi.stable_api import Quotex

load_dotenv()

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")
EMAIL = os.getenv("QUOTEX_EMAIL")
PASSWORD = os.getenv("QUOTEX_PASSWORD")
PORT = int(os.getenv("PORT", 10000))

REAL_PAIRS = ["USD/EGP", "EUR/USD", "GBP/USD", "USD/JPY", "AUD/USD", "USD/CAD", "EUR/GBP", "USD/CHF"]
bot_on = True

# Flask - Render ফ্রি তে Live থাকার জন্য, এটা না থাকলে Failed দেখায়
app_flask = Flask(__name__)
@app_flask.route("/")
def home():
    return "Monster Bot is Alive!"

if not EMAIL or not PASSWORD:
    print("❌ .env ফাইলে EMAIL / PASSWORD পাই নাই ভাই")
    exit()

q = Quotex(EMAIL, PASSWORD)
check, reason = q.connect()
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
        out.append({'open': c['open'], 'high': c['max'], 'low':
