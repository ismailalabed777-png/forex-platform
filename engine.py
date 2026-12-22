import requests
import pandas as pd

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

def calculate_indicators(df):
    """حساب المؤشرات (EMA, RSI, ATR) باستخدام Pandas مباشرة"""
    df["EMA_20"] = df["close"].ewm(span=20, adjust=False).mean()
    df["EMA_50"] = df["close"].ewm(span=50, adjust=False).mean()

    delta = df["close"].diff()
    gain = delta.clip(lower=0).ewm(alpha=1/14, min_periods=14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/14, min_periods=14, adjust=False).mean()
    rs = gain / loss
    df["RSI"] = 100 - (100 / (1 + rs))

    prev_close = df["close"].shift(1)
    tr1 = df["high"] - df["low"]
    tr2 = (df["high"] - prev_close).abs()
    tr3 = (df["low"] - prev_close).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    df["ATR"] = tr.ewm(alpha=1/14, min_periods=14, adjust=False).mean()
    return df

def detect_smc_and_patterns(df):
    """كشف فجوات السعر (FVG)، مناطق العرض/الطلب (Order Blocks)، ونماذج الشموع"""
    signals = []
    buy_pts = 0
    sell_pts = 0

    c1, c2, c3 = df.iloc[-3], df.iloc[-2], df.iloc[-1]

    if c3["low"] > c1["high"]:
        buy_pts += 15
        signals.append("🟢 فجوة شرائية (Bullish FVG) تدعم الصعود")
    elif c3["high"] < c1["low"]:
        sell_pts += 15
        signals.append("🔴 فجوة بيعية (Bearish FVG) تدعم الهبوط")

    if c2["close"] < c2["open"] and c3["close"] > c3["open"] and c3["close"] > c2["high"]:
        buy_pts += 20
        signals.append("🟢 منطقة طلب / ابتلاع شرائي (Bullish Order Block)")
    elif c2["close"] > c2["open"] and c3["close"] < c3["open"] and c3["close"] < c2["low"]:
        sell_pts += 20
        signals.append("🔴 منطقة عرض / ابتلاع بيعي (Bearish Order Block)")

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
    """دمج الفريمات الثلاثة وإصدار بطاقة التوصية الكاملة بالأهداف الثلاثة"""
    df_15m = fetch_candles(symbol, "15min", api_key, 80)
    df_5m = fetch_candles(symbol, "5min", api_key, 80)
    df_1m = fetch_candles(symbol, "1min", api_key, 80)

    if df_15m is None or df_5m is None or df_1m is None:
        return None

    df_15m = calculate_indicators(df_15m)
    df_5m = calculate_indicators(df_5m)
    df_1m = calculate_indicators(df_1m)

    buy_score, sell_score = 0, 0
    details = []

    # أ) الاتجاه العام (15m)
    if df_15m.iloc[-1]["close"] > df_15m.iloc[-1]["EMA_50"]:
        buy_score += 30
        details.append("📈 [15m] الاتجاه العام صاعد (السعر فوق EMA 50)")
    else:
        sell_score += 30
        details.append("📉 [15m] الاتجاه العام هابط (السعر تحت EMA 50)")

    # ب) هيكل السوق و SMC على فريم (5m)
    b_smc, s_smc, smc_msgs = detect_smc_and_patterns(df_5m)
    buy_score += b_smc
    sell_score += s_smc
    for m in smc_msgs:
        details.append(f"[5m] {m}")

    # ج) توقيت الدخول والزخم على فريم (1m)
    last_1 = df_1m.iloc[-1]
    if last_1["EMA_20"] > last_1["EMA_50"] and last_1["RSI"] < 65:
        buy_score += 25
        details.append("⚡ [1m] زخم شرائي نشط مع مجال للصعود (RSI متوازن)")
    elif last_1["EMA_20"] < last_1["EMA_50"] and last_1["RSI"] > 35:
        sell_score += 25
        details.append("⚡ [1m] زخم بيعي نشط مع مجال للهبوط (RSI متوازن)")

    # دقة الأرقام حسب الزوج (الذهب والين برقمين/ثلاثة، والعملات بخمسة)
    decimals = 2 if "XAU" in symbol else (3 if "JPY" in symbol else 5)

    price = round(last_1["close"], decimals)
    atr = last_1["ATR"]
    sup_5 = round(df_5m["low"].tail(25).min(), decimals)
    res_5 = round(df_5m["high"].tail(25).max(), decimals)

    # بناء التوصية الجاهزة (سواء كانت إشارة فورية أو سيناريو معلق)
    if buy_score >= 70:
        decision = "BUY"
        rec_title = f"🟢 شراء فوري (BUY NOW) - {symbol}"
        entry = price
        sl = round(entry - (atr * 2.0), decimals)
        tp1 = round(entry + (atr * 2.0), decimals)  # 1:1
        tp2 = round(entry + (atr * 3.5), decimals)  # 1:1.75
        tp3 = round(entry + (atr * 5.0), decimals)  # 1:2.5
        alt_order = f"أو أمر معلق Buy Limit عند الدعم: {sup_5}"
    elif sell_score >= 70:
        decision = "SELL"
        rec_title = f"🔴 بيع فوري (SELL NOW) - {symbol}"
        entry = price
        sl = round(entry + (atr * 2.0), decimals)
        tp1 = round(entry - (atr * 2.0), decimals)  # 1:1
        tp2 = round(entry - (atr * 3.5), decimals)  # 1:1.75
        tp3 = round(entry - (atr * 5.0), decimals)  # 1:2.5
        alt_order = f"أو أمر معلق Sell Limit عند المقاومة: {res_5}"
    else:
        decision = "WAIT"
        # إعداد توصية جاهزة لأقرب سيناريو حسب تفوق نقاط الشراء أو البيع
        if buy_score >= sell_score:
            rec_title = f"⏳ توصية معلقة (BUY STOP عند الاختراق) - {symbol}"
            entry = res_5
            sl = round(entry - (atr * 2.0), decimals)
            tp1 = round(entry + (atr * 2.0), decimals)
            tp2 = round(entry + (atr * 3.5), decimals)
            tp3 = round(entry + (atr * 5.0), decimals)
            alt_order = f"سيناريو بديل: Buy Limit من الدعم {sup_5}"
        else:
            rec_title = f"⏳ توصية معلقة (SELL STOP عند الكسر) - {symbol}"
            entry = sup_5
            sl = round(entry + (atr * 2.0), decimals)
            tp1 = round(entry - (atr * 2.0), decimals)
            tp2 = round(entry - (atr * 3.5), decimals)
            tp3 = round(entry - (atr * 5.0), decimals)
            alt_order = f"سيناريو بديل: Sell Limit من المقاومة {res_5}"

    return {
        "symbol": symbol,
        "decimals": decimals,
        "price": price,
        "buy_score": min(buy_score, 100),
        "sell_score": min(sell_score, 100),
        "decision": decision,
        "rec_title": rec_title,
        "entry": entry,
        "sl": sl,
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "alt_order": alt_order,
        "sup_5": sup_5,
        "res_5": res_5,
        "details": details,
        "df_5m": df_5m
    }
