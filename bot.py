os, logging, threading, time
from datetime import datetime
import pytz
from flask import Flask
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ApplicationBuilder, CommandHandler, CallbackQueryHandler, ContextTypes
import yfinance as yf
import pandas as pd
import numpy as np

app = Flask(__name__)
@app.route('/')
def home(): return "Bot is running..."
def run_web():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
threading.Thread(target=run_web, daemon=True).start()

TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "0") or 0)
logging.basicConfig(level=logging.INFO)

STATE = {"on": True, "auto": True, "last_signal_min": "", "last_dir": "", "last_signal_time": 0, "wins": 0, "losses": 0, "consecutive_loss": 0, "stopped_today": False}
MARKETS = {"EUR/USD":"EURUSD=X","GBP/USD":"GBPUSD=X","USD/JPY":"USDJPY=X","AUD/USD":"AUDUSD=X","USD/CAD":"USDCAD=X","GBP/JPY":"GBPJPY=X","EUR/GBP":"EURGBP=X","USD/CHF":"USDCHF=X"}
NEWS_HOURS = [(13,30),(14,30),(18,30),(19,30)]

def analyze(symbol):
    try:
        df = yf.download(symbol, period="1d", interval="1m", progress=False)
        if df is None or len(df)
