"""Delta-skip routing in window_results (no Qt needed)."""

import unittest

from uwuchat_companion.window_results import (
    apply_error,
    apply_result,
)


class _View:
    def __init__(self) -> None:
        self.busy_calls: list[bool] = []
        self.shown: list = []

    def set_busy(self, busy: bool, *_args) -> None:
        self.busy_calls.append(busy)

    def show_characters(self, characters) -> None:
        self.shown.append(characters)

    def set_history(self, history) -> None:
        self.shown.append(history)

    def accept_send(self, history) -> None:
        self.shown.append(("send", history))

    def set_thinking(self, _busy: bool) -> None:
        pass

    def clear_chat(self) -> None:
        self.shown.clear()


class _Label:
    def __init__(self) -> None:
        self.text = ""

    def setText(self, text: str) -> None:
        self.text = text


class _Pages:
    def __init__(self, window) -> None:
        self._window = window

    def currentWidget(self):
        return self._window._current

    def setCurrentWidget(self, widget) -> None:
        self._window._current = widget


class FakeWindow:
    def __init__(self) -> None:
        self._last_roster_ids = None
        self._last_thread_ids = None
        self._model_load_pending = False
        self._account_dialog = None
        self.character_view = _View()
        self.chat_view = _View()
        self.login_view = _View()
        self.login_view.status = _Label()
        self.header_character = _Label()
        self.unlock_view = object()
        self.pages = _Pages(self)
        self._current = None
        self.models_loaded = 0
        self.roster_shown: list = []

    def _show_roster(self, result) -> None:
        self.roster_shown.append(result)

    def _load_models(self) -> None:
        self.models_loaded += 1

    def _start(self, _action, _values):
        pass

    def _refresh_history(self) -> None:
        pass


class RosterDeltaTests(unittest.TestCase):
    def test_unchanged_poll_skips_repaint_and_models(self) -> None:
        window = FakeWindow()
        roster = [{"id": 1, "botname": "UwU"}]
        apply_result(window, "characters", roster)
        self.assertEqual(len(window.roster_shown), 1)
        self.assertEqual(window.models_loaded, 1)
        apply_result(window, "characters", [{"id": 1}])
        self.assertEqual(len(window.roster_shown), 1)
        self.assertEqual(window.models_loaded, 1)
        self.assertIn(False, window.character_view.busy_calls)

    def test_changed_poll_repaints(self) -> None:
        window = FakeWindow()
        apply_result(window, "characters", [{"id": 1}])
        apply_result(
            window, "characters", [{"id": 1}, {"id": 2}]
        )
        self.assertEqual(len(window.roster_shown), 2)
        self.assertEqual(window._last_roster_ids, ["1", "2"])

    def test_locked_resets_and_shows_unlock(self) -> None:
        window = FakeWindow()
        window._last_roster_ids = ["1"]
        window._last_thread_ids = ["9"]
        apply_result(window, "characters", {"locked": True})
        self.assertIsNone(window._last_roster_ids)
        self.assertIsNone(window._last_thread_ids)
        self.assertEqual(window.roster_shown, [{"locked": True}])

    def test_login_always_applies(self) -> None:
        window = FakeWindow()
        apply_result(window, "login", [{"id": 1}])
        apply_result(window, "login", [{"id": 1}])
        self.assertEqual(len(window.roster_shown), 2)


class ThreadDeltaTests(unittest.TestCase):
    def test_unchanged_thread_skips_repaint(self) -> None:
        window = FakeWindow()
        thread = {"messages": [{"id": 10}]}
        apply_result(window, "reload_thread", thread)
        self.assertEqual(len(window.chat_view.shown), 1)
        apply_result(
            window, "reload_thread", {"messages": [{"id": 10}]}
        )
        self.assertEqual(len(window.chat_view.shown), 1)
        self.assertIn(False, window.chat_view.busy_calls)

    def test_new_message_repaints(self) -> None:
        window = FakeWindow()
        apply_result(window, "reload_thread", {"messages": []})
        apply_result(
            window,
            "reload_thread",
            {"messages": [{"id": 10}, {"id": 11}]},
        )
        self.assertEqual(len(window.chat_view.shown), 2)
        self.assertEqual(window._last_thread_ids, ["10", "11"])

    def test_send_always_applies(self) -> None:
        window = FakeWindow()
        apply_result(
            window,
            "send_message",
            {"history": {"messages": [{"id": 10}]}, "session": {}},
        )
        apply_result(
            window,
            "send_message",
            {"history": {"messages": [{"id": 10}]}, "session": {}},
        )
        self.assertEqual(len(window.chat_view.shown), 2)


class SignOutTests(unittest.TestCase):
    def test_sign_out_resets_deltas(self) -> None:
        window = FakeWindow()
        window._last_roster_ids = ["1"]
        window._last_thread_ids = ["9"]
        window.character_view = _View()
        window._current = None
        from uwuchat_companion import window_results

        window_results._show_signed_out(window)
        self.assertIsNone(window._last_roster_ids)
        self.assertIsNone(window._last_thread_ids)


if __name__ == "__main__":
    unittest.main()
