# BTC + Kalshi Signal Desk V2

Mobile-friendly Streamlit app. Reads public Coinbase BTC candles and public Kalshi
market/orderbook data. Calculates a rough, short-horizon probability baseline and
screens for a potential edge. It does not execute orders or connect to an account.

## Run
```bash
python -m pip install -r requirements.txt
streamlit run app.py
```

For iPhone access, deploy this folder to Streamlit Community Cloud using a GitHub
repository, then open the resulting app URL in Safari. Or run Streamlit on a computer
and open its LAN address from the iPhone on the same Wi-Fi.

## Important
- The $25 reference budget and $0.50 idea-risk display are user-configured safeguards,
  not a recommendation to trade.
- No authenticated endpoints, API keys, account access, or order placement.
- The model assumes zero drift and lognormal short-horizon returns based on recent
  one-minute realized volatility. It is not calibrated or backtested.
- Verify the exact contract rules, strike, and settlement measurement time manually.
- The fee input is a placeholder and must be checked against the current Kalshi fee schedule.
- Signals are research prompts, not financial advice or guaranteed profitable trades.
