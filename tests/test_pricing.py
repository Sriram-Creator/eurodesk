"""Black-Scholes checks against textbook values, parity, and expiration payoffs."""

import math

import pytest

from eurodesk.pricing import analyze_position, bs_price, greeks, implied_vol, price_option


def test_hull_textbook_values():
    # Hull, Options, Futures, and Other Derivatives: S=42, K=40, r=10%, sigma=20%, T=0.5, q=0.
    call = bs_price(42, 40, 0.5, 0.10, 0.20, 0.0, "call")
    put = bs_price(42, 40, 0.5, 0.10, 0.20, 0.0, "put")
    assert round(call, 2) == 4.76
    assert round(put, 2) == 0.81


def test_put_call_parity():
    spot, strike, years, rate, div, vol = 100.0, 105.0, 0.5, 0.04, 0.01, 0.30
    call = bs_price(spot, strike, years, rate, vol, div, "call")
    put = bs_price(spot, strike, years, rate, vol, div, "put")
    parity = spot * math.exp(-div * years) - strike * math.exp(-rate * years)
    assert call - put == pytest.approx(parity, abs=1e-9)


def test_price_option_matches_hull_via_day_count():
    result = price_option(42, 40, 182.5, 0.10, 0.0, 0.20, "call")
    assert result["price"] == pytest.approx(4.76, abs=0.005)
    assert result["plain"].startswith("A 182.5-day call")
    assert price_option(100, 100, 8, 0.04, 0.0, 0.20, "call")["plain"].startswith("An 8-day call")
    assert price_option(100, 100, 18, 0.04, 0.0, 0.20, "put")["plain"].startswith("An 18-day put")
    assert price_option(100, 100, 110, 0.04, 0.0, 0.20, "call")["plain"].startswith("A 110-day call")


def test_implied_vol_roundtrip():
    spot, years, rate, div = 100.0, 1.0, 0.05, 0.01
    for strike, vol, kind in (
        (80.0, 0.35, "put"),
        (100.0, 0.20, "call"),
        (120.0, 0.28, "call"),
        (70.0, 0.45, "call"),
    ):
        premium = bs_price(spot, strike, years, rate, vol, div, kind)
        solved = implied_vol(premium, spot, strike, years, rate, div, kind)
        assert solved == pytest.approx(vol, abs=1e-4)


def test_implied_vol_rejects_prices_outside_bounds():
    assert implied_vol(0.01, 100, 50, 0.5, 0.04, 0.0, "call") is None
    assert implied_vol(150, 100, 100, 0.5, 0.04, 0.0, "call") is None


def test_expired_option_is_exercise_value():
    assert bs_price(100, 90, 0, 0.05, 0.2, 0, "call") == 10
    assert bs_price(100, 90, 0, 0.05, 0.2, 0, "put") == 0


@pytest.mark.parametrize("kind", ["call", "put"])
def test_greeks_match_finite_differences(kind):
    spot, strike, years, rate, div, vol = 100.0, 105.0, 0.5, 0.04, 0.01, 0.30
    values = greeks(spot, strike, years, rate, vol, div, kind)

    def price(**kw):
        return bs_price(
            kw.get("spot", spot),
            strike,
            kw.get("years", years),
            kw.get("rate", rate),
            kw.get("vol", vol),
            div,
            kind,
        )

    h = 1e-3
    delta = (price(spot=spot + h) - price(spot=spot - h)) / (2 * h)
    gamma = (price(spot=spot + h) - 2 * price() + price(spot=spot - h)) / h**2
    hv = 1e-4
    vega = (price(vol=vol + hv) - price(vol=vol - hv)) / (2 * hv) * 0.01
    hr = 1e-4
    rho = (price(rate=rate + hr) - price(rate=rate - hr)) / (2 * hr) * 0.01
    day = 1 / 365
    theta = (price(years=years - day) - price(years=years + day)) / 2
    assert values["delta"] == pytest.approx(delta, abs=1e-4)
    assert values["gamma"] == pytest.approx(gamma, abs=1e-4)
    assert values["vega"] == pytest.approx(vega, abs=1e-4)
    assert values["rho"] == pytest.approx(rho, abs=1e-4)
    assert values["theta"] == pytest.approx(theta, abs=2e-3)


def test_bull_call_spread_payoff():
    result = analyze_position(
        100,
        30,
        0.04,
        0.0,
        0.20,
        [
            {"kind": "call", "strike": 100, "qty": 1, "premium": 5},
            {"kind": "call", "strike": 110, "qty": -1, "premium": 2},
        ],
    )
    assert result["max_profit"] == pytest.approx(7, abs=0.05)
    assert result["max_loss"] == pytest.approx(-3, abs=0.05)
    assert any(abs(level - 103) < 0.15 for level in result["breakevens"])


def test_long_call_has_limited_loss_and_open_profit():
    result = analyze_position(
        100,
        30,
        0.04,
        0.0,
        0.20,
        [{"kind": "call", "strike": 100, "qty": 1, "premium": 2}],
    )
    assert result["max_profit"] is None
    assert result["max_loss"] == pytest.approx(-2, abs=0.05)
    assert any(abs(level - 102) < 0.15 for level in result["breakevens"])
