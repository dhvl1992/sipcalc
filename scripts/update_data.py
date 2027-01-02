"""
Daily update of data/market.json (runs on GitHub Actions, see .github/workflows/update-data.yml).

Idea: market.json already holds our own history since 2011. Each run only ADDS new days.
  1. Download only the last few days from Yahoo (from our last saved day minus a week).
  2. Add a new day only if ALL 5 risk ETFs have a price for it. A half-blank day is not added;
     it is tried again next run (for WAIT_DAYS, then skipped). Old days are never changed.
     New days are joined to our last saved day. Yahoo often drops that exact day from its reply,
     so we keep our own copy of its closing prices ("anchor" in market.json) and use that instead.
  3. Update latest prices, but never move a price to an older date.
  4. Write one line about this run to data/status.json (the page shows it under the gear button).

This script never fails in red (so GitHub sends no email). Problems are written to status.json instead.
To rebuild all history from scratch: python scripts/build_full_history.py
"""
import json, os, sys, time, datetime as dt
import numpy as np
import pandas as pd

RISK_ETFS  = ["NIFTYBEES", "JUNIORBEES", "MON100", "GOLDBEES", "EBBETF0433"]
PRICE_ONLY = ["LIQUIDBEES"]
MAX_DAY    = 0.35            # a one-day move bigger than 35% = unadjusted split -> 0
WAIT_DAYS  = 5               # a half-blank day older than this is skipped, so it can't block newer days
OUT        = "data/market.json"
STATUS     = "data/status.json"
KEEP_RUNS  = 60              # status lines kept (about 3 weeks of 3 runs a day)
IST        = dt.timezone(dt.timedelta(hours=5, minutes=30))
ns         = lambda t: t + ".NS"
yyyymmdd   = lambda d: int(d.strftime("%Y%m%d"))
pretty     = lambda n: dt.datetime.strptime(str(n), "%Y%m%d").strftime("%-d %b")


def update():
    """Returns (state, message). state: ok = new day added, idle = nothing new, warn / fail = problem."""
    import yfinance as yf

    # ---- 1. Our own history ----
    if not os.path.exists(OUT):
        return "fail", "market.json is missing. Run scripts/build_full_history.py once."
    old = json.load(open(OUT))
    R = old["returns"]
    assert R["assets"] == RISK_ETFS, f"market.json assets {R['assets']} != {RISK_ETFS}"
    last = R["dates"][-1]
    last_d = dt.datetime.strptime(str(last), "%Y%m%d").date()

    # ---- 2. Download only recent days (3 tries) ----
    tickers = [ns(t) for t in RISK_ETFS + PRICE_ONLY]
    start = last_d - dt.timedelta(days=7)
    raw, err = None, ""
    for attempt in range(1, 4):
        try:
            raw = yf.download(tickers, start=start.isoformat(), auto_adjust=False, progress=False, threads=False)
            if raw is not None and not raw.empty:
                break
            err = "empty reply"
        except Exception as e:
            err = str(e)[:120]
        raw = None
        print(f"attempt {attempt}: {err}")
        time.sleep(20 * attempt)
    if raw is None:
        return "fail", f"Yahoo gave no data (3 tries: {err}). Data stays up to {pretty(last)}."

    # Market not closed yet (a backup run that starts during market hours) -> today's row is a live price. Drop it.
    now = dt.datetime.now(IST)
    if raw.index[-1].date() == now.date() and now.hour * 60 + now.minute < 15 * 60 + 45:
        raw = raw.iloc[:-1]
        print(f"Market not closed yet ({now:%H:%M} IST) -> ignoring today's live prices")

    adj   = raw["Adj Close"].reindex(columns=tickers)   # includes dividends -> returns
    close = raw["Close"].reindex(columns=tickers)       # real traded price   -> holdings
    adj.index = [yyyymmdd(d) for d in adj.index]
    close.index = [yyyymmdd(d) for d in close.index]
    risk_cols = [ns(t) for t in RISK_ETFS]

    # ---- 3. Add new complete days ----
    # Price on our last saved day: from Yahoo if it has it, else from our own saved copy (the anchor)
    anchor = old.get("anchor", {})
    prev = {}
    for t in RISK_ETFS:
        c = ns(t)
        if last in adj.index and pd.notna(adj.at[last, c]):
            prev[c] = float(adj.at[last, c])
        elif anchor.get("date") == last and t in anchor["close"]:
            # Yahoo lowers older adjusted prices after a dividend; take that ratio from the nearest earlier day
            ratio = (adj[c] / close[c])[adj.index < last].dropna()
            prev[c] = anchor["close"][t] * (float(ratio.iloc[-1]) if len(ratio) else 1.0)
    missing = [t for t in RISK_ETFS if ns(t) not in prev]
    if missing:
        msg = f"No {pretty(last)} price for {', '.join(missing)} (not in Yahoo's reply, not in our anchor), so new days can't be joined safely."
        state, added, notes = "warn", [], []
    else:
        state, msg, added, notes = None, "", [], []
        prev = pd.Series(prev)[risk_cols]
        for d in [d for d in adj.index if d > last]:
            row = adj.loc[d, risk_cols]
            if row.isna().all():                       # empty row (holiday on Yahoo) -> skip
                continue
            if row.isna().any():                       # half-blank day -> stop, try again next run
                age = (now.date() - dt.datetime.strptime(str(d), "%Y%m%d").date()).days
                if age > WAIT_DAYS:                    # waited enough -> skip; its move is counted in the next day
                    continue
                miss = [c.replace(".NS", "") for c in risk_cols if pd.isna(row[c])]
                state, msg = "warn", f"{pretty(d)}: no price yet for {', '.join(miss)}. Will try again next run."
                break
            r = row.astype(float) / prev - 1
            for c in risk_cols:
                if abs(r[c]) > MAX_DAY:
                    notes.append(f"{c.replace('.NS','')} {r[c]:+.0%} on {pretty(d)} {str(d)[:4]} treated as split, set to 0")
                    r[c] = 0.0
            for t in RISK_ETFS:
                R["lr"][t].append(int(round(np.log1p(r[ns(t)]) * R["scale"])))
            R["dates"].append(int(d))
            added.append(int(d))
            prev = row.astype(float)
        if added:
            anchor = {"date": added[-1], "close": {t: round(float(close.at[added[-1], ns(t)]), 4) for t in RISK_ETFS}}

    # ---- 4. Latest prices (never go back to an older date) ----
    prices = old["prices"]
    for t in RISK_ETFS + PRICE_ONLY:
        s = close[ns(t)].dropna()
        if len(s):
            d = str(s.index[-1]); d = f"{d[:4]}-{d[4:6]}-{d[6:]}"
            if t not in prices or d >= prices[t]["date"]:
                prices[t] = {"close": round(float(s.iloc[-1]), 2), "date": d}

    # ---- 5. Write (only if something changed) ----
    old_text = open(OUT).read()
    out = {"updated": now.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
           "prices": prices, "anchor": anchor, "returns": R, "notes": old.get("notes", []) + notes}
    if added or json.dumps(prices) != json.dumps(json.loads(old_text)["prices"]):
        with open(OUT, "w") as f:
            json.dump(out, f, separators=(",", ":"))

    upto = pretty(R["dates"][-1])
    if added:
        txt = f"Added {', '.join(pretty(d) for d in added)}."
        return ("warn", f"{txt} {msg}") if state == "warn" else ("ok", txt)
    if state == "warn":
        return "warn", f"{msg} Data stays up to {upto}."
    return "idle", f"No new day yet. Data up to {upto}."


# ---------------- run, then log the result ----------------
try:
    state, msg = update()
except Exception as e:
    state, msg = "fail", f"Script error: {type(e).__name__}: {str(e)[:150]}"

print(f"[{state}] {msg}")
try:
    log = json.load(open(STATUS))
except (FileNotFoundError, ValueError):
    log = []
try:
    upto = json.load(open(OUT))["returns"]["dates"][-1]
except Exception:
    upto = None
log.append({"t": dt.datetime.now(IST).strftime("%Y-%m-%d %H:%M"), "s": state, "m": msg, "upto": upto})
os.makedirs(os.path.dirname(STATUS), exist_ok=True)
with open(STATUS, "w") as f:
    json.dump(log[-KEEP_RUNS:], f, indent=0)
sys.exit(0)   # never red: problems live in status.json
