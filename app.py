import time
import urllib3
import requests
import streamlit as st
import plotly.graph_objects as go
from engine import full_market_scan

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

st.set_page_config(page_title="منصة السكالبينج الذكية", layout="wide")

st.markdown("""
<style>
.stAlert, .stMarkdown, p, h1, h2, h3 {
    direction: rtl;
    text-align: right;
}
</style>
""", unsafe_allow_html=True)

st.title("🤖 منصة التحليل والتنفيذ الآلي (MT5 Auto-Trader)")

def send_telegram_alert(token, chat_id, text):
    if not token or not chat_id:
        return
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "Markdown"}
    try:
        requests.post(url, json=payload, timeout=5)
    except Exception:
        pass

def execute_mt5_trade(meta_token, account_id, symbol, action, lot, sl, tp1, tp2, tp3, region="london"):
    if not meta_token or not account_id:
        return False, "بيانات MetaApi غير مكتملة"

    mt5_symbol = symbol.replace("/", "")
    url = f"https://mt-client-api-v1.{region}.agiliumtrade.ai/users/current/accounts/{account_id}/trade"
    headers = {
        "auth-token": meta_token.strip(),
        "Content-Type": "application/json"
    }
    action_type = "ORDER_TYPE_BUY" if action == "BUY" else "ORDER_TYPE_SELL"

    if lot >= 0.03:
        l1 = round(lot * 0.4, 2)
        l2 = round(lot * 0.3, 2)
        l3 = max(round(lot - l1 - l2, 2), 0.01)
        orders = [(l1, tp1), (l2, tp2), (l3, tp3)]
    else:
        orders = [(lot, tp2)]

    results = []
    for vol, target_tp in orders:
        payload = {
            "actionType": action_type,
            "symbol": mt5_symbol,
            "volume": vol,
            "comment": "Sniper_98_Auto"
        }
        if sl and sl > 0:
            payload["stopLoss"] = sl
        if target_tp and target_tp > 0:
            payload["takeProfit"] = target_tp

        try:
            r = requests.post(url, json=payload, headers=headers, timeout=15, verify=False)
            if r.status_code in [200, 201]:
                results.append(f"✅ تم فتح {vol} لوت بنجاح!")
            else:
                results.append(f"⚠️ رد السيرفر ({r.status_code}): {r.text}")
        except Exception as e:
            results.append(f"❌ فشل الاتصال: {str(e)}")

    return True, " | ".join(results)

def calculate_lot_size(balance, risk_pct, entry, sl, symbol):
    risk_amount = balance * (risk_pct / 100.0)
    price_diff = abs(entry - sl)
    if price_diff == 0:
        return 0.01
    contract_size = 100 if "XAU" in symbol else (1000 if "JPY" in symbol else 100000)
    lot = risk_amount / (price_diff * contract_size)
    return max(round(lot, 2), 0.01)

default_api = st.secrets.get("TWELVE_DATA_KEY", "")
default_tg_token = st.secrets.get("TG_TOKEN", "")
default_tg_chat = st.secrets.get("TG_CHAT_ID", "")
default_meta_token = st.secrets.get("META_API_TOKEN", "")
default_meta_acc = st.secrets.get("META_ACCOUNT_ID", "")

with st.sidebar:
    st.header("🔑 مفاتيح البيانات")
    api_key = st.text_input("Twelve Data API Key", value=default_api, type="password")

    st.header("⚡ التداول الآلي (MT5 - MetaApi)")
    auto_trade_enabled = st.toggle("تفعيل التنفيذ الآلي عند ثقة ≥ 98%", value=False)
    min_confidence = st.slider("الحد الأدنى للثقة للتنفيذ الآلي (%):", 90, 100, 98)
    meta_region = st.selectbox("منطقة السيرفر (Region):", ["london", "new-york"], index=0)
    meta_token = st.text_input("MetaApi Token", value=default_meta_token, type="password")
    meta_account_id = st.text_input("MetaApi Account ID", value=default_meta_acc)

    if st.button("🧪 اختبار الاتصال (صفقة EURUSD 0.01)", use_container_width=True):
        ok, msg = execute_mt5_trade(meta_token, meta_account_id, "EUR/USD", "BUY", 0.01, 0, 0, 0, 0, meta_region)
        st.info(msg)

    st.header("💰 إدارة رأس المال")
    balance = st.number_input("رأس المال ($):", min_value=10.0, value=500.0, step=50.0)
    risk_pct = st.slider("نسبة المخاطرة (%):", 0.5, 5.0, 1.0, 0.5)

    st.header("📲 تنبيهات تيليجرام")
    tg_token = st.text_input("Bot Token", value=default_tg_token, type="password")
    tg_chat_id = st.text_input("Chat ID", value=default_tg_chat)

    st.header("🎯 قائمة المراقبة")
    watchlist = st.multiselect(
        "الأزواج المراقبة:",
        ["XAU/USD", "EUR/USD", "GBP/USD", "USD/JPY", "GBP/JPY"],
        default=["XAU/USD", "EUR/USD"]
    )

    mode = st.radio("وضع التشغيل:", ["فحص يدوي فوري", "مراقبة وتداول آلي مستمر (Auto-Bot)"])
    scan_interval = st.slider("فترة الفحص (ثانية):", 60, 300, 90)

if not api_key:
    st.info("👈 افتح القائمة الجانبية (>>) في أعلى اليسار وأدخل مفتاح Twelve Data API للبدء.")
    st.stop()

if "last_alerts" not in st.session_state:
    st.session_state.last_alerts = {}
if "executed_trades" not in st.session_state:
    st.session_state.executed_trades = set()

placeholder = st.empty()

def run_cycle():
    with placeholder.container():
        st.caption(f"آخر تحديث: {time.strftime('%H:%M:%S')} | المخاطرة: ${balance * (risk_pct/100):.2f} | التنفيذ الآلي (≥{min_confidence}%): {'مفعّل 🟢' if auto_trade_enabled else 'متوقف ⚪'}")

        for sym in watchlist:
            res = full_market_scan(sym, api_key)
            if not res:
                st.warning(f"⚠️ تعذر جلب بيانات {sym}.")
                continue

            dec = res["decimals"]
            lot_size = calculate_lot_size(balance, risk_pct, res["entry"], res["sl"], sym)
            max_score = max(res["buy_score"], res["sell_score"])

            with st.container(border=True):
                c1, c2, c3 = st.columns([1.5, 1, 1])
                c1.markdown(f"### {sym}\n**السعر الحالي:** `{res['price']:.{dec}f}`")
                c2.metric("قوة الشراء", f"{res['buy_score']}%")
                c3.metric("قوة البيع", f"{res['sell_score']}%")

                trade_status_msg = ""
                if auto_trade_enabled and res["decision"] in ["BUY", "SELL"] and max_score >= min_confidence:
                    trade_uid = f"{sym}_{res['decision']}_{res['entry']}"
                    if trade_uid not in st.session_state.executed_trades:
                        ok, exec_res = execute_mt5_trade(
                            meta_token, meta_account_id, sym, res["decision"],
                            lot_size, res["sl"], res["tp1"], res["tp2"], res["tp3"], meta_region
                        )
                        if ok:
                            st.session_state.executed_trades.add(trade_uid)
                        trade_status_msg = f"\n\n🤖 **حالة التنفيذ الآلي في MT5:** {exec_res}"

                rec_box = (
                    f"📌 **{res['rec_title']}** (نسبة التأكيد: **{max_score}%**)\n\n"
                    f"• **نقطة الدخول (Entry):** `{res['entry']:.{dec}f}`\n"
                    f"• **وقف الخسارة (SL):** `{res['sl']:.{dec}f}`\n"
                    f"• **الهدف الأول (TP1):** `{res['tp1']:.{dec}f}`\n"
                    f"• **الهدف الثاني (TP2):** `{res['tp2']:.{dec}f}`\n"
                    f"• **الهدف الثالث (TP3):** `{res['tp3']:.{dec}f}`\n"
                    f"• **حجم اللوت:** `{lot_size}` | {res['alt_order']}"
                    f"{trade_status_msg}"
                )

                if res["decision"] == "BUY":
                    st.success(rec_box)
                elif res["decision"] == "SELL":
                    st.error(rec_box)
                else:
                    st.info(rec_box)

                alert_key = f"{sym}_{res['decision']}_{max_score >= min_confidence}"
                if res["decision"] in ["BUY", "SELL"] and st.session_state.last_alerts.get(sym) != alert_key:
                    st.session_state.last_alerts[sym] = alert_key
                    auto_tag = "⚡ *تم التنفيذ آلياً في MT5!*" if (auto_trade_enabled and max_score >= min_confidence) else "👀 *توصية للمتابعة*"
                    tg_msg = (
                        f"🚨 *إشارة سكالبينج ({sym}) - ثقة {max_score}%*\n"
                        f"{auto_tag}\n\n"
                        f"📍 *الدخول:* `{res['entry']:.{dec}f}`\n"
                        f"🛑 *الوقف (SL):* `{res['sl']:.{dec}f}`\n"
                        f"🎯 *TP1:* `{res['tp1']:.{dec}f}`\n"
                        f"🎯 *TP2:* `{res['tp2']:.{dec}f}`\n"
                        f"🎯 *TP3:* `{res['tp3']:.{dec}f}`\n"
                        f"📦 *اللوت:* `{lot_size}`\n"
                        f"{trade_status_msg}"
                    )
                    send_telegram_alert(tg_token, tg_chat_id, tg_msg)
                elif res["decision"] == "WAIT":
                    st.session_state.last_alerts[sym] = "WAIT"

                with st.expander(f"📊 الشارت وتفاصيل الفحص لـ {sym}"):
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
    st.success("🔄 وضع المراقبة والتداول الآلي نشط... يتم فحص السوق باستمرار.")
    while True:
        run_cycle()
        time.sleep(scan_interval)
