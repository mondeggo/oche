"""The shutdown notice: the button's secret URL, the state screens poll, and the setting."""

from typing import Literal

from fastapi import APIRouter, HTTPException, Request

from app.services import notice

router = APIRouter(include_in_schema=False)


@router.get("/api/button/shutdown")
@router.get("/api/shutdown")  # The address 0.5.0 gave; kept so configured buttons keep working.
async def shutdown(token: str = "", cancel: bool = False):
    """Called by the power button before the board computer turns off: a plain GET with the
    token, so a microcontroller needs nothing more than one HTTP request. cancel=1 clears it."""
    if not notice.valid(token):
        raise HTTPException(403, "Wrong token.")
    notice.announce(not cancel)
    return notice.status()


@router.get("/api/button/reset")
async def reset_button(request: Request, token: str = "", press: Literal["short", "long", "very_long"] = "short"):
    """The game button: a short press restarts a game that has not started yet, or asks to hold
    the button to confirm; a long press restarts; a very long press ends the game."""
    if not notice.valid(token):
        raise HTTPException(403, "Wrong token.")
    runtime = request.app.state.runtime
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


@router.get("/api/notice")
async def status():
    return notice.status()


@router.get("/api/shutdown-button")
async def button(request: Request):
    base = str(request.base_url).rstrip("/")
    token = notice.token()
    # Each button has its own path under /api/button/, so more buttons can join later.
    return {"url": f"{base}/api/button/shutdown?token={token}", "game_url": f"{base}/api/button/reset?token={token}&press="}


@router.post("/api/shutdown-button")
async def renew(request: Request):
    notice.new_token()
    return await button(request)
