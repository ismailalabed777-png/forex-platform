import time
import requests
import streamlit as st
import plotly.graph_objects as go
from engine import full_market_scan

st.set_page_config(page_title="منصة السكالبينج الذكية", layout="wide")
st.title("🤖 منصة التحليل الآلي وإدارة المخاطر (SMC + Scalping)")

# دالة إرسال تنبيه تيليجرام
def send_telegram_alert(token, chat_id, text):
    if not token or not chat_id:
        return
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "Markdown"}
    try:
        requests.post(url, json=payload, timeout=5)
    except Exception:
        pass

# دالة حساب حجم اللوت (Lot Size)
def calculate_lot_size(balance, risk_pct, entry, sl, symbol):
    risk_amount = balance * (risk_pct / 100.0)
    price_diff = abs(entry - sl)
    if price_diff == 0:
        return 0.01
    
    if "XAU" in symbol:
        contract_size = 100
    elif "JPY" in symbol:
        contract_size = 1000
    else:
        contract_size = 100000
        
    lot = risk_amount / (price_diff * contract_size)
    return max(round(lot, 2), 0.01)

# قراءة المفاتيح المحفوظة في السحابة إن وجدت
default_api = st.secrets.get("TWELVE_DATA_KEY", "")
default_tg_token = st.secrets.get("TG_TOKEN", "")
default_tg_chat = st.secrets.get("TG_CHAT_ID", "")

# --- الشريط الجانبي ---
with st.sidebar:
    st.header("🔑 مفاتيح التشغيل")
    api_key = st.text_input("Twelve Data API Key", value=default_api, type="password")
    
    st.header("💰 إدارة رأس المال")
    balance = st.number_input("رأس المال ($):", min_value=10.0, value=500.0, step=50.0)
    risk_pct = st.slider("نسبة المخاطرة في الصفقة (%):", 0.5, 5.0, 1.0, 0.5)

    st.header("📲 تنبيهات تيليجرام")
    tg_token = st.text_input("Bot Token", value=default_tg_token, type="password")
    tg_chat_id = st.text_input("Chat ID", value=default_tg_chat)
    
    st.header("🎯 قائمة المراقبة")
    watchlist = st.multiselect(
        "الأزواج المراقبة:",
        ["XAU/USD", "EUR/USD", "GBP/USD", "USD/JPY", "GBP/JPY"],
        default=["XAU/USD", "EUR/USD"]
    )
    
    mode = st.radio("وضع التشغيل:", ["فحص يدوي فوري", "مراقبة تلقائية في الخلفية (Auto-Scan)"])
    scan_interval = st.slider("فترة الفحص التلقائي (بالثواني):", 60, 300, 90)

if not api_key:
    st.info("👈 أدخل مفتاح Twelve Data API من القائمة الجانبية للبدء.")
    st.stop()

if "last_alerts" not in st.session_state:
    st.session_state.last_alerts = {}

placeholder = st.empty()

def run_cycle():
    with placeholder.container():
        st.caption(f"آخر تحديث: {time.strftime('%H:%M:%S')} | المخاطرة لكل صفقة: ${balance * (risk_pct/100):.2f}")
        
        for sym in watchlist:
            res = full_market_scan(sym, api_key)
            if not res:
                st.warning(f"⚠️ تعذر جلب بيانات {sym} (تحقق من حد الطلبات المجانية في الدقيقة).")
                continue

            lot_size = calculate_lot_size(balance, risk_pct, res["price"], res["sl"], sym) if res["sl"] > 0 else 0.01

            with st.container(border=True):
                c1, c2, c3, c4 = st.columns([1.5, 1, 1, 2.2])
                c1.markdown(f"### {sym}\n**السعر:** `{res['price']:.5f}`")
                c2.metric("قوة الشراء", f"{res['buy_score']}%")
                c3.metric("قوة البيع", f"{res['sell_score']}%")
                
                if res["decision"] == "BUY":
                    c4.success(f"🟢 **شراء قوي** | اللوت المقترح: **{lot_size}**\n{res['order_type']}\nSL: `{res['sl']:.5f}` | TP: `{res['tp']:.5f}`")
                elif res["decision"] == "SELL":
                    c4.error(f"🔴 **بيع قوي** | اللوت المقترح: **{lot_size}**\n{res['order_type']}\nSL: `{res['sl']:.5f}` | TP: `{res['tp']:.5f}`")
                else:
                    c4.info(f"⏳ **مراقبة / أوامر معلقة**\n{res['order_type']}")

                alert_key = f"{sym}_{res['decision']}"
                if res["decision"] in ["BUY", "SELL"] and st.session_state.last_alerts.get(sym) != alert_key:
                    st.session_state.last_alerts[sym] = alert_key
                    msg = (
                        f"🚨 *إشارة سكالبينج جديدة ({res['symbol']})*\n"
                        f"الاتجاه: *{res['decision']}* (قوة {max(res['buy_score'], res['sell_score'])}%)\n"
                        f"📦 حجم اللوت المقترح: `{lot_size}`\n"
                        f"السعر الحالي: `{res['price']:.5f}`\n"
                        f"التنفيذ: {res['order_type']}\n"
                        f"🛑 وقف الخسارة: `{res['sl']:.5f}`\n"
                        f"🎯 الهدف: `{res['tp']:.5f}`\n\n"
                        f"*الأسباب:*\n" + "\n".join(res["details"])
                    )
                    send_telegram_alert(tg_token, tg_chat_id, msg)
                elif res["decision"] == "WAIT":
                    st.session_state.last_alerts[sym] = "WAIT"

                with st.expander(f"تفاصيل التحليل والشارت لـ {sym}"):
                    for d in res["details"]:
                        st.write(d)
                    
                    df = res["df_5m"]
                    fig = go.Figure(data=[go.Candlestick(
                        x=df["datetime"], open=df["open"], high=df["high"], low=df["low"], close=df["close"]
                    )])
                    fig.add_hline(y=res["res_5"], line_dash="dash", line_color="red")
                    fig.add_hline(y=res["sup_5"], line_dash="dash", line_color="green")
                    fig.update_layout(height=320, xaxis_rangeslider_visible=False, template="plotly_dark", margin=dict(l=5, r=5, t=10, b=5))
                    st.plotly_chart(fig, use_container_width=True)

            time.sleep(2)

if mode == "فحص يدوي فوري":
    if st.button("🚀 ابدأ الفحص الآن", use_container_width=True):
        run_cycle()
else:
    st.success("🔄 وضع المراقبة التلقائية نشط... ستصلك الإشارات على تيليجرام فور تحققها.")
    while True:
        run_cycle()
        time.sleep(scan_interval)
