"""The shutdown notice: the button's secret URL, the state screens poll, and the setting."""

import asyncio
from typing import Literal

from fastapi import APIRouter, HTTPException, Request

from app.core.local import LocalOptions, LocalPlayer
from app.i18n import translate
from app.services import engines, notice

router = APIRouter(include_in_schema=False)


_background: set[asyncio.Task] = set()


@router.get("/api/button/shutdown")
async def shutdown(request: Request, token: str = "", cancel: bool = False):
    """Called by the power button before the board computer turns off: a plain GET with the
    token, so a microcontroller needs nothing more than one HTTP request. cancel=1 clears it.
    The lights go off as a sign the press was heard (back on if cancelled); the button gets
    its answer without waiting for them."""
    if not notice.valid(token):
        raise HTTPException(403, "Wrong token.")
    notice.announce(not cancel)
    task = asyncio.create_task(request.app.state.runtime.lights_for_shutdown(not cancel))
    _background.add(task)
    task.add_done_callback(_background.discard)
    return notice.status()


def quick_game(request: Request, *, bot: bool) -> LocalOptions:
    """A game started at the board with no phone: 501, single out, one leg, two players or a
    player against an automatic bot of medium strength. Players are guests, so no profile
    counts it; names follow Oche's language."""
    language = request.app.state.ui.config.language
    players = [LocalPlayer(name=translate("Player {0}", language, **{"0": 1}), guest=True)]
    players.append(
        LocalPlayer(name=translate("Bot {0}", language, **{"0": 2}), auto="medium") if bot
        else LocalPlayer(name=translate("Player {0}", language, **{"0": 2}), guest=True)
    )
    return LocalOptions(
        mode="x01", starting_score=501, double_out=False, legs=1, players=players,
        input="manual" if engines.chosen() == engines.MANUAL else "autodarts",
    )


@router.get("/api/button/reset")
async def reset_button(request: Request, token: str = "", press: Literal["short", "long", "very_long"] = "short"):
    """The game button. Without a game, a short press starts a quick game for two players and a
    long press one against a bot. During a game, a short press restarts a game that has not
    started yet, or asks to hold the button to confirm; a long press restarts; a very long press
    ends the game."""
    if not notice.valid(token):
        raise HTTPException(403, "Wrong token.")
    runtime = request.app.state.runtime
    if not runtime.local.active:
        if press == "very_long":
            return {"action": "none", **notice.status()}
        bot = press == "long"
        await runtime.start_local(quick_game(request, bot=bot))
        notice.flash("quick_bot" if bot else "quick_players", 4)
        return {"action": "started", **notice.status()}
    if press == "very_long":
        await runtime.stop_local()
        notice.flash("ended", 4)
        return {"action": "ended", **notice.status()}
    if press == "short" and runtime.local_started():
        notice.flash("confirm_restart", notice.CONFIRM_SECONDS)
        return {"action": "confirm", **notice.status()}
    await runtime.restart_local()
    notice.flash("restarted", 4)
    return {"action": "restarted", **notice.status()}


@router.get("/api/button/end")
async def end_button(request: Request, token: str = ""):
    """Ends the game in progress at once, for a button that only quits."""
    if not notice.valid(token):
        raise HTTPException(403, "Wrong token.")
    runtime = request.app.state.runtime
    if not runtime.local.active:
        return {"action": "none", **notice.status()}
    await runtime.stop_local()
    notice.flash("ended", 4)
    return {"action": "ended", **notice.status()}


@router.get("/api/notice")
async def status():
    return notice.status()


@router.get("/api/shutdown-button")
async def button(request: Request):
    base = str(request.base_url).rstrip("/")
    token = notice.token()
    # Each button has its own path under /api/button/, so more buttons can join later.
    return {"url": f"{base}/api/button/shutdown?token={token}", "game_url": f"{base}/api/button/reset?token={token}&press=",
            "end_url": f"{base}/api/button/end?token={token}"}


@router.post("/api/shutdown-button")
async def renew(request: Request):
    notice.new_token()
    return await button(request)
