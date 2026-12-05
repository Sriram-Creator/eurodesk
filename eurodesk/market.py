"""Yahoo Finance quotes and option chains via yfinance.

Missing or empty feeds return a plain error so the desk can fall back to typed inputs.
"""

from __future__ import annotations

import logging
import math
import re
import time
from datetime import date, datetime

from .pricing import bs_price, greeks, implied_vol

log = logging.getLogger("eurodesk")

_SYMBOL = re.compile(r"^[A-Z0-9.^=-]{1,15}$")
_CACHE: dict[str, tuple[float, dict]] = {}
_TTL = 90.0


def _num(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def _clean_symbol(symbol: str) -> str | None:
    text = (symbol or "").strip().upper()
    if not _SYMBOL.match(text):
        return None
    return text


def _cached(key: str, build):
    now = time.monotonic()
    hit = _CACHE.get(key)
    if hit and now - hit[0] < _TTL:
        return hit[1]
    value = build()
    if value.get("ok"):
        _CACHE[key] = (now, value)
    return value


def _ticker(symbol: str):
    import yfinance as yf

    logging.getLogger("yfinance").setLevel(logging.CRITICAL)
    return yf.Ticker(symbol)


def _history(ticker):
    hist = ticker.history(period="6mo", auto_adjust=False)
    if hist is None or getattr(hist, "empty", True) or "Close" not in getattr(hist, "columns", []):
        return None, None
    closes = [v for v in (_num(x) for x in hist["Close"].tolist()) if v and v > 0]
    if not closes:
        return None, None
    stamp = hist.index[-1]
    as_of = stamp.date().isoformat() if hasattr(stamp, "date") else str(stamp)[:10]
    return closes, as_of


def _realized_vol(closes: list[float]) -> float | None:
    if len(closes) < 9:
        return None
    window = closes[-22:]
    rets = []
    for prev, cur in zip(window, window[1:]):
        if prev > 0 and cur > 0:
            rets.append(math.log(cur / prev))
    if len(rets) < 8:
        return None
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)
    return math.sqrt(var) * math.sqrt(252.0)


def get_quote(symbol: str) -> dict:
    clean = _clean_symbol(symbol)
    if not clean:
        return {"ok": False, "error": "Enter a ticker such as AAPL, MSFT, or SPY."}

    def build() -> dict:
        try:
            ticker = _ticker(clean)
            closes, as_of = _history(ticker)
            spot = closes[-1] if closes else None
            if spot is None:
                try:
                    spot = _num(ticker.fast_info.last_price)
                except Exception:
                    spot = None
            if spot is None or spot <= 0:
                return {
                    "ok": False,
                    "symbol": clean,
                    "error": "No price came back for that ticker. Check the symbol, or type a spot price on Price & payoff.",
                }
            prev = closes[-2] if closes and len(closes) > 1 else spot
            change = spot - prev
            realized = _realized_vol(closes) if closes else None
            return {
                "ok": True,
                "symbol": clean,
                "spot": round(spot, 4),
                "previous_close": round(prev, 4),
                "change": round(change, 4),
                "change_pct": round(change / prev * 100, 2) if prev else 0.0,
                "realized_vol": round(realized, 4) if realized else None,
                "as_of": as_of,
                "currency": "USD",
                "source": "Yahoo Finance via yfinance",
                "note": "Dividend yield is not loaded from the feed. Leave it at 0% unless you know the stock pays one.",
            }
        except Exception:
            log.exception("quote failed for %s", clean)
            return {
                "ok": False,
                "symbol": clean,
                "error": "The quote feed did not answer. You can still type a spot, strike, and volatility on Price & payoff.",
            }

    return _cached(f"quote:{clean}", build)


def _median(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[mid]
    return 0.5 * (ordered[mid - 1] + ordered[mid])


def _contract(row, spot: float, years: float, rate: float, div: float, fallback_vol: float, kind: str) -> dict:
    bid = _num(row.get("bid"))
    ask = _num(row.get("ask"))
    last = _num(row.get("lastPrice"))
    vendor_iv = _num(row.get("impliedVolatility"))
    if bid is not None and ask is not None and bid > 0 and ask > 0 and ask >= bid:
        mid = (bid + ask) / 2.0
    elif last is not None and last > 0:
        mid = last
    else:
        mid = None
    iv = vendor_iv if vendor_iv is not None and 0.01 < vendor_iv < 5 else None
    strike = float(row["strike"])
    if iv is None and mid is not None and years > 0 and spot > 0:
        iv = implied_vol(mid, spot, strike, years, rate, div, kind)
    # One volatility for every model price, so the column is comparable across strikes.
    model = bs_price(spot, strike, years, rate, fallback_vol, div, kind)
    delta = greeks(spot, strike, years, rate, fallback_vol, div, kind)["delta"]
    return {
        "bid": round(bid, 4) if bid is not None else None,
        "ask": round(ask, 4) if ask is not None else None,
        "last": round(last, 4) if last is not None else None,
        "iv": round(iv, 4) if iv is not None else None,
        "model": round(model, 4) if model is not None else None,
        "delta": round(delta, 4) if delta is not None else None,
    }


def get_chain(symbol: str, expiry: str | None, rate: float, div: float) -> dict:
    clean = _clean_symbol(symbol)
    if not clean:
        return {"ok": False, "error": "Enter a ticker such as AAPL or SPY."}
    quote = get_quote(clean)
    if not quote.get("ok"):
        return quote

    def build() -> dict:
        try:
            ticker = _ticker(clean)
            expirations = [str(item) for item in (ticker.options or [])]
            if not expirations:
                return {
                    "ok": False,
                    "symbol": clean,
                    "spot": quote["spot"],
                    "error": "Yahoo has no listed options for this ticker. Price a contract by hand on Price & payoff.",
                }
            chosen = expiry if expiry in expirations else None
            if chosen is None:
                today = date.today()
                for item in expirations:
                    try:
                        when = datetime.strptime(item, "%Y-%m-%d").date()
                    except ValueError:
                        continue
                    if (when - today).days >= 7:
                        chosen = item
                        break
                chosen = chosen or expirations[0]
            chain = ticker.option_chain(chosen)
            when = datetime.strptime(chosen, "%Y-%m-%d").date()
            days = (when - date.today()).days
            years = max(days, 0) / 365.0
            spot = float(quote["spot"])
            calls = chain.calls if chain.calls is not None else []
            puts = chain.puts if chain.puts is not None else []

            grouped: dict[float, dict] = {}
            vendor_ivs: list[float] = []
            for frame, kind in ((calls, "call"), (puts, "put")):
                if len(frame) == 0:
                    continue
                for row in frame.to_dict(orient="records"):
                    strike = _num(row.get("strike"))
                    if strike is None or strike <= 0:
                        continue
                    key = round(strike, 4)
                    slot = grouped.setdefault(key, {"strike": key})
                    slot[kind] = row
                    iv = _num(row.get("impliedVolatility"))
                    if iv is not None and 0.05 < iv < 3 and abs(math.log(strike / spot)) < 0.15:
                        vendor_ivs.append(iv)

            if not grouped:
                return {
                    "ok": False,
                    "symbol": clean,
                    "spot": quote["spot"],
                    "expirations": expirations,
                    "error": "The chain came back empty. Try another expiration, or price a contract by hand.",
                }

            realized = quote.get("realized_vol")
            model_vol = _median(vendor_ivs)
            if model_vol is not None:
                vol_source = "the middle of the near-the-money implied volatilities"
            elif realized:
                model_vol = float(realized)
                vol_source = "about one month of realized volatility, because implied volatilities were missing"
            else:
                model_vol = 0.30
                vol_source = "a 30% stand-in, because the feed had no usable volatility"

            strikes = sorted(grouped)
            atm_index = min(range(len(strikes)), key=lambda i: abs(strikes[i] - spot))
            window = strikes[max(0, atm_index - 8) : atm_index + 9]
            rows = []
            blank_quotes = 0
            quote_count = 0
            for strike in window:
                slot = grouped[strike]
                call_row = slot.get("call")
                put_row = slot.get("put")
                call = (
                    _contract(call_row, spot, years, rate, div, model_vol, "call")
                    if call_row
                    else None
                )
                put = (
                    _contract(put_row, spot, years, rate, div, model_vol, "put")
                    if put_row
                    else None
                )
                for side in (call, put):
                    if not side:
                        continue
                    quote_count += 1
                    if side["bid"] is None and side["ask"] is None:
                        blank_quotes += 1
                rows.append({"strike": strike, "call": call, "put": put})

            atm_strike = strikes[atm_index]
            atm_ivs = []
            for side_name in ("call", "put"):
                raw = grouped.get(atm_strike, {}).get(side_name)
                if raw:
                    iv = _num(raw.get("impliedVolatility"))
                    if iv is not None and 0.01 < iv < 5:
                        atm_ivs.append(iv)
            atm_iv = sum(atm_ivs) / len(atm_ivs) if atm_ivs else model_vol
            expected = spot * atm_iv * math.sqrt(years) if years > 0 and atm_iv else None
            warning = None
            if quote_count and blank_quotes / quote_count > 0.7:
                warning = "Most bid and ask prices are blank. That is common when the market is closed. Last prices are used for volatility when they exist."
            if days < 0:
                warning = "This expiration has already passed, so model prices are exercise values."
            return {
                "ok": True,
                "symbol": clean,
                "spot": round(spot, 4),
                "expiry": chosen,
                "expirations": expirations,
                "days": days,
                "model_vol": round(model_vol, 4),
                "model_vol_source": vol_source,
                "atm_strike": atm_strike,
                "expected_move": round(expected, 2) if expected else None,
                "expected_move_pct": round(expected / spot * 100, 1) if expected else None,
                "rows": rows,
                "shown": len(rows),
                "available": len(strikes),
                "warning": warning,
                "source": "Yahoo Finance via yfinance",
                "rate": rate,
                "div": div,
            }
        except Exception:
            log.exception("chain failed for %s", clean)
            return {
                "ok": False,
                "symbol": clean,
                "spot": quote.get("spot"),
                "error": "The option chain could not be loaded. You can still price a contract by hand on Price & payoff.",
            }

    key = f"chain:{clean}:{expiry or ''}:{round(rate, 5)}:{round(div, 5)}"
    return _cached(key, build)


def _usable_iv(value) -> float | None:
    number = _num(value)
    if number is None or number <= 0.01 or number >= 5:
        return None
    return round(number, 4)


def shape_iv_surface(spot: float, chains: list[dict], strike_band: float = 0.12, max_strikes: int = 13) -> dict:
    """Turn raw chain rows into a strike-by-expiry grid. Missing or empty quotes stay None."""
    if spot <= 0:
        raise ValueError("Spot has to be above zero.")
    expiries: list[str] = []
    by_expiry: dict[str, dict[float, float | None]] = {}
    all_strikes: set[float] = set()
    for chain in chains:
        expiry = str(chain.get("expiry") or "")
        if not expiry or expiry in by_expiry:
            continue
        cells: dict[float, float | None] = {}
        for row in chain.get("rows") or []:
            strike = _num(row.get("strike"))
            if strike is None or strike <= 0:
                continue
            strike = round(float(strike), 4)
            cells[strike] = _usable_iv(row.get("iv"))
            all_strikes.add(strike)
        expiries.append(expiry)
        by_expiry[expiry] = cells
    if not expiries or not all_strikes:
        return {"strikes": [], "expiries": expiries, "grid": []}
    near = [strike for strike in sorted(all_strikes) if abs(strike / spot - 1) <= strike_band]
    if len(near) < 3:
        near = sorted(sorted(all_strikes, key=lambda strike: abs(strike - spot))[:max_strikes])
    elif len(near) > max_strikes:
        keep = set(sorted(near, key=lambda strike: abs(strike - spot))[:max_strikes])
        near = [strike for strike in near if strike in keep]
    grid = [[by_expiry[expiry].get(strike) for expiry in expiries] for strike in near]
    return {"strikes": near, "expiries": expiries, "grid": grid}


def get_iv_surface(symbol: str, kind: str = "call") -> dict:
    """Implied-volatility grid for a few expirations near the spot. Uses listed IVs only."""
    clean = _clean_symbol(symbol)
    if not clean:
        return {"ok": False, "error": "Enter a ticker such as AAPL or SPY."}
    side = str(kind or "call").strip().lower()
    if side not in ("call", "put"):
        return {"ok": False, "error": "Choose calls or puts."}
    quote = get_quote(clean)
    if not quote.get("ok"):
        return quote

    def build() -> dict:
        try:
            ticker = _ticker(clean)
            expirations = [str(item) for item in (ticker.options or [])][:4]
            if not expirations:
                return {
                    "ok": False,
                    "symbol": clean,
                    "spot": quote["spot"],
                    "error": "Yahoo has no listed options for this ticker.",
                }
            chains = []
            for expiry in expirations:
                chain = ticker.option_chain(expiry)
                frame = chain.calls if side == "call" else chain.puts
                rows = []
                if frame is not None and len(frame):
                    for row in frame.to_dict(orient="records"):
                        rows.append({"strike": row.get("strike"), "iv": row.get("impliedVolatility")})
                chains.append({"expiry": expiry, "rows": rows})
            shaped = shape_iv_surface(float(quote["spot"]), chains)
            return {
                "ok": True,
                "symbol": clean,
                "spot": quote["spot"],
                "kind": side,
                "source": "Yahoo Finance via yfinance",
                **shaped,
            }
        except Exception:
            log.exception("iv surface failed for %s", clean)
            return {
                "ok": False,
                "symbol": clean,
                "spot": quote.get("spot"),
                "error": "The volatility map could not be loaded. The pricer still works with numbers you type.",
            }

    return _cached(f"iv:{clean}:{side}", build)
