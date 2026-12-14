"""TV view: a full-screen display that follows every local game, a remote for a phone or tablet,
and a self-service kiosk whose join code lets a guest's phone organise games."""

from pathlib import Path

from app.core.integrations.registry import Integration, Page, register

from .guests import admit, expose, guard
from .routes import api, pages

HERE = Path(__file__).parent

integration = register(Integration(
    id="tv",
    name="TV view",
    description="A full-screen game view for a TV, and a remote to run games from a phone or tablet.",
    enabled_by_default=True,
    order=50,
    pages=(Page("tv", "TV view", "/integrations/tv", "tv"),),
    routers=(pages, api),
    guards=(guard,),
    admits=(admit,),
    exposes=(expose,),
    templates=HERE / "templates",
    static=HERE / "static",
))
