"""z.ai GLM Coding Plan quota (the `zai` provider of the claude-code backend).

z.ai sends Claude Code no `rate_limit_event`, so the subscription windows come from its monitor endpoint:

    GET https://api.z.ai/api/monitor/usage/quota/limit
    {"code":200,"success":true,"data":{"level":"lite","limits":[
        {"type":"CREDIT_LIMIT","unit":3,"number":5,"usage":2000,"currentValue":0,"remaining":2000,"percentage":0},
        {"type":"CREDIT_LIMIT","unit":6,"number":1,"usage":10000,"currentValue":0,"remaining":10000,"percentage":0,
         "nextResetTime":1795172992999}]}}

`usage` is the window's limit, `currentValue` what is spent in it, `percentage` 0..100, `nextResetTime` ms (absent
while the rolling 5-hour window has not started). unit 3 = hours (5 h window), unit 6 = weeks (7-day window).
Every function here swallows errors: a quota check must never break a turn.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

BASE_URL = "https://api.z.ai/api/anthropic"
QUOTA_URL = "https://api.z.ai/api/monitor/usage/quota/limit"
WINDOWS = {3: "five_hour", 6: "seven_day"}   # unit -> the window names the claude-code backend already uses


def api_key(env_name: str) -> str:
    key = os.environ.get(env_name, "").strip()
    if not key:
        raise RuntimeError(f"provider zai: the API key variable {env_name} is not set "
                           f"(set it once: setx {env_name} <key>, then open a new shell)")
    return key


def fetch(key: str, timeout: float = 15.0, url: str = QUOTA_URL) -> dict:
    """The endpoint's `data` ({} on any failure). Tries a bare key, then `Bearer <key>`."""
    for auth in (key, f"Bearer {key}"):
        req = urllib.request.Request(url, headers={"Authorization": auth, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                continue
            return {}
        except (OSError, ValueError):
            return {}
        if body.get("success") and isinstance(body.get("data"), dict):
            return body["data"]
        if str(body.get("code")) in ("401", "403"):
            continue
        return {}
    return {}


def windows(data: dict) -> dict:
    """{window name: {limit, used, remaining, utilization, resets_at}} for the CREDIT_LIMIT entries."""
    out: dict = {}
    for lim in data.get("limits") or []:
        if not isinstance(lim, dict) or lim.get("type") != "CREDIT_LIMIT":
            continue
        name = WINDOWS.get(lim.get("unit"))
        if not name:
            continue
        reset = lim.get("nextResetTime")
        out[name] = {"limit": lim.get("usage"), "used": lim.get("currentValue"), "remaining": lim.get("remaining"),
                     "utilization": float(lim.get("percentage") or 0) / 100,
                     "resets_at": float(reset) / 1000 if reset else None}
    return out


def to_utilization(data: dict) -> dict:
    """The claude-code backend's utilization shape: {five_hour, seven_day, resets_at} (0..1, Unix time).
    `resets_at` is the soonest reset of an exhausted window, else the soonest reset known."""
    w = windows(data)
    out: dict = {k: v["utilization"] for k, v in w.items()}
    resets_at = reset_time(w)
    if resets_at:
        out["resets_at"] = resets_at
    return out


def reset_time(w: dict, exhausted_only: bool = False) -> float | None:
    def done(v: dict) -> bool:
        return v["utilization"] >= 1 or (v.get("remaining") is not None and v["remaining"] <= 0)
    full = [v["resets_at"] for v in w.values() if v.get("resets_at") and done(v)]
    if full:
        return min(full)
    if exhausted_only:
        return None
    known = [v["resets_at"] for v in w.values() if v.get("resets_at")]
    return min(known) if known else None


def shortfall(w: dict, need: float) -> tuple[str, float | None] | None:
    """(window, resets_at) of the first window whose `remaining` is below `need` credits, else None.
    `need` is capped at 80% of the window's limit, so a turn bigger than a window still gets to start."""
    for name in ("five_hour", "seven_day"):
        v = w.get(name)
        if not v or v.get("remaining") is None:
            continue
        want = min(need, 0.8 * v["limit"]) if v.get("limit") else need
        if v["remaining"] < want:
            reset = v.get("resets_at")
            if not reset and name == "five_hour":
                reset = time.time() + 5 * 3600   # rolling window with no reset time given: at most 5 h away
            return name, reset
    return None
