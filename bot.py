import asyncio,os,logging,threading,time
from datetime import datetime
import pytz
from flask import Flask
from telegram import InlineKeyboardButton,InlineKeyboardMarkup,Update
from telegram.ext import ApplicationBuilder,CommandHandler,CallbackQueryHandler,ContextTypes
import yfinance as yf
import pandas as pd
import numpy as np
NL=chr(10)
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
STATE={"on":True,"last_min":"","last_time":0,"chat":0}
MARKETS={"EUR/USD":"EURUSD=X","GBP/USD":"GBPUSD=X","USD/JPY":"USDJPY=X","AUD/USD":"AUDUSD=X","USD/CAD":"USDCAD=X","GBP/JPY":"GBPJPY=X","EUR/GBP":"EURGBP=X","USD/CHF":"USDCHF=X"}
def get_chat():
 return STATE["chat"] if STATE["chat"]!=0 else ADMIN_ID
def S(x):
 return x.iloc[:,0] if isinstance(x,pd.DataFrame) else x
def analyze(sym):
 try:
  df=yf.download(sym,period="1d",interval="1m",progress=False,auto_adjust=False)
  if df is None or len(df)<100:
   return None
  close=S(df['Close']);high=S(df['High']);low=S(df['Low']);open_=S(df['Open']);vol=S(df['Volume'])
  e9=close.ewm(span=9).mean();e21=close.ewm(span=21).mean();e50=close.ewm(span=50).mean()
  d=close.diff();g=d.clip(lower=0).rolling(14).mean();l=-d.clip(upper=0).rolling(14).mean()
  rsi=100-(100/(1+(g/(l+0.000001))))
  m=close.ewm(span=12).mean()-close.ewm(span=26).mean();ms=m.ewm(span=9).mean()
  ma20=close.rolling(20).mean();std20=close.rolling(20).std()
  up=ma20+2*std20;dn=ma20-2*std20
  avg_vol=float(vol.iloc[-20:].mean());cur_vol=float(vol.iloc[-1])
  vol_ok=cur_vol>avg_vol
  sup=float(low.iloc[-50:].min());res=float(high.iloc[-50:].max())
  last=float(close.iloc[-1])
  o0=float(open_.iloc[-1]);c0=float(close.iloc[-1]);h0=float(high.iloc[-1]);l0=float(low.iloc[-1])
  o1=float(open_.iloc[-2]);c1=float(close.iloc[-2])
  body=abs(c0-o0);upper=h0-max(c0,o0);lower=min(c0,o0)-l0
  pattern="";pat_score=0;pat_dir=""
  if c0>o0 and c1<o1 and c0>=o1 and o0<=c1:
   pattern="Bullish Engulfing";pat_score=18;pat_dir="up"
  elif c0<o0 and c1>o1 and c0<=o1 and o0>=c1:
   pattern="Bearish Engulfing";pat_score=18;pat_dir="down"
  elif lower>body*2 and upper<body*0.5 and c0>o0:
   pattern="Hammer";pat_score=15;pat_dir="up"
  elif upper>body*2 and lower<body*0.5 and c0<o0:
   pattern="Shooting Star";pat_score=15;pat_dir="down"
  elif body<=(h0-l0)*0.1:
   pattern="Doji";pat_score=-5;pat_dir=""
  elif lower>body*2.5 and c0>o0:
   pattern="Pin Bar";pat_score=12;pat_dir="up"
  elif upper>body*2.5 and c0<o0:
   pattern="Pin Bar";pat_score=12;pat_dir="down"
  if e9.iloc[-1]>e21.iloc[-1]>e50.iloc[-1]:
   trend="up";trend_score=15
  elif e9.iloc[-1]<e21.iloc[-1]<e50.iloc[-1]:
   trend="down";trend_score=15
  else:
   trend="up" if c0>float(close.iloc[-2]) else "down";trend_score=2
  if pat_dir!="":
   direction=pat_dir
  else:
   direction=trend
  score=20
  score+=pat_score
  if direction==trend:
   score+=trend_score
  else:
   score-=8
  rv=float(rsi.iloc[-1])
  if direction=="up":
   if 55<rv<68: score+=12
   elif 50<rv<=55: score+=5
   elif rv>=72: score-=10
   elif rv<45: score-=10
  else:
   if 32<rv<45: score+=12
   elif 45<=rv<50: score+=5
   elif rv<=28: score-=10
   elif rv>55: score-=10
  mv=float(m.iloc[-1]);msv=float(ms.iloc[-1]);md=abs(mv-msv)
  if direction=="up":
   if mv>msv: score+=10+min(8,int(md*1000))
   else: score-=10
  else:
   if mv<msv: score+=10+min(8,int(md*1000))
   else: score-=10
  if direction=="up" and last<=float(dn.iloc[-1])*1.001: score+=10
  if direction=="down" and last>=float(up.iloc[-1])*0.999: score+=10
  if direction=="up" and last>=float(up.iloc[-1]): score-=8
  if direction=="down" and last<=float(dn.iloc[-1]): score-=8
  if direction=="up" and abs(last-sup)/last<0.0005: score+=10
  if direction=="down" and abs(last-res)/last<0.0005: score+=10
  if vol_ok: score+=5
  else: score-=5
  atr=(float(high.iloc[-20:].max())-float(low.iloc[-20:].min()))/last*100
  risky=False
  if atr<0.03: score-=15;risky=True
  elif atr<0.05: score-=8;risky=True
  elif atr>0.12: score+=5
  if pattern=="Doji": risky=True
  score=max(25,min(95,int(score)))
  return {"direction":direction,"score":score,"price":last,"pattern":pattern,"risky":risky}
 except Exception as e:
  logging.error(e);return None
def find_best():
 best=None;bn=""
 for n,s in MARKETS.items():
  r=analyze(s);time.sleep(1)
  if r and (best is None or r["score"]>best["score"]):
   best=r;bn=n
 return bn,best
async def start(u,c):
 STATE["chat"]=u.effective_chat.id;STATE["on"]=True
 kb=[[InlineKeyboardButton("✅ বট চালু",callback_data="on"),InlineKeyboardButton("❌ বট বন্ধ",callback_data="off")]]
 txt="👋 মনস্টার বট চালু আছে"+NL+"এখন থেকে সিগন্যাল এইখানেই আসবে"
 await u.message.reply_text(txt,reply_markup=InlineKeyboardMarkup(kb))
async def test_cmd(u,c):
 STATE["chat"]=u.effective_chat.id
 await u.message.reply_text("টেস্ট করতেছি ভাই, পুরা মার্কেট দেখতেছি... ৩০ সেকেন্ড ওয়েট করো")
 n,r=find_best()
 if not r:
  await u.message.reply_text("মার্কেট ডাটা পাই নাই, ২ মিনিট পর আবার /test দাও");return
 d="উপরে ⬆️" if r["direction"]=="up" else "নিচে ⬇️"
 risk_txt=""
 if r["risky"]:
  risk_txt=NL+"⚠️ মার্কেট রিস্কি, সাবধানে"
 pat_txt=""
 if r["pattern"]:
  pat_txt=NL+"প্যাটার্ন: "+r["pattern"]
 msg="⚠️ রেডি থাকো ভাই"+NL+"মার্কেট: "+n+NL+d+" যাবে"+NL+"প্রফিটের সম্ভাবনা: "+str(r["score"])+"%"+pat_txt+risk_txt
 await u.message.reply_text(msg)
async def button(u,c):
 q=u.callback_query;await q.answer();STATE["chat"]=q.message.chat.id
 if q.data=="on": STATE["on"]=True
 if q.data=="off": STATE["on"]=False
 await q.edit_message_text("হইছে ভাই। বট এখন: "+("চালু" if STATE["on"] else "বন্ধ"))
async def auto_loop(app):
 while True:
  try:
   await asyncio.sleep(15)
   now=datetime.now(pytz.timezone('Asia/Dhaka'))
   chat=get_chat()
   if chat==0: continue
   if not STATE["on"]: continue
   if time.time()-STATE["last_time"]<120: continue
   mk=now.strftime("%H:%M")
   if mk==STATE["last_min"]: continue
   n,r=find_best()
   if not r: continue
   d="উপরে ⬆️" if r["direction"]=="up" else "নিচে ⬇️"
   STATE["last_min"]=mk;STATE["last_time"]=time.time()
   risk_txt=""
   if r["risky"]:
    risk_txt=NL+"⚠️ মার্কেট রিস্কি, সাবধানে"
   pat_txt=""
   if r["pattern"]:
    pat_txt=NL+"প্যাটার্ন: "+r["pattern"]
   msg1="⚠️ রেডি থাকো ভাই"+NL+"মার্কেট: "+n+NL+d+" যাবে"+NL+"প্রফিটের সম্ভাবনা: "+str(r["score"])+"%"+pat_txt+risk_txt
   await app.bot.send_message(chat,msg1)
   await asyncio.sleep(10)
   msg2="✅ এখন ট্রেড নিন"+NL+"মার্কেট: "+n+NL+d+" চাপ দিন"+NL+"১ মিনিটের ট্রেড"
   await app.bot.send_message(chat,msg2)
  except Exception as e:
   logging.error(e);await asyncio.sleep(30)
async def post_init(app):
 asyncio.create_task(auto_loop(app))
def main():
 if not TOKEN:
  print("BOT_TOKEN নাই");return
 print("Bot is running...")
 a=ApplicationBuilder().token(TOKEN).post_init(post_init).build()
 a.add_handler(CommandHandler("start",start));a.add_handler(CommandHandler("test",test_cmd));a.add_handler(CallbackQueryHandler(button));a.run_polling()
if __name__=="__main__":
 main()
