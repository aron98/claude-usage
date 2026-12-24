"""`claude-usage wait`: block until a threshold or a reset, then return the outcome."""
import time

from . import state


def _until(check, path, window, timeout, poll):
    """Call check(reading, started, now) until it names an outcome or time runs out.

    Uses the wall clock, so time the computer spent asleep counts.
    """
    started = time.time()
    while True:
        now = time.time()
        sessions, _ = state.load(path)
        reading = state.pick(sessions, window, now)
        outcome = check(reading, started, now)
        if outcome in ("reached", "reset"):
            return outcome, reading, now
        if timeout is not None and now - started >= timeout:
            return "timeout", reading, now
        if outcome:
            return outcome, reading, now
        pause = poll
        if timeout is not None:
            pause = min(pause, started + timeout - now)
        time.sleep(max(0.01, pause))


def for_threshold(path, window, threshold, timeout, give_up_after, poll):
    def check(reading, started, now):
        # An old reading is good enough here: usage only grows until the window resets.
        if reading["status"] == "ok" and reading["used_percentage"] >= threshold:
            return "reached"
        # min(): after the clock was set back, a confirmation can lie in the future.
        last_sign = max(started, min(reading["confirmed_at"] or 0, now))
        return "no-data" if now - last_sign >= give_up_after else None

    return _until(check, path, window, timeout, poll)


def for_reset(path, window, timeout, give_up_after, poll):
    target = None

    def check(reading, started, now):
        nonlocal target
        if reading["status"] == "reset" or (target is not None and now >= target):
            return "reset"
        if reading["status"] == "ok":
            if target is not None and reading["resets_at"] > target + state.SAME_WINDOW:
                return "reset"
            target = reading["resets_at"]
        # With a known reset time the clock is enough, however old the reading gets.
        if target is None and now - started >= give_up_after:
            return "no-data"
        return None

    return _until(check, path, window, timeout, poll)
