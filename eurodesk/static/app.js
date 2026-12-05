const $ = (id) => document.getElementById(id);

const PRESETS = {
  "long-call": {
    help: "You buy a call. You profit at expiration if the stock rises above the strike plus what you paid. The most you can lose is that premium.",
    build(spot) {
      return { shares: 0, entry: spot, legs: [{ kind: "call", strike: niceStrike(spot, 1), qty: 1, premium: "" }] };
    },
  },
  "long-put": {
    help: "You buy a put. You profit at expiration if the stock falls below the strike minus what you paid. The most you can lose is that premium.",
    build(spot) {
      return { shares: 0, entry: spot, legs: [{ kind: "put", strike: niceStrike(spot, 1), qty: 1, premium: "" }] };
    },
  },
  "bull-call": {
    help: "You buy a call and sell a higher-strike call. The sale cuts the cost. Profit stops once the stock passes the higher strike.",
    build(spot) {
      const [low, high] = spreadStrikes(spot, 1, 1.1);
      return {
        shares: 0,
        entry: spot,
        legs: [
          { kind: "call", strike: low, qty: 1, premium: "" },
          { kind: "call", strike: high, qty: -1, premium: "" },
        ],
      };
    },
  },
  "bear-put": {
    help: "You buy a put and sell a lower-strike put. You profit if the stock falls, and the sold put caps that profit.",
    build(spot) {
      const [low, high] = spreadStrikes(spot, 0.9, 1);
      return {
        shares: 0,
        entry: spot,
        legs: [
          { kind: "put", strike: high, qty: 1, premium: "" },
          { kind: "put", strike: low, qty: -1, premium: "" },
        ],
      };
    },
  },
  "straddle": {
    help: "You buy a call and a put at the same strike. You need a large move either way. If the stock finishes near the strike, you lose both premiums.",
    build(spot) {
      const strike = niceStrike(spot, 1);
      return {
        shares: 0,
        entry: spot,
        legs: [
          { kind: "call", strike, qty: 1, premium: "" },
          { kind: "put", strike, qty: 1, premium: "" },
        ],
      };
    },
  },
  "covered-call": {
    help: "You own one share and sell a call above the current price. The premium softens a small drop. Above the strike, further gains are capped.",
    build(spot) {
      const step = strikeStep(spot);
      let strike = niceStrike(spot, 1.05);
      if (strike <= spot) strike = niceStrike(spot, 1) + step;
      return { shares: 1, entry: round2(spot), legs: [{ kind: "call", strike, qty: -1, premium: "" }] };
    },
  },
};

let quote = null;
let chainExpiries = [];
let lastChain = null;

function strikeStep(spot) {
  if (spot >= 200) return 5;
  if (spot >= 50) return 1;
  return 0.5;
}

function niceStrike(spot, mult) {
  const step = strikeStep(spot);
  return Math.round((spot * mult) / step) * step;
}

function spreadStrikes(spot, lowMult, highMult) {
  const step = strikeStep(spot);
  let low = niceStrike(spot, lowMult);
  let high = niceStrike(spot, highMult);
  if (high <= low) high = low + step;
  return [low, high];
}

function round2(n) {
  return Math.round(n * 100) / 100;
}

function money(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
  const n = Number(value);
  return n.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function compact(value, digits = 2) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
  return Number(value).toLocaleString(undefined, { maximumFractionDigits: digits });
}

function setStatus(id, kind, text) {
  const el = $(id);
  el.className = "status" + (kind ? " " + kind : "");
  el.textContent = text || "";
}

async function getJSON(url) {
  const res = await fetch(url);
  const data = await res.json().catch(() => ({ ok: false, error: "The desk sent a response that was not readable." }));
  if (!res.ok && data.ok !== false) data.ok = false;
  if (!res.ok && !data.error) data.error = "That request was rejected. Check the numbers.";
  return data;
}

async function postJSON(url, body) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({ ok: false, error: "The desk sent a response that was not readable." }));
  if (!res.ok && !data.error) data.error = "That request was rejected. Check the numbers.";
  return data;
}

function readNumber(id, label) {
  const value = Number($(id).value);
  if (!Number.isFinite(value)) throw new Error(label + " needs a plain number.");
  return value;
}

function switchTab(name) {
  document.querySelectorAll(".tab").forEach((tab) => {
    tab.classList.toggle("is-on", tab.dataset.tab === name);
  });
  document.querySelectorAll(".panel").forEach((panel) => {
    panel.hidden = panel.id !== name;
  });
}

function drawChart(svg, points, spot) {
  const w = 640;
  const h = 280;
  const pad = { l: 54, r: 16, t: 16, b: 36 };
  const xs = points.map((p) => p.spot);
  const ys = points.map((p) => p.payoff);
  let minX = Math.min(...xs);
  let maxX = Math.max(...xs);
  let minY = Math.min(0, ...ys);
  let maxY = Math.max(0, ...ys);
  if (maxY - minY < 1e-6) {
    minY -= 1;
    maxY += 1;
  }
  const innerW = w - pad.l - pad.r;
  const innerH = h - pad.t - pad.b;
  const x = (v) => pad.l + ((v - minX) / (maxX - minX)) * innerW;
  const y = (v) => pad.t + ((maxY - v) / (maxY - minY)) * innerH;
  const zero = y(0);
  const parts = [];
  parts.push(`<line x1="${pad.l}" y1="${zero}" x2="${w - pad.r}" y2="${zero}" stroke="#8a8175" stroke-width="1"/>`);
  for (let i = 0; i < points.length - 1; i += 1) {
    const y0 = points[i].payoff;
    const y1 = points[i + 1].payoff;
    const color = (y0 + y1) / 2 >= 0 ? "#d7efe4" : "#f8d5dc";
    parts.push(
      `<polygon points="${x(points[i].spot)},${y(y0)} ${x(points[i + 1].spot)},${y(y1)} ${x(points[i + 1].spot)},${zero} ${x(points[i].spot)},${zero}" fill="${color}"/>`
    );
  }
  const line = points.map((p) => `${x(p.spot)},${y(p.payoff)}`).join(" ");
  parts.push(`<polyline points="${line}" fill="none" stroke="#1d1914" stroke-width="2"/>`);
  if (spot >= minX && spot <= maxX) {
    parts.push(`<line x1="${x(spot)}" y1="${pad.t}" x2="${x(spot)}" y2="${h - pad.b}" stroke="#9a3412" stroke-dasharray="4 4"/>`);
  }
  const ticks = 4;
  for (let i = 0; i <= ticks; i += 1) {
    const value = minX + ((maxX - minX) * i) / ticks;
    const px = x(value);
    parts.push(`<text x="${px}" y="${h - 12}" text-anchor="middle" font-size="11" fill="#5e574c">${Math.round(value)}</text>`);
  }
  for (let i = 0; i <= 3; i += 1) {
    const value = minY + ((maxY - minY) * i) / 3;
    parts.push(`<text x="8" y="${y(value) + 4}" font-size="11" fill="#5e574c">${value.toFixed(1)}</text>`);
  }
  svg.innerHTML = parts.join("");
}

function stat(label, value, hint) {
  return `<div class="stat"><span>${label}</span><b>${value}</b><small>${hint}</small></div>`;
}

function applyPreset() {
  const preset = PRESETS[$("s-preset").value];
  const spot = Number($("s-spot").value) || 100;
  const built = preset.build(spot);
  $("preset-help").textContent = preset.help;
  $("s-shares").value = built.shares;
  $("s-entry").value = built.entry;
  renderLegs(built.legs);
}

function renderLegs(legs) {
  $("legs").innerHTML = legs.map((leg, index) => `
    <div class="leg">
      <label>
        <span>Type</span>
        <select data-field="kind" data-index="${index}">
          <option value="call" ${leg.kind === "call" ? "selected" : ""}>Call</option>
          <option value="put" ${leg.kind === "put" ? "selected" : ""}>Put</option>
        </select>
        <small>Call for a rise, put for a fall.</small>
      </label>
      <label>
        <span>Strike</span>
        <input data-field="strike" data-index="${index}" type="number" min="0" step="0.5" value="${leg.strike}">
        <small>Price used at expiration.</small>
      </label>
      <label>
        <span>Quantity</span>
        <input data-field="qty" data-index="${index}" type="number" step="1" value="${leg.qty}">
        <small>Positive buys. Negative sells.</small>
      </label>
      <label>
        <span>Premium</span>
        <input data-field="premium" data-index="${index}" type="number" min="0" step="0.01" placeholder="Model" value="${leg.premium === null || leg.premium === undefined ? "" : leg.premium}">
        <small>Blank uses Black-Scholes.</small>
      </label>
      <button type="button" class="text remove-leg" data-index="${index}">Remove</button>
    </div>
  `).join("");
}

function collectLegs() {
  const rows = [...$("legs").querySelectorAll(".leg")];
  return rows.map((row) => {
    const kind = row.querySelector('[data-field="kind"]').value;
    const strike = Number(row.querySelector('[data-field="strike"]').value);
    const qty = Number(row.querySelector('[data-field="qty"]').value);
    const premiumRaw = row.querySelector('[data-field="premium"]').value.trim();
    if (!Number.isFinite(strike) || strike <= 0) throw new Error("Each strike has to be above zero.");
    if (!Number.isFinite(qty) || qty === 0) throw new Error("Quantity cannot be zero. Use a negative number to sell.");
    let premium = null;
    if (premiumRaw !== "") {
      premium = Number(premiumRaw);
      if (!Number.isFinite(premium) || premium < 0) throw new Error("Premium has to be zero or more. Selling uses a negative quantity.");
    }
    return { kind, strike, qty, premium };
  });
}

async function calculatePrice() {
  setStatus("price-status", "", "Calculating…");
  try {
    const marketRaw = $("p-market").value.trim();
    const body = {
      spot: readNumber("p-spot", "Spot"),
      strike: readNumber("p-strike", "Strike"),
      days: readNumber("p-days", "Days"),
      rate_pct: readNumber("p-rate", "Interest rate"),
      div_pct: readNumber("p-div", "Dividend yield"),
      vol_pct: readNumber("p-vol", "Volatility"),
      kind: $("p-kind").value,
      market_price: marketRaw === "" ? null : Number(marketRaw),
    };
    const qty = readNumber("p-qty", "Quantity");
    const priced = await postJSON("/api/price", body);
    if (!priced.ok) {
      setStatus("price-status", "error", priced.error || "Could not price that option.");
      return;
    }
    const position = await postJSON("/api/position", {
      ...body,
      legs: [{ kind: body.kind, strike: body.strike, qty, premium: null }],
      stock_qty: 0,
    });
    $("price-plain").textContent = priced.plain;
    const iv = $("price-iv");
    if (priced.iv_note) {
      iv.hidden = false;
      iv.textContent = priced.iv_note;
    } else {
      iv.hidden = true;
    }
    $("price-stats").innerHTML = [
      stat("Model price", "$" + money(priced.price), "European value per share."),
      stat("Exercise value", "$" + money(priced.exercise_value), "What it would be worth if it expired now."),
      stat("Time value", "$" + money(priced.time_value), "Model price minus exercise value."),
      stat("Breakeven", "$" + money(priced.breakeven), "Stock price where expiration profit is zero, for one long option."),
      stat("Delta", compact(priced.delta, 3), "Price change for a $1 move in the stock."),
      stat("Gamma", compact(priced.gamma, 4), "How fast delta itself changes."),
      stat("Vega", compact(priced.vega, 3), "Price change if volatility rises by 1 point."),
      stat("Theta", compact(priced.theta, 3), "Price change after one calendar day."),
      stat("Rho", compact(priced.rho, 3), "Price change if the interest rate rises by 1 point."),
    ].join("");
    if (position.ok) {
      drawChart($("price-chart"), position.points, body.spot);
      $("payoff-plain").textContent = position.plain;
    } else {
      $("payoff-plain").textContent = position.error || "The payoff diagram could not be drawn.";
    }
    $("price-out").hidden = false;
    setStatus("price-status", "ok", "");
  } catch (err) {
    setStatus("price-status", "error", err.message || "Could not calculate.");
  }
}

function renderQuote(data) {
  const vol = data.realized_vol ? (data.realized_vol * 100).toFixed(1) + "%" : "not enough history";
  const sign = data.change > 0 ? "+" : "";
  $("lookup-card").hidden = false;
  $("lookup-card").innerHTML = `
    <h3>${data.symbol} at $${money(data.spot)}</h3>
    <p>Change from the prior close: ${sign}${money(data.change)} (${sign}${compact(data.change_pct, 2)}%).
    About one month of realized volatility: ${vol}.</p>
    <p class="fine">${data.note} Source: ${data.source}${data.as_of ? ". Last bar " + data.as_of : ""}.</p>
    <div class="actions">
      <button type="button" class="primary" id="use-quote">Use these numbers</button>
      <button type="button" class="ghost" id="open-chain">Open the chain</button>
    </div>
  `;
  $("chip").textContent = `${data.symbol} $${money(data.spot)}`;
  $("use-quote").addEventListener("click", () => useQuote(data));
  $("open-chain").addEventListener("click", () => {
    $("c-symbol").value = data.symbol;
    switchTab("chain");
    loadChain();
  });
}

function useQuote(data) {
  const vol = data.realized_vol ? (data.realized_vol * 100).toFixed(1) : "20";
  const strike = niceStrike(data.spot, 1);
  $("p-spot").value = data.spot;
  $("s-spot").value = data.spot;
  $("s-entry").value = round2(data.spot);
  $("p-strike").value = strike;
  $("p-days").value = 30;
  $("s-days").value = 30;
  $("p-vol").value = vol;
  $("s-vol").value = vol;
  $("p-rate").value = 4;
  $("s-rate").value = 4;
  $("p-div").value = 0;
  $("s-div").value = 0;
  $("p-kind").value = "call";
  $("p-qty").value = 1;
  $("p-market").value = "";
  $("c-symbol").value = data.symbol;
  $("q-symbol").value = data.symbol;
  $("v-symbol").value = data.symbol;
  applyPreset();
  setStatus("lookup-status", "ok", "Copied " + data.symbol + " into Price & payoff: spot, a near strike, 30 days, and the realized volatility.");
  calculatePrice();
}

async function lookup(event) {
  event.preventDefault();
  const symbol = $("q-symbol").value.trim();
  setStatus("lookup-status", "", "Looking up " + symbol + "…");
  $("lookup-card").hidden = true;
  try {
    const data = await getJSON("/api/quote?symbol=" + encodeURIComponent(symbol));
    if (!data.ok) {
      setStatus("lookup-status", "error", data.error || "No quote.");
      $("chip").textContent = "Live quote unavailable. The $100 example still works.";
      return;
    }
    quote = data;
    renderQuote(data);
    setStatus("lookup-status", "ok", "");
  } catch (err) {
    setStatus("lookup-status", "error", "The desk could not reach the quote feed.");
  }
}

function fillExpiries(list, selected) {
  const select = $("c-expiry");
  chainExpiries = list || [];
  select.innerHTML = chainExpiries.map((item) => `<option value="${item}">${item}</option>`).join("");
  select.disabled = chainExpiries.length === 0;
  if (selected) select.value = selected;
}

async function loadChain(event) {
  if (event) event.preventDefault();
  const symbol = $("c-symbol").value.trim();
  const expiry = $("c-expiry").value;
  const rate = $("c-rate").value;
  const div = $("c-div").value;
  setStatus("chain-status", "", "Loading the chain for " + symbol + "…");
  $("chain-wrap").hidden = true;
  $("chain-help").hidden = true;
  $("chain-summary").hidden = true;
  try {
    const params = new URLSearchParams({ symbol, rate_pct: rate, div_pct: div });
    if (expiry && chainExpiries.includes(expiry)) params.set("expiry", expiry);
    const data = await getJSON("/api/chain?" + params.toString());
    if (!data.ok) {
      setStatus("chain-status", "error", data.error || "No chain.");
      if (data.spot) $("chip").textContent = `${data.symbol || symbol} $${money(data.spot)}`;
      return;
    }
    fillExpiries(data.expirations, data.expiry);
    lastChain = {
      spot: data.spot,
      days: Math.max(data.days, 0),
      rate: Number(rate),
      div: Number(div),
      volPct: ((data.model_vol || 0.2) * 100).toFixed(1),
    };
    const move = data.expected_move
      ? ` A rough one-standard-deviation move by expiration is about $${money(data.expected_move)} (${compact(data.expected_move_pct, 1)}%).`
      : "";
    $("chain-summary").hidden = false;
    $("chain-summary").innerHTML = `
      <h3>${data.symbol} at $${money(data.spot)}, expiration ${data.expiry}</h3>
      <p>${data.days} calendar days left. Model volatility is ${(data.model_vol * 100).toFixed(1)}%, from ${data.model_vol_source}.${move}</p>
      <p class="fine">Showing ${data.shown} of ${data.available} strikes near the stock price. ${data.warning || ""}</p>
    `;
    $("chain-body").innerHTML = data.rows.map((row) => {
      const atm = row.strike === data.atm_strike ? "atm" : "";
      const call = row.call || {};
      const put = row.put || {};
      const iv = (value) => (value == null ? "—" : (value * 100).toFixed(1) + "%");
      return `<tr class="${atm}">
        <td><button type="button" class="text use-contract" data-strike="${row.strike}" data-kind="call">Price call</button>
            <button type="button" class="text use-contract" data-strike="${row.strike}" data-kind="put">Price put</button></td>
        <td>${money(call.bid)}</td>
        <td>${money(call.ask)}</td>
        <td>${money(call.model)}</td>
        <td>${iv(call.iv)}</td>
        <td>${compact(call.delta, 2)}</td>
        <td class="strike">${money(row.strike)}</td>
        <td>${compact(put.delta, 2)}</td>
        <td>${iv(put.iv)}</td>
        <td>${money(put.model)}</td>
        <td>${money(put.bid)}</td>
        <td>${money(put.ask)}</td>
      </tr>`;
    }).join("");
    $("chain-wrap").hidden = false;
    $("chain-help").hidden = false;
    $("chip").textContent = `${data.symbol} $${money(data.spot)}`;
    setStatus("chain-status", "ok", "");
  } catch (err) {
    setStatus("chain-status", "error", "The chain could not be loaded.");
  }
}

function useContract(strike, kind) {
  $("p-strike").value = strike;
  $("p-kind").value = kind;
  $("p-market").value = "";
  $("p-qty").value = 1;
  if (lastChain) {
    $("p-spot").value = lastChain.spot;
    $("p-days").value = lastChain.days;
    $("p-rate").value = lastChain.rate;
    $("p-div").value = lastChain.div;
    $("p-vol").value = lastChain.volPct;
  }
  switchTab("price");
  calculatePrice();
}

async function drawStrategy(event) {
  event.preventDefault();
  setStatus("strategy-status", "", "Drawing…");
  try {
    const legs = collectLegs();
    const shares = readNumber("s-shares", "Shares");
    if (legs.length === 0 && shares === 0) throw new Error("Add an option or some shares.");
    const body = {
      spot: readNumber("s-spot", "Spot"),
      days: readNumber("s-days", "Days"),
      rate_pct: readNumber("s-rate", "Interest rate"),
      div_pct: readNumber("s-div", "Dividend yield"),
      vol_pct: readNumber("s-vol", "Volatility"),
      legs,
      stock_qty: shares,
      stock_entry: readNumber("s-entry", "Share entry"),
    };
    const data = await postJSON("/api/position", body);
    if (!data.ok) {
      setStatus("strategy-status", "error", data.error || "Could not draw that strategy.");
      return;
    }
    $("strategy-plain").textContent = data.plain;
    $("strategy-stats").innerHTML = [
      stat("Best case", data.max_profit_text, "Profit at expiration, per share."),
      stat("Worst case", data.max_loss_text, "Loss at expiration, per share."),
      stat("Option debit", "$" + money(data.option_debit), "Positive means you pay. Negative means you receive premium."),
      stat("Breakeven", data.breakevens.length ? data.breakevens.map((n) => "$" + money(n)).join(", ") : "—", "Where the expiration payoff crosses zero."),
      stat("Delta", compact(data.delta, 3), "Share-equivalent of the whole position."),
      stat("Theta", compact(data.theta, 3), "How the model value changes after one day."),
    ].join("");
    const shareRow = data.stock_qty
      ? `<tr><td>${data.stock_qty > 0 ? "Buy" : "Sell"}</td><td>Share</td><td>—</td><td>${money(data.stock_entry)}</td><td>${compact(data.stock_qty, 2)}</td></tr>`
      : "";
    $("strategy-legs").innerHTML = shareRow + data.legs.map((leg) => `
      <tr>
        <td>${leg.qty > 0 ? "Buy" : "Sell"}</td>
        <td>${leg.kind}</td>
        <td>${money(leg.strike)}</td>
        <td>${money(leg.premium)}</td>
        <td>${compact(leg.delta, 2)}</td>
      </tr>
    `).join("");
    drawChart($("strategy-chart"), data.points, body.spot);
    $("strategy-out").hidden = false;
    setStatus("strategy-status", "ok", "");
  } catch (err) {
    setStatus("strategy-status", "error", err.message || "Could not draw that strategy.");
  }
}

let volKind = "call";

function ivShade(value, low, high) {
  if (value == null || Number.isNaN(Number(value))) return "";
  const span = high - low;
  const t = span <= 1e-9 ? 0.5 : (value - low) / span;
  const r = Math.round(216 + (194 - 216) * t);
  const g = Math.round(239 + (65 - 239) * t);
  const b = Math.round(228 + (12 - 228) * t);
  return `rgb(${r}, ${g}, ${b})`;
}

function renderVol(data) {
  const values = data.grid.flat().filter((value) => value != null);
  const low = values.length ? Math.min(...values) : 0;
  const high = values.length ? Math.max(...values) : 0;
  const head = `<tr><th class="strike">Strike</th>${data.expiries.map((expiry) => `<th>${expiry.slice(5)}</th>`).join("")}</tr>`;
  const body = data.strikes.map((strike, row) => {
    const cells = data.grid[row].map((value) => {
      if (value == null) return `<td class="blank">·</td>`;
      const ink = value > low + (high - low) * 0.72 ? "#fff8f5" : "#1d1914";
      return `<td style="background:${ivShade(value, low, high)};color:${ink}">${(value * 100).toFixed(1)}</td>`;
    }).join("");
    return `<tr><td class="strike">${money(strike)}</td>${cells}</tr>`;
  }).join("");
  $("vol-table").innerHTML = head + body;
  $("vol-wrap").hidden = data.strikes.length === 0;
  $("vol-legend").hidden = false;
}

async function loadVol(event) {
  if (event) event.preventDefault();
  const symbol = $("v-symbol").value.trim();
  setStatus("vol-status", "", "Loading the volatility map for " + symbol + "…");
  $("vol-wrap").hidden = true;
  try {
    const data = await getJSON("/api/iv?symbol=" + encodeURIComponent(symbol) + "&kind=" + volKind);
    if (!data.ok) {
      setStatus("vol-status", "error", data.error || "No volatility map.");
      return;
    }
    renderVol(data);
    $("chip").textContent = `${data.symbol} $${money(data.spot)}`;
    const label = volKind === "call" ? "call" : "put";
    setStatus("vol-status", "ok", data.strikes.length
      ? `${data.symbol} ${label} implied volatility, in percent, for strikes near $${money(data.spot)}.`
      : "The chain came back without strikes near the spot.");
  } catch (err) {
    setStatus("vol-status", "error", "The volatility map could not be loaded.");
  }
}

document.querySelectorAll("nav .tab").forEach((tab) => {
  tab.addEventListener("click", () => switchTab(tab.dataset.tab));
});

$("vol-form").addEventListener("submit", loadVol);
document.querySelectorAll(".vol-switch .tab").forEach((button) => {
  button.addEventListener("click", () => {
    volKind = button.dataset.kind;
    document.querySelectorAll(".vol-switch .tab").forEach((item) => {
      item.classList.toggle("is-on", item === button);
    });
    if ($("v-symbol").value.trim()) loadVol();
  });
});

$("lookup-form").addEventListener("submit", lookup);
$("chain-form").addEventListener("submit", loadChain);
$("c-expiry").addEventListener("change", () => {
  if (chainExpiries.length) loadChain();
});
$("price-form").addEventListener("submit", (event) => {
  event.preventDefault();
  calculatePrice();
});
$("textbook-btn").addEventListener("click", () => {
  $("p-spot").value = 42;
  $("p-strike").value = 40;
  $("p-days").value = 182.5;
  $("p-rate").value = 10;
  $("p-div").value = 0;
  $("p-vol").value = 20;
  $("p-kind").value = "call";
  $("p-qty").value = 1;
  $("p-market").value = "";
  calculatePrice();
});
$("chain-body").addEventListener("click", (event) => {
  const button = event.target.closest(".use-contract");
  if (!button) return;
  useContract(button.dataset.strike, button.dataset.kind);
});
$("s-preset").addEventListener("change", applyPreset);
$("add-leg").addEventListener("click", () => {
  const current = collectLegs();
  if (current.length >= 4) {
    setStatus("strategy-status", "error", "Four options is the limit on this desk.");
    return;
  }
  const spot = Number($("s-spot").value) || 100;
  current.push({ kind: "call", strike: niceStrike(spot, 1), qty: 1, premium: "" });
  renderLegs(current);
});
$("legs").addEventListener("click", (event) => {
  const button = event.target.closest(".remove-leg");
  if (!button) return;
  button.closest(".leg")?.remove();
});
$("strategy-form").addEventListener("submit", drawStrategy);

applyPreset();
calculatePrice();
lookup({ preventDefault() {} });
