"""Public access: guests reach Oche from the internet through a tunnel, such as Cloudflare's.

A home page on its own domain (say example.com) takes the TV's 4-digit code: the first digit picks
the game, so the home page knows to send darts codes to Oche at its public address (say
darts.example.com). A request from the internet reaches only what integrations `expose`, such as
joining with the code and the organiser's pages; everything else is local only, even with
the access PIN."""

import re

from pydantic import BaseModel, ConfigDict, field_validator
from starlette.requests import HTTPConnection

from app import config

HOST = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")


def _host(value: str) -> str:
    """A bare host name: a pasted address loses its scheme, path and trailing dot."""
    value = value.strip().lower()
    value = re.sub(r"^[a-z]+://", "", value).split("/", 1)[0].rstrip(".")
    if value and not HOST.match(value):
        raise ValueError("Enter a domain name, such as example.com.")
    return value


class PublicAccess(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # The home page guests open and type the code on; empty keeps the kiosk on the local network.
    home: str = ""
    # Oche's own address through the tunnel, which the home page sends darts codes to.
    host: str = ""
    # The first digit of the TV's code, which tells the home page the game is darts.
    digit: str = "1"

    @field_validator("home", "host")
    @classmethod
    def _domain(cls, value: str) -> str:
        return _host(value)

    @field_validator("digit")
    @classmethod
    def _digit(cls, value: str) -> str:
        if not re.fullmatch(r"[0-9]", value.strip()):
            raise ValueError("The game number is one digit.")
        return value.strip()


def load() -> PublicAccess:
    try:
        return PublicAccess.model_validate(config.load_config().get("public", {}))
    except ValueError:
        return PublicAccess()


def save(value: PublicAccess) -> PublicAccess:
    settings = config.load_config()
    settings["public"] = value.model_dump()
    config.save_config(settings)
    return value


def enabled() -> bool:
    saved = load()
    return bool(saved.home and saved.host)


def from_internet(connection: HTTPConnection) -> bool:
    """Whether a request came through the tunnel. Cloudflare marks every request it forwards,
    and any request for the public address counts too, whichever tunnel carried it."""
    if "cf-connecting-ip" in connection.headers:
        return True
    host = load().host
    return bool(host) and (connection.url.hostname or "").lower() == host


def scheme(connection: HTTPConnection) -> str:
    """The scheme the browser used. A tunnel ends HTTPS and reaches Oche over plain HTTP, so a
    page at https://<public host> would otherwise look like another origin than Oche itself."""
    forwarded = connection.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    if from_internet(connection) and forwarded in {"http", "https"}:
        return forwarded
    return connection.url.scheme


def client(connection: HTTPConnection) -> str:
    """Who is asking: the guest's own address through Cloudflare, else the direct peer."""
    forwarded = connection.headers.get("cf-connecting-ip", "")
    return forwarded or (connection.client.host if connection.client else "")


# The home page joins with a POST of the code to the game's /j, from its own origin.
JOIN = "/j"


def joins_from_home(connection: HTTPConnection, method: str) -> bool:
    """The one change another site may ask for: joining, from the configured home page."""
    saved = load()
    return (method == "POST" and connection.url.path == JOIN and bool(saved.home and saved.host)
            and connection.headers.get("origin") == f"https://{saved.home}")
