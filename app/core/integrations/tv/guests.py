"""Self-service play: the kiosk TV shows a join code, one phone organises the games and can
invite co-organisers. The session ends when an organiser or the owner ends it, or after a
quiet spell, and the TV then shows a fresh code."""

import ipaddress
import secrets
import socket
import time

from fastapi import Request
from fastapi.responses import JSONResponse

from app.services import access, public

COOKIE = "oche_guest"
IDLE_SECONDS = 20 * 60
# Five wrong codes keep a phone waiting a minute; twenty in all give the TV a new code, so the
# code's 1,000 choices cannot be tried one after another from the internet.
ATTEMPTS, LOCKOUT_SECONDS, RENEW_AFTER = 5, 60, 20
# Organisers run games and tournaments; everything else stays with the owner.
GUEST_WRITES = ("/api/local/", "/api/tournament", "/api/tv/session/", "/api/tv/look", "/api/players")


def _join_code() -> str:
    """Four digits: the game's digit, which the public home page routes by, then three."""
    return f"{public.load().digit}{secrets.randbelow(1000):03d}"


class GuestSessions:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.reset()

    def reset(self) -> None:
        # The join code works only until someone organises; the invite link adds co-organisers.
        self.join = _join_code()
        self.invite = secrets.token_urlsafe(9)
        self.organisers: set[str] = set()
        self.seen = self.clock()
        self.failures: dict[str, tuple[int, float]] = {}
        self.wrong = 0

    def _expire(self) -> None:
        if self.organisers and self.clock() - self.seen > IDLE_SECONDS:
            self.reset()
        elif not self.organisers and not self.join.startswith(public.load().digit):
            # The owner chose another game number: the TV shows a code that starts with it.
            self.join = _join_code()

    def claim(self, code: str, client: str = "") -> str | None:
        self._expire()
        count, until = self.failures.get(client, (0, 0.0))
        if until > self.clock():
            raise PermissionError("Too many wrong codes. Wait a minute and try again.")
        if (code == self.join and not self.organisers) or (code == self.invite and self.organisers):
            token = secrets.token_urlsafe(24)
            self.organisers.add(token)
            self.seen = self.clock()
            self.failures.pop(client, None)
            return token
        count += 1
        self.failures[client] = (0, self.clock() + LOCKOUT_SECONDS) if count >= ATTEMPTS else (count, 0.0)
        self.wrong += 1
        if self.wrong >= RENEW_AFTER and not self.organisers:
            self.join, self.wrong = _join_code(), 0
        return None

    def organiser(self, token: str | None) -> bool:
        self._expire()
        if token and token in self.organisers:
            self.seen = self.clock()
            return True
        return False

    def status(self) -> dict:
        self._expire()
        return {"code": None if self.organisers else self.join, "organisers": len(self.organisers)}


sessions = GuestSessions()


def lan_address() -> str | None:
    """This device's address on the local network, for a TV that opened Oche as localhost."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            # No packet is sent; the route chooses the outgoing interface.
            probe.connect(("10.254.254.254", 1))
            return probe.getsockname()[0]
    except OSError:
        return None


def public_base(request: Request) -> str:
    """The address phones should open: the TV's own address, unless it is this device only,
    or the public address for a phone that came from the internet."""
    if public.from_internet(request) and (reach := public.load().host):
        return f"https://{reach}"
    host = request.url.hostname or ""
    try:
        loopback = host == "localhost" or ipaddress.ip_address(host).is_loopback
    except ValueError:
        loopback = False
    if loopback and (address := lan_address()):
        port = request.url.port
        default = {"http": 80, "https": 443}.get(request.url.scheme)
        return f"{request.url.scheme}://{address}{f':{port}' if port and port != default else ''}"
    return str(request.base_url).rstrip("/")


# Without the access PIN, a device reaches the TV screens, joining and the organiser's pages.
PAGES = ("/tv", "/tv/kiosk", "/j", "/tv/guest", "/tv/guest/tournament", "/tv/guest/players")
READS = ("/api/local", "/api/local/changes", "/api/local/live", "/api/engines", "/api/tv/session", "/api/tv/look", "/api/tournament", "/api/ui")


def admit(connection, method: str) -> bool:
    path = connection.url.path
    if method in {"GET", "HEAD"}:
        return path in PAGES or path in READS or path.startswith(("/j/", "/api/tournament/history", "/api/players"))
    if method == "POST" and path == "/j":
        return True
    # Guests add players but only the owner forgets one.
    if path.startswith("/api/players") and method != "POST":
        return False
    return path.startswith(GUEST_WRITES) and sessions.organiser(connection.cookies.get(COOKIE))


# From the internet: joining with the code, then the organiser's pages and what they use.
# The TV screens and the owner's pages stay on the local network.
JOIN = "/j"
GUEST_PAGES = ("/tv/guest", "/tv/guest/tournament", "/tv/guest/players")


def expose(connection, method: str) -> bool:
    path = connection.url.path
    if path == JOIN or path.startswith(JOIN + "/"):
        return method in {"GET", "HEAD"} or (method == "POST" and path == JOIN)
    if not sessions.organiser(connection.cookies.get(COOKIE)):
        return False
    if method in {"GET", "HEAD"}:
        return path in GUEST_PAGES or path in READS or path.startswith(("/api/tournament/history", "/api/players"))
    if path.startswith("/api/players") and method != "POST":
        return False
    return path.startswith(GUEST_WRITES)


def guard(request: Request):
    """An organiser's phone changes games and tournaments only, never Oche's own settings,
    until it signs in with the access PIN."""
    if request.method in {"GET", "HEAD", "OPTIONS"} or not sessions.organiser(request.cookies.get(COOKIE)):
        return None
    forgetting = request.url.path.startswith("/api/players") and request.method != "POST"
    if (request.url.path.startswith(GUEST_WRITES) and not forgetting) or request.url.path in {"/j", "/login"}:
        return None
    if access.enabled() and access.owner(request):
        return None
    return JSONResponse({"detail": "Organisers can run games and tournaments only."}, status_code=403)
