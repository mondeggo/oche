"""Notices for every open screen, driven by physical buttons (an ESP32, for example).

A power button calls a secret URL before the board computer powers off, and the screens
say that Oche is shutting down. A game button restarts or ends the game; the screens show a
short message, or ask to hold the button to confirm. Both buttons share one secret token."""

import json
import secrets
import time

from app import config

# The notice goes away by itself if the computer does not shut down after all.
SECONDS = 10 * 60

# A game button's question waits this long for the long press that confirms it.
CONFIRM_SECONDS = 10

_state = {"since": None, "message": None}


def _path():
    return config.CONFIG_FILE.with_name("shutdown.json")


def token() -> str:
    """The secret in the button's URL, created the first time it is needed."""
    try:
        value = json.loads(_path().read_text(encoding="utf-8")).get("token")
        if value:
            return value
    except (OSError, ValueError):
        pass
    return new_token()


def new_token() -> str:
    value = secrets.token_urlsafe(18)
    path = _path()
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps({"token": value}), encoding="utf-8")
    temporary.chmod(0o600)
    temporary.replace(path)
    return value


def valid(value: str) -> bool:
    return bool(value) and secrets.compare_digest(value, token())


def announce(on: bool) -> None:
    _state["since"] = time.time() if on else None


def status() -> dict:
    since = _state["since"]
    if since and time.time() - since > SECONDS:
        _state["since"] = since = None
    message = _state["message"]
    if message and message["until"] <= time.time():
        _state["message"] = message = None
    return {"shutdown": since is not None, "since": since,
            "message": message and {**message, "remaining": round(message["until"] - time.time(), 1)}}


def flash(kind: str, seconds: float, **values) -> None:
    """A short message on every screen, such as "Game restarted" or a question to confirm."""
    _state["message"] = {"kind": kind, "values": values, "until": time.time() + seconds, "id": secrets.token_hex(4)}


def asking(kind: str) -> bool:
    message = _state["message"]
    return bool(message and message["kind"] == kind and message["until"] > time.time())


def clear_message() -> None:
    _state["message"] = None
