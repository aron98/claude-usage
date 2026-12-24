"""The status line command: save the usage, then print a line.

It always exits 0. Claude Code blanks the status line on any other exit code.
"""
import json
import os
import signal
import sys
import time

from . import config, paths, render, state


def main(argv):
    raw = b""
    try:
        raw = sys.stdin.buffer.read()
    except Exception:
        pass
    lines = []
    try:
        line = _collect(raw, argv[1:])
    except Exception as error:
        line = "usage: error (%s)" % type(error).__name__
        print("claude-usage: %r" % error, file=sys.stderr)
    try:
        lines.append(_wrapped_output(raw))
    except Exception as error:
        print("claude-usage: wrapped status line failed: %r" % error, file=sys.stderr)
    lines.append(line.encode("utf-8", "replace"))
    try:
        sys.stdout.buffer.write(b"\n".join(part for part in lines if part))
        sys.stdout.buffer.flush()
    except OSError:
        # Claude Code cancelled this run. Keep the interpreter quiet about it at exit.
        os.dup2(os.open(os.devnull, os.O_WRONLY), 1)
    return 0


def _options(argv):
    """`statusline` flags. Parsed by hand because argparse doubles the start-up time."""
    given = {"config": None, "config-dir": None, "segments": []}
    flags = {}
    rest = list(argv)
    while rest:
        flag = rest.pop(0)
        if flag in ("--show", "--hide"):
            flags["show"] = flag == "--show"
        elif flag in ("--color", "--no-color"):
            flags["color"] = flag == "--color"
        elif flag == "--segment" and rest:
            given["segments"].append(rest.pop(0))
        elif flag == "--separator" and rest:
            flags["separator"] = rest.pop(0)
        elif flag in ("--config", "--config-dir") and rest:
            given[flag[2:]] = rest.pop(0)
        else:
            print("claude-usage: ignoring %r" % flag, file=sys.stderr)
    if given["segments"]:
        flags["segments"] = given["segments"]
    return given["config"], given["config-dir"], flags


def _collect(raw, argv):
    config_path, config_dir, flags = _options(argv)
    settings, problems = config.load(paths.config_file(config_path))
    for problem in problems:
        print("claude-usage: %s" % problem, file=sys.stderr)
    settings["statusline"].update(flags)

    try:
        payload = json.loads(raw)
    except (ValueError, RecursionError):
        payload = None
    if not isinstance(payload, dict):
        print("claude-usage: the input is not a JSON object", file=sys.stderr)
        payload = {}

    now = time.time()
    path = paths.state_file(paths.claude_dir(config_dir))
    try:
        sessions = state.record(path, payload, now)
    except OSError as error:
        print("claude-usage: cannot save the usage: %s" % error, file=sys.stderr)
        sessions, _ = state.load(path)
        state.apply(sessions, payload, now)
    if not settings["statusline"]["show"]:
        return ""
    return render.status_line(sessions, settings, now)


def _wrapped_output(raw):
    """Output of the status line that was there before the install, or nothing."""
    manifest = paths.running_manifest()
    if manifest is None:
        return b""
    try:
        with open(manifest, encoding="utf-8") as handle:
            original = json.load(handle).get("original_status_line")
    except FileNotFoundError:
        return b""
    command = original.get("command") if isinstance(original, dict) else None
    if not isinstance(command, str) or not command:
        return b""

    import subprocess

    child = subprocess.Popen(
        ["/bin/sh", "-c", command], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    )

    def stop(signum, frame):
        child.terminate()
        os._exit(0)

    signal.signal(signal.SIGTERM, stop)
    output, _ = child.communicate(raw)
    # Same rule as Claude Code: a command that fails shows nothing.
    return output.rstrip(b"\n") if child.returncode == 0 else b""
