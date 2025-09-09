import streamlit as st
import pandas as pd
import numpy as np
import requests
from datetime import datetime
from time import sleep
import math

st.set_page_config(layout="wide", page_title="Survival Crypto Analyzer (All USDT Perp)")
st.title("🛡️ Survival Crypto Analyzer — Todos Pares USDT (Perp)")

BINANCE_FAPI_BASE = "https://fapi.binance.com"
EXCHANGE_INFO = BINANCE_FAPI_BASE + "/fapi/v1/exchangeInfo"
KLINES = BINANCE_FAPI_BASE + "/fapi/v1/klines"
TICKER_24H = BINANCE_FAPI_BASE + "/fapi/v1/ticker/24hr"

@st.cache_data(ttl=300)
def fetch_usdt_perp_symbols():
    r = requests.get(EXCHANGE_INFO, timeout=10)
    r.raise_for_status()
    info = r.json()
    symbols = []
    for s in info.get("symbols", []):
        if s.get("status") == "TRADING" and s.get("symbol", "").endswith("USDT"):
            symbols.append(s["symbol"])
    return sorted(list(set(symbols)))

@st.cache_data(ttl=120)
def fetch_ohlcv(symbol: str, interval: str = "4h", limit: int = 500):
    params = {"symbol": symbol, "interval": interval, "limit": limit}
    r = requests.get(KLINES, params=params, timeout=10)
    r.raise_for_status()
    data = r.json()
    df = pd.DataFrame(data, columns=[
        "open_time","open","high","low","close","volume",
        "close_time","quote_asset_volume","num_trades",
        "taker_buy_base","taker_buy_quote","ignore"
    ])
    df["time"] = pd.to_datetime(df["open_time"], unit="ms")
    df["open"] = df["open"].astype(float)
    df["high"] = df["high"].astype(float)
    df["low"] = df["low"].astype(float)
    df["close"] = df["close"].astype(float)
    df["volume"] = df["volume"].astype(float)
    return df[["time","open","high","low","close","volume"]]

def ema(series, period):
    return series.ewm(span=period, adjust=False).mean()

def rsi(series, period=14):
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.rolling(window=period).mean()
    avg_loss = loss.rolling(window=period).mean()
    rs = avg_gain / (avg_loss + 1e-9)
    return 100 - (100 / (1 + rs))

def macd(series, fast=12, slow=26, signal=9):
    macd_line = ema(series, fast) - ema(series, slow)
    signal_line = ema(macd_line, signal)
    hist = macd_line - signal_line
    return macd_line, signal_line, hist

def fib_levels(df, window=250):
    recent = df.tail(window)
    swing_high = recent["high"].max()
    swing_low = recent["low"].min()
    diff = swing_high - swing_low
    if math.isclose(diff, 0):
        return {}
    levels = {
        "0.0%": swing_high,
        "23.6%": swing_high - 0.236*diff,
        "38.2%": swing_high - 0.382*diff,
        "50.0%": swing_high - 0.5*diff,
        "61.8%": swing_high - 0.618*diff,
        "78.6%": swing_high - 0.786*diff,
        "100%": swing_low
    }
    return levels

def pivot_sr(df, lookback=20):
    highs = df["high"].reset_index(drop=True)
    lows = df["low"].reset_index(drop=True)
    times = df["time"].reset_index(drop=True)
    sr = []
    n = len(df)
    if n < 2*lookback + 1:
        return []
    for i in range(lookback, n - lookback):
        window_high = highs.iloc[i-lookback:i+lookback+1]
        window_low = lows.iloc[i-lookback:i+lookback+1]
        if highs.iloc[i] == window_high.max():
            sr.append(("R", times.iloc[i], highs.iloc[i]))
        if lows.iloc[i] == window_low.min():
            sr.append(("S", times.iloc[i], lows.iloc[i]))
    return sr[-8:]

def compute_indicators(df):
    df = df.copy()
    df["EMA20"] = ema(df["close"], 20)
    df["EMA50"] = ema(df["close"], 50)
    df["EMA200"] = ema(df["close"], 200)
    df["RSI"] = rsi(df["close"], 14)
    macd_line, signal_line, hist = macd(df["close"])
    df["MACD"] = macd_line
    df["MACD_signal"] = signal_line
    df["MACD_hist"] = hist
    return df

def decide_signal(last_row):
    cond_trend_up = last_row["close"] > last_row["EMA200"]
    cond_trend_down = last_row["close"] < last_row["EMA200"]
    cond_rsi_buy = last_row["RSI"] < 35
    cond_rsi_sell = last_row["RSI"] > 65
    cond_macd_buy = last_row["MACD"] > last_row["MACD_signal"]
    cond_macd_sell = last_row["MACD"] < last_row["MACD_signal"]
    score_buy = int(cond_trend_up) + int(cond_rsi_buy) + int(cond_macd_buy)
    score_sell = int(cond_trend_down) + int(cond_rsi_sell) + int(cond_macd_sell)
    if score_buy >= 2 and score_buy > score_sell:
        return "BUY"
    elif score_sell >= 2 and score_sell > score_buy:
        return "SELL"
    else:
        return "NEUTRAL"

# UI
col1, col2 = st.columns([1,3])
with col1:
    st.header("Configurações")
    interval = st.selectbox("Timeframe", ["4h","1h","1d"], index=0)
    max_pairs = st.slider("Máx. pares a analisar (por vez)", min_value=20, max_value=500, value=120, step=10)
    bars = st.slider("Barras por par (máx 1000)", min_value=100, max_value=1000, value=500, step=50)
    refresh = st.button("Atualizar sinais agora")
    st.markdown("---")
    st.markdown("Filtrar por símbolo (ex: BTC, ETH, SOL):")
    q = st.text_input("Filtro", value="")

with col2:
    st.markdown("Este painel busca pares USDT perp públicos na Binance Futures, calcula indicadores e mostra sinais. Não executa ordens. Use com responsabilidade.")

symbols = fetch_usdt_perp_symbols()

if q:
    symbols = [s for s in symbols if q.upper() in s]

@st.cache_data(ttl=60)
def fetch_24h(sym_list):
    out = {}
    for i in range(0, len(sym_list), 50):
        batch = sym_list[i:i+50]
        params = {"symbols": str(batch).replace("'", '"')}
        r = requests.get(TICKER_24H, params=params, timeout=10)
        if r.status_code != 200:
            for s in batch:
                rr = requests.get(TICKER_24H, params={"symbol":s}, timeout=5)
                if rr.status_code==200:
                    try:
                        j = rr.json()
                        out[s] = float(j.get("quoteVolume", 0))
                    except:
                        out[s] = 0.0
            continue
        arr = r.json()
        for item in arr:
            out[item["symbol"]] = float(item.get("quoteVolume", 0))
    return out

vols = fetch_24h(symbols)
symbols_sorted = sorted(symbols, key=lambda s: vols.get(s,0), reverse=True)
symbols_display = symbols_sorted[:max_pairs]

st.sidebar.header("Top sinais")
st.sidebar.write("Top oportunidades por sinal e volume")

@st.cache_data(ttl=30)
def analyze_symbols(symbols_list, interval, bars):
    rows = []
    details = {}
    for s in symbols_list:
        try:
            df = fetch_ohlcv(s, interval=interval, limit=bars)
            df = compute_indicators(df)
            last = df.iloc[-1]
            signal = decide_signal(last)
            rows.append({
                "symbol": s,
                "time": last["time"],
                "close": float(last["close"]),
                "RSI": float(last["RSI"]),
                "EMA200": float(last["EMA200"]),
                "MACD": float(last["MACD"]),
                "MACD_signal": float(last["MACD_signal"]),
                "signal": signal,
                "volume_24h": vols.get(s, 0)
            })
            details[s] = df.tail(400)
            sleep(0.01)
        except Exception as e:
            rows.append({"symbol": s, "time": None, "close": None, "RSI": None, "EMA200": None, "MACD": None, "MACD_signal": None, "signal": "ERR", "volume_24h": vols.get(s,0)})
    dfres = pd.DataFrame(rows)
    order_map = {"BUY":0, "SELL":1, "NEUTRAL":2, "ERR":3}
    dfres["rank"] = dfres["signal"].map(order_map).fillna(4)
    dfres = dfres.sort_values(["rank","volume_24h"], ascending=[True, False]).reset_index(drop=True)
    return dfres, details

if refresh:
    st.cache_data.clear()

with st.spinner("Analisando pares..."):
    signals_df, detail_map = analyze_symbols(symbols_display, interval, bars)

st.markdown(f"**Pares encontrados:** {len(symbols)} — mostrando top {len(symbols_display)} por volume.")
st.dataframe(signals_df[["symbol","close","RSI","EMA200","signal","volume_24h"]].head(200))

top_n = 12
top_signals = signals_df[signals_df["signal"].isin(["BUY","SELL"])].head(top_n)
if not top_signals.empty:
    st.sidebar.table(top_signals[["symbol","signal","close","volume_24h"]].head(top_n))
else:
    st.sidebar.write("Nenhum BUY/SELL forte no momento.")

st.markdown("---")
st.header("Explorar símbolo")
sym_choice = st.selectbox("Escolha um par", options=list(detail_map.keys()) if detail_map else symbols_display, index=0)

if sym_choice and sym_choice in detail_map:
    dfp = detail_map[sym_choice].copy()
    st.subheader(f"{sym_choice} — Últimas {len(dfp)} barras ({interval})")
    last = dfp.iloc[-1]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Preço", f"{last['close']:.6f}")
    c2.metric("RSI", f"{last['RSI']:.2f}")
    c3.metric("EMA200", f"{last['EMA200']:.6f}")
    c4.metric("MACD", f"{last['MACD']:.6f} / {last['MACD_signal']:.6f}")
    st.line_chart(dfp.set_index("time")[["close","EMA20","EMA50","EMA200"]], height=400)
    c5, c6 = st.columns(2)
    with c5:
        st.line_chart(dfp.set_index("time")[["RSI"]], height=250)
    with c6:
        st.line_chart(dfp.set_index("time")[["MACD","MACD_signal"]], height=250)
    fibs = fib_levels(dfp, window=min(len(dfp), 500))
    sr = pivot_sr(dfp)
    st.markdown("**Fibonacci (último range)**")
    if fibs:
        for k,v in fibs.items():
            st.write(f"{k}: {v:.8f}")
    else:
        st.write("Fib indisponível")
    st.markdown("**Suportes/Resistências detectados**")
    if sr:
        for ttype, ttime, level in sr[-8:]:
            st.write(f"{ttype} — {level:.8f} — {ttime}")
    else:
        st.write("S/R não detectado")
st.markdown("---")
st.markdown("⚠️ Este painel é apenas um analisador técnico. Não executa ordens. Use com responsabilidade.")