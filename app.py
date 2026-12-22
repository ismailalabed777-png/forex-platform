import time
import requests
import streamlit as st
import plotly.graph_objects as go
from engine import full_market_scan

st.set_page_config(page_title="منصة السكالبينج الذكية | Exness", layout="wide")

st.markdown("""
<style>
.stAlert, .stMarkdown, p, h1, h2, h3 {
    direction: rtl;
    text-align: right;
}
</style>
""", unsafe_allow_html=True)

st.title("🎯 منصة القنص والتحليل الفوري (Exness Sniper)")

def send_telegram_alert(token, chat_id, text):
    if not token or not chat_id:
        return False
    url = f"https://api.telegram.org/bot{token.strip()}/sendMessage"
    payload = {
        "chat_id": chat_id.strip(),
        "text": text,
        "parse_mode": "Markdown"
    }
    try:
        r = requests.post(url, json=payload, timeout=8)
        return r.status_code == 200
    except Exception:
        return False

def calculate_lot_details(balance, risk_pct, entry, sl, symbol):
    risk_amount = balance * (risk_pct / 100.0)
    price_diff = abs(entry - sl)
    if price_diff == 0:
        return 0.01, risk_amount, 0.01, 0.0, 0.0

    # أحجام العقود القياسية في Exness (Standard / Pro / Raw)
    contract_size = 100 if "XAU" in symbol else (1000 if "JPY" in symbol else 100000)
    raw_lot = risk_amount / (price_diff * contract_size)
    total_lot = max(round(raw_lot, 2), 0.01)

    if total_lot >= 0.03:
        l1 = round(total_lot * 0.4, 2)
        l2 = round(total_lot * 0.3, 2)
        l3 = max(round(total_lot - l1 - l2, 2), 0.01)
    else:
        l1, l2, l3 = total_lot, 0.0, 0.0

    return total_lot, risk_amount, l1, l2, l3

default_api = st.secrets.get("TWELVE_DATA_KEY", "")
default_tg_token = st.secrets.get("TG_TOKEN", "")
default_tg_chat = st.secrets.get("TG_CHAT_ID", "")

with st.sidebar:
    st.header("🔑 مفاتيح الربط")
    api_key = st.text_input("Twelve Data API Key", value=default_api, type="password")

    st.header("📲 تنبيهات تيليجرام الفورية")
    tg_token = st.text_input("Telegram Bot Token", value=default_tg_token, type="password")
    tg_chat_id = st.text_input("Telegram Chat ID", value=default_tg_chat)
    min_alert_score = st.slider("الحد الأدنى للثقة لإرسال تنبيه (%):", 70, 100, 85, 5)
    exness_suffix = st.text_input("لاحقة رموز Exness (اتركها m أو امسحها):", value="m")

    if st.button("🔔 إرسال رسالة اختبار لتيليجرام", use_container_width=True):
        ok = send_telegram_alert(
            tg_token, tg_chat_id,
            "✅ *تم ربط منصة القنص بنجاح!*\nستصلك الصفقات هنا بأرقام قابلة للنسخ بلمسة واحدة."
        )
        if ok:
            st.success("وصلت رسالة الاختبار إلى تيليجرام بنجاح!")
        else:
            st.error("تعذر الإرسال، تأكد من Bot Token و Chat ID.")

    st.header("💰 إدارة رأس المال (Exness)")
    balance = st.number_input("رأس المال ($):", min_value=10.0, value=500.0, step=50.0)
    risk_pct = st.slider("نسبة المخاطرة في الصفقة (%):", 0.5, 5.0, 1.0, 0.5)

    st.header("🎯 قائمة المراقبة")
    watchlist = st.multiselect(
        "الأزواج المراقبة:",
        ["XAU/USD", "EUR/USD", "GBP/USD", "USD/JPY", "GBP/JPY"],
        default=["XAU/USD", "EUR/USD"]
    )

    mode = st.radio("وضع التشغيل:", ["فحص يدوي فوري", "مراقبة آلية مستمرة (24/7)"])
    scan_interval = st.slider("فترة الفحص (ثانية):", 60, 300, 90)

if not api_key:
    st.info("👈 افتح القائمة الجانبية (>>) في أعلى اليسار وأدخل مفتاح Twelve Data API للبدء.")
    st.stop()

if "last_alerts" not in st.session_state:
    st.session_state.last_alerts = {}

placeholder = st.empty()

def run_cycle():
    with placeholder.container():
        risk_usd = balance * (risk_pct / 100.0)
        st.caption(
            f"آخر تحديث: {time.strftime('%H:%M:%S')} | "
            f"رأس المال: ${balance:,.2f} | "
            f"المخاطرة: ${risk_usd:.2f} ({risk_pct}%) | "
            f"تنبيهات تيليجرام: ≥ {min_alert_score}%"
        )

        for sym in watchlist:
            res = full_market_scan(sym, api_key)
            if not res:
                st.warning(f"⚠️ تعذر جلب بيانات {sym}.")
                continue

            dec = res["decimals"]
            exness_sym = f"{sym.replace('/', '')}{exness_suffix.strip()}"
            total_lot, risk_usd, l1, l2, l3 = calculate_lot_details(
                balance, risk_pct, res["entry"], res["sl"], sym
            )
            max_score = max(res["buy_score"], res["sell_score"])
            is_sniper = max_score >= 98

            with st.container(border=True):
                c1, c2, c3 = st.columns([1.6, 1, 1])
                sniper_badge = " 🔥 [قنص ≥98%]" if is_sniper else ""
                c1.markdown(f"### {sym} (`{exness_sym}`){sniper_badge}\n**السعر الحالي:** `{res['price']:.{dec}f}`")
                c2.metric("قوة الشراء", f"{res['buy_score']}%")
                c3.metric("قوة البيع", f"{res['sell_score']}%")

                split_text = (
                    f"(`{l1}` TP1 | `{l2}` TP2 | `{l3}` TP3)"
                    if total_lot >= 0.03 else f"(صفقة واحدة `{total_lot}`)"
                )

                rec_box = (
                    f"📌 **{res['rec_title']}** (الثقة: **{max_score}%**)\n\n"
                    f"• **الرمز في Exness:** `{exness_sym}`\n"
                    f"• **حجم اللوت الكلي:** `{total_lot}` {split_text}\n"
                    f"• **نقطة الدخول (Entry):** `{res['entry']:.{dec}f}`\n"
                    f"• **وقف الخسارة (SL):** `{res['sl']:.{dec}f}` (مخاطرة `${risk_usd:.2f}`)\n"
                    f"• **الهدف الأول (TP1):** `{res['tp1']:.{dec}f}`\n"
                    f"• **الهدف الثاني (TP2):** `{res['tp2']:.{dec}f}`\n"
                    f"• **الهدف الثالث (TP3):** `{res['tp3']:.{dec}f}`\n"
                    f"• **أمر بديل:** {res['alt_order']}"
                )

                if res["decision"] == "BUY":
                    st.success(rec_box)
                elif res["decision"] == "SELL":
                    st.error(rec_box)
                else:
                    st.info(rec_box)

                alert_key = f"{sym}_{res['decision']}_{round(res['entry'], dec)}"
                if (
                    res["decision"] in ["BUY", "SELL"]
                    and max_score >= min_alert_score
                    and st.session_state.last_alerts.get(sym) != alert_key
                ):
                    st.session_state.last_alerts[sym] = alert_key
                    action_ar = "🟢 شراء فوري (BUY)" if res["decision"] == "BUY" else "🔴 بيع فوري (SELL)"
                    header_tag = "🔥 *فرصة قنص مؤكدة (≥ 98%)* 🔥" if is_sniper else "⚡ *إشارة سكالبينج جاهزة*"

                    tg_msg = (
                        f"{header_tag}\n"
                        f"━━━━━━━━━━━━━━\n"
                        f"📌 *الزوج:* `{exness_sym}`\n"
                        f"📊 *العملية:* {action_ar}\n"
                        f"🎯 *نسبة الثقة:* *{max_score}%*\n"
                        f"📦 *اللوت الكلي:* `{total_lot}`\n"
                        f"━━━━━━━━━━━━━━\n"
                        f"📍 *الدخول:* `{res['entry']:.{dec}f}`\n"
                        f"🛑 *الوقف (SL):* `{res['sl']:.{dec}f}`\n"
                        f"✅ *الهدف 1:* `{res['tp1']:.{dec}f}` (لوت `{l1}`)\n"
                        f"✅ *الهدف 2:* `{res['tp2']:.{dec}f}` (لوت `{l2}`)\n"
                        f"✅ *الهدف 3:* `{res['tp3']:.{dec}f}` (لوت `{l3}`)\n"
                        f"━━━━━━━━━━━━━━\n"
                        f"💡 _المس أي رقم لنسخه فوراً إلى MT5_"
                    )
                    send_telegram_alert(tg_token, tg_chat_id, tg_msg)
                elif res["decision"] == "WAIT":
                    st.session_state.last_alerts[sym] = "WAIT"

                with st.expander(f"📊 الشارت وتفاصيل الفحص الفني لـ {sym}"):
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
                    fig.update_layout(
                        height=360,
                        xaxis_rangeslider_visible=False,
                        template="plotly_dark",
                        margin=dict(l=5, r=5, t=10, b=5)
                    )
                    st.plotly_chart(fig, use_container_width=True)

            time.sleep(2)

if mode == "فحص يدوي فوري":
    if st.button("🚀 ابدأ الفحص واستخرج التوصيات الآن", use_container_width=True):
        run_cycle()
else:
    st.success("🔄 وضع المراقبة الآلية نشط... يتم فحص السوق وإرسال التنبيهات لتيليجرام.")
    while True:
        run_cycle()
        time.sleep(scan_interval)
