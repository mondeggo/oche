"""The shutdown notice: the button's secret URL, the state screens poll, and the setting."""

from fastapi import APIRouter, HTTPException, Request

from app.services import notice

router = APIRouter(include_in_schema=False)


@router.get("/api/shutdown")
async def shutdown(token: str = "", cancel: bool = False):
    """Called by the power button before the board computer turns off: a plain GET with the
    token, so a microcontroller needs nothing more than one HTTP request. cancel=1 clears it."""
    if not notice.valid(token):
        raise HTTPException(403, "Wrong token.")
    notice.announce(not cancel)
    return notice.status()


@router.get("/api/notice")
async def status():
    return notice.status()


@router.get("/api/shutdown-button")
async def button(request: Request):
    base = str(request.base_url).rstrip("/")
    return {"url": f"{base}/api/shutdown?token={notice.token()}"}


@router.post("/api/shutdown-button")
async def renew(request: Request):
    notice.new_token()
    return await button(request)
