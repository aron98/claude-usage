import unittest

from helpers import payload

from claude_usage import state

NOW = 1_800_000_000
SOON, LATER = NOW + 3600, NOW + 3600 + 5 * 3600


class Merge(unittest.TestCase):
    def setUp(self):
        self.sessions = {}

    def report(self, session, api_ms, five, at):
        return state.apply(self.sessions, payload(session, api_ms, five=five), at)

    def pick(self, at, window="5h"):
        return state.pick(self.sessions, window, at)

    def check(self, at, percentage, confirmed_at):
        reading = self.pick(at)
        self.assertEqual(
            (reading["used_percentage"], reading["confirmed_at"]), (percentage, confirmed_at)
        )

    def test_startup_numbers_are_not_confirmed(self):
        self.report("a", 0, None, NOW)
        self.report("a", 0, (22, SOON), NOW + 1)
        self.check(NOW + 1, 22, None)

    def test_a_response_confirms_even_the_same_number(self):
        self.report("a", 0, (22, SOON), NOW)
        self.report("a", 50, (22, SOON), NOW + 10)
        self.check(NOW + 10, 22, NOW + 10)

    def test_timed_runs_do_not_confirm(self):
        self.report("a", 0, None, NOW)
        self.report("a", 50, (22, SOON), NOW + 10)
        for second in range(20, 200, 10):
            self.report("a", 50, (22, SOON), NOW + second)
        self.check(NOW + 200, 22, NOW + 10)

    def test_changed_number_confirms_without_api_time(self):
        data = payload(five=(22, SOON))
        del data["cost"]
        state.apply(self.sessions, data, NOW)
        data["rate_limits"]["five_hour"]["used_percentage"] = 23
        state.apply(self.sessions, data, NOW + 5)
        self.check(NOW + 5, 23, NOW + 5)

    def test_idle_session_does_not_hide_a_busy_one(self):
        self.report("idle", 0, None, NOW)
        self.report("idle", 10, (30, SOON), NOW + 1)
        self.report("busy", 0, None, NOW + 2)
        self.report("busy", 10, (55, SOON), NOW + 3)
        self.report("idle", 10, (30, SOON), NOW + 60)
        self.check(NOW + 60, 55, NOW + 3)

    def test_idle_session_first_seen_late_does_not_hide_a_busy_one(self):
        self.report("busy", 0, None, NOW)
        self.report("busy", 10, (55, SOON), NOW + 1)
        self.report("idle", 99, (30, SOON), NOW + 2000)
        self.check(NOW + 2000, 55, NOW + 1)

    def test_later_window_wins_over_a_higher_percentage(self):
        self.report("old", 0, None, NOW)
        self.report("old", 10, (90, SOON), NOW + 1)
        self.report("new", 0, None, NOW + 2)
        self.report("new", 10, (3, LATER), NOW + 3)
        self.check(NOW + 4, 3, NOW + 3)

    def test_slightly_different_reset_is_the_same_window(self):
        self.report("a", 0, (40, SOON), NOW)
        self.report("b", 0, (35, SOON + 2), NOW)
        self.assertEqual(self.pick(NOW)["used_percentage"], 40)

    def test_lowered_usage_shows_once_the_higher_reading_is_outdated(self):
        self.report("gone", 0, None, NOW)
        self.report("gone", 10, (90, SOON), NOW + 1)
        self.report("live", 0, None, NOW)
        self.report("live", 10, (20, SOON), NOW + 100)
        self.check(NOW + 100, 90, NOW + 100)
        self.report("live", 20, (21, SOON), NOW + 1000)
        self.check(NOW + 1000, 21, NOW + 1000)

    def test_same_session_may_lower_its_number(self):
        self.report("a", 0, None, NOW)
        self.report("a", 10, (90, SOON), NOW + 1)
        self.report("a", 20, (20, SOON), NOW + 2)
        self.check(NOW + 2, 20, NOW + 2)

    def test_resumed_session_with_a_saved_lower_number(self):
        self.report("a", 10, None, NOW)
        self.report("a", 20, (60, SOON), NOW + 1)
        self.report("a", 20, None, NOW + 50)
        self.report("a", 20, (55, SOON), NOW + 51)
        self.check(NOW + 51, 60, NOW + 1)

    def test_window_that_has_reset(self):
        self.report("a", 0, None, NOW)
        self.report("a", 10, (90, SOON), NOW + 1)
        reading = self.pick(SOON)
        self.assertEqual((reading["status"], reading["used_percentage"]), ("reset", None))
        self.assertTrue(state.is_stale(reading, 900, SOON))
        self.report("a", 20, (2, LATER), SOON + 5)
        self.check(SOON + 5, 2, SOON + 5)

    def test_reading_from_the_future_does_not_evict(self):
        self.report("ahead", 0, None, NOW + 90000)
        self.report("ahead", 10, (10, NOW + 95000), NOW + 90001)
        self.report("a", 0, None, NOW)
        self.report("a", 10, (50, NOW + 95000), NOW + 1)
        self.check(NOW + 2, 50, NOW + 1)

    def test_unusable_values_are_ignored(self):
        for bad in (("50", SOON), (None, SOON), (50, None), (True, SOON), (50, NOW - 1), (-1, SOON)):
            self.report("a", 0, bad, NOW)
        self.assertEqual(self.pick(NOW)["status"], "unknown")
        for data in ({}, {"session_id": 5}, {"session_id": "a", "rate_limits": [], "cost": 3}):
            state.apply(self.sessions, data, NOW)
        self.assertEqual(self.pick(NOW)["status"], "unknown")

    def test_forgets_old_sessions_but_keeps_the_current_reading(self):
        self.report("x", 0, (10, NOW + 500000), NOW)
        self.report("y", 0, (30, NOW + 500000), NOW)
        state.forget(self.sessions, NOW + 90000)
        self.assertEqual(list(self.sessions), ["y"])

    def test_unchanged_run_is_not_saved_every_time(self):
        self.assertTrue(self.report("a", 0, (10, SOON), NOW))
        self.assertFalse(self.report("a", 0, (10, SOON), NOW + 1))
        self.assertTrue(self.report("a", 0, (10, SOON), NOW + 11))


if __name__ == "__main__":
    unittest.main()
