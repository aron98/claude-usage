"""Text for people: times, ages and the status line."""
import math
import re
import time

from .config import color_code, duration
from .state import WINDOWS, is_stale, pick


def percent(value):
    """Rounded down, so "80%" never shows before 80 is reached."""
    return "%d" % math.floor(round(value, 6))


def clock(timestamp, now):
    there, here = time.localtime(timestamp), time.localtime(now)
    same_day = there[:3] == here[:3]
    return time.strftime("%H:%M" if same_day else "%a %d %b %H:%M", there)


def span(seconds):
    seconds = max(0, int(seconds))
    if seconds < 60:
        return "%ds" % seconds
    minutes = seconds // 60
    if minutes < 60:
        return "%dm" % minutes
    hours, minutes = divmod(minutes, 60)
    if hours < 24:
        return "%dh %02dm" % (hours, minutes)
    return "%dd %dh" % divmod(hours, 24)


def _paint(text, code):
    return "\033[%sm%s\033[0m" % (code, text) if code and text else text


def _color(reading, stale, options):
    colors = options["colors"]
    if stale:
        return color_code(colors["stale"])
    if reading["used_percentage"] >= options["alert_at"]:
        return color_code(colors["alert"])
    if reading["used_percentage"] >= options["warn_at"]:
        return color_code(colors["warn"])
    return color_code(colors["normal"])


def status_line(sessions, config, now):
    options = config["statusline"]
    stale_after = duration(config["stale_after"])
    readings = {window: pick(sessions, window, now) for window in WINDOWS}
    values = {}
    for window, reading in readings.items():
        if reading["status"] != "ok":
            continue
        confirmed_at = reading["confirmed_at"]
        values[window + "_pct"] = percent(reading["used_percentage"])
        values[window + "_reset"] = clock(reading["resets_at"], now)
        values[window + "_left"] = span(reading["resets_at"] - now)
        values[window + "_age"] = "?" if confirmed_at is None else span(now - confirmed_at)
        stale = is_stale(reading, stale_after, now)
        values[window + "_stale"] = options["stale_mark"] if stale else ""

    shown = []
    for segment in options["segments"]:
        used = [w for w in WINDOWS if "{%s_" % w in segment]
        ended = [w for w in used if readings[w]["status"] == "reset"]
        if any(readings[w]["status"] == "unknown" for w in used):
            continue
        if ended:
            text, code = "%s reset" % ended[0], color_code(options["colors"]["stale"])
        else:
            text = re.sub(r"\{(\w+)\}", lambda m: values.get(m[1], m[0]), segment)
            code = ""
            if used:
                highest = max(used, key=lambda w: readings[w]["used_percentage"])
                stale = is_stale(readings[highest], stale_after, now)
                code = _color(readings[highest], stale, options)
        shown.append(_paint(text, code) if options["color"] else text)
    return options["separator"].join(shown) or options["no_data"]
