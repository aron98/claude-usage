"""The readable summary and the JSON report."""
import time

from . import render, state

VERSION = 1


def _iso(timestamp):
    if timestamp is None:
        return None
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(timestamp))


def window_json(reading, stale_after, now):
    confirmed_at = reading["confirmed_at"]
    return {
        "status": reading["status"],
        "used_percentage": reading["used_percentage"],
        "resets_at": reading["resets_at"],
        "resets_at_iso": _iso(reading["resets_at"]),
        "confirmed_at": None if confirmed_at is None else int(confirmed_at),
        "confirmed_at_iso": _iso(confirmed_at),
        "age_seconds": None if confirmed_at is None else max(0, int(now - confirmed_at)),
        "stale": state.is_stale(reading, stale_after, now),
    }


def usage_json(sessions, stale_after, config_dir, now):
    return {
        "version": VERSION,
        "checked_at": int(now),
        "checked_at_iso": _iso(now),
        "config_dir": config_dir,
        "windows": {
            window: window_json(state.pick(sessions, window, now), stale_after, now)
            for window in state.WINDOWS
        },
    }


def describe(window, reading, stale_after, now):
    """One line about one window."""
    if reading["status"] == "unknown":
        return "%s: no reading yet" % window
    if reading["status"] == "reset":
        when = render.clock(reading["resets_at"], now)
        return "%s: window reset at %s, no newer reading yet" % (window, when)
    if reading["confirmed_at"] is None:
        age = "not confirmed by a response yet"
    else:
        age = "confirmed %s ago" % render.span(now - reading["confirmed_at"])
    return "%s: %s%% used, resets %s (in %s), %s%s" % (
        window,
        render.percent(reading["used_percentage"]),
        render.clock(reading["resets_at"], now),
        render.span(reading["resets_at"] - now),
        age,
        ", STALE" if state.is_stale(reading, stale_after, now) else "",
    )
