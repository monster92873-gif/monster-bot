import asyncio,os,logging,threading,time
from datetime import datetime
import pytz
from flask import Flask
from telegram import InlineKeyboardButton,InlineKeyboardMarkup,Update
from telegram.ext import ApplicationBuilder,CommandHandler,CallbackQueryHandler,ContextTypes
import yfinance as yf
import pandas as pd
app=Flask(__name__)
@app.route('/')
def home():
 return "Bot is running..."
def run_web():
 app.run(host="0.0.0.0",port=int(os.environ.get("PORT",10000)))
threading.Thread(target=run_web,daemon=True).start()
TOKEN=os.getenv("BOT_TOKEN","").strip()
ADMIN_ID=int(os.getenv("ADMIN_ID","0") or 0)
logging.basicConfig(level=logging.INFO)
STATE={"on":True,"auto":True,"last_min":"","last_time":0,"wins":0,"losses":0,"closs":0,"stopped":False,"chat":0}
MARKETS={"EUR/USD":"EURUSD=X","GBP/USD":"GBPUSD=X","USD/JPY":"USDJPY=X","AUD/USD":"AUDUSD=X","USD/CAD":"USDCAD=X","GBP/JPY":"GBPJPY=X","EUR/GBP":"EURGBP=X","USD/CHF":"USDCHF=X"}
NEWS=[(13,30),(14,30),(18,30),(19,30)]
def get_chat():
 return STATE["chat"] if STATE["chat"]!=0 else ADMIN_ID
def S(x):
 return x.iloc[:,0] if isinstance(x,pd.DataFrame) else x
def analyze(sym):
 try:
  df=yf.download(sym,period="1d",interval="1m",progress=False,auto_adjust=False)
  if df is None or len(df)<100:
   return None
  close=S(df['Close']);high=S(df['High']);low=S(df['Low'])
  e9=close.ewm(span=9).mean();e21=close.ewm(span=21).mean();e50=close.ewm(span=50).mean()
  d=close.diff();g=d.clip(lower=0).rolling(14).mean();l=-d.clip(upper=0).rolling(14).mean()
  rsi=100-(100/(1+(g/(l+0.000001))))
  m=close.ewm(span=12).mean()-close.ewm(span=26).mean();ms=m.ewm(span=9).mean()
  last=float(close.iloc[-1]);ph=float(high.iloc[-11:-1].max());pl=float(low.iloc[-11:-1].min())
  score=30;rv=float(rsi.iloc[-1]);mv=float(m.iloc[-1]);msv=float(ms.iloc[-1]);md=abs(mv-msv)
  if e9.iloc[-1]>e21.iloc[-1]>e50.iloc[-1]:
   dr="up";score+=15
  elif e9.iloc[-1]<e21.iloc[-1]<e50.iloc[-1]:
   dr="down";score+=15
  else:
   dr="up" if close.iloc[-1]>close.iloc[-2] else "down";score+=2
  if dr=="up":
   if 55<rv<68: score+=12
   elif 50<rv<=55: score+=5
   elif rv>=70: score+=2
   else: score-=5
   if mv>msv: score+=10+min(8,int(md*1000))
   else
