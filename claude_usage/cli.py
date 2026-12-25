"""The `claude-usage` command line."""
import argparse
import json
import os
import sys
import time

from . import config, paths, report, state, wait

EXIT_OK = EXIT_REACHED = 0
EXIT_ERROR = 1
EXIT_USAGE = 2  # argparse's own code
EXIT_RESET = 3
EXIT_TIMEOUT = 4
EXIT_NO_DATA = 5

OUTCOMES = {
    "reached": EXIT_REACHED,
    "reset": EXIT_RESET,
    "timeout": EXIT_TIMEOUT,
    "no-data": EXIT_NO_DATA,
}

EPILOG = """exit codes:
  0  done; for `wait --at`: the percentage is reached
  1  error
  2  wrong arguments
  3  `wait --reset`: the window has reset
  4  `wait`: timed out
  5  no usable data
"""


def _argument(convert):
    def parse(text):
        try:
            return convert(text)
        except ValueError as error:
            raise argparse.ArgumentTypeError(str(error))

    return parse


def _version():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, ".claude-plugin", "plugin.json"), encoding="utf-8") as handle:
        return json.load(handle)["version"]


def _parser():
    seconds = _argument(config.duration)
    # SUPPRESS keeps a subcommand's defaults from overwriting flags given before it.
    common = argparse.ArgumentParser(add_help=False, argument_default=argparse.SUPPRESS)
    common.add_argument("--config", metavar="FILE", help="use this config file")
    common.add_argument(
        "--config-dir", metavar="DIR",
        help="Claude Code's config directory (default: $CLAUDE_CONFIG_DIR or ~/.claude)",
    )  # fmt: skip
    reading = argparse.ArgumentParser(add_help=False, argument_default=argparse.SUPPRESS)
    reading.add_argument("--json", action="store_true", help="print JSON")
    reading.add_argument(
        "--stale-after", type=seconds, metavar="DURATION",
        help="a reading not confirmed for this long is stale (default: 15m)",
    )  # fmt: skip

    parser = argparse.ArgumentParser(
        prog="claude-usage",
        description="Show how much of the Claude subscription limits is used.",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        parents=[common, reading],
    )
    parser.add_argument("--version", action="version", version=_version())
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")

    waiting = commands.add_parser(
        "wait", parents=[common, reading],
        help="block until a percentage or a reset",
        epilog=EPILOG, formatter_class=argparse.RawDescriptionHelpFormatter,
    )  # fmt: skip
    goal = waiting.add_mutually_exclusive_group()
    goal.add_argument("--at", type=_argument(config.percentage), metavar="PERCENT",
                      help="the percentage to wait for (default: 80)")  # fmt: skip
    goal.add_argument("--reset", action="store_true", help="wait until the window has reset")
    waiting.add_argument("--window", choices=list(state.WINDOWS), help="default: 5h")
    waiting.add_argument("--timeout", type=seconds, metavar="DURATION",
                         help="stop waiting after this long, e.g. 90s, 15m, 1h30m")  # fmt: skip
    waiting.add_argument("--give-up-after", type=seconds, metavar="DURATION",
                         help="exit with 5 after this long without a confirmed "
                         "reading (default: 30m)")  # fmt: skip
    waiting.add_argument("--poll", type=seconds, default=2.0, metavar="DURATION",
                         help="how often to look (default: 2s)")  # fmt: skip

    commands.add_parser("record", help="save a session's numbers, run by the mod")
    return parser


def _load_state(path):
    sessions, problem = state.load(path)
    if problem:
        print("claude-usage: %s" % problem, file=sys.stderr)
    return sessions


def _summary(args, stale_after, config_dir):
    now = time.time()
    sessions = _load_state(paths.state_file(config_dir))
    readings = {window: state.pick(sessions, window, now) for window in state.WINDOWS}
    if getattr(args, "json", False):
        print(json.dumps(report.usage_json(sessions, stale_after, config_dir, now), indent=2))
    else:
        for window, reading in readings.items():
            print(report.describe(window, reading, stale_after, now))
        if all(reading["status"] == "unknown" for reading in readings.values()):
            print("No session has reported usage yet. Numbers arrive with the next response "
                  "of a session that has the usage-watch plugin loaded.")  # fmt: skip
    usable = any(reading["status"] == "ok" for reading in readings.values())
    return EXIT_OK if usable else EXIT_NO_DATA


def _wait(args, settings, stale_after, config_dir):
    path = paths.state_file(config_dir)
    window = args.window or settings["window"]
    give_up_after = args.give_up_after or config.duration(settings["give_up_after"])
    threshold = None
    _load_state(path)  # reports a broken file once, not on every poll
    if args.reset:
        result = wait.for_reset(path, window, args.timeout, give_up_after, args.poll)
    else:
        threshold = settings["threshold"] if args.at is None else args.at
        result = wait.for_threshold(
            path, window, threshold, args.timeout, give_up_after, args.poll
        )
    outcome, reading, now = result
    if getattr(args, "json", False):
        details = report.window_json(reading, stale_after, now)
        print(json.dumps({
            "version": report.VERSION, "result": outcome, "window": window,
            "threshold": threshold, "checked_at": int(now), "reading": details,
        }, indent=2))  # fmt: skip
    else:
        print("%s: %s" % (outcome, report.describe(window, reading, stale_after, now)))
    return OUTCOMES[outcome]


def _run(argv):
    args = _parser().parse_args(argv)
    config_dir = paths.claude_dir(getattr(args, "config_dir", None))
    settings, problems = config.load(paths.config_file(getattr(args, "config", None)))
    for problem in problems:
        print("claude-usage: %s (using the default)" % problem, file=sys.stderr)
    stale_after = getattr(args, "stale_after", None) or config.duration(settings["stale_after"])
    if args.command == "wait":
        return _wait(args, settings, stale_after, config_dir)
    return _summary(args, stale_after, config_dir)


def main(argv):
    try:
        code = _run(argv)
        sys.stdout.flush()
        return code
    except OSError as error:
        print("claude-usage: %s" % error, file=sys.stderr)
        return EXIT_ERROR
    except KeyboardInterrupt:
        return 130
