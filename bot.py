
import os, threading, time, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
import yfinance as yf
import pandas as pd
import numpy as np
from telegram import Bot
import asyncio

# Render চালু রাখার জন্য ছোট সার্ভার
def run_server():
    port = int(os.environ.get("PORT", 10000))
    class H(BaseHTTPRequestHandler):
        def do_GET(self): self.send_response(200); self.end_headers(); self.wfile.write(b"OK")
        def log_message(self, *a): pass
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
        if df is None or df.empty or len(df) < 30: return None
        if isinstance(df.columns, pd.MultiIndex): df.columns = df.columns.get_level_values(0)
        df = df.dropna()
        close = df['Close'].values.flatten()
        open_ = df['Open'].values.flatten()
        high = df['High'].values.flatten()
        low = df['Low'].values.flatten()
        vol = df['Volume'].values.flatten() if 'Volume' in df else np.ones(len(df))

        price = float(close[-1])
        o, h, l, c = float(open_[-1]), float(high[-1]), float(low[-1]), float(close[-1])
        prev_o, prev_c = float(open_[-2]), float(close[-2])
        body = abs(c - o)
        candle_range = h - l if h != l else 0.0001
        upper_wick = h - max(o, c)
        lower_wick = min(o, c) - l
        body_ratio = body / candle_range

        # --- 1. TREND : EMA 9 / 21 ---
        ema9 = pd.Series(close).ewm(span=9).mean().iloc[-1]
        ema21 = pd.Series(close).ewm(span=21).mean().iloc[-1]
        trend_up = ema9 > ema21
        trend_down = ema9 < ema21
        trend_score = 20 if trend_up else -20 if trend_down else 0

        # --- 2. RSI : মোমেন্টাম ---
        delta = pd.Series(close).diff()
        gain = delta.where(delta > 0, 0).rolling(14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
        rsi = float(100 - (100 / (1 + gain/loss)).iloc[-1])
        rsi_score = 25 if rsi < 32 else 15 if rsi < 40 else -25 if rsi > 68 else -15 if rsi > 60 else 0

        # --- 3. MACD ---
        ema12 = pd.Series(close).ewm(span=12).mean()
        ema26 = pd.Series(close).ewm(span=26).mean()
        macd = float((ema12 - ema26).iloc[-1])
        macd_sig = float((ema12 - ema26).ewm(span=9).mean().
