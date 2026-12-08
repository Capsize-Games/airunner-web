"""ID-based delta handling for the REST-only desktop companion."""

import unittest

from uwuchat_companion.delta_sync import (
    POLL_INTERVAL_MS,
    is_locked,
    roster_changed,
    roster_ids,
    should_poll,
    thread_changed,
    thread_message_ids,
)


class RosterIdsTests(unittest.TestCase):
    def test_list_payload(self) -> None:
        self.assertEqual(
            roster_ids([{"id": 1}, {"chatbot_id": 2}]),
            ["1", "2"],
        )

    def test_characters_mapping(self) -> None:
        self.assertEqual(
            roster_ids({"characters": [{"id": 3}]}),
            ["3"],
        )

    def test_locked_is_not_comparable(self) -> None:
        self.assertTrue(is_locked({"locked": True}))
        self.assertIsNone(roster_ids({"locked": True}))

    def test_malformed_payload_is_not_comparable(self) -> None:
        self.assertIsNone(roster_ids(None))
        self.assertIsNone(roster_ids("oops"))
        self.assertIsNone(roster_ids({"characters": "oops"}))


class RosterChangedTests(unittest.TestCase):
    def test_first_load_always_applies(self) -> None:
        self.assertTrue(roster_changed(None, [{"id": 1}]))

    def test_identical_ids_are_not_a_delta(self) -> None:
        old = [{"id": 1, "botname": "UwU"}]
        new = [{"id": 1, "botname": "Renamed"}]
        self.assertFalse(roster_changed(roster_ids(old), new))

    def test_added_or_removed_bot_is_a_delta(self) -> None:
        self.assertTrue(roster_changed(["1"], [{"id": 1}, {"id": 2}]))
        self.assertTrue(roster_changed(["1", "2"], [{"id": 1}]))

    def test_locked_passes_through_to_unlock_flow(self) -> None:
        self.assertTrue(roster_changed(["1"], {"locked": True}))

    def test_unrecognised_payload_falls_back_to_refetch(self) -> None:
        self.assertTrue(roster_changed(["1"], None))
        self.assertTrue(roster_changed(["1"], {"unexpected": 1}))


class ThreadChangedTests(unittest.TestCase):
    def test_message_ids_compared_by_id(self) -> None:
        old = {"messages": [{"id": 10}, {"id": 11}]}
        same = {"messages": [{"id": 10}, {"id": 11}]}
        more = {"messages": [{"id": 10}, {"id": 11}, {"id": 12}]}
        self.assertIsNotNone(thread_message_ids(old))
        self.assertFalse(thread_changed(thread_message_ids(old), same))
        self.assertTrue(thread_changed(thread_message_ids(old), more))

    def test_history_key_supported(self) -> None:
        self.assertEqual(
            thread_message_ids({"history": [{"row_id": 5}]}),
            ["5"],
        )

    def test_bad_thread_falls_back_to_refetch(self) -> None:
        self.assertTrue(thread_changed(["10"], None))
        self.assertTrue(thread_changed(None, {"messages": []}))


class ShouldPollTests(unittest.TestCase):
    def test_chat_view_polls_thread(self) -> None:
        self.assertEqual(
            should_poll("chat", False, True), "reload_thread"
        )

    def test_roster_view_polls_characters(self) -> None:
        self.assertEqual(
            should_poll("roster", False, False), "characters"
        )

    def test_busy_workers_skip_the_tick(self) -> None:
        self.assertIsNone(should_poll("chat", True, True))
        self.assertIsNone(should_poll("roster", True, False))

    def test_login_and_unlock_views_never_poll(self) -> None:
        self.assertIsNone(should_poll("login", False, False))
        self.assertIsNone(should_poll("unlock", False, False))
        self.assertIsNone(should_poll("other", False, True))

    def test_chat_without_character_does_not_poll(self) -> None:
        self.assertIsNone(should_poll("chat", False, False))

    def test_interval_is_sane(self) -> None:
        self.assertGreaterEqual(POLL_INTERVAL_MS, 5000)


if __name__ == "__main__":
    unittest.main()
