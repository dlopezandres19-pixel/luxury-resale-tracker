"""
LVMH (EPA: MC / MC.PA) daily closing price, in EUR -> data_v2/lvmh_price.json

Feeds the "Show LVMH share price" overlays on the dashboard: resale charts (section 5,
daily closes) and the China housing chart (section 2, month-end closes since 2019).
Source: Yahoo Finance via yfinance; falls back to Stooq's daily CSV if Yahoo fails.
Each run re-downloads everything since START and merges it into the existing file,
so a failed day is filled in automatically on the next run.
"""
import csv, io, json, os, sys, urllib.request
from datetime import datetime, timezone

START = "2019-01-01"            # housing chart starts Jan 2019; resale history Sep 10, 2026
OUT = "data_v2/lvmh_price.json"
TICKER = "MC.PA"


def from_yahoo():
    import yfinance as yf
    df = yf.Ticker(TICKER).history(start=START, interval="1d", auto_adjust=False)
    if df is None or df.empty:
        raise RuntimeError("yfinance returned no rows")
    return [{"date": idx.strftime("%Y-%m-%d"), "close": round(float(row["Close"]), 2)}
            for idx, row in df.iterrows() if row["Close"] == row["Close"]]  # skip NaN


def from_stooq():
    d1, d2 = START.replace("-", ""), datetime.now(timezone.utc).strftime("%Y%m%d")
    url = f"https://stooq.com/q/d/l/?s=mc.fr&i=d&d1={d1}&d2={d2}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    txt = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
    rows = list(csv.DictReader(io.StringIO(txt)))
    if not rows or "Close" not in rows[0]:
        raise RuntimeError(f"unexpected Stooq response: {txt[:120]!r}")
    return [{"date": r["Date"], "close": round(float(r["Close"]), 2)} for r in rows if r.get("Close")]


def main():
    rows, source = None, None
    for name, fn in (("Yahoo Finance", from_yahoo), ("Stooq", from_stooq)):
        try:
            rows, source = fn(), name
            print(f"{name}: {len(rows)} rows, {rows[0]['date']} -> {rows[-1]['date']}")
            break
        except Exception as e:  # try the next source
            print(f"{name} failed: {e}")
    if not rows:
        sys.exit("No price source worked - existing file left untouched.")

    # Sanity check: drop anything absurd rather than corrupt the series.
    rows = [r for r in rows if 50 < r["close"] < 2000]

    # Drop today's bar if Paris hasn't closed yet (cash close 17:30 CET = 16:30 UTC).
    now = datetime.now(timezone.utc)
    if now.hour < 17:
        rows = [r for r in rows if r["date"] != now.strftime("%Y-%m-%d")]

    merged = {}
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as f:
            for r in json.load(f).get("prices", []):
                merged[r["date"]] = r["close"]
    for r in rows:
        merged[r["date"]] = r["close"]

    out = {
        "ticker": "EPA: MC (MC.PA)",
        "currency": "EUR",
        "source": source,
        "updated_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "prices": [{"date": d, "close": merged[d]} for d in sorted(merged)],
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, separators=(",", ":"))
    last = out["prices"][-1]
    print(f"Saved {len(out['prices'])} closes to {OUT} (last: {last['date']} EUR {last['close']})")


if __name__ == "__main__":
    main()
