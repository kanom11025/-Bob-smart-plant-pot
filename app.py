from flask import Flask, request, render_template_string
from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import ApplicationBuilder, MessageHandler, ContextTypes, filters
import pandas as pd
import os
from datetime import datetime
import time
import asyncio
import requests
from sklearn.linear_model import LinearRegression

# ===== CONFIG =====
BOT_TOKEN = "8090693281:AAHsmAcb8qyRfilX4q2YuWBgbHc-gVHSnT8"  # 👈 ใส่ Token ของคุณ
CHAT_ID = 8184843955    # 👈 ใส่ Chat ID ของคุณ
RENDER_URL = "https://your-app.onrender.com"  # 👈 ใส่ลิงก์จริงตอน deploy

EXCEL_FILE = "data_log.xlsx"

# ===== GLOBAL =====
latest_moisture = None
last_alert_time = 0
moisture_log = []

# ===== KEYBOARD =====
keyboard = [
    ["📊 ความชื้น", "🤖 ทำนาย"],
    ["📈 Dashboard"]
]
reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

# ===== AI =====
data = pd.read_csv("data.csv")
model = LinearRegression()
model.fit(data[['soil','temperature','humidity']], data['days_left'])

def convert_to_percent(raw):
    return round((raw / 4095) * 100)

def predict_days(soil):
    if soil < 35:
        return None, "🚨 ดินแห้งมาก รีบรดน้ำทันที!"
    if soil < 45:
        return 0, "⚠️ เริ่มแห้ง ควรรดน้ำวันนี้"
    if soil > 85:
        return 5, "💧 ดินชื้นมาก"

    days = round(model.predict([[soil,34,55]])[0])

    if days < 0:
        return None, "🚨 ควรรดน้ำตอนนี้!"

    return days, "ปกติ"

# ===== FLASK =====
app = Flask(__name__)

@app.route("/")
def home():
    return "Bot is running"

@app.route("/update", methods=["POST"])
def update_data():
    global latest_moisture, moisture_log, last_alert_time

    data = request.get_json(force=True)
    raw = int(data["moisture"])
    latest_moisture = raw

    percent = convert_to_percent(raw)

    moisture_log.append({
        "time": datetime.now().strftime("%H:%M:%S"),
        "value": percent
    })

    if len(moisture_log) > 20:
        moisture_log.pop(0)

    # 🔔 แจ้งเตือน
    if percent < 35:
        if time.time() - last_alert_time > 300:
            requests.post(
                f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
                data={
                    "chat_id": CHAT_ID,
                    "text": f"🚨 ดินแห้ง {percent}% รีบรดน้ำ!"
                }
            )
            last_alert_time = time.time()

    return {"status":"ok"}

@app.route("/dashboard")
def dashboard():
    if not moisture_log:
        return "<h2>No Data</h2>"

    times = [x["time"] for x in moisture_log]
    values = [x["value"] for x in moisture_log]

    percent = convert_to_percent(latest_moisture) if latest_moisture else 0

    html = f"""
    <html>
    <head>
        <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
        <meta http-equiv="refresh" content="5">
    </head>
    <body style="text-align:center;">
        <h1>🌱 Dashboard</h1>
        <h2>{percent}%</h2>
        <canvas id="c"></canvas>

        <script>
        new Chart(document.getElementById('c'), {{
            type: 'line',
            data: {{
                labels: {times},
                datasets: [{{
                    label: 'Moisture %',
                    data: {values}
                }}]
            }}
        }});
        </script>
    </body>
    </html>
    """
    return render_template_string(html)

# ===== TELEGRAM WEBHOOK =====
@app.route(f"/{BOT_TOKEN}", methods=["POST"])
async def webhook():
    update = Update.de_json(request.get_json(force=True), bot)
    await app_telegram.process_update(update)
    return "ok"

async def reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text

    if "📊" in text:
        if latest_moisture is None:
            msg = "ยังไม่มีข้อมูล"
        else:
            percent = convert_to_percent(latest_moisture)
            msg = f"💧 {percent}%"

    elif "🤖" in text:
        if latest_moisture is None:
            msg = "ยังไม่มีข้อมูล"
        else:
            soil = convert_to_percent(latest_moisture)
            days, reason = predict_days(soil)
            msg = reason if days is None else f"{days} วัน"

    elif "📈" in text:
        msg = f"{RENDER_URL}/dashboard"

    else:
        msg = "กดปุ่มด้านล่าง 👇"

    await update.message.reply_text(msg, reply_markup=reply_markup)

# ===== INIT =====
app_telegram = ApplicationBuilder().token(BOT_TOKEN).build()
app_telegram.add_handler(MessageHandler(filters.TEXT, reply))

# ===== RUN =====
if __name__ == "__main__":
    requests.get(f"https://api.telegram.org/bot{BOT_TOKEN}/setWebhook?url={RENDER_URL}/{BOT_TOKEN}")
    import os
app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
