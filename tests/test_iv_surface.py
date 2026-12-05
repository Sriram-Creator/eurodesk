"""Shaping of the strike-by-expiry implied-volatility grid. No network."""

from eurodesk.market import shape_iv_surface


def _chain(expiry, rows):
    return {"expiry": expiry, "rows": rows}


def test_surface_keeps_strikes_near_spot_and_blanks_missing_quotes():
    spot = 100
    chains = [
        _chain("2026-12-18", [
            {"strike": 70, "iv": 0.9},
            {"strike": 95, "iv": 0.22},
            {"strike": 100, "iv": 0},
            {"strike": 105, "iv": None},
            {"strike": 180, "iv": 0.4},
        ]),
        _chain("2026-12-25", [
            {"strike": 95, "iv": 0.25},
            {"strike": 100, "iv": 0.21},
            {"strike": 105, "iv": 0.28},
        ]),
    ]
    grid = shape_iv_surface(spot, chains)
    assert grid["strikes"] == [95, 100, 105]
    assert grid["expiries"] == ["2026-12-18", "2026-12-25"]
    assert grid["grid"][0] == [0.22, 0.25]
    assert grid["grid"][1] == [None, 0.21]
    assert grid["grid"][2] == [None, 0.28]


def test_surface_caps_the_number_of_strikes():
    rows = [{"strike": 80 + i, "iv": 0.2} for i in range(40)]
    grid = shape_iv_surface(100, [_chain("2026-12-18", rows)], max_strikes=13)
    assert len(grid["strikes"]) == 13
    assert min(grid["strikes"]) >= 87
    assert max(grid["strikes"]) <= 113
