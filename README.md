# Eurodesk

Eurodesk is a small learning desk for European options. You look up a US ticker, read an option chain, price a call or put with Black-Scholes, and draw the expiration payoff of a simple strategy.

It is a teaching tool, not a recommendation to trade. A longer tour of every box and number is in [docs/Eurodesk-Beginner-Guide.pdf](docs/Eurodesk-Beginner-Guide.pdf) (source: [docs/beginner-guide.html](docs/beginner-guide.html)).

## Requirements

- Python 3.10 or newer
- A network connection if you want live quotes. The pricer still runs without one.

## Setup and launch

Clone this repository and start the desk from its folder.

**macOS and Linux**

```bash
git clone <your-repo-url>
cd eurodesk
chmod +x start.sh    # only if your clone did not keep the executable bit
./start.sh
```

Then open http://127.0.0.1:8741

`start.sh` creates a `.venv`, installs the app, and starts it. Leave that terminal open. Stop the desk with Ctrl+C.

Another port:

```bash
EURODESK_PORT=8790 ./start.sh
```

**Windows**

`start.sh` needs Git Bash or WSL. In PowerShell, from the cloned folder:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"
.\.venv\Scripts\eurodesk
```

Then open http://127.0.0.1:8741. To change the port, set `EURODESK_PORT` before the last command.

## Tests

The tests check the pricing math offline. They do not call Yahoo.

macOS and Linux, after `./start.sh` has created the virtual environment:

```bash
.venv/bin/pytest
```

Windows:

```powershell
.\.venv\Scripts\pytest
```

They cover a textbook call and put (about $4.76 and $0.81), put-call parity, implied volatility, the Greeks, and a bull call spread payoff.

## Features

- **Look up.** Spot price and about one month of realized volatility from Yahoo Finance through yfinance. If the feed fails, type the numbers yourself.
- **Option chain.** Bid, ask, implied volatility, and a European model price near the stock. Choose another expiration from the list.
- **Volatility map.** A grid of implied volatility by strike and expiration for calls or puts. Empty quotes stay blank.
- **Price & payoff.** Black-Scholes price, delta, gamma, vega, theta, and rho, plus a chart of profit at expiration. An optional market price solves implied volatility. **Load textbook example** fills the $4.76 call.
- **Strategy.** Long call, long put, bull call spread, bear put spread, long straddle, or covered call. Up to four option legs. A blank premium uses the model.

Listed US equity options can usually be exercised early. Eurodesk prices the European formula only, which pays off at expiration.
