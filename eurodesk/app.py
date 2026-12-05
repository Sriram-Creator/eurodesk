"""Small web desk for European options."""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .market import get_chain, get_iv_surface, get_quote
from .pricing import analyze_position, price_option

log = logging.getLogger("eurodesk")
STATIC = Path(__file__).resolve().parent / "static"

app = FastAPI(title="Eurodesk", version="0.1.0")


class PriceIn(BaseModel):
    spot: float = 100
    strike: float = 100
    days: float = 30
    rate_pct: float = 4
    div_pct: float = 0
    vol_pct: float = 20
    kind: str = "call"
    market_price: float | None = None


class LegIn(BaseModel):
    kind: str
    strike: float
    qty: float = 1
    premium: float | None = None


class PositionIn(BaseModel):
    spot: float = 100
    days: float = 30
    rate_pct: float = 4
    div_pct: float = 0
    vol_pct: float = 20
    legs: list[LegIn] = Field(default_factory=list)
    stock_qty: float = 0
    stock_entry: float | None = None


def _rate(percent: float) -> float:
    if percent < -5 or percent > 30:
        raise ValueError("Interest rate should be a percent such as 4 for 4%.")
    return percent / 100.0


def _div(percent: float) -> float:
    if percent < 0 or percent > 30:
        raise ValueError("Dividend yield should be a percent such as 0.5 for 0.5%.")
    return percent / 100.0


def _vol(percent: float) -> float:
    if percent < 0 or percent > 300:
        raise ValueError("Volatility should be a percent such as 20 for 20%.")
    return percent / 100.0


@app.exception_handler(ValueError)
def _value_error(_request, exc: ValueError):
    return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


@app.get("/favicon.ico")
def favicon():
    return Response(status_code=204)


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/quote")
def quote(symbol: str):
    return get_quote(symbol)


@app.get("/api/iv")
def iv_surface(symbol: str, kind: str = "call"):
    return get_iv_surface(symbol, kind)


@app.get("/api/chain")
def chain(symbol: str, expiry: str | None = None, rate_pct: float = 4, div_pct: float = 0):
    return get_chain(symbol, expiry, _rate(rate_pct), _div(div_pct))


@app.post("/api/price")
def price(body: PriceIn):
    result = price_option(
        spot=body.spot,
        strike=body.strike,
        days=body.days,
        rate=_rate(body.rate_pct),
        div=_div(body.div_pct),
        vol=_vol(body.vol_pct),
        kind=body.kind,
        market_price=body.market_price,
    )
    return {"ok": True, **result}


@app.post("/api/position")
def position(body: PositionIn):
    result = analyze_position(
        spot=body.spot,
        days=body.days,
        rate=_rate(body.rate_pct),
        div=_div(body.div_pct),
        vol=_vol(body.vol_pct),
        legs=[leg.model_dump() for leg in body.legs],
        stock_qty=body.stock_qty,
        stock_entry=body.stock_entry,
    )
    return {"ok": True, **result}


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")
