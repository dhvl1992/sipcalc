# sipcalc → "Investing"

Live at `dhvl1992.github.io/sipcalc/` (repo name kept so old links keep working).

- `/` – chooser: **ETF SIP** or **Momentum Investing**
- `etf/` – the ETF SIP app (below)
- `momentum/` – multi-year breakout strategy: Colab scanner + Google Sheet trade log + dashboard

## ETF SIP (`etf/`)

Monthly ETF SIP splitter, holdings tracker and risk check.

- **This month** – split the SIP by target %, or "Fill the gaps" (new money goes to what is below target, nothing sold).
- **Holdings** – qty + avg price per ETF, value, gain/loss, mix vs target, drift warnings. Saved only on your phone (use Save backup).
- **Risk** – 10,000 possible futures for the next 1 / 3 / 6 months, built from real past days (5-day blocks). Bad case, very bad case, chance of a loss, worst real past stretch, 2020-crash replay, and which ETF the risk comes from.

## Market data
`.github/workflows/update-data.yml` runs `scripts/update_data.py` every weekday at 18:47 IST (plus two backup runs).
`data/market.json` is our own history (latest prices + cleaned daily returns since 2011). Each run only **adds new days**,
and only days where all 5 ETFs have a price. Old days are never changed.
It also keeps the closes of the last saved day (`anchor`), so a day missing from Yahoo's reply can't block the days after it.
Each run writes one line to `data/status.json`; the ⚙︎ button on the ETF page shows it. The job never fails red, so no emails.
Run it by hand: **Actions → Update market data → Run workflow**.
Rebuild all history from scratch (only if market.json is lost): `python scripts/build_full_history.py`.
