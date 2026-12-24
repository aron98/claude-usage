"""Settings: the defaults, the optional config file, and durations such as "1h30m"."""
import copy
import json
import re

DEFAULTS = {
    "window": "5h",
    "threshold": 80,
    "stale_after": "15m",
    "give_up_after": "30m",
    "refresh_interval": 10,
    "statusline": {
        "show": True,
        "segments": ["5h {5h_pct}%{5h_stale} (resets {5h_reset})", "7d {7d_pct}%{7d_stale}"],
        "separator": " · ",
        "stale_mark": "?",
        "no_data": "usage: no data yet",
        "color": True,
        "warn_at": 60,
        "alert_at": 80,
        "colors": {"normal": "", "warn": "yellow", "alert": "red", "stale": "dim"},
    },
}

COLOR_CODES = {
    "": "", "dim": "2", "bold": "1",
    "black": "30", "red": "31", "green": "32", "yellow": "33",
    "blue": "34", "magenta": "35", "cyan": "36", "white": "37", "gray": "90",
}  # fmt: skip

_UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400}


def duration(value):
    """Seconds from 90, "90", "90s", "15m", "1h30m" or "2d"."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        seconds = float(value)
    elif isinstance(value, str) and re.fullmatch(r"\d+(\.\d+)?", value):
        seconds = float(value)
    elif isinstance(value, str) and re.fullmatch(r"(\d+(\.\d+)?[smhd])+", value):
        parts = re.findall(r"(\d+(?:\.\d+)?)([smhd])", value)
        seconds = sum(float(number) * _UNITS[unit] for number, unit in parts)
    else:
        raise ValueError("not a duration: %r (examples: 90s, 15m, 1h30m)" % (value,))
    if not 0 < seconds < 1e10:
        raise ValueError("a duration must be more than zero: %r" % (value,))
    return seconds


def percentage(value):
    number = float(value)
    if not 0 < number <= 100:
        raise ValueError("a percentage must be above 0 and at most 100: %r" % (value,))
    return number


def color_code(value):
    """The SGR code for a colour name, or for a code given directly, such as "1;31"."""
    if value in COLOR_CODES:
        return COLOR_CODES[value]
    if isinstance(value, str) and re.fullmatch(r"\d+(;\d+)*", value):
        return value
    raise ValueError("unknown colour: %r" % (value,))


def _json_percentage(value):
    if isinstance(value, (bool, str)):
        raise ValueError("expected a number, got %r" % (value,))
    percentage(value)


def _whole_seconds(value):
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise ValueError("expected a whole number of seconds, at least 1, got %r" % (value,))


def _window(value):
    if value not in ("5h", "7d"):
        raise ValueError('expected "5h" or "7d", got %r' % (value,))


def _of_type(kind):
    def check(value):
        if not isinstance(value, kind):
            raise ValueError("expected %s, got %r" % (kind.__name__, value))

    return check


def _strings(value):
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError("expected a list of strings, got %r" % (value,))


CHECKS = {
    "window": _window,
    "threshold": _json_percentage,
    "stale_after": duration,
    "give_up_after": duration,
    "refresh_interval": _whole_seconds,
    "statusline.show": _of_type(bool),
    "statusline.segments": _strings,
    "statusline.separator": _of_type(str),
    "statusline.stale_mark": _of_type(str),
    "statusline.no_data": _of_type(str),
    "statusline.color": _of_type(bool),
    "statusline.warn_at": _json_percentage,
    "statusline.alert_at": _json_percentage,
    "statusline.colors.normal": color_code,
    "statusline.colors.warn": color_code,
    "statusline.colors.alert": color_code,
    "statusline.colors.stale": color_code,
}


def load(path):
    """Return (config, problems). A bad value is reported and its default used."""
    config = copy.deepcopy(DEFAULTS)
    try:
        with open(path, encoding="utf-8") as handle:
            given = json.load(handle)
    except FileNotFoundError:
        return config, []
    except (OSError, ValueError, RecursionError) as error:
        return config, ["cannot read %s: %s" % (path, error)]
    problems = []
    _merge(config, given, "", problems)
    return config, ["%s: %s" % (path, problem) for problem in problems]


def _merge(target, given, prefix, problems):
    if not isinstance(given, dict):
        problems.append("%s must be an object" % (prefix.rstrip(".") or "the file"))
        return
    for key, value in given.items():
        name = prefix + key
        if key not in target:
            problems.append("unknown setting %s" % name)
        elif isinstance(target[key], dict):
            _merge(target[key], value, name + ".", problems)
        else:
            try:
                CHECKS[name](value)
                target[key] = value
            except (ValueError, TypeError) as error:
                problems.append("%s: %s" % (name, error))
