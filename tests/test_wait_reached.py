import signal
import subprocess
import sys
import time
import unittest

from helpers import REACHED, TIMEOUT, TOOL, WaitTest


class Reached(WaitTest):
    def test_already_reached(self):
        self.write_state(80)
        self.assertEqual(self.wait("--at", "80"), REACHED)
        self.assertEqual(self.result["result"], "reached")
        self.assertEqual(self.result["reading"]["used_percentage"], 80)

    def test_old_reading_above_the_threshold_still_counts(self):
        self.write_state(85, confirmed_ago=9000)
        self.assertEqual(self.wait("--at", "80"), REACHED)
        self.assertTrue(self.result["reading"]["stale"])

    def test_reached_later(self):
        self.write_state(79.9)
        self.later(0.6, self.write_state, 80)
        self.assertEqual(self.wait("--at", "80", "--timeout", "10s"), REACHED)
        self.assertGreater(self.took, 0.5)

    def test_reached_through_the_collector(self):
        self.write_state(10)
        self.later(0.3, self.respond, 81, session="b")
        self.assertEqual(self.wait("--at", "80", "--timeout", "10s"), REACHED)

    def test_other_window(self):
        self.write_state(95, window="seven_day")
        self.assertEqual(self.wait("--at", "80", "--timeout", "0.2s"), TIMEOUT)
        self.assertEqual(self.wait("--at", "80", "--window", "7d"), REACHED)

    def test_defaults_come_from_the_config(self):
        self.write_state(50, window="seven_day")
        self.write_config({"window": "7d", "threshold": 50})
        self.assertEqual(self.wait(), REACHED)
        self.assertEqual((self.result["window"], self.result["threshold"]), ("7d", 50))
        self.assertEqual(self.wait("--at", "60", "--timeout", "0.2s"), TIMEOUT)

    def test_window_ending_is_not_reaching(self):
        self.write_state(10, resets_in=1)
        self.assertEqual(self.wait("--at", "80", "--timeout", "1.5s"), TIMEOUT)
        self.assertEqual(self.result["reading"]["status"], "reset")

    def test_readable_output(self):
        self.write_state(85)
        result = self.run_tool("wait", "--at", "80")
        self.assertRegex(result.stdout, r"^reached: 5h: 85% used, resets .*\n$")

    def test_interrupt(self):
        self.write_state(10)
        # A background job of a shell inherits an ignored SIGINT, and so would the child.
        default = lambda: signal.signal(signal.SIGINT, signal.SIG_DFL)
        child = subprocess.Popen(
            [sys.executable, TOOL, "wait"], env=self.env, stderr=subprocess.PIPE, preexec_fn=default
        )
        self.addCleanup(child.kill)
        time.sleep(0.6)
        child.send_signal(2)
        self.assertEqual(child.communicate(timeout=5)[1], b"")
        self.assertEqual(child.returncode, 130)


if __name__ == "__main__":
    unittest.main()
