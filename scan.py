import time
import requests
import pandas as pd
from config import (
    MEXC_BASE_URL, MEXC_KLINE_ENDPOINT, MEXC_TICKERS_ENDPOINT,
    KLINE_INTERVAL, KLINE_HOURS, TOP_PAIRS_COUNT
)


def fetch_current_price(symbol):
    url = f"{MEXC_BASE_URL}{MEXC_TICKERS_ENDPOINT}"
    try:
        resp = requests.get(url, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        if not data.get("success"):
            return None
        for t in data.get("data", []):
            if t.get("symbol") == symbol:
                return float(t.get("lastPrice", 0))
        return None
    except Exception as e:
        print(f"[SCAN] Error fetching price for {symbol}: {e}")
        return None


def fetch_current_prices(symbols):
    url = f"{MEXC_BASE_URL}{MEXC_TICKERS_ENDPOINT}"
    try:
        resp = requests.get(url, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        if not data.get("success"):
            return {}
        prices = {}
        for t in data.get("data", []):
            sym = t.get("symbol", "")
            if sym in symbols:
                prices[sym] = float(t.get("lastPrice", 0))
        return prices
    except Exception as e:
        print(f"[SCAN] Error fetching prices: {e}")
        return {}


def fetch_top_pairs(count=TOP_PAIRS_COUNT):
    url = f"{MEXC_BASE_URL}{MEXC_TICKERS_ENDPOINT}"
    try:
        resp = requests.get(url, timeout=10)
        resp.raise_for_status()
        data = resp.json()

        if not data.get("success"):
            print(f"[SCAN] Failed to fetch tickers: {data}")
            return []

        tickers = data.get("data", [])
        usdt_pairs = [
            t for t in tickers
            if t.get("symbol", "").endswith("_USDT")
        ]

        usdt_pairs.sort(key=lambda x: float(x.get("volume24", 0)), reverse=True)
        top = usdt_pairs[:count]
        symbols = [t["symbol"] for t in top]
        print(f"[SCAN] Top {len(symbols)} pairs by 24h volume: {', '.join(symbols)}")
        return symbols

    except Exception as e:
        print(f"[SCAN] Error fetching top pairs: {e}")
        return []


def fetch_klines(symbol, interval=KLINE_INTERVAL, hours=KLINE_HOURS):
    url = f"{MEXC_BASE_URL}{MEXC_KLINE_ENDPOINT.format(symbol=symbol)}"
    now = int(time.time())
    start = now - (hours * 3600)
    params = {"interval": interval, "start": start, "end": now}

    try:
        resp = requests.get(url, params=params, timeout=10)
        resp.raise_for_status()
        data = resp.json()

        if not data.get("success") or not data.get("data"):
            return None

        klines = data["data"]
        if isinstance(klines, dict):
            df = pd.DataFrame({
                "open_time": klines.get("time", []),
                "open": klines.get("open", []),
                "high": klines.get("high", []),
                "low": klines.get("low", []),
                "close": klines.get("close", []),
                "volume": klines.get("vol", []),
            })
        elif isinstance(klines, list):
            df = pd.DataFrame(klines)
            col_map = {"t": "open_time", "o": "open", "h": "high", "l": "low", "c": "close", "a": "volume"}
            df = df.rename(columns={k: v for k, v in col_map.items() if k in df.columns})
        else:
            return None

        for col in ["open", "high", "low", "close", "volume"]:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce")

        df.dropna(subset=["close"], inplace=True)
        if "open_time" in df.columns:
            df = df.sort_values("open_time").reset_index(drop=True)

        return df

    except Exception as e:
        print(f"[SCAN] Error fetching klines for {symbol}: {e}")
        return None
