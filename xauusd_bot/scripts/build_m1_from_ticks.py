"""Build real XAUUSD M1 bid candles (with real spread) from Dukascopy tick CSVs.

Input : weekly gzip CSVs with columns  timestamp,ask,bid,ask_volume,bid_volume  (UTC)
        e.g. https://github.com/Touhid-HZ/xauusd-tick-data-2025 (MIT, Dukascopy feed)
Output: CSV (gz) with columns time,open,high,low,close,tick_volume,spread,spread_max
        time = bar OPEN time in UTC; OHLC built from BID (same as MT5 charts);
        spread = mean(ask-bid) of the minute, spread_max = max(ask-bid).

Usage:
    python scripts/build_m1_from_ticks.py --out data/XAUUSD_M1.csv.gz DIR [DIR ...]
"""
from __future__ import annotations

import argparse
import glob
import os
import sys

import pandas as pd


def convert_file(path: str) -> pd.DataFrame:
    df = pd.read_csv(path, usecols=["timestamp", "ask", "bid"], dtype={"ask": "float64", "bid": "float64"})
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True, format="ISO8601")
    df = df[(df["bid"] > 0) & (df["ask"] >= df["bid"])]
    df["spr"] = df["ask"] - df["bid"]
    df = df.set_index("timestamp").sort_index()
    g = df.resample("1min", label="left", closed="left")
    out = g["bid"].ohlc()
    out["tick_volume"] = g["bid"].count()
    out["spread"] = g["spr"].mean()
    out["spread_max"] = g["spr"].max()
    out = out[out["tick_volume"] > 0]  # no fabricated bars for minutes without ticks
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("dirs", nargs="+")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    files: list[str] = []
    for d in a.dirs:
        files += sorted(glob.glob(os.path.join(d, "**", "*.csv.gz"), recursive=True))
    if not files:
        print("no tick files found", file=sys.stderr)
        return 1
    parts = []
    for i, f in enumerate(files, 1):
        part = convert_file(f)
        parts.append(part)
        print(f"[{i}/{len(files)}] {os.path.basename(f)} -> {len(part)} bars", flush=True)
    m1 = pd.concat(parts)
    # weekly files can overlap at boundaries: merge duplicates correctly
    if m1.index.has_duplicates:
        m1 = m1.groupby(level=0).agg(
            open=("open", "first"), high=("high", "max"), low=("low", "min"), close=("close", "last"),
            tick_volume=("tick_volume", "sum"), spread=("spread", "mean"), spread_max=("spread_max", "max"))
    m1 = m1.sort_index()
    m1.index.name = "time"
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    m1.round({"open": 3, "high": 3, "low": 3, "close": 3, "spread": 4, "spread_max": 4}).to_csv(a.out)
    print(f"saved {len(m1)} M1 bars {m1.index[0]} -> {m1.index[-1]} to {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
