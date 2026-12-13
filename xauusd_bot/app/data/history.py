"""Loading historical M1 data and building multi-timeframe roots."""
from __future__ import annotations

import pandas as pd

from app.core.bars import ALL_TFS, Bars, resample_m1


def load_m1_csv(path: str, start: str | None = None, end: str | None = None) -> pd.DataFrame:
    df = pd.read_csv(path, parse_dates=["time"], index_col="time")
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC")
    df = df.sort_index()
    df = df[~df.index.duplicated(keep="last")]
    if start:
        df = df[df.index >= pd.Timestamp(start, tz="UTC")]
    if end:
        df = df[df.index < pd.Timestamp(end, tz="UTC")]
    return df


def build_roots(m1: pd.DataFrame, tfs=ALL_TFS) -> dict[str, Bars]:
    return {tf: Bars.from_df(tf, resample_m1(m1, tf)) for tf in tfs}
