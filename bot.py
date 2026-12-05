 
import os, asyncio, requests
from datetime import datetime
from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes
from quotexapi.stable_api import Quotex

load_dotenv()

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
    return sum(c["close"] for c in candles[-period:]) / period

def get_rsi(candles, period=14):
    if len(candles) < period + 1:
        return 50
    gains = 0
    losses = 0
    for i in range(-period, 0):
        d = candles[i]["close"] - candles[i-1]["close"]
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
    candle_up = last["close"] > last["open"]
    ema = get_ema(c1)
    rsi = get_rsi(c1)
    ema_up = last["close"] > ema
    break_high = last["close"] > prev["high"]
    high = max(c["high"] for c in c1[-5:])
    low = min(c["low"] for c in c1[-5:])
    is_sideways = (high - low) < 0.001
    trend_5_up = c5[-1]["close"] > c5[-5]["close"] if len(c5) > 5 else True
    trend_15_up = c15[-1]["close"] > c15[-5]["close"] if len(c15) > 5 else True
    trend_up = trend_5_up and trend_15_up
    vol = last.get("volume", 100)
    avg_vol = sum(c.get("volume", 100) for c in c1[-10:]) / 10
    vol_good = vol > avg_vol
    hour = datetime.now().hour
    good_session = 17 <= hour <= 22
    candle_size = abs(last["close"] - last["open"])
    avg_size = sum(abs(c["close"] - c["open"]) for c in c1[-10:]) / 10
    big_candle = candle_size > avg_size * 2.5
    double_up = candle_up and prev["close"] > prev["open"]
    double_down = (not candle_up) and prev["close"] < prev["open"]
    double_confirm = double_up or double_down
    score = 50
    if ema_up:
        score += 8
    if candle_up:
        score += 8
    if 50 < rsi < 70:
        score += 7
    if break_high:
        score += 7
    if trend_up:
        score += 10
    if vol_good:
        score += 8
    if good_session:
        score
