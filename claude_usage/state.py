"""The state file: what each session last reported, and how that becomes one reading.

Claude Code gives every session only the numbers from its own last API response, and a
timed status line run repeats them unchanged. So the file keeps one record per session,
and a record's time moves only when there is evidence of a new response.
"""
import fcntl
import json
import math
import os
import time

VERSION = 1
WINDOWS = {"5h": "five_hour", "7d": "seven_day"}

# Reset times this close together (seconds) mean the same window.
SAME_WINDOW = 300
# A reading is outdated once another session has had a response this much later. The margin
# covers long responses: the numbers arrive at the start, the evidence only at the end.
OUTDATED_AFTER = 900

SEEN_WRITE_INTERVAL = 10
FORGET_AFTER = 86400
LOCK_WAIT = 0.3


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


# --- reading and writing -------------------------------------------------------------


def _valid_window(window):
    return (
        isinstance(window, dict)
        and is_number(window.get("used_percentage"))
        and is_number(window.get("resets_at"))
        and is_number(window.get("received_at"))
        and (window.get("confirmed_at") is None or is_number(window["confirmed_at"]))
    )


def _valid_session(record):
    return (
        isinstance(record, dict)
        and is_number(record.get("seen_at"))
        and isinstance(record.get("windows"), dict)
        and all(_valid_window(w) for w in record["windows"].values())
    )


def load(path):
    """Return (sessions, problem). A missing file is not a problem, only empty."""
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        return {}, None
    except (OSError, ValueError, RecursionError) as error:
        return {}, "cannot read %s: %s" % (path, error)
    if not isinstance(data, dict) or not isinstance(data.get("sessions"), dict):
        return {}, "%s does not have the expected structure" % path
    if data.get("version") != VERSION:
        return {}, "%s has an unknown version" % path
    return {sid: r for sid, r in data["sessions"].items() if _valid_session(r)}, None


def _save(path, sessions):
    # The fixed name is safe because only the lock holder writes, and a writer that was
    # killed halfway leaves one file that the next one overwrites.
    temporary = path + ".tmp"
    with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as handle:
        json.dump({"version": VERSION, "sessions": sessions}, handle, separators=(",", ":"))
    os.replace(temporary, path)


def _lock(path):
    """Take the writers' lock, or return None if it stays busy. The OS frees it on exit."""
    descriptor = os.open(path + ".lock", os.O_RDWR | os.O_CREAT, 0o600)
    deadline = time.monotonic() + LOCK_WAIT
    while True:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return descriptor
        except OSError:
            if time.monotonic() >= deadline:
                os.close(descriptor)
                return None
            time.sleep(0.005)


def record(path, payload, now):
    """Merge one status line payload into the state file and return all sessions."""
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    lock = _lock(path)
    try:
        sessions, problem = load(path)
        changed = apply(sessions, payload, now)
        # Without the lock nothing is saved. The next run sees the same difference again.
        if lock is not None:
            if problem:
                os.replace(path, path + ".corrupt")
            if changed or problem:
                forget(sessions, now)
                _save(path, sessions)
        return sessions
    finally:
        if lock is not None:
            os.close(lock)


# --- one session's record ------------------------------------------------------------


def _reported_windows(payload, now):
    limits = payload.get("rate_limits")
    found = {}
    for key in WINDOWS.values():
        window = limits.get(key) if isinstance(limits, dict) else None
        if not isinstance(window, dict):
            continue
        percentage, resets_at = window.get("used_percentage"), window.get("resets_at")
        if is_number(percentage) and percentage >= 0 and is_number(resets_at) and resets_at > now:
            found[key] = (percentage, resets_at)
    return found


def apply(sessions, payload, now):
    """Update the payload's session in place. Return whether that is worth saving."""
    session_id = payload.get("session_id")
    if not isinstance(session_id, str) or not session_id:
        return False
    cost = payload.get("cost")
    api_ms = cost.get("total_api_duration_ms") if isinstance(cost, dict) else None
    api_ms = api_ms if is_number(api_ms) else None

    old = sessions.get(session_id)
    before = old or {"api_ms": None, "reported": [], "windows": {}, "seen_at": 0}
    # Time spent on API requests grows with every response, a subagent's included.
    responded = (
        api_ms is not None and is_number(before.get("api_ms")) and api_ms > before["api_ms"]
    )
    reported = _reported_windows(payload, now)
    windows = dict(before["windows"])
    for key, (percentage, resets_at) in reported.items():
        last = windows.get(key)
        same = last and (last["used_percentage"], last["resets_at"]) == (percentage, resets_at)
        # A number that changes while the session runs came from the server too. One that
        # only appears, as at startup, may be a saved one of unknown age.
        moved = last and not same and key in (before.get("reported") or [])
        if responded or moved:
            confirmed_at = now
        elif same or (last and not _beats(percentage, resets_at, last)):
            continue
        else:
            confirmed_at = None
        windows[key] = {
            "used_percentage": percentage,
            "resets_at": resets_at,
            "confirmed_at": confirmed_at,
            "received_at": now,
        }
    new = {"api_ms": api_ms, "reported": sorted(reported), "windows": windows, "seen_at": now}
    sessions[session_id] = new
    ignoring_time = dict(new, seen_at=before["seen_at"])
    return ignoring_time != old or abs(now - before["seen_at"]) >= SEEN_WRITE_INTERVAL


def _beats(percentage, resets_at, last):
    if abs(resets_at - last["resets_at"]) > SAME_WINDOW:
        return resets_at > last["resets_at"]
    return percentage > last["used_percentage"]


def forget(sessions, now):
    """Drop sessions not seen for a day, unless a current reading comes from them."""
    needed = {pick(sessions, window, now)["session"] for window in WINDOWS}
    for session_id in list(sessions):
        if now - sessions[session_id]["seen_at"] > FORGET_AFTER and session_id not in needed:
            del sessions[session_id]


# --- all sessions together -----------------------------------------------------------


def pick(sessions, window, now):
    """The account's reading for "5h" or "7d".

    `status` is "ok", "reset" (the last known window is over and nothing newer is known)
    or "unknown" (never reported).
    """
    key = WINDOWS[window]
    readings = [
        dict(_undated_if_future(record["windows"][key], now), session=session_id)
        for session_id, record in sessions.items()
        if key in record["windows"]
    ]
    result = {
        "status": "unknown",
        "used_percentage": None,
        "resets_at": None,
        "confirmed_at": None,
        "session": None,
    }
    if not readings:
        return result
    live = [r for r in readings if r["resets_at"] > now]
    if not live:
        last = max(readings, key=lambda r: r["resets_at"])
        return dict(
            result,
            status="reset",
            resets_at=last["resets_at"],
            confirmed_at=last["confirmed_at"],
            session=last["session"],
        )
    newest = max((r["confirmed_at"] or 0) for r in live)
    live = [r for r in live if r["received_at"] >= newest - OUTDATED_AFTER]
    latest_reset = max(r["resets_at"] for r in live)
    current = [r for r in live if latest_reset - r["resets_at"] <= SAME_WINDOW]
    best = max(current, key=lambda r: (r["used_percentage"], r["confirmed_at"] or 0))
    confirmed = [r["confirmed_at"] for r in current if r["confirmed_at"] is not None]
    return dict(
        result,
        status="ok",
        used_percentage=best["used_percentage"],
        resets_at=best["resets_at"],
        confirmed_at=max(confirmed) if confirmed else None,
        session=best["session"],
    )


def _undated_if_future(reading, now):
    """After the clock was set back, a time stamp from "later" says nothing."""
    if reading["received_at"] <= now + 1:
        return reading
    return dict(reading, received_at=0, confirmed_at=None)


def is_stale(reading, stale_after, now):
    """True unless a real response is known to have confirmed a live window recently."""
    if reading["status"] != "ok" or reading["confirmed_at"] is None:
        return True
    return now - reading["confirmed_at"] > stale_after
