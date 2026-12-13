"""MT5 -> HTTP bridge. Run this ON WINDOWS next to a logged-in MetaTrader 5 terminal.

    pip install MetaTrader5 fastapi uvicorn python-dotenv
    set BRIDGE_TOKEN=some-long-secret
    python mt5_bridge/server.py           (listens on 0.0.0.0:8765)

The bot (Linux / Docker) then uses DATA_PROVIDER=mt5_bridge, MT5_BRIDGE_URL, MT5_BRIDGE_TOKEN.
Read-only: exposes bars, tick and symbol info. It has NO order endpoints.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import Depends, FastAPI, Header, HTTPException, Query  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.data.base import DataUnavailable  # noqa: E402
from app.data.mt5_provider import MT5Provider  # noqa: E402

TOKEN = os.environ.get("BRIDGE_TOKEN") or get_settings().mt5_bridge_token
s = get_settings()
provider = MT5Provider(s.mt5_symbol, s.mt5_login, s.mt5_password, s.mt5_server, s.mt5_path,
                       s.mt5_server_utc_offset_hours)
app = FastAPI(title="MT5 bridge (read-only)")


def auth(x_bridge_token: str | None = Header(default=None)):
    if TOKEN and x_bridge_token != TOKEN:
        raise HTTPException(401, "bad token")


@app.get("/health", dependencies=[Depends(auth)])
def health():
    ok = provider.is_connected() or provider.connect()
    return {"connected": bool(ok), "symbol": provider.symbol}


@app.get("/bars", dependencies=[Depends(auth)])
def bars(tf: str = Query(..., pattern="^(M1|M5|M15|M30|H1|H4|D1)$"), count: int = Query(500, ge=1, le=5000)):
    try:
        df = provider.get_bars(tf, count)
    except DataUnavailable as e:
        raise HTTPException(503, str(e))
    out = df.reset_index()
    out["time"] = out["time"].astype("int64") // 10**9
    return {"tf": tf, "bars": out.to_dict(orient="records")}


@app.get("/tick", dependencies=[Depends(auth)])
def tick():
    try:
        t = provider.get_tick()
    except DataUnavailable as e:
        raise HTTPException(503, str(e))
    return {"time": t.time, "bid": t.bid, "ask": t.ask}


@app.get("/symbol", dependencies=[Depends(auth)])
def symbol():
    try:
        return provider.symbol_info()
    except DataUnavailable as e:
        raise HTTPException(503, str(e))


if __name__ == "__main__":
    import uvicorn

    provider.connect()
    uvicorn.run(app, host=os.environ.get("BRIDGE_HOST", "0.0.0.0"), port=int(os.environ.get("BRIDGE_PORT", "8765")))
