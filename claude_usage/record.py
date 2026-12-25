"""`claude-usage record`, run by the mod: save a session's numbers, then print the status line.

It always exits 0 and reports problems on standard error.
"""
import json
import sys
import time

from . import config, paths, render, state


def main(argv):
    settings, problems = config.load(paths.config_file())
    try:
        payload = json.loads(sys.stdin.buffer.read())
    except (ValueError, RecursionError):
        payload = None
    if not isinstance(payload, dict):
        problems.append("the input is not a JSON object")
        payload = {}

    now = time.time()
    path = paths.state_file(paths.claude_dir())
    try:
        sessions = state.record(path, payload, now)
    except OSError as error:
        problems.append("cannot save the usage: %s" % error)
        sessions, _ = state.load(path)
        state.apply(sessions, payload, now)
    for problem in problems:
        print("claude-usage: %s" % problem, file=sys.stderr)
    if settings["statusline"]["show"]:
        line = render.status_line(sessions, settings, now)
        sys.stdout.buffer.write(line.encode("utf-8", "replace"))
    return 0
