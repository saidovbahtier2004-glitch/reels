import os
import sys

import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
DATA = os.path.join(ROOT, "data", "XAUUSD_M1.csv.gz")


@pytest.fixture(scope="session")
def real_m1():
    """~3 months of REAL XAUUSD M1 data (built from Dukascopy ticks). Skips if not built."""
    if not os.path.exists(DATA):
        pytest.skip("real data not built: run scripts/build_m1_from_ticks.py")
    from app.data.history import load_m1_csv
    return load_m1_csv(DATA, "2025-03-01", "2025-06-01")


@pytest.fixture(scope="session")
def real_roots(real_m1):
    from app.data.history import build_roots
    return build_roots(real_m1)


def make_m1(prices, start="2025-01-06 00:00", spread=0.3):
    """Synthetic M1 frame from a list of (o,h,l,c)."""
    idx = pd.date_range(start, periods=len(prices), freq="1min", tz="UTC")
    a = np.array(prices, float)
    return pd.DataFrame({"open": a[:, 0], "high": a[:, 1], "low": a[:, 2], "close": a[:, 3],
                         "tick_volume": 10.0, "spread": spread}, index=idx)
