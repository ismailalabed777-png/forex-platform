import time
import requests
import streamlit as st
import plotly.graph_objects as go
from engine import full_market_scan

st.set_page_config(page_title="منصة السكالبينج الذكية", layout="wide")
st.title("🤖 منصة التحليل الآلي والتوصيات (SMC + Scalping)")

def send_telegram_alert(token, chat_id, text):
    if not token or not chat_id:
        return
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "Markdown"}
    try:
        requests.post(url, json=payload, timeout=5)
    except Exception:
        pass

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

default_api = st.secrets.get("TWELVE_DATA_KEY", "")
default_tg_token = st.secrets.get("TG_TOKEN", "")
default_tg_chat = st.secrets.get("TG_CHAT_ID", "")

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
    st.info("👈 افتح القائمة الجانبية (>>) في أعلى اليسار وأدخل مفتاح Twelve Data API للبدء.")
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

            dec = res["decimals"]
            lot_size = calculate_lot_size(balance, risk_pct, res["entry"], res["sl"], sym)

            with st.container(border=True):
                # رأس البطاقة: السعر وقوة الاتجاه
                c1, c2, c3 = st.columns([1.5, 1, 1])
                c1.markdown(f"### {sym}\n**السعر الحالي:** `{res['price']:.{dec}f}`")
                c2.metric("قوة الشراء", f"{res['buy_score']}%")
                c3.metric("قوة البيع", f"{res['sell_score']}%")

                # بطاقة التوصية الجاهزة بالأهداف الثلاثة
                rec_box = (
                    f"📌 **{res['rec_title']}**\n\n"
                    f"• **نقطة الدخول (Entry):** `{res['entry']:.{dec}f}`\n"
                    f"• **وقف الخسارة (SL):** `{res['sl']:.{dec}f}`\n"
                    f"• **الهدف الأول (TP1):** `{res['tp1']:.{dec}f}` *(تأمين الصفقة)*\n"
                    f"• **الهدف الثاني (TP2):** `{res['tp2']:.{dec}f}` *(هدف أساسي)*\n"
                    f"• **الهدف الثالث (TP3):** `{res['tp3']:.{dec}f}` *(هدف ممتد)*\n"
                    f"• **حجم اللوت المقترح:** `{lot_size}` | {res['alt_order']}"
                )

                if res["decision"] == "BUY":
                    st.success(rec_box)
                elif res["decision"] == "SELL":
                    st.error(rec_box)
                else:
                    st.info(rec_box)

                # إرسال التوصية الجاهزة إلى تيليجرام عند تحقق إشارة قوية
                alert_key = f"{sym}_{res['decision']}"
                if res["decision"] in ["BUY", "SELL"] and st.session_state.last_alerts.get(sym) != alert_key:
                    st.session_state.last_alerts[sym] = alert_key
                    tg_msg = (
                        f"🚨 *توصية سكالبينج جاهزة ({sym})*\n"
                        f"*{res['rec_title']}*\n\n"
                        f"📍 *الدخول:* `{res['entry']:.{dec}f}`\n"
                        f"🛑 *وقف الخسارة (SL):* `{res['sl']:.{dec}f}`\n"
                        f"🎯 *الهدف 1 (TP1):* `{res['tp1']:.{dec}f}`\n"
                        f"🎯 *الهدف 2 (TP2):* `{res['tp2']:.{dec}f}`\n"
                        f"🎯 *الهدف 3 (TP3):* `{res['tp3']:.{dec}f}`\n"
                        f"📦 *اللوت المقترح:* `{lot_size}`\n\n"
                        f"*أسباب الدخول:*\n" + "\n".join(res["details"])
                    )
                    send_telegram_alert(tg_token, tg_chat_id, tg_msg)
                elif res["decision"] == "WAIT":
                    st.session_state.last_alerts[sym] = "WAIT"

                # الشارت مع رسم خطوط الدخول والوقف والأهداف الثلاثة
                with st.expander(f"📊 عرض الشارت ومستويات الأهداف لـ {sym}"):
                    for d in res["details"]:
                        st.write(d)
                    
                    df = res["df_5m"]
                    fig = go.Figure(data=[go.Candlestick(
                        x=df["datetime"], open=df["open"], high=df["high"], low=df["low"], close=df["close"]
                    )])
                    fig.add_hline(y=res["entry"], line_dash="solid", line_color="cyan", annotation_text="Entry")
                    fig.add_hline(y=res["sl"], line_dash="dash", line_color="red", annotation_text="SL")
                    fig.add_hline(y=res["tp1"], line_dash="dot", line_color="lime", annotation_text="TP1")
                    fig.add_hline(y=res["tp2"], line_dash="dot", line_color="green", annotation_text="TP2")
                    fig.add_hline(y=res["tp3"], line_dash="dot", line_color="gold", annotation_text="TP3")
                    fig.update_layout(height=360, xaxis_rangeslider_visible=False, template="plotly_dark", margin=dict(l=5, r=5, t=10, b=5))
                    st.plotly_chart(fig, use_container_width=True)

            time.sleep(2)

if mode == "فحص يدوي فوري":
    if st.button("🚀 ابدأ الفحص واستخرج التوصيات الآن", use_container_width=True):
        run_cycle()
else:
    st.success("🔄 وضع المراقبة التلقائية نشط... ستصلك التوصيات بأهدافها على تيليجرام فور تحققها.")
    while True:
        run_cycle()
        time.sleep(scan_interval)
