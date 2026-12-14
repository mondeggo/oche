"""Self-service play: the kiosk TV shows a join code, one phone organises the games and can
invite co-organisers. The session ends when an organiser or the owner ends it, or after a
quiet spell, and the TV then shows a fresh code."""

import ipaddress
import secrets
import socket
import time

from fastapi import Request
from fastapi.responses import JSONResponse

from app.services import access

COOKIE = "oche_guest"
IDLE_SECONDS = 20 * 60
# Organisers run games and tournaments; everything else stays with the owner.
GUEST_WRITES = ("/api/local/", "/api/tournament", "/api/tv/session/", "/api/tv/look", "/api/players")


def _join_code() -> str:
    return f"{secrets.randbelow(10_000):04d}"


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

    def _expire(self) -> None:
        if self.organisers and self.clock() - self.seen > IDLE_SECONDS:
            self.reset()

    def claim(self, code: str) -> str | None:
        self._expire()
        if (code == self.join and not self.organisers) or (code == self.invite and self.organisers):
            token = secrets.token_urlsafe(24)
            self.organisers.add(token)
            self.seen = self.clock()
            return token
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
    """The address phones should open: the TV's own address, unless it is this device only."""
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
READS = ("/api/local", "/api/local/live", "/api/engines", "/api/tv/session", "/api/tv/look", "/api/tournament", "/api/ui")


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
