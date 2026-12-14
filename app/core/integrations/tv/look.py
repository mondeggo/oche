"""How the TV screens look: a theme, a dartboard style, the dart heatmap and the fun scenes.
The owner sets it on the TV view page, and an organising phone can change it too."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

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


def load() -> TvLook:
    saved = config.load_config().get("integrations", {}).get("tv", {}).get("look", {})
    try:
        return TvLook.model_validate(saved)
    except ValueError:
        return TvLook()


def save(look: TvLook) -> TvLook:
    settings = config.load_config()
    integrations = dict(settings.get("integrations", {}))
    integrations["tv"] = {**integrations.get("tv", {}), "look": look.model_dump()}
    settings["integrations"] = integrations
    config.save_config(settings)
    return look
