
import os, threading, time, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
import yfinance as yf
from telegram import Bot
import asyncio

# ===== Render এর জন্য সার্ভার - হাত দিবা না =====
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

def get_signal():
    try:
        df = yf.download(SYMBOL, period="1d", interval="1m")
        if df.empty: return None
        close = df['Close'].flatten()
        delta = close.diff()
        gain = delta.where(delta > 0, 0).rolling(14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
        rs = gain / loss
        rsi = 100 - (100 / (1 + rs))
        last_rsi = float(rsi.iloc[-1])
        price = float(close.iloc[-1])
        prev = float(close.iloc[-2])
        if last_rsi < 30:
            return "CALL / উপরে 🟢📈", 65 + (30 - int(last_rsi))
        elif last_rsi > 70:
            return "PUT / নিচে 🔴📉", 65 + (int(last_rsi) - 70)
        elif price > prev and last_rsi > 50:
            return "CALL / উপরে 🟢📈", 55 + (int(last_rsi) - 50)
        elif price < prev and last_rsi < 50:
            return "PUT / নিচে 🔴📉", 55 + (50 - int(last_rsi))
        else:
            return "CALL / উপরে 🟢📈", 52
    except: return None

print("Bot চালু - 1 মিনিট, রিয়েল USD/EGP, OTC বাদ")

while True:
    now = datetime.datetime.now()
    # প্রতি মিনিটের 50 সেকেন্ডে = পরের ক্যান্ডেলের 10 সেকেন্ড আগে
    if now.second == 50:
        res = get_signal()
        if res:
            direction, conf = res
            msg1 = f"⏳ রেডি থাকো ভাই!\n📊 তুমি এই মার্কেটে ঢুকো: {MARKET}\n🕯️ পরের ক্যান্ডেল: {direction} যাইতে পারে\n✅ প্রফিটের সম্ভাবনা: {conf}%\n👉 10 সেকেন্ড পর ঢুকবা"
            asyncio.run(send_msg(msg1))
            time.sleep(10)
            msg2 = f"✅ এখন ঢুকো ভাই!\n📊 মার্কেট: {MARKET} - {direction} চাপ দাও"
            asyncio.run(send_msg(msg2))
            time.sleep(50)
    time.sleep(1)
