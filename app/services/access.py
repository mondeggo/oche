"""An optional access PIN. Without one, everyone on the network is the owner, as before.
With one, other devices reach only what integrations admit, such as the TV and the kiosk,
until they enter the PIN on /login. The PIN lives in access.json, apart from settings.

A request from the internet never counts as the owner, PIN or not: it reaches only static
files and what integrations expose (see app/services/public.py)."""

import hashlib
import hmac
import json
import secrets
import time
from urllib.parse import quote

from starlette.requests import HTTPConnection
from starlette.responses import JSONResponse, RedirectResponse

from app import config
from app.core.integrations import registry
from app.services import public

COOKIE = "oche_owner"
SESSION_DAYS = 30
ITERATIONS = 200_000
ATTEMPTS, LOCKOUT_SECONDS = 5, 30
# Pages and files anyone may load: the PIN form itself and what every page needs.
PUBLIC = ("/static/", "/login", "/healthz", "/favicon.ico", "/api/notice")

_cache: dict = {}
_failures: dict[str, tuple[int, float]] = {}


def _path():
    return config.CONFIG_FILE.with_name("access.json")


def _load() -> dict:
    path = _path()
    if _cache.get("path") != path:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        _cache.update(path=path, data=data)
    return _cache["data"]


def _save(data: dict) -> None:
    path = _path()
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data), encoding="utf-8")
    temporary.chmod(0o600)
    temporary.replace(path)
    _cache.update(path=path, data=data)


def _hash(pin: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt), ITERATIONS).hex()


def enabled() -> bool:
    return bool(_load().get("hash"))


def set_pin(pin: str | None) -> None:
    """A new PIN, or none, also signs every device out."""
    if pin is None:
        _save({})
        return
    if not (pin.isdigit() and 4 <= len(pin) <= 12):
        raise ValueError("Use a PIN of 4 to 12 digits.")
    salt = secrets.token_hex(16)
    _save({"salt": salt, "hash": _hash(pin, salt), "secret": secrets.token_hex(32)})


def check_pin(pin: str, client: str) -> bool:
    """Compares in constant time; five wrong PINs lock this device out for 30 seconds."""
    count, until = _failures.get(client, (0, 0.0))
    if until > time.monotonic():
        raise PermissionError("Too many attempts. Wait 30 seconds and try again.")
    data = _load()
    if data.get("hash") and hmac.compare_digest(_hash(pin, data["salt"]), data["hash"]):
        _failures.pop(client, None)
        return True
    count += 1
    _failures[client] = (0, time.monotonic() + LOCKOUT_SECONDS) if count >= ATTEMPTS else (count, 0.0)
    return False


def _sign(expires: int) -> str:
    return hmac.new(bytes.fromhex(_load()["secret"]), str(expires).encode(), hashlib.sha256).hexdigest()


def session_cookie() -> tuple[str, int]:
    expires = int(time.time()) + SESSION_DAYS * 86400
    return f"{expires}.{_sign(expires)}", SESSION_DAYS * 86400


def owner(connection: HTTPConnection) -> bool:
    if not enabled():
        return True
    value = connection.cookies.get(COOKIE, "")
    expires, _, signature = value.partition(".")
    if not expires.isdigit() or int(expires) < time.time():
        return False
    return hmac.compare_digest(signature, _sign(int(expires)))


def admitted(connection: HTTPConnection, method: str) -> bool:
    path = connection.url.path
    if path.startswith(PUBLIC) or (method == "POST" and path == "/login"):
        return True
    # The power button has no PIN; its URL carries its own token, which the route checks.
    if path.startswith("/api/button/") and method == "GET":
        return True
    return any(admit(connection, method) for integration in registry.integrations()
               if integration.admits and integration.enabled for admit in integration.admits)


# What a request from the internet may load besides what integrations expose.
INTERNET = ("/static/", "/favicon.ico")


def exposed(connection: HTTPConnection, method: str) -> bool:
    path = connection.url.path
    if path.startswith(INTERNET) or (path == "/api/notice" and method == "GET"):
        return True
    return any(expose(connection, method) for integration in registry.integrations()
               if integration.exposes and integration.enabled for expose in integration.exposes)


class AccessMiddleware:
    """Checks HTTP requests and WebSockets alike, so terminals and event streams need the PIN too."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket"):
            return await self.app(scope, receive, send)
        connection = HTTPConnection(scope)
        method = scope.get("method", "GET")
        if public.from_internet(connection):
            if scope["type"] == "http" and exposed(connection, method):
                return await self.app(scope, receive, send)
            if scope["type"] == "websocket":
                return await send({"type": "websocket.close", "code": 4404})
            # The rest is local only and stays out of sight: the address itself leads to joining.
            if connection.url.path == "/" and method in {"GET", "HEAD"}:
                response = RedirectResponse("/j", status_code=303)
            else:
                response = JSONResponse({"detail": "Not Found"}, status_code=404)
            return await response(scope, receive, send)
        if owner(connection) or (scope["type"] == "http" and admitted(connection, method)):
            return await self.app(scope, receive, send)
        if scope["type"] == "websocket":
            return await send({"type": "websocket.close", "code": 4401})
        path = connection.url.path
        if method in {"GET", "HEAD"} and not path.startswith("/api/"):
            target = path + (f"?{connection.url.query}" if connection.url.query else "")
            response = RedirectResponse(f"/login?next={quote(target)}", status_code=303)
        else:
            response = JSONResponse({"detail": "Enter the access PIN on this device first."}, status_code=401)
        await response(scope, receive, send)
