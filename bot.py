import os
import threading
import time
import datetime
from http.server import BaseHTTPRequestHandler
from http.server import HTTPServer
import yfinance as yf
import pandas as pd
import numpy as np
from telegram import Bot
import asyncio

def run_server():
    port = int(os.environ.get("PORT", 10000))
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"OK")
        def log_message(self, *a):
            pass
    HTTPServer(('0.0.0.0', port), H).serve_forever()

threading.Thread(target=run_server, daemon=True).start()

TOKEN = os.environ.get("BOT_TOKEN", "")
CHAT_ID = os.environ.get("CHAT_ID", "")
MARKET = "USD/EGP"
SYMBOL = "EGP=X"

async def send_msg(text):
    bot = Bot(token=TOKEN)
    await bot.send_message(chat_id=CHAT_ID, text=text)

def analyze():
    try:
        df = yf.download(SYMBOL, period="2d", interval="1m")
        if df is None or df.empty:
            return None
        if len(df) < 30:
            return None
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df = df.dropna()
        close = df['Close'].values.flatten()
        open_ = df['Open'].values.flatten()
        high = df['High'].values.flatten()
        low = df['Low'].values.flatten()
        vol = df['Volume'].values.flatten()
        price = float(close[-1])
        o = float(open_[-1])
           h = float(high[-1])
        l = float(low[-1])
        c = float(close[-1])
        prev_o = float(open_[-2])
        prev_c = float(close[-2])
        body = abs(c - o)
        rng = h - l
       if rng ==     0:
        rng = 0.0001
    up_wick = h - max(o, c)
    low_wick = min(o, c) - l
    body_ratio = body / rng
    s_close = pd.Series(close)
    ema9 = s_close.ewm(span=9).mean().iloc[-1]
    ema21 = s_close.ewm(span=21).mean().iloc[-1]
    trend_up = ema9 > ema21
    trend_down = ema9 < ema21
    if trend_up:
        trend_score = 20
    elif trend_down:
        trend_score = -20
    else:
        trend_score = 0
    delta = s_close.diff()
    g = delta.where(delta > 0, 0)
    lo = -delta.where(delta < 0, 0)
    gain = g.rolling(14).mean()
    loss = lo.rolling(14).mean()
    rs = gain / loss
    rsi = float(100 - (100 / (1 + rs)).iloc[-1])
    if rsi < 32:
        rsi_score = 25
    elif rsi < 40:
        rsi_score = 15
    elif rsi > 68:
        rsi_score = -25
    elif rsi > 60:
        rsi_score = -15
    else:
        rsi_score = 0
    ema12 = s_close.ewm(span=12).mean()
    ema26 = s_close.ewm(span=26).mean()
    macd_line = ema12 - ema26
    macd = float(macd_line.iloc[-1])
    macd_sig = float(macd_line.ewm(span=9).mean().iloc[-1])
    if macd > macd_sig:
        macd_score = 15
    else:
        macd_score = -15
    pattern_score = 0
    is_hammer = low_wick > body * 2
    is_hammer = is_hammer and up_wick < body * 0.5
    is_hammer = is_hammer and c > o
    is_shoot = up_wick > body * 2
    is_shoot = is_shoot and low_wick < body * 0.5
    is_shoot = is_shoot and c < o
    is_bull = prev_c < prev_o and c > o
    is_bull = is_bull and c > prev_o and o < prev_c
    is_bear = prev_c > prev_o and c < o
    is_bear = is_bear and c < prev_o and o > prev_c
    is_green = body_ratio > 0.7 and c > o
    is_red = body_ratio > 0.7 and c < o
    is_doji = body_ratio < 0.1
    if is_hammer:
        pattern_score = 25
    elif is_shoot:
        pattern_score = -25
    elif is_bull:
        pattern_score = 30
    elif is_bear:
        pattern_score = -30
    elif is_green:
        pattern_score = 15
    elif is_red:
        pattern_score = -15
    recent_high = float(np.max(high[-20:]))
    recent_low = float(np.min(low[-20:]))
    sr_score = 0
    if abs(price - recent_low) / price < 0.001:
        sr_score = 15
    elif abs(price - recent_high) / price < 0.001:
        sr_score = -15
    avg_vol = float(np.mean(vol[-20:]))
    vol_ok = vol[-1] >= avg_vol * 0.8
    if is_doji:
        return None
    if not vol_ok and abs(pattern_score) < 25:
        return None
    total = trend_score + rsi_score
    total = total + macd_score + pattern_score + sr_score
    power = abs(total)
    if power < 40:
        return None
    if power >= 95:
        conf = 88
    elif power >= 80:
        conf = 82 + int((power - 80) / 3)
    elif power >= 65:
        conf = 77 + int((power - 65) / 3)
    elif power >= 50:
        conf = 72 + int((power - 50) / 3)
    else:
        conf = 68 + int((power - 40) / 2)
    if total > 0:
        cf = 0
        if trend_up:
            cf = cf + 1
        if rsi_score > 0:
            cf = cf + 1
        if pattern_score > 0:
            cf = cf + 1
        if cf < 2:
            return None
        return ("CALL / উপরে", conf)
       else:
        cf = 0
        if trend_down:
            cf = cf + 1
        if rsi_score < 0:
            cf = cf + 1
        if pattern_score < 0:
            cf = cf + 1
        if cf < 2:
            return None
        return ("PUT / নিচে", conf)
        except:
        return None

        print("FINAL BOT চালু")

        while True:
        now = datetime.datetime.now()
        if now.second == 50:
        res = analyze()
        if res:
            direction, conf = res
            m1 = "⏳ রেডি থাকো ভাই!\n"
            m1 = m1 + "📊 মার্কেট: " + MARKET + "\n"
            m1 = m1 + "🕯️ পরের ক্যান্ডেল: " + direction + "\n"
            m1 = m1 + "✅ চান্স: " + str(conf) + "%"
            asyncio.run(send_msg(m1))
            time.sleep(10)
            m2 = "✅ এখন ঢুকো ভাই!\n"
            m2 = m2 + "📊 মার্কেট: " + MARKET + " - "
            m2 = m2 + direction + " চাপ দাও"
            asyncio.run(send_msg(m2))
            time.sleep(50)
          time.sleep(1)
