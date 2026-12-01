# Eurodesk

A small European options desk for learning. Look up a US ticker, scan an option chain, price a call or put with Black-Scholes, and draw the expiration payoff of a simple strategy.

It follows the shape of a research terminal (Python, a local web page, Yahoo Finance) and leaves out portfolios, alerts, and multi-model plumbing.

## Run

Python 3.10 or newer.

```bash
./start.sh
```

Then open http://127.0.0.1:8741

The script creates a `.venv`, installs the app, and starts the desk. To pick another port:

```bash
EURODESK_PORT=8790 ./start.sh
```

## Tests

```bash
.venv/bin/pytest
```

The tests check Black-Scholes against a textbook call and put (about $4.76 and $0.81), put-call parity, implied volatility, the Greeks, and a bull call spread payoff. They do not use the network.

## What you can do

- **Look up.** Spot price and about one month of realized volatility from Yahoo Finance (`yfinance`). If the feed fails, the message says so and the pricer still works.
- **Option chain.** Bid, ask, implied volatility, and a European model price for strikes near the stock. Pick another expiration from the list.
- **Price & payoff.** Spot, strike, days, interest rate, dividend yield, and volatility, with short notes under each box. Defaults are filled in (stock at $100, 30 days, 20% volatility). Greeks are delta, gamma, vega, theta, and rho. An optional market price solves implied volatility. **Load textbook example** drops in the classic $4.76 call.
- **Strategy.** Long call, long put, bull call spread, bear put spread, long straddle, or covered call. Add up to four option legs. Blank premiums use the model.

Listed US equity options can usually be exercised early. This desk prices the European formula only, which cannot exercise early. That difference matters most for deep in-the-money puts and for calls on stocks with large dividends.

Quotes can be missing or delayed. Type your own spot, premium, and volatility whenever a cell is blank.

This is a teaching tool, not a recommendation to trade.
