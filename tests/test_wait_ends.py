import unittest

from helpers import NO_DATA, RESET, TIMEOUT, USAGE, WaitTest


class Ends(WaitTest):
    def test_timeout(self):
        self.write_state(10)
        self.assertEqual(self.wait("--at", "80", "--timeout", "0.4s"), TIMEOUT)
        self.assertGreaterEqual(self.took, 0.4)

    def test_no_data_at_all(self):
        self.assertEqual(self.wait("--at", "80", "--give-up-after", "0.4s"), NO_DATA)
        self.assertGreaterEqual(self.took, 0.4)
        self.assertEqual(self.wait("--reset", "--give-up-after", "0.4s"), NO_DATA)

    def test_gives_up_when_readings_go_stale(self):
        self.write_state(10, confirmed_ago=1000)
        self.assertEqual(self.wait("--at", "80", "--give-up-after", "0.4s"), NO_DATA)
        self.write_config({"give_up_after": "0.4s"})
        self.assertEqual(self.wait("--at", "80"), NO_DATA)

    def test_confirmed_readings_keep_it_waiting(self):
        for tenths in range(0, 30, 3):
            self.later(tenths / 10, self.confirm, 10)
        self.assertEqual(
            self.wait("--at", "80", "--give-up-after", "1.7s", "--timeout", "2.8s"), TIMEOUT
        )

    def test_reset_by_the_clock(self):
        self.write_state(90, resets_in=2, confirmed_ago=9000)
        self.assertEqual(self.wait("--reset", "--give-up-after", "0.1s"), RESET)

    def test_reset_by_a_newer_window(self):
        self.write_state(90)
        self.later(0.5, self.write_state, 1, resets_in=9000)
        self.assertEqual(self.wait("--reset", "--timeout", "10s"), RESET)

    def test_already_reset(self):
        self.write_state(90, resets_in=-5)
        self.assertEqual(self.wait("--reset"), RESET)

    def test_reset_timeout(self):
        self.write_state(90)
        self.assertEqual(self.wait("--reset", "--timeout", "0.2s"), TIMEOUT)

    def test_corrupt_state(self):
        self.write_state(90)
        with open(self.state_path, "w") as handle:
            handle.write("{")
        self.assertEqual(self.wait("--at", "80", "--give-up-after", "0.2s"), NO_DATA)

    def test_wrong_arguments(self):
        for args in (
            ("--at", "0"), ("--at", "101"), ("--at", "x"), ("--at", "5", "--reset"),
            ("--timeout", "soon"), ("--timeout", "0"), ("--window", "1h"),
        ):  # fmt: skip
            self.assertEqual(self.wait(*args), USAGE, args)


if __name__ == "__main__":
    unittest.main()
