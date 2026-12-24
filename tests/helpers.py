"""Shared set-up: every test runs against throw-away directories, never the real ~/.claude."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TOOL = os.path.join(ROOT, "bin", "claude-usage")


def payload(session="a", api_ms=0, five=None, seven=None, **extra):
    """A status line payload. `five` and `seven` are (percentage, resets_at)."""
    data = {"session_id": session, "cost": {"total_api_duration_ms": api_ms}}
    limits = {}
    for key, value in (("five_hour", five), ("seven_day", seven)):
        if value:
            limits[key] = {"used_percentage": value[0], "resets_at": value[1]}
    if limits:
        data["rate_limits"] = limits
    data.update(extra)
    return data


class ToolTest(unittest.TestCase):
    def setUp(self):
        self.home = os.path.realpath(tempfile.mkdtemp(prefix="claude-usage-test-"))
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        self.config_dir = os.path.join(self.home, ".claude")
        self.state_path = os.path.join(self.config_dir, "claude-usage", "state.json")
        self.now = int(time.time())
        self.env = {"PATH": os.environ["PATH"], "HOME": self.home, "TZ": "UTC", "LC_ALL": "C"}

    def run_tool(self, *args, stdin="", env=None, tool=TOOL):
        return subprocess.run(
            [sys.executable, tool, *args],
            input=stdin if isinstance(stdin, str) else json.dumps(stdin),
            capture_output=True, text=True, env=dict(self.env, **(env or {})), timeout=30,
        )  # fmt: skip

    def report(self, *args, env=None):
        return json.loads(self.run_tool("--json", *args, env=env).stdout)["windows"]

    def collect(self, data, *args, **kwargs):
        result = self.run_tool("statusline", *args, stdin=data, **kwargs)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def respond(self, percentage, resets_in=3600, session="a", window="five"):
        """A session that reports `percentage` from a response just now."""
        value = {window: (percentage, self.now + resets_in)}
        self.collect(payload(session, 0))
        return self.collect(payload(session, 100, **value))

    def write_config(self, data):
        path = os.path.join(self.home, ".config", "claude-usage", "config.json")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as handle:
            handle.write(data if isinstance(data, str) else json.dumps(data))

    def write_state(self, percentage=50, resets_in=3600, confirmed_ago=0, window="five_hour"):
        confirmed = None if confirmed_ago is None else self.now - confirmed_ago
        reading = {
            "used_percentage": percentage,
            "resets_at": self.now + resets_in,
            "confirmed_at": confirmed,
            "received_at": self.now if confirmed is None else confirmed,
        }
        record = {"api_ms": 1, "reported": [], "windows": {window: reading}, "seen_at": self.now}
        os.makedirs(os.path.dirname(self.state_path), exist_ok=True)
        temporary = self.state_path + ".test"
        with open(temporary, "w") as handle:
            json.dump({"version": 1, "sessions": {"a": record}}, handle)
        os.replace(temporary, self.state_path)


REACHED, USAGE, RESET, TIMEOUT, NO_DATA = 0, 2, 3, 4, 5


class WaitTest(ToolTest):
    def wait(self, *args):
        started = time.time()
        result = self.run_tool("wait", "--poll", "0.05s", "--json", *args)
        self.took = time.time() - started
        self.result = json.loads(result.stdout) if result.stdout else None
        return result.returncode

    def later(self, seconds, action, *args, **kwargs):
        timer = threading.Timer(seconds, action, args, kwargs)
        timer.start()
        self.addCleanup(timer.join)

    def confirm(self, percentage):
        self.now = int(time.time())
        self.write_state(percentage)
