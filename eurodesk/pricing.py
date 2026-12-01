"""European Black-Scholes-Merton prices, Greeks, implied vol, and expiration payoffs.

T is in years. Rates, dividend yields, and volatility are decimals (0.20 means 20%).
Vega is the price change for a 1-point volatility move (20% to 21%).
Theta is the price change for one calendar day.
Rho is the price change for a 1-point interest-rate move (4% to 5%).
"""

from __future__ import annotations

import math
from typing import Any

_SQRT_2 = math.sqrt(2.0)
_SQRT_2PI = math.sqrt(2.0 * math.pi)


def _cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / _SQRT_2))


def _pdf(x: float) -> float:
    return math.exp(-0.5 * x * x) / _SQRT_2PI


def _call(kind: str) -> bool:
    name = str(kind).strip().lower()
    if name in ("call", "c"):
        return True
    if name in ("put", "p"):
        return False
    raise ValueError("Option type should be call or put.")


def _check(spot: float, strike: float, years: float, vol: float) -> None:
    if spot <= 0 or strike <= 0:
        raise ValueError("Spot and strike have to be above zero.")
    if years < 0:
        raise ValueError("Time to expiration cannot be negative.")
    if vol < 0:
        raise ValueError("Volatility cannot be negative.")


def _discounted_intrinsic(spot: float, strike: float, years: float, rate: float, div: float, is_call: bool) -> float:
    """Price when volatility is zero: the forward payoff, discounted."""
    if years == 0:
        return max(spot - strike, 0.0) if is_call else max(strike - spot, 0.0)
    forward = spot * math.exp((rate - div) * years)
    df = math.exp(-rate * years)
    if is_call:
        return df * max(forward - strike, 0.0)
    return df * max(strike - forward, 0.0)


def d1_d2(spot: float, strike: float, years: float, rate: float, vol: float, div: float = 0.0) -> tuple[float, float]:
    vol_sqrt = vol * math.sqrt(years)
    d1 = (math.log(spot / strike) + (rate - div + 0.5 * vol * vol) * years) / vol_sqrt
    return d1, d1 - vol_sqrt


def bs_price(
    spot: float,
    strike: float,
    years: float,
    rate: float,
    vol: float,
    div: float = 0.0,
    kind: str = "call",
) -> float:
    is_call = _call(kind)
    _check(spot, strike, years, vol)
    if years == 0 or vol == 0:
        return _discounted_intrinsic(spot, strike, years, rate, div, is_call)
    d1, d2 = d1_d2(spot, strike, years, rate, vol, div)
    df_div = math.exp(-div * years)
    df_rate = math.exp(-rate * years)
    if is_call:
        return spot * df_div * _cdf(d1) - strike * df_rate * _cdf(d2)
    return strike * df_rate * _cdf(-d2) - spot * df_div * _cdf(-d1)


def greeks(
    spot: float,
    strike: float,
    years: float,
    rate: float,
    vol: float,
    div: float = 0.0,
    kind: str = "call",
) -> dict[str, float]:
    is_call = _call(kind)
    _check(spot, strike, years, vol)
    empty = {"delta": 0.0, "gamma": 0.0, "vega": 0.0, "theta": 0.0, "rho": 0.0}
    if years <= 0 or vol <= 0:
        forward = spot * math.exp((rate - div) * years)
        in_money = forward > strike if years > 0 else (spot > strike if is_call else spot < strike)
        if is_call:
            empty["delta"] = math.exp(-div * years) if in_money else 0.0
        else:
            empty["delta"] = -math.exp(-div * years) if (forward < strike if years > 0 else spot < strike) else 0.0
        return empty

    d1, d2 = d1_d2(spot, strike, years, rate, vol, div)
    df_div = math.exp(-div * years)
    df_rate = math.exp(-rate * years)
    pdf = _pdf(d1)
    sqrt_t = math.sqrt(years)
    gamma = df_div * pdf / (spot * vol * sqrt_t)
    vega = spot * df_div * pdf * sqrt_t / 100.0
    theta_core = -(spot * df_div * pdf * vol) / (2.0 * sqrt_t)
    if is_call:
        delta = df_div * _cdf(d1)
        theta = (theta_core - rate * strike * df_rate * _cdf(d2) + div * spot * df_div * _cdf(d1)) / 365.0
        rho = strike * years * df_rate * _cdf(d2) / 100.0
    else:
        delta = df_div * (_cdf(d1) - 1.0)
        theta = (theta_core + rate * strike * df_rate * _cdf(-d2) - div * spot * df_div * _cdf(-d1)) / 365.0
        rho = -strike * years * df_rate * _cdf(-d2) / 100.0
    return {"delta": delta, "gamma": gamma, "vega": vega, "theta": theta, "rho": rho}


def _bounds(spot: float, strike: float, years: float, rate: float, div: float, is_call: bool) -> tuple[float, float]:
    df_div = math.exp(-div * years)
    df_rate = math.exp(-rate * years)
    if is_call:
        lower = max(spot * df_div - strike * df_rate, 0.0)
        upper = spot * df_div
    else:
        lower = max(strike * df_rate - spot * df_div, 0.0)
        upper = strike * df_rate
    return lower, upper


def implied_vol(
    price: float,
    spot: float,
    strike: float,
    years: float,
    rate: float,
    div: float = 0.0,
    kind: str = "call",
) -> float | None:
    """Volatility that matches a market price. None when no fair volatility exists."""
    is_call = _call(kind)
    _check(spot, strike, years, 0.0)
    if years <= 0 or not math.isfinite(price):
        return None
    lower, upper = _bounds(spot, strike, years, rate, div, is_call)
    if price <= lower + 1e-8 or price >= upper - 1e-8:
        return None
    lo, hi = 1e-4, 5.0
    seed = math.sqrt(2.0 * math.pi / years) * price / spot
    sigma = min(max(seed, 0.05), 2.0) if math.isfinite(seed) else 0.3
    for _ in range(60):
        model = bs_price(spot, strike, years, rate, sigma, div, kind)
        diff = model - price
        if abs(diff) < 1e-7:
            return sigma
        if diff > 0:
            hi = sigma
        else:
            lo = sigma
        d1, _ = d1_d2(spot, strike, years, rate, sigma, div)
        vega = spot * math.exp(-div * years) * _pdf(d1) * math.sqrt(years)
        if vega < 1e-8:
            sigma = 0.5 * (lo + hi)
            continue
        nxt = sigma - diff / vega
        if not math.isfinite(nxt) or nxt <= lo or nxt >= hi:
            nxt = 0.5 * (lo + hi)
        sigma = nxt
    return sigma


def _day_article(days: float) -> str:
    """'An 8-day call', 'A 30-day call'. Eleven and eighteen only, not 110 or 182."""
    text = f"{days:g}"
    if text.startswith("8"):
        return "An"
    head = text.split(".", 1)[0]
    if head in {"11", "18"}:
        return "An"
    return "A"


def exercise_value(spot: float, strike: float, kind: str) -> float:
    if _call(kind):
        return max(spot - strike, 0.0)
    return max(strike - spot, 0.0)


def _round(value: float | None, digits: int = 4) -> float | None:
    if value is None or not math.isfinite(value):
        return None
    return round(float(value), digits)


def price_option(
    spot: float,
    strike: float,
    days: float,
    rate: float,
    div: float,
    vol: float,
    kind: str = "call",
    market_price: float | None = None,
) -> dict[str, Any]:
    """One contract, with plain-language notes for the screen."""
    if days > 3650:
        raise ValueError("Use an expiration inside 10 years.")
    years = days / 365.0
    is_call = _call(kind)
    kind_name = "call" if is_call else "put"
    model = bs_price(spot, strike, years, rate, vol, div, kind_name)
    g = greeks(spot, strike, years, rate, vol, div, kind_name)
    exercise = exercise_value(spot, strike, kind_name)
    above = model - exercise
    iv = None
    iv_note = None
    if market_price is not None:
        if market_price < 0:
            raise ValueError("Market price cannot be negative.")
        iv = implied_vol(market_price, spot, strike, years, rate, div, kind_name)
        if iv is None:
            iv_note = "That market price sits outside the prices this European model can match, so there is no implied volatility."
        else:
            iv_note = (
                f"The typed volatility is {vol * 100:.1f}%. "
                f"The market price implies {iv * 100:.1f}%."
            )

    if is_call:
        breakeven = strike + model
        where = f"At expiration it makes money if the stock rises above ${breakeven:.2f}."
    else:
        breakeven = strike - model
        if breakeven <= 0:
            where = "The premium is at least the strike, so this put does not break even at expiration."
        else:
            where = f"At expiration it makes money if the stock falls below ${breakeven:.2f}."

    if above >= -0.005:
        extra = (
            f"About ${max(above, 0):.2f} of the price is time value: room for the stock to move before expiration."
        )
    else:
        extra = (
            "The model price is below the exercise value. That can happen for a European option when the dividend yield is high, "
            "because the contract cannot be exercised early."
        )

    plain = (
        f"{_day_article(days)} {days:g}-day {kind_name} struck at ${strike:.2f} is worth about ${model:.2f} per share with these inputs. "
        f"{where} {extra}"
    )
    return {
        "kind": kind_name,
        "price": _round(model, 4),
        "exercise_value": _round(exercise, 4),
        "time_value": _round(above, 4),
        "breakeven": _round(breakeven, 4),
        "delta": _round(g["delta"], 4),
        "gamma": _round(g["gamma"], 6),
        "vega": _round(g["vega"], 4),
        "theta": _round(g["theta"], 4),
        "rho": _round(g["rho"], 4),
        "implied_vol": _round(iv, 6) if iv is not None else None,
        "iv_note": iv_note,
        "plain": plain,
        "inputs": {
            "spot": spot,
            "strike": strike,
            "days": days,
            "rate": rate,
            "div": div,
            "vol": vol,
        },
    }


def _leg_premium(leg: dict[str, Any], spot: float, years: float, rate: float, div: float, vol: float) -> dict[str, Any]:
    kind = str(leg.get("kind", "")).strip().lower()
    qty = float(leg.get("qty", 1))
    if qty == 0:
        raise ValueError("A leg needs a quantity other than zero. Use a negative quantity to sell.")
    if abs(qty) > 1000:
        raise ValueError("Keep each quantity between -1000 and 1000.")
    if kind in ("call", "put"):
        strike = float(leg["strike"])
        raw = leg.get("premium")
        premium = None if raw is None or raw == "" else float(raw)
        if premium is None:
            premium = bs_price(spot, strike, years, rate, vol, div, kind)
        if premium < 0:
            raise ValueError("Premium cannot be negative. Selling is a negative quantity, not a negative premium.")
        g = greeks(spot, strike, years, rate, vol, div, kind) if years > 0 and vol > 0 else greeks(
            spot, strike, max(years, 0.0), rate, vol, div, kind
        )
        return {
            "kind": kind,
            "strike": strike,
            "qty": qty,
            "premium": premium,
            "model_price": bs_price(spot, strike, years, rate, vol, div, kind),
            "delta": g["delta"],
            "gamma": g["gamma"],
            "vega": g["vega"],
            "theta": g["theta"],
        }
    raise ValueError("Each option leg should be a call or a put.")


def _payoff_at(price: float, legs: list[dict[str, Any]], stock_qty: float, stock_entry: float) -> float:
    total = stock_qty * (price - stock_entry)
    for leg in legs:
        if leg["kind"] == "call":
            intrinsic = max(price - leg["strike"], 0.0)
        else:
            intrinsic = max(leg["strike"] - price, 0.0)
        total += leg["qty"] * (intrinsic - leg["premium"])
    return total


def analyze_position(
    spot: float,
    days: float,
    rate: float,
    div: float,
    vol: float,
    legs: list[dict[str, Any]],
    stock_qty: float = 0.0,
    stock_entry: float | None = None,
) -> dict[str, Any]:
    """Expiration profit for a few option legs, plus a share position if you add one."""
    if spot <= 0:
        raise ValueError("Spot has to be above zero.")
    if days < 0 or days > 3650:
        raise ValueError("Use an expiration between 0 and 3650 days.")
    if vol < 0:
        raise ValueError("Volatility cannot be negative.")
    if abs(stock_qty) > 10000:
        raise ValueError("Share quantity is too large for this desk.")
    if not legs and stock_qty == 0:
        raise ValueError("Add an option or some shares.")
    years = days / 365.0
    entry = spot if stock_entry is None else float(stock_entry)
    if stock_qty != 0 and entry < 0:
        raise ValueError("Share entry price cannot be negative.")
    filled = [_leg_premium(leg, spot, years, rate, div, vol) for leg in legs]

    strikes = [leg["strike"] for leg in filled]
    anchors = [spot, *strikes] or [spot]
    lo = max(0.0, min(anchors) * 0.7)
    hi = max(anchors) * 1.35
    if hi <= lo:
        hi = lo + spot
    steps = 121
    width = (hi - lo) / (steps - 1)
    points = []
    for i in range(steps):
        px = lo + width * i
        points.append({"spot": round(px, 4), "payoff": round(_payoff_at(px, filled, stock_qty, entry), 4)})

    def at(px: float) -> float:
        return _payoff_at(px, filled, stock_qty, entry)

    span = max(spot, max(strikes) if strikes else spot)
    right_near, right_far = at(span * 2.0), at(span * 4.0)
    left_near, left_far = at(span * 0.25), at(max(span * 0.02, 0.01))
    profit_open_up = right_far > right_near + 0.25
    profit_open_down = left_far > left_near + 0.25
    loss_open_up = right_far < right_near - 0.25
    loss_open_down = left_far < left_near - 0.25

    grid_values = [p["payoff"] for p in points]
    # Include the far probes so a payoff that peaks outside the chart window is still seen.
    probes = grid_values + [right_near, right_far, left_near, left_far, at(0.0)]
    best = max(probes)
    worst = min(probes)

    if profit_open_up and profit_open_down:
        profit_text = "Unlimited if the stock moves far enough either way."
        max_profit = None
    elif profit_open_up:
        profit_text = "Unlimited if the stock rises far enough."
        max_profit = None
    elif profit_open_down:
        profit_text = "Unlimited if the stock falls far enough."
        max_profit = None
    else:
        max_profit = best
        profit_text = f"a gain of ${best:.2f} per share"

    if loss_open_up or loss_open_down:
        max_loss = None
        loss_text = "unlimited. A short option can lose more than the premium you received"
    elif worst < -0.005:
        max_loss = worst
        loss_text = f"a loss of ${abs(worst):.2f} per share"
    else:
        max_loss = worst
        loss_text = "no loss at expiration inside this picture"

    breakevens: list[float] = []
    samples = [(0.0, at(0.0))] + [(p["spot"], p["payoff"]) for p in points] + [(span * 4.0, right_far)]
    for (x0, y0), (x1, y1) in zip(samples, samples[1:]):
        if y0 == 0:
            breakevens.append(x0)
        elif y0 * y1 < 0:
            breakevens.append(x0 + (x1 - x0) * (0 - y0) / (y1 - y0))
    # Drop duplicates from the dense grid.
    cleaned: list[float] = []
    for value in breakevens:
        if value < 0:
            continue
        if all(abs(value - prev) > max(span, 1) * 0.004 for prev in cleaned):
            cleaned.append(round(value, 2))

    option_debit = sum(leg["qty"] * leg["premium"] for leg in filled)
    delta = stock_qty + sum(leg["qty"] * leg["delta"] for leg in filled)
    gamma = sum(leg["qty"] * leg["gamma"] for leg in filled)
    vega = sum(leg["qty"] * leg["vega"] for leg in filled)
    theta = sum(leg["qty"] * leg["theta"] for leg in filled)

    if option_debit > 0.005:
        cash = f"The options cost about ${option_debit:.2f} per share to open."
    elif option_debit < -0.005:
        cash = f"The options bring in about ${abs(option_debit):.2f} per share when you open them."
    else:
        cash = "The options open for about zero net premium."
    if stock_qty > 0:
        cash += f" You also buy {stock_qty:g} share(s) around ${entry:.2f}."
    elif stock_qty < 0:
        cash += f" You also sell {abs(stock_qty):g} share(s) around ${entry:.2f}."

    if abs(delta) < 0.05:
        delta_text = "Delta is near zero, so a one-dollar move in the stock barely changes the position today."
    elif delta > 0:
        delta_text = f"Delta is {delta:.2f}, close to holding {delta:.2f} share(s)."
    else:
        delta_text = f"Delta is {delta:.2f}, close to being short {abs(delta):.2f} share(s)."

    if cleaned:
        be_text = "It expires around even at " + ", ".join(f"${b:.2f}" for b in cleaned) + "."
    else:
        be_text = "The expiration payoff does not cross zero inside the range drawn here."
    best = profit_text[0].lower() + profit_text[1:]
    worst = loss_text[0].lower() + loss_text[1:]
    plain = (
        f"{cash} At expiration the best case is {best.rstrip('.')}, "
        f"and the worst case is {worst.rstrip('.')}. {be_text} {delta_text}"
    )

    return {
        "legs": [
            {
                "kind": leg["kind"],
                "strike": round(leg["strike"], 4),
                "qty": leg["qty"],
                "premium": round(leg["premium"], 4),
                "delta": round(leg["delta"], 4),
            }
            for leg in filled
        ],
        "stock_qty": stock_qty,
        "stock_entry": entry if stock_qty else None,
        "option_debit": round(option_debit, 4),
        "max_profit": _round(max_profit, 4) if max_profit is not None else None,
        "max_loss": _round(max_loss, 4) if max_loss is not None else None,
        "max_profit_text": profit_text,
        "max_loss_text": loss_text,
        "breakevens": cleaned,
        "delta": round(delta, 4),
        "gamma": round(gamma, 6),
        "vega": round(vega, 4),
        "theta": round(theta, 4),
        "points": points,
        "spot": spot,
        "plain": plain,
    }
