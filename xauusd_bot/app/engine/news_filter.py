"""Economic-calendar news filter.

Sources:
  1. Weekly calendar JSON (default: ForexFactory export format, list of
     {"title","country","date" (ISO with offset),"impact"}),
  2. a manual JSON file the admin can edit (same format) - always applied.
Gold-relevant USD events (CPI, NFP, FOMC, Fed, PCE, Unemployment Claims, Powell...) and any
other USD "High" impact event block NEW signals from N minutes before to N minutes after.
If the calendar cannot be loaded and fail_closed=True, new signals are blocked (safer than
trading blind into NFP).
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
from dataclasses import dataclass

import httpx
import pandas as pd

log = logging.getLogger(__name__)

KEYWORDS = [
    r"\bCPI\b", r"Consumer Price", r"Non-?Farm", r"\bNFP\b", r"FOMC", r"Federal Funds", r"\bFed\b",
    r"Federal Reserve", r"\bPCE\b", r"Unemployment Claims", r"Jobless Claims", r"Powell", r"Interest Rate",
    r"Employment Change", r"Unemployment Rate", r"\bPPI\b", r"\bGDP\b", r"ISM",
]
_KW = re.compile("|".join(KEYWORDS), re.I)


@dataclass
class NewsEvent:
    time: int          # unix UTC
    title: str
    country: str
    impact: str

    @property
    def relevant(self) -> bool:
        if self.country.upper() not in ("USD", "US", "ALL"):
            return False
        return self.impact.lower() == "high" or bool(_KW.search(self.title))


def parse_events(raw: list[dict]) -> list[NewsEvent]:
    out = []
    for e in raw:
        try:
            ts = pd.Timestamp(e["date"])
            if ts.tzinfo is None:
                ts = ts.tz_localize("UTC")
            out.append(NewsEvent(int(ts.tz_convert("UTC").timestamp()), str(e.get("title", "")),
                                 str(e.get("country", "")), str(e.get("impact", ""))))
        except Exception:
            log.debug("skip bad calendar row %s", e)
    return sorted(out, key=lambda x: x.time)


class NewsFilter:
    def __init__(self, url: str | None, manual_file: str | None, before_min: int = 30, after_min: int = 30,
                 fail_closed: bool = True, refresh_s: int = 3600):
        self.url = url
        self.manual_file = manual_file
        self.before = before_min * 60
        self.after = after_min * 60
        self.fail_closed = fail_closed
        self.refresh_s = refresh_s
        self.events: list[NewsEvent] = []
        self.loaded_at: float | None = None
        self.last_error: str | None = None
        self.enabled = True

    async def refresh(self) -> None:
        events: list[NewsEvent] = []
        err = None
        if self.url:
            try:
                async with httpx.AsyncClient(timeout=15, headers={"User-Agent": "xauusd-signal-bot"}) as c:
                    r = await c.get(self.url)
                    r.raise_for_status()
                    events += parse_events(r.json())
            except Exception as e:
                err = f"calendar download failed: {e}"
                log.warning(err)
        events += self._manual()
        self.events = sorted(events, key=lambda x: x.time)
        if err is None or self.events:
            self.loaded_at = time.time() if err is None else self.loaded_at
        self.last_error = err

    def _manual(self) -> list[NewsEvent]:
        if not self.manual_file or not os.path.exists(self.manual_file):
            return []
        try:
            with open(self.manual_file, encoding="utf-8") as f:
                return parse_events(json.load(f))
        except Exception as e:
            log.error("manual news file invalid: %s", e)
            return []

    def load_static(self, raw: list[dict]) -> None:
        self.events = parse_events(raw)
        self.loaded_at = time.time()
        self.last_error = None

    @property
    def calendar_ok(self) -> bool:
        return self.loaded_at is not None and time.time() - self.loaded_at < 3 * self.refresh_s

    def blocking_event(self, now: int) -> NewsEvent | None:
        for e in self.events:
            if e.relevant and e.time - self.before <= now <= e.time + self.after:
                return e
        return None

    def check(self, now: int) -> tuple[bool, str]:
        """Returns (blocked, reason)."""
        if not self.enabled:
            return False, "news filter disabled"
        e = self.blocking_event(now)
        if e:
            mins = (e.time - now) // 60
            when = f"in {mins} min" if mins >= 0 else f"{-mins} min ago"
            return True, f"high-impact news: {e.title} ({e.country}) {when}"
        if not self.calendar_ok and self.fail_closed:
            return True, f"economic calendar unavailable ({self.last_error or 'not loaded'}) - fail-closed"
        return False, "no high-impact USD news nearby"

    def upcoming(self, now: int, hours: int = 48) -> list[NewsEvent]:
        return [e for e in self.events if e.relevant and now - self.after <= e.time <= now + hours * 3600]
