"""Route asynchronous native API results to the owning view."""

from typing import Any

from .delta_sync import (
    is_locked,
    roster_changed,
    roster_ids,
    thread_changed,
    thread_message_ids,
)


def apply_result(window, action: str, result: Any) -> None:
    """Dispatch one sanitized operation result to its native view."""
    if action == "load_models":
        window._model_load_pending = False
        window.chat_view.set_model_data(result)
    elif action == "select_model":
        window.chat_view.set_model_data(result)
    elif action in {"login", "characters", "capsize_signin", "capsize_unlock",
                    "create_random"}:
        _show_roster_result(window, action, result)
    elif action == "open_character":
        window._show_thread(result)
    elif action in {"send_message", "reload_thread", "delete_message"}:
        _show_chat_result(window, action, result)
    elif action == "sign_out":
        _show_signed_out(window)
    elif action.startswith("key_") or action == "password_recovery":
        _show_recovery_result(window, action, result)
    elif window._account_dialog:
        window._handle_account_result(action, result)


def _show_roster_result(window, action: str, result: Any) -> None:
    if is_locked(result):
        window._last_roster_ids = None
        window._last_thread_ids = None
    elif action == "characters":
        # Timer poll or manual refresh: skip the repaint (and the
        # model reload) when the roster IDs are unchanged. Anything
        # unrecognised counts as changed and refetches by full load.
        if not roster_changed(
            getattr(window, "_last_roster_ids", None), result
        ):
            window.character_view.set_busy(False)
            return
        window._last_roster_ids = roster_ids(result)
    else:
        window._last_roster_ids = roster_ids(result)
    window._show_roster(result)
    if window.pages.currentWidget() is not window.unlock_view:
        window._load_models()
    if action == "capsize_unlock" and window._account_dialog:
        window._start("identity_status", {})


def _show_chat_result(window, action: str, result: dict[str, Any]) -> None:
    if action == "send_message" and result.get("cancelled"):
        window.chat_view.set_thinking(False)
        window.chat_view.set_busy(False)
        window._refresh_history()
        return
    history = result.get("history", result)
    if action == "reload_thread" and not thread_changed(
        getattr(window, "_last_thread_ids", None), history
    ):
        # Timer poll with no new messages: leave the transcript alone.
        window.chat_view.set_busy(False)
        return
    window._last_thread_ids = thread_message_ids(history)
    if action == "send_message":
        window.chat_view.accept_send(history)
    else:
        window.chat_view.set_history(history)
    window.chat_view.set_busy(False)
    if action == "send_message":
        session = result.get("session", {})
        window._conversation_id = session.get("conversation_id")


def _show_signed_out(window) -> None:
    window._model_load_pending = False
    window._last_roster_ids = None
    window._last_thread_ids = None
    window.character_view.set_busy(False)
    window.chat_view.clear_chat()
    window.login_view.status.setText("Signed out.")
    window.header_character.setText("UwUchat")
    window.pages.setCurrentWidget(window.login_view)


def _show_recovery_result(window, action: str, result: dict[str, Any]) -> None:
    if window._recovery_dialog:
        window._recovery_dialog.handle_result(action, result)
    result.pop("recovery_key", None)


def apply_error(window, action: str, message: str) -> None:
    """Show one generic operation error without exposing credentials."""
    if action == "load_models":
        window._model_load_pending = False
        window.chat_view.set_model_error("Could not load models.")
    elif action == "select_model":
        window.chat_view.set_model_error(
            "Could not save the model selection."
        )
    elif action == "login":
        _login_error(window, message)
    elif action == "characters":
        _characters_error(window, message)
    elif action == "create_random":
        window.character_view.show_error(message)
    elif action == "open_character":
        _open_error(window, message)
    elif action in {"send_message", "reload_thread", "delete_message"}:
        _chat_error(window, action, message)
    elif action == "capsize_signin":
        _capsize_signin_error(window, message)
    elif action == "capsize_unlock":
        _capsize_unlock_error(window, message)
    elif window._account_dialog:
        window._account_dialog.handle_error(message)
    elif window._recovery_dialog:
        window._recovery_dialog.handle_error(message)


def _login_error(window, message: str) -> None:
    window.login_view.set_busy(False)
    window.login_view.show_error(message)


def _characters_error(window, message: str) -> None:
    if window.pages.currentWidget() == window.unlock_view:
        window.unlock_view.show_error("Sign in again or unlock chat history.")
    elif window.pages.currentWidget() == window.login_view:
        window.login_view.set_busy(False)
        window.login_view.status.setText("Sign in to your UwUchat account.")
    else:
        window.character_view.set_busy(False)
        window.character_view.status.setText(message)


def _open_error(window, message: str) -> None:
    window.character_view.set_busy(False)
    window.chat_view.set_busy(False)
    window.chat_view.show_error(message)


def _chat_error(window, action: str, message: str) -> None:
    window.chat_view.set_busy(False)
    window.chat_view.show_error(message)
    if action == "send_message":
        window._refresh_history()


def _capsize_signin_error(window, message: str) -> None:
    window.login_view.set_busy(False)
    window.login_view.show_error(message)


def _capsize_unlock_error(window, message: str) -> None:
    window.unlock_view.set_busy(False)
    window.unlock_view.show_error(message)


__all__ = ["apply_error", "apply_result"]
