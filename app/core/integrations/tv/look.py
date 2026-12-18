"""How the TV screens look: a theme, a dartboard style, the dart heatmap and the fun scenes,
and the name of the place on the kiosk. The owner sets them on the TV view page; an organising
phone can change the look but not the name."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app import config

Theme = Literal["oche", "arena", "mono", "gazette", "blueprint", "pop", "worldcup"]
Board = Literal["look", "classic", "neon", "mono", "blueprint", "gold"]


class TvLook(BaseModel):
    model_config = ConfigDict(extra="forbid")
    theme: Theme = "oche"
    # "look" draws the board in the theme's own colours.
    board: Board = "look"
    # Faint dots where the throwing player's earlier darts landed this game.
    heatmap: bool = True
    # Big animated moments on the TV: 180, a bust, a miss, a won leg.
    scenes: bool = True


def _saved(key: str, default):
    return config.load_config().get("integrations", {}).get("tv", {}).get(key, default)


def _store(key: str, value) -> None:
    settings = config.load_config()
    integrations = dict(settings.get("integrations", {}))
    integrations["tv"] = {**integrations.get("tv", {}), key: value}
    settings["integrations"] = integrations
    config.save_config(settings)


def load() -> TvLook:
    saved = _saved("look", {})
    try:
        return TvLook.model_validate(saved)
    except ValueError:
        return TvLook()


def save(look: TvLook) -> TvLook:
    _store("look", look.model_dump())
    return look


class KioskName(BaseModel):
    """The name of the place, shown large above the kiosk's code. Only the owner sets it."""
    model_config = ConfigDict(extra="forbid")
    name: str = Field("", max_length=40)


def kiosk_name() -> str:
    saved = _saved("kiosk_name", "")
    return saved.strip() if isinstance(saved, str) else ""


def save_kiosk_name(body: KioskName) -> str:
    _store("kiosk_name", body.name.strip())
    return kiosk_name()


def kiosk_matrix() -> bool:
    """Whether the LED matrices scroll the kiosk's join code between games."""
    return _saved("kiosk_matrix", True) is not False


def save_kiosk_matrix(on: bool) -> bool:
    _store("kiosk_matrix", bool(on))
    return kiosk_matrix()
