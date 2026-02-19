import pandas as pd
import numpy as np
from config import (
    RSI_PERIOD, RSI_OVERSOLD, RSI_OVERBOUGHT,
    EMA_FAST, EMA_SLOW,
    MACD_FAST, MACD_SLOW, MACD_SIGNAL,
    ATR_PERIOD, PIVOT_LOOKBACK,
    SL_ATR_MULT, RRR_TP1, RRR_TP2, RRR_TP3, LEVERAGE,
    MIN_CANDLES, MIN_SIGNAL_SCORE, MIN_ATR_PERCENT
)


def calc_rsi(series, period=RSI_PERIOD):
    delta = series.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = -delta.where(delta < 0, 0.0)
    avg_gain = gain.rolling(window=period).mean()
    avg_loss = loss.rolling(window=period).mean()
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))


def calc_ema(series, period):
    return series.ewm(span=period, adjust=False).mean()


def calc_macd(series, fast=MACD_FAST, slow=MACD_SLOW, signal=MACD_SIGNAL):
    ema_fast = calc_ema(series, fast)
    ema_slow = calc_ema(series, slow)
    macd_line = ema_fast - ema_slow
    signal_line = calc_ema(macd_line, signal)
    histogram = macd_line - signal_line
    return macd_line, signal_line, histogram


def calc_atr(high, low, close, period=ATR_PERIOD):
    tr1 = high - low
    tr2 = (high - close.shift(1)).abs()
    tr3 = (low - close.shift(1)).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(window=period).mean()


def find_swing_highs(high, lookback=PIVOT_LOOKBACK):
    pivots = []
    for i in range(lookback, len(high) - 1):
        window = high.iloc[i - lookback:i + 1]
        if high.iloc[i] == window.max():
            pivots.append(high.iloc[i])
    return pivots


def find_swing_lows(low, lookback=PIVOT_LOOKBACK):
    pivots = []
    for i in range(lookback, len(low) - 1):
        window = low.iloc[i - lookback:i + 1]
        if low.iloc[i] == window.min():
            pivots.append(low.iloc[i])
    return pivots


def find_nearest_support(price, swing_lows):
    below = [s for s in swing_lows if s < price]
    if not below:
        return None
    below.sort(reverse=True)
    return below[0]


def find_nearest_resistance(price, swing_highs):
    above = [s for s in swing_highs if s > price]
    if not above:
        return None
    above.sort()
    return above[0]


def analyze_pair(symbol, df):
    if df is None or len(df) < MIN_CANDLES:
        return None

    close = df["close"]
    high = df["high"]
    low = df["low"]
    current_price = close.iloc[-1]

    rsi = calc_rsi(close)
    rsi_val = rsi.iloc[-1]
    ema_fast = calc_ema(close, EMA_FAST)
    ema_slow_line = calc_ema(close, EMA_SLOW)
    ema_fast_val = ema_fast.iloc[-1]
    ema_slow_val = ema_slow_line.iloc[-1]

    macd_line, signal_line, histogram = calc_macd(close)
    macd_val = macd_line.iloc[-1]
    signal_val = signal_line.iloc[-1]
    hist_val = histogram.iloc[-1]
    prev_hist = histogram.iloc[-2] if len(histogram) > 1 else 0

    atr = calc_atr(high, low, close)
    atr_val = atr.iloc[-1]

    if pd.isna(atr_val) or atr_val == 0:
        return None

    atr_pct = (atr_val / current_price) * 100
    if atr_pct < MIN_ATR_PERCENT:
        return None

    swing_highs = find_swing_highs(high)
    swing_lows = find_swing_lows(low)

    score = 0
    reasons = []

    if rsi_val < RSI_OVERSOLD:
        score += 2
        reasons.append(f"RSI oversold ({rsi_val:.1f})")
    elif rsi_val < 40:
        score += 1
        reasons.append(f"RSI near oversold ({rsi_val:.1f})")
    elif rsi_val > RSI_OVERBOUGHT:
        score -= 2
        reasons.append(f"RSI overbought ({rsi_val:.1f})")
    elif rsi_val > 60:
        score -= 1
        reasons.append(f"RSI near overbought ({rsi_val:.1f})")

    if current_price > ema_fast_val:
        score += 1
        reasons.append("Price above EMA20")
    else:
        score -= 1
        reasons.append("Price below EMA20")

    if ema_fast_val > ema_slow_val:
        score += 1
        reasons.append("EMA20 > EMA50 (bullish trend)")
    else:
        score -= 1
        reasons.append("EMA20 < EMA50 (bearish trend)")

    if macd_val > signal_val:
        score += 1
        reasons.append("MACD bullish")
    else:
        score -= 1
        reasons.append("MACD bearish")

    if hist_val > 0 and prev_hist <= 0:
        score += 1
        reasons.append("MACD histogram flipped bullish")
    elif hist_val < 0 and prev_hist >= 0:
        score -= 1
        reasons.append("MACD histogram flipped bearish")

    if abs(score) < MIN_SIGNAL_SCORE:
        return None

    if score >= MIN_SIGNAL_SCORE:
        direction = "LONG"
    elif score <= -MIN_SIGNAL_SCORE:
        direction = "SHORT"
    else:
        return None

    decimals = _get_decimals(current_price)

    if direction == "LONG":
        support = find_nearest_support(current_price, swing_lows)
        if support and (current_price - support) < (2 * atr_val):
            entry_price = round((current_price + support) / 2, decimals)
        else:
            entry_price = round(ema_fast_val + (0.1 * atr_val), decimals)

        sl = round(entry_price - (SL_ATR_MULT * atr_val), decimals)
        risk = entry_price - sl

        tp1 = round(entry_price + (risk * RRR_TP1), decimals)
        tp2 = round(entry_price + (risk * RRR_TP2), decimals)
        tp3 = round(entry_price + (risk * RRR_TP3), decimals)

    else:
        resistance = find_nearest_resistance(current_price, swing_highs)
        if resistance and (resistance - current_price) < (2 * atr_val):
            entry_price = round((current_price + resistance) / 2, decimals)
        else:
            entry_price = round(ema_fast_val - (0.1 * atr_val), decimals)

        sl = round(entry_price + (SL_ATR_MULT * atr_val), decimals)
        risk = sl - entry_price

        tp1 = round(entry_price - (risk * RRR_TP1), decimals)
        tp2 = round(entry_price - (risk * RRR_TP2), decimals)
        tp3 = round(entry_price - (risk * RRR_TP3), decimals)

    signal_strength = "STRONG" if abs(score) >= 5 else "MODERATE"

    return {
        "symbol": symbol.replace("_", ""),
        "symbol_raw": symbol,
        "direction": direction,
        "signal_strength": signal_strength,
        "order_type": "LIMIT",
        "entry_price": entry_price,
        "current_price": current_price,
        "tp1": tp1,
        "tp2": tp2,
        "tp3": tp3,
        "sl": sl,
        "risk": round(risk, decimals),
        "rrr_tp1": RRR_TP1,
        "rrr_tp2": RRR_TP2,
        "rrr_tp3": RRR_TP3,
        "leverage": LEVERAGE,
        "score": score,
        "rsi": round(rsi_val, 2),
        "ema_fast": round(ema_fast_val, decimals),
        "ema_slow": round(ema_slow_val, decimals),
        "macd": round(macd_val, 6),
        "macd_signal": round(signal_val, 6),
        "macd_hist": round(hist_val, 6),
        "atr": round(atr_val, decimals),
        "atr_pct": round(atr_pct, 2),
        "reasons": reasons,
    }


def _get_decimals(price):
    if price >= 1000:
        return 2
    elif price >= 1:
        return 4
    elif price >= 0.01:
        return 6
    else:
        return 8
