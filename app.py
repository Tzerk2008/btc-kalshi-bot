import math
from datetime import datetime, timezone
from statistics import pstdev

import pandas as pd
import requests
import streamlit as st

st.set_page_config(page_title="BTC + Kalshi Signal Desk", page_icon="₿", layout="centered")

COINBASE_CANDLES = "https://api.exchange.coinbase.com/products/BTC-USD/candles"
KALSHI_BASE = "https://external-api.kalshi.com/trade-api/v2"
HEADERS = {"User-Agent": "BTC-Kalshi-Signal-Desk/2.0", "Accept": "application/json"}

st.title("₿ BTC + Kalshi Signal Desk")
st.caption("V2 • live public data • signals only • no order placement")

st.warning(
    "Real-money mode is NOT enabled. This version only reads public prices and produces "
    "research signals. It cannot log in, deposit, buy, sell, or place orders. Signals are "
    "estimates, not guarantees. Test and verify independently before risking money."
)

# User-selected risk settings from the requested configuration.
PAPER_BUDGET = 25.00
MAX_IDEA_RISK = 0.50  # 2% of $25; informational sizing cap, not a trade instruction.
MIN_NET_EDGE = 0.05  # 5 percentage points after estimated fee allowance.
ESTIMATED_FEE_PER_CONTRACT = 0.02  # Conservative placeholder; verify current fee schedule.
MAX_SPREAD = 0.08
MIN_MINUTES_LEFT = 1.0
MAX_MINUTES_LEFT = 30.0

def get_json(url, params=None, timeout=15):
    response = requests.get(url, params=params, headers=HEADERS, timeout=timeout)
    response.raise_for_status()
    return response.json()

@st.cache_data(ttl=15, show_spinner=False)
def get_btc_candles():
    payload = get_json(COINBASE_CANDLES, {"granularity": 60})
    if not isinstance(payload, list) or len(payload) < 25:
        raise ValueError("Not enough one-minute BTC candles were returned.")
    # Coinbase: [time, low, high, open, close, volume], newest first.
    payload = sorted(payload, key=lambda row: row[0])
    df = pd.DataFrame(payload, columns=["time", "low", "high", "open", "close", "volume"])
    df["close"] = df["close"].astype(float)
    df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
    return df.tail(61)

@st.cache_data(ttl=15, show_spinner=False)
def get_open_btc_markets():
    data = get_json(f"{KALSHI_BASE}/markets", {"status": "open", "limit": 1000})
    markets = data.get("markets", [])
    selected = []
    for market in markets:
        ticker = str(market.get("ticker", "")).upper()
        title = str(market.get("title", "")).lower()
        series = str(market.get("series_ticker", "")).upper()
        if "BTC" in ticker or "BITCOIN" in title or "BITCOIN" in series:
            selected.append(market)
    return selected

def as_float(value):
    try:
        return float(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None

def best_orderbook_prices(ticker, market):
    # Prefer the order book. Kalshi's public orderbook returns bids for YES and NO.
    # YES ask = 1 - best NO bid; NO ask = 1 - best YES bid.
    try:
        data = get_json(f"{KALSHI_BASE}/markets/{ticker}/orderbook", {"depth": 10})
        book = data.get("orderbook_fp", data.get("orderbook", {}))
        yes_levels = book.get("yes_dollars", book.get("yes", []))
        no_levels = book.get("no_dollars", book.get("no", []))
        yes_bid = max((float(level[0]) for level in yes_levels), default=None)
        no_bid = max((float(level[0]) for level in no_levels), default=None)
        yes_ask = (1.0 - no_bid) if no_bid is not None else as_float(market.get("yes_ask_dollars"))
        no_ask = (1.0 - yes_bid) if yes_bid is not None else as_float(market.get("no_ask_dollars"))
        if yes_bid is None:
            yes_bid = as_float(market.get("yes_bid_dollars"))
        if no_bid is None:
            no_bid = as_float(market.get("no_bid_dollars"))
        return yes_bid, yes_ask, no_bid, no_ask
    except Exception:
        yes_bid = as_float(market.get("yes_bid_dollars"))
        yes_ask = as_float(market.get("yes_ask_dollars"))
        no_bid = as_float(market.get("no_bid_dollars"))
        no_ask = as_float(market.get("no_ask_dollars"))
        return yes_bid, yes_ask, no_bid, no_ask

def minutes_until(value):
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return (dt - datetime.now(timezone.utc)).total_seconds() / 60.0
    except Exception:
        return None

def probability_above_strike(df, strike, minutes_left):
    closes = df["close"].astype(float).tolist()
    log_returns = [
        math.log(closes[i] / closes[i - 1])
        for i in range(1, len(closes))
        if closes[i - 1] > 0 and closes[i] > 0
    ]
    if len(log_returns) < 20:
        raise ValueError("Insufficient return observations.")
    # Sample standard deviation per one-minute return. Drift is deliberately
    # set to zero; this is a simple lognormal baseline, not a validated forecast.
    sigma_1m = pstdev(log_returns)
    if sigma_1m <= 0:
        raise ValueError("Volatility estimate is zero.")
    spot = closes[-1]
    horizon = max(minutes_left, 0.05)
    sigma_h = sigma_1m * math.sqrt(horizon)
    z = (math.log(spot / strike) - 0.5 * sigma_h * sigma_h) / sigma_h
    # P(S_T > K) = standard normal CDF(z)
    p_above = 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))
    return max(0.001, min(0.999, p_above)), spot, sigma_1m

def dollars(value):
    return "—" if value is None else f"${value:,.2f}"

def cents(value):
    return "—" if value is None else f"{value * 100:.1f}¢"

st.subheader("1. Live market snapshot")
try:
    btc_df = get_btc_candles()
    btc_price = float(btc_df["close"].iloc[-1])
    ret_5m = (btc_price / float(btc_df["close"].iloc[-6]) - 1) * 100
    ret_15m = (btc_price / float(btc_df["close"].iloc[-16]) - 1) * 100
    a, b, c = st.columns(3)
    a.metric("BTC / USD", dollars(btc_price))
    b.metric("5-minute move", f"{ret_5m:+.3f}%")
    c.metric("15-minute move", f"{ret_15m:+.3f}%")
    st.caption(f"Coinbase public one-minute candles • latest candle {btc_df['time'].iloc[-1]}")
except Exception as exc:
    btc_df = None
    st.error(f"Bitcoin data unavailable: {exc}")

st.divider()
st.subheader("2. Choose a Kalshi Bitcoin contract")
try:
    markets = get_open_btc_markets()
except Exception as exc:
    markets = []
    st.error(f"Kalshi market data unavailable: {exc}")

if markets:
    labels = [
        f"{m.get('title', 'Untitled')}  |  {m.get('ticker', 'no ticker')}"
        for m in markets
    ]
    chosen_index = st.selectbox(
        "Open BTC markets",
        range(len(markets)),
        format_func=lambda i: labels[i],
    )
    market = markets[chosen_index]
    ticker = str(market.get("ticker", ""))
    st.write(f"**{market.get('title', 'Selected market')}**")
    st.caption(f"Ticker: {ticker} • Status: {market.get('status', 'unknown')}")

    # The user must explicitly confirm contract semantics. Do not infer them from a title.
    strike_default = as_float(market.get("floor_strike"))
    if strike_default is None:
        strike_default = btc_price if btc_df is not None else 0.0

    strike = st.number_input(
        "Settlement threshold / strike (USD)",
        min_value=0.01,
        value=float(max(0.01, strike_default)),
        step=100.0,
        help="Confirm this against the contract's full rules before relying on any signal.",
    )
    settlement_direction = st.radio(
        "What does YES mean at settlement?",
        ["BTC above the threshold", "BTC below the threshold"],
        help="Read the market rules and choose the exact settlement condition.",
    )

    close_at = market.get("close_time") or market.get("expiration_time") or market.get("latest_expiration_time")
    mins = minutes_until(close_at)
    if mins is None:
        mins = st.number_input(
            "Minutes until the contract's settlement measurement",
            min_value=0.1, max_value=1440.0, value=15.0, step=1.0,
            help="Enter the time remaining until the outcome is measured, not merely when trading closes.",
        )
    else:
        st.write(f"Market close field: `{close_at}`")
        st.caption(f"Minutes until close field: {mins:.1f}. Confirm that this matches the settlement measurement time.")

    yes_bid, yes_ask, no_bid, no_ask = best_orderbook_prices(ticker, market)
    p1, p2, p3, p4 = st.columns(4)
    p1.metric("YES bid", cents(yes_bid))
    p2.metric("YES ask", cents(yes_ask))
    p3.metric("NO bid", cents(no_bid))
    p4.metric("NO ask", cents(no_ask))

    st.divider()
    st.subheader("3. Model estimate and signal")

    if st.button("Calculate signal", type="primary", use_container_width=True):
        if btc_df is None:
            st.error("BTC data is unavailable; cannot calculate.")
        elif mins <= MIN_MINUTES_LEFT or mins > MAX_MINUTES_LEFT:
            st.warning("No signal: this V2 model is limited to contracts with 1–30 minutes remaining.")
        elif strike <= 0:
            st.warning("No signal: enter a valid strike.")
        else:
            try:
                p_above, spot, sigma = probability_above_strike(btc_df, strike, mins)
                p_yes = p_above if settlement_direction == "BTC above the threshold" else 1.0 - p_above
                p_no = 1.0 - p_yes
                yes_spread = (yes_ask - yes_bid) if yes_ask is not None and yes_bid is not None else None
                no_spread = (no_ask - no_bid) if no_ask is not None and no_bid is not None else None

                # Estimated net edge uses ask-side entry price and a placeholder
                # per-contract fee allowance. This is a screening estimate only.
                yes_edge = p_yes - yes_ask - ESTIMATED_FEE_PER_CONTRACT if yes_ask is not None else None
                no_edge = p_no - no_ask - ESTIMATED_FEE_PER_CONTRACT if no_ask is not None else None

                st.metric("Model YES probability", f"{p_yes * 100:.1f}%")
                st.metric("Model NO probability", f"{p_no * 100:.1f}%")
                st.caption(
                    f"Baseline model • spot ${spot:,.2f} • threshold ${strike:,.2f} • "
                    f"1-minute realized volatility {sigma * 100:.4f}%"
                )
                st.info(
                    "This probability is a rough statistical baseline using recent one-minute "
                    "volatility, zero drift, and a lognormal assumption. It is not calibrated, "
                    "does not include jumps/news, and may be badly wrong."
                )

                spread_ok_yes = yes_spread is not None and yes_spread <= MAX_SPREAD
                spread_ok_no = no_spread is not None and no_spread <= MAX_SPREAD
                yes_ok = yes_edge is not None and yes_edge >= MIN_NET_EDGE and spread_ok_yes
                no_ok = no_edge is not None and no_edge >= MIN_NET_EDGE and spread_ok_no

                if yes_ok and (not no_ok or yes_edge >= no_edge):
                    signal, edge, entry, side = "POTENTIAL YES EDGE", yes_edge, yes_ask, "YES"
                elif no_ok:
                    signal, edge, entry, side = "POTENTIAL NO EDGE", no_edge, no_ask, "NO"
                else:
                    signal, edge, entry, side = "WAIT — NO QUALIFYING EDGE", None, None, None

                if signal.startswith("POTENTIAL"):
                    st.success(signal)
                    st.write(
                        f"Screening edge: **{edge * 100:.1f} percentage points** after "
                        f"the app's placeholder fee allowance. Indicative entry: **{cents(entry)}**."
                    )
                    st.write(
                        f"Position-size ceiling for this idea: **${MAX_IDEA_RISK:.2f}** "
                        f"(2% of the $25 reference budget; not a recommendation)."
                    )
                else:
                    st.warning(signal)
                    st.write("No trade is suggested by the configured filters.")

                st.caption(
                    f"Filters: minimum estimated net edge {MIN_NET_EDGE*100:.0f}¢; "
                    f"maximum spread {MAX_SPREAD*100:.0f}¢; "
                    f"fee placeholder {ESTIMATED_FEE_PER_CONTRACT*100:.0f}¢/contract."
                )
                st.session_state["last_signal"] = {
                    "ticker": ticker, "market": market.get("title", ""),
                    "signal": signal, "edge": edge, "entry": entry, "side": side,
                    "prob_yes": p_yes, "calculated_at": datetime.now(timezone.utc).isoformat()
                }
            except Exception as exc:
                st.error(f"Could not calculate signal: {exc}")

    if "last_signal" in st.session_state and st.session_state["last_signal"]["ticker"] == ticker:
        last = st.session_state["last_signal"]
        if last["side"]:
            st.info(
                f"Last result: {last['signal']} • {last['calculated_at']} "
                "— informational only; verify live quotes and the full contract rules."
            )
else:
    st.info("No open BTC markets were found in the current public markets page.")

st.divider()
st.subheader("4. Risk controls")
st.write(f"- Reference testing budget: **${PAPER_BUDGET:.2f}**")
st.write(f"- Maximum idea-risk display: **${MAX_IDEA_RISK:.2f}**")
st.write("- One signal at a time; no compounding or automatic re-entry.")
st.write("- No trade if the model horizon, strike, settlement direction, quote, or spread is unclear.")
st.write("- No automatic execution, API keys, account access, deposits, or withdrawals.")

st.caption(
    "Important limitations: public REST data may be delayed or cached. The model is not "
    "backtested and its probability is not validated. The fee allowance is only a placeholder; "
    "check the current Kalshi fee schedule. Market close time may differ from the settlement "
    "measurement time. A displayed edge can disappear before a human could act. This tool "
    "does not model queue position, partial fills, slippage, taxes, or all settlement details."
)
