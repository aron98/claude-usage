import fcntl
import json
import os
import subprocess
import sys
import unittest

from helpers import TOOL, ToolTest, payload


class StatusLine(ToolTest):
    def plain(self, data, *args, **kwargs):
        return self.collect(data, "--no-color", *args, **kwargs)

    def both(self, session="a", api_ms=100):
        return payload(session, api_ms, five=(62, self.now + 60), seven=(31, self.now + 90000))

    def test_default_line(self):
        self.collect(payload())
        self.assertRegex(self.plain(self.both()), r"^5h 62% \(resets .*\d\d:\d\d\) · 7d 31%$")

    def test_missing_rate_limits(self):
        self.assertEqual(self.plain(payload()), "usage: no data yet")
        self.assertEqual(self.report()["5h"]["status"], "unknown")
        self.assertEqual(self.run_tool().returncode, 5)

    def test_missing_rate_limits_keeps_other_sessions_numbers(self):
        self.respond(44)
        self.assertIn("5h 44%", self.plain(payload("b")))

    def test_one_window_missing(self):
        self.respond(31, 90000, window="seven")
        self.assertEqual(self.plain(payload("b")), "7d 31%")
        windows = self.report()
        self.assertEqual((windows["5h"]["status"], windows["7d"]["status"]), ("unknown", "ok"))
        self.assertEqual(self.run_tool().returncode, 0)

    def test_reset_window(self):
        self.write_state(90, resets_in=-10, confirmed_ago=100)
        self.assertEqual(self.plain(payload("b")), "5h reset")
        reading = self.report()["5h"]
        self.assertEqual((reading["status"], reading["used_percentage"]), ("reset", None))
        self.assertTrue(reading["stale"])

    def test_stale(self):
        self.write_state(50, confirmed_ago=1000)
        self.assertIn("5h 50%?", self.plain(payload("b")))
        self.assertTrue(self.report()["5h"]["stale"])
        self.assertFalse(self.report("--stale-after", "1h")["5h"]["stale"])
        self.write_config({"stale_after": "1h"})
        self.assertFalse(self.report()["5h"]["stale"])
        self.assertTrue(self.report("--stale-after", "10m")["5h"]["stale"])

    def test_unconfirmed_is_stale(self):
        self.collect(payload(five=(50, self.now + 60)))
        reading = self.report()["5h"]
        self.assertEqual((reading["confirmed_at"], reading["stale"]), (None, True))

    def test_garbage_input(self):
        for text in ("", "not json", "[]", "null", "\x00\xff", "[" * 100000):
            result = self.run_tool("statusline", "--no-color", stdin=text)
            self.assertEqual((result.returncode, result.stdout), (0, "usage: no data yet"))

    def test_corrupt_state_recovers(self):
        for text in ("{broken", "", "[]", '{"version":1,"sessions":[]}', '{"version":99,"sessions":{}}'):
            os.makedirs(os.path.dirname(self.state_path), exist_ok=True)
            with open(self.state_path, "w") as handle:
                handle.write(text)
            result = self.run_tool("--json")
            self.assertEqual(result.returncode, 5)
            self.assertIn("state.json", result.stderr)
            self.assertIn("5h 62%", self.plain(self.both()))
            self.assertTrue(os.path.exists(self.state_path + ".corrupt"))
            self.assertEqual(self.report()["5h"]["used_percentage"], 62)

    def test_damaged_record_does_not_hide_the_others(self):
        self.respond(44)
        with open(self.state_path) as handle:
            data = json.load(handle)
        data["sessions"]["bad"] = {"seen_at": "x", "windows": 3}
        with open(self.state_path, "w") as handle:
            json.dump(data, handle)
        self.assertEqual(self.report()["5h"]["used_percentage"], 44)

    def test_unwritable_state_directory(self):
        os.makedirs(self.config_dir)
        with open(os.path.join(self.config_dir, "claude-usage"), "w"):
            pass
        self.assertIn("5h 62%", self.plain(self.both()))

    def test_busy_lock_does_not_block_or_lose_the_reading(self):
        self.collect(payload())
        with open(self.state_path + ".lock") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertIn("5h 62%", self.plain(self.both()))
            self.assertEqual(self.report()["5h"]["status"], "unknown")
        self.plain(self.both())
        self.assertIsNotNone(self.report()["5h"]["confirmed_at"])

    def test_concurrent_writers(self):
        sessions = 12
        command = [sys.executable, TOOL, "statusline"]
        for api_ms in (0, 100):
            running = []
            for number in range(sessions):
                data = payload("s%d" % number, api_ms, five=(number + 1, self.now + 3600))
                child = subprocess.Popen(
                    command, env=self.env, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL
                )
                child.stdin.write(json.dumps(data).encode())
                running.append(child)
            for child in running:
                child.stdin.close()
            for child in running:
                self.assertEqual(child.wait(20), 0)
        with open(self.state_path) as handle:
            self.assertEqual(len(json.load(handle)["sessions"]), sessions)
        reading = self.report()["5h"]
        self.assertEqual(reading["used_percentage"], sessions)
        self.assertIsNotNone(reading["confirmed_at"])

    def test_config_directories_are_kept_apart(self):
        self.respond(44)
        other = {"CLAUDE_CONFIG_DIR": os.path.join(self.home, "work")}
        self.assertEqual(self.report(env=other)["5h"]["status"], "unknown")
        self.collect(payload("w", five=(7, self.now + 60)), env=other)
        self.assertEqual(self.report(env=other)["5h"]["used_percentage"], 7)
        self.assertEqual(self.report()["5h"]["used_percentage"], 44)

    def test_hidden_still_collects(self):
        self.write_config({"statusline": {"show": False}})
        self.assertEqual(self.plain(self.both()), "")
        self.assertEqual(self.report()["5h"]["used_percentage"], 62)
        self.assertIn("5h 62%", self.plain(self.both(), "--show"))

    def test_format_and_colors(self):
        self.write_config({"statusline": {
            "segments": ["week {7d_pct}/{unknown}", "{5h_pct}"], "separator": " | ",
            "colors": {"warn": "1;35"},
        }})  # fmt: skip
        self.collect(payload())
        line = self.collect(self.both())
        self.assertEqual(line, "week 31/{unknown} | \033[1;35m62\033[0m")
        flags = ("--segment", "x{5h_pct}", "--no-color")
        self.assertEqual(self.collect(self.both(), *flags), "x62")

    def test_broken_config_uses_defaults(self):
        self.write_config("{oops")
        self.assertIn("5h 62%", self.plain(self.both()))
        self.write_config({"threshold": 900, "nope": 1, "statusline": {"color": "x", "show": False}})
        self.assertEqual(self.plain(self.both()), "")
        errors = self.run_tool().stderr
        for name in ("threshold", "nope", "statusline.color"):
            self.assertIn(name, errors)

    def test_percentage_is_rounded_down(self):
        self.assertIn("5h 79%", self.respond(79.9))

    def test_files_are_private(self):
        self.respond(1)
        self.assertEqual(os.stat(self.state_path).st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
