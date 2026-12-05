
import os, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
import yfinance as yf
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

def run_server():
    port = int(os.environ.get("PORT", 10000))
    HTTPServer(('0.0.0.0', port), BaseHTTPRequestHandler).serve_forever()
threading.Thread(target=run_server, daemon=True).start()

CHAT_ID = None

def get_signal():
    try:
        df = yf.download("EGP=X", period="1d", interval="1m", progress=False)
        if df.empty:
            return None
        close = df['Close'].flatten()
        delta = close.diff()
        gain = delta.where(delta > 0, 0).rolling(14).mean()
        loss = -delta.where(delta < 0, 0).rolling(14).mean()
        rs = gain / loss
        rsi = 100 - (100 / (1 + rs))
        last_rsi = float(rsi.iloc[-1])
        price = float(close.iloc[-1])
        prev = float(close.iloc[-2])
        
        if last_rsi < 30:
            confidence = 65 + (30 - last_rsi)
            direction = "CALL / উপরে 🟢📈"
        elif last_rsi > 70:
            confidence = 65 + (last_rsi - 70)
            direction = "PUT / নিচে 🔴📉"
        elif price > prev and last_rsi > 50:
            confidence = 55 + (last_rsi - 50) / 2
            direction = "CALL / উপরে 🟢📈"
        elif price < prev and last_rsi < 50:
            confidence = 55 + (50 - last_rsi) / 2
            direction = "PUT / নিচে 🔴📉"
        else:
            confidence = 52
            direction = "CALL / উপরে 🟢📈" if price > prev else "PUT / নিচে 🔴📉"

        if confidence > 85:
            confidence = 85
        if confidence < 52:
            confidence = 52

        return f"📊 USD/EGP Signal\n\n{direction}\nPrice: {price:.4f}\nRSI: {last_rsi:.1f}\n✅ সম্ভাবনা: {int(confidence)}%\n⏱️ 1 Min Trade এর জন্য"
    except Exception as e:
        print("Error:", e)
        return None

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global CHAT_ID
    CHAT_ID = update.effective_chat.id
    await update.message.reply_text("✅ Signal Bot চালু!\nএখন থেকে প্রতি 5 মিনিট পর পর USD/EGP এর সিগন্যাল পাবা।\nউপরে নাকি নিচে + কত % সম্ভাবনা - সব বলে দিবে।")

async def send_signal_job(context: ContextTypes.DEFAULT_TYPE):
    if CHAT_ID is None:
        return
    sig = get_signal()
    if sig:
        await context.bot.send_message(chat_id=CHAT_ID, text=sig)

if __name__ == "__main__":
    token = os.getenv("BOT_TOKEN")
    app = ApplicationBuilder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.job_queue.run_repeating(send_signal_job, interval=300, first=10)
    print("Bot choltesi...")
    app.run_polling()
