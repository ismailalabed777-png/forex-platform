import requests
import pandas as pd
import pandas_ta as ta

def fetch_candles(symbol, interval, api_key, outputsize=100):
    url = f"https://api.twelvedata.com/time_series?symbol={symbol}&interval={interval}&outputsize={outputsize}&apikey={api_key}"
    try:
        res = requests.get(url, timeout=10).json()
        if "values" not in res:
            return None
        df = pd.DataFrame(res["values"]).iloc[::-1].reset_index(drop=True)
        for col in ["open", "high", "low", "close"]:
            df[col] = df[col].astype(float)
        df["datetime"] = pd.to_datetime(df["datetime"])
        return df
    except Exception:
        return None

def detect_smc_and_patterns(df):
    """كشف فجوات السعر (FVG)، مناطق العرض/الطلب (Order Blocks)، ونماذج الشموع"""
    signals = []
    buy_pts = 0
    sell_pts = 0

    c1, c2, c3 = df.iloc[-3], df.iloc[-2], df.iloc[-1]

    # 1. كشف فجوة القيمة العادلة (Fair Value Gap - FVG)
    if c3["low"] > c1["high"]:
        buy_pts += 15
        signals.append("🟢 فجوة شرائية (Bullish FVG) تدعم الصعود")
    elif c3["high"] < c1["low"]:
        sell_pts += 15
        signals.append("🔴 فجوة بيعية (Bearish FVG) تدعم الهبوط")

    # 2. كشف مناطق الطلب والعرض (Order Blocks البسيطة)
    if c2["close"] < c2["open"] and c3["close"] > c3["open"] and c3["close"] > c2["high"]:
        buy_pts += 20
        signals.append("🟢 منطقة طلب / ابتلاع شرائي (Bullish Order Block)")
    elif c2["close"] > c2["open"] and c3["close"] < c3["open"] and c3["close"] < c2["low"]:
        sell_pts += 20
        signals.append("🔴 منطقة عرض / ابتلاع بيعي (Bearish Order Block)")

    # 3. نماذج الشموع الانعكاسية (Pin Bar / Rejection)
    body = abs(c3["close"] - c3["open"])
    lower_wick = min(c3["open"], c3["close"]) - c3["low"]
    upper_wick = c3["high"] - max(c3["open"], c3["close"])

    if lower_wick > (body * 2.2) and upper_wick < body:
        buy_pts += 10
        signals.append("🕯️ ذيل رفض سفلي قوي (Pin Bar شرائي)")
    elif upper_wick > (body * 2.2) and lower_wick < body:
        sell_pts += 10
        signals.append("🕯️ ذيل رفض علوي قوي (Pin Bar بيعي)")

    return buy_pts, sell_pts, signals

def full_market_scan(symbol, api_key):
    """دمج الفريمات الثلاثة (15m, 5m, 1m) وإخراج القرار النهائي"""
    df_15m = fetch_candles(symbol, "15min", api_key, 80)
    df_5m = fetch_candles(symbol, "5min", api_key, 80)
    df_1m = fetch_candles(symbol, "1min", api_key, 80)

    if df_15m is None or df_5m is None or df_1m is None:
        return None

    # حساب المؤشرات الأساسية
    for df in [df_15m, df_5m, df_1m]:
        df["EMA_20"] = ta.ema(df["close"], length=20)
        df["EMA_50"] = ta.ema(df["close"], length=50)
        df["RSI"] = ta.rsi(df["close"], length=14)
        df["ATR"] = ta.atr(df["high"], df["low"], df["close"], length=14)

    buy_score, sell_score = 0, 0
    details = []

    # أ) الاتجاه العام (15m) -> 30 نقطة
    if df_15m.iloc[-1]["close"] > df_15m.iloc[-1]["EMA_50"]:
        buy_score += 30
        details.append("📈 [15m] الاتجاه العام صاعد (السعر فوق EMA 50)")
    else:
        sell_score += 30
        details.append("📉 [15m] الاتجاه العام هابط (السعر تحت EMA 50)")

    # ب) هيكل السوق و SMC على فريم (5m) -> حتى 45 نقطة
    b_smc, s_smc, smc_msgs = detect_smc_and_patterns(df_5m)
    buy_score += b_smc
    sell_score += s_smc
    for m in smc_msgs:
        details.append(f"[5m] {m}")

    # ج) توقيت الدخول والزخم على فريم (1m) -> 25 نقطة
    last_1 = df_1m.iloc[-1]
    if last_1["EMA_20"] > last_1["EMA_50"] and last_1["RSI"] < 65:
        buy_score += 25
        details.append("⚡ [1m] زخم شرائي نشط مع مجال للصعود (RSI متوازن)")
    elif last_1["EMA_20"] < last_1["EMA_50"] and last_1["RSI"] > 35:
        sell_score += 25
        details.append("⚡ [1m] زخم بيعي نشط مع مجال للهبوط (RSI متوازن)")

    # تحديد المستويات السعرية والأوامر المعلقة
    price = last_1["close"]
    atr = last_1["ATR"]
    sup_5 = df_5m["low"].tail(25).min()
    res_5 = df_5m["high"].tail(25).max()

    decision = "WAIT"
    order_type = "لا يوجد"
    sl, tp = 0.0, 0.0

    if buy_score >= 70:
        decision = "BUY"
        order_type = f"Buy Now أو Buy Limit عند {sup_5:.5f}"
        sl = price - (atr * 2.2)
        tp = price + (atr * 3.5)
    elif sell_score >= 70:
        decision = "SELL"
        order_type = f"Sell Now أو Sell Limit عند {res_5:.5f}"
        sl = price + (atr * 2.2)
        tp = price - (atr * 3.5)
    else:
        order_type = f"Buy Stop فوق {res_5:.5f} | Sell Stop تحت {sup_5:.5f}"

    return {
        "symbol": symbol,
        "price": price,
        "buy_score": min(buy_score, 100),
        "sell_score": min(sell_score, 100),
        "decision": decision,
        "order_type": order_type,
        "sl": sl,
        "tp": tp,
        "sup_5": sup_5,
        "res_5": res_5,
        "details": details,
        "df_5m": df_5m
    }
