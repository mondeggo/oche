"""A shutdown notice for every open screen: a button wired to an ESP32 calls a secret URL
before the board computer powers off, and the screens say that Oche is shutting down."""

import json
import secrets
import time

from app import config

# The notice goes away by itself if the computer does not shut down after all.
SECONDS = 10 * 60

_state = {"since": None}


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
    return {"shutdown": since is not None, "since": since}
