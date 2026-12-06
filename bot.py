import os, asyncio, requests, threading
from datetime import datetime
from dotenv import load_dotenv
from flask import Flask
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes
load_dotenv()
TELEGRAM_TOKEN=os.getenv("TELEGRAM_TOKEN")
CHAT_ID=os.getenv("CHAT_ID")
bot_on=True
LAST_SIGNAL={"pair":None,"time":None}
app_flask=Flask(__name__)
@app_flask.route('/')
def home(): return "Bot Live"
threading.Thread(target=lambda: app_flask.run(host="0.0.0.0",port=int(os.getenv("PORT",10000))),daemon=True).start()
YAHOO_MAP={"EUR/USD":"EURUSD=X","GBP/USD":"GBPUSD=X","USD/JPY":"JPY=X","AUD/USD":"AUDUSD=X","USD/CAD":"USDCAD=X","EUR/GBP":"EURGBP=X","USD/CHF":"USDCHF=X","EUR/JPY":"EURJPY=X","GBP/JPY":"GBPJPY=X","AUD/JPY":"AUDJPY=X","EUR/AUD":"EURAUD=X","NZD/USD":"NZDUSD=X","USD/EGP":"EGP=X","EUR/CAD":"EURCAD=X","GBP/CAD":"GBPCAD=X","AUD/CAD":"AUDCAD=X","NZD/JPY":"NZDJPY=X","CAD/JPY":"CADJPY=X"}
def get_live_candles(pair,timeframe="1m",count=100):
    symbol=YAHOO_MAP.get(pair)
    mp={"1m":("1m","1d"),"5m":("5m","5d"),"15m":("15m","5d"),"1h":("1h","5d")}
    interval,rng=mp[timeframe]
    try:
        url=f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range={rng}&interval={interval}"
        r=requests.get(url,headers={"User-Agent":"Mozilla/5.0"},timeout=15)
        data=r.json()["chart"]["result"][0]
        q=data["indicators"]["quote"][0]
        out=[]
        for i in range(len(q["open"])):
            if q["open"][i] is None: continue
            out.append({'open':q["open"][i],'high':q["high"][i],'low':q["low"][i],'close':q["close"][i],'volume':q["volume"][i] if q["volume"][i] else 100})
        return out[-count:]
    except: return []
def get_rsi_list(candles,period=14):
    rsis=[]
    for idx in range(len(candles)):
        if idx<period: rsis.append(50); continue
        gains=losses=0
        for i in range(idx-period+1,idx+1):
            d=candles[i]['close']-candles[i-1]['close']
            if d>0: gains+=d
            else: losses+=-d
        rsis.append(70 if losses==0 else 100-(100/(1+gains/losses)))
    return rsis
def get_rsi(candles):
    r=get_rsi_list(candles); return r[-1] if r else 50
def get_ema(candles,period=14):
    return sum(c['close'] for c in candles[-period:])/period if len(candles)>=period else 0
def get_macd(candles):
    return sum(c['close'] for c in candles[-12:])/12-sum(c['close'] for c in candles[-26:])/26 if len(candles)>=26 else 0
def get_atr(candles,period=14):
    if len(candles)<period+1: return 0
    trs=[max(candles[i]['high']-candles[i]['low'],abs(candles[i]['high']-candles[i-1]['close']),abs(candles[i]['low']-candles[i-1]['close'])) for i in range(-period,0)]
    return sum(trs)/len(trs)
def get_spread_score(candles):
    last=candles[-1]; rng=last['high']-last['low']
    if rng==0: return -8,"স্প্রেড বেশি ⚠️"
    return 4,"স্প্রেড ঠিক ✅"
def get_session():
    h=datetime.now().hour
    if 14<=h<18: return "London ✅",6
    if 19<=h<23: return "New York ✅",6
    if 13<=h<14 or 18<=h<19: return "Session মাঝামাঝি ⚠️",0
    return "Asia / Off Session ⚠️",-6
def detect_pattern(c1):
    last=c1[-1]; prev=c1[-2]
    body=abs(last['close']-last['open']); upper=last['high']-max(last['close'],last['open']); lower=min(last['close'],last['open'])-last['low']
    if last['close']>prev['open'] and last['open']<prev['close'] and prev['close']<prev['open']: return "Bullish Engulfing",12
    if last['close']<prev['open'] and last['open']>prev['close'] and prev['close']>prev['open']: return "Bearish Engulfing",12
    if lower>body*2 and upper<body*0.5: return "Pin Bar / Hammer",10
    if upper>body*2 and lower<body*0.5: return "Shooting Star",10
    if body<(last['high']-last['low'])*0.15: return "Doji",-5
    return "No Pattern",0
def get_structure(c1):
    highs=[c['high'] for c in c1[-10:]]; lows=[c['low'] for c in c1[-10:]]
    if highs[-1]>highs[-5]>highs[-9] and lows[-1]>lows[-5]>lows[-9]: return "Uptrend Structure ✅",8
    if lows[-1]<lows[-5]<lows[-9] and highs[-1]<highs[-5]<highs[-9]: return "Downtrend Structure ✅",8
    return "Structure ভাঙা ⚠️",-6
def get_divergence(c1):
    rsis=get_rsi_list(c1)
    if len(c1)<20: return "No Divergence",0
    if c1[-1]['high']>c1[-10]['high'] and rsis[-1]<rsis[-10]: return "Bearish Divergence ⚠️",-10
    if c1[-1]['low']<c1[-10]['low'] and rsis[-1]>rsis[-10]: return "Bullish Divergence ✅",8
    return "No Divergence",0
def analyze_market(pair):
    c1=get_live_candles(pair,"1m",100); c5=get_live_candles(pair,"5m",50); c15=get_live_candles(pair,"15m",50); c1h=get_live_candles(pair,"1h",50)
    if len(c1)<20: return None
    last=c1[-1]; high_20=max(c['high'] for c in c1[-20:]); low_20=min(c['low'] for c in c1[-20:])
    ema=get_ema(c1); rsi=get_rsi(c1); macd=get_macd(c1)
    ema_up=last['close']>ema; candle_up=last['close']>last['open']
    trend_5_up=c5[-1]['close']>c5[-5]['close'] if len(c5)>5 else True
    trend_15_up=c15[-1]['close']>c15[-5]['close'] if len(c15)>5 else True
    trend_up=trend_5_up and trend_15_up
    h1_up=c1h[-1]['close']>c1h[-5]['close'] if len(c1h)>5 else True
    vol=last.get('volume',100); avg_vol=sum(c.get('volume',100) for c in c1[-10:])/10; vol_good=vol>avg_vol
    pattern_name,pattern_score=detect_pattern(c1); struct_name,struct_score=get_structure(c1); div_name,div_score=get_divergence(c1)
    atr=get_atr(c1); avg_candle=sum(abs(c['close']-c['open']) for c in c1[-10:])/10; atr_good=atr>avg_candle*0.5 and atr<avg_candle*3
    spread_score,spread_name=get_spread_score(c1); session_name,session_score=get_session()
    closes=[c['close'] for c in c1[-20:]]; avg=sum(closes)/len(closes); std=(sum((x-avg)**2 for x in closes)/len(closes))**0.5; upper_bb=avg+2*std; lower_bb=avg-2*std
    now_str=datetime.now().strftime("%H:%M"); is_news=now_str in ["14:30","18:30","20:30","19:00","13:30","15:30"]
    score=50; details=[]
    if ema_up: score+=6; details.append("EMA ✅")
    else: details.append("EMA ❌")
    if candle_up: score+=5; details.append("ক্যান্ডেল উপরে ✅")
    else: details.append("ক্যান্ডেল নিচে ✅")
    if 50<rsi<70: score+=6; details.append(f"RSI {int(rsi)} ✅")
    else: score-=3; details.append(f"RSI {int(rsi)} ⚠️")
    if macd>0 and candle_up: score+=6; details.append("MACD ✅")
    elif macd<0 and not candle_up: score+=6; details.append("MACD ✅")
    else: details.append("MACD ❌")
    if trend_up: score+=8; details.append("ট্রেন্ড ✅")
    else: score-=4; details.append("ট্রেন্ড ❌")
    if h1_up==candle_up: score+=7; details.append("1H ট্রেন্ড ✅")
    else: score-=6; details.append("1H ট্রেন্ড বিপরীত ⚠️")
    if vol_good: score+=6; details.append("ভলিউম ✅")
    else: score-=5; details.append("ভলিউম কম ⚠️")
    score+=pattern_score; details.append(f"প্যাটার্ন: {pattern_name}")
    score+=struct_score; details.append(struct_name)
    score+=div_score; details.append(div_name)
    if atr_good: score+=5; details.append("ATR ✅")
    else: score-=6; details.append("ATR খারাপ ⚠️")
    score+=spread_score; details.append(spread_name)
    score+=session_score; details.append(f"সেশন: {session_name}")
    if last['close']>upper_bb: score-=5; details.append("Bollinger উপরে - রিস্ক ⚠️")
    if last['close']<lower_bb: score-=5; details.append("Bollinger নিচে - রিস্ক ⚠️")
    if (high_20-low_20)<0.0008: score-=8; details.append("সাইডওয়েজ ⚠️")
    if is_news: score-=10; details.append("নিউজ টাইম ⚠️")
    score=max(30,min(95,score))
    if score>=50: direction="উপরে"; arrow="⬆️"; final_score=int(score)
    else: direction="নিচে"; arrow="⬇️"; final_score=int(max(30,min(95,100-score)))
    return direction,arrow,final_score,", ".join(details)
def find_best_market():
    best=None; best_score=0
    for pair in YAHOO_MAP.keys():
        r=analyze_market(pair)
        if r:
            d,a,s,det=r
            if s>best_score: best_score=s; best=(pair,d,a,s,det)
    return best
async def send_msg(text):
    url=f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(url,data={"chat_id":CHAT_ID,"text":text})
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    kb=[[InlineKeyboardButton("✅ বট চালু",callback_data
