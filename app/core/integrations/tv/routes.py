"""The TV, remote and kiosk pages reuse Play's page and scripts in a display without the sidebar.
An organiser's phone gets its own Play and tournament pages after joining with the kiosk's code."""

import re

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel

from app.core.integrations import registry
from app.services import engines, public
from app.templating import templates

from . import look
from .guests import COOKIE, public_base, sessions

pages = APIRouter(include_in_schema=False)
api = APIRouter(prefix="/api/tv")
STATIC = "/static/integrations/tv"
GUEST_PLAY, GUEST_TOURNAMENT, GUEST_PLAYERS = "/tv/guest", "/tv/guest/tournament", "/tv/guest/players"


def require_enabled() -> None:
    # Switched off, the integration adds no pages.
    if not registry.enabled("tv"):
        raise HTTPException(404)


def play(request: Request, display: str, sections=(), scripts=(), extra_styles=(), **context):
    require_enabled()
    return templates.TemplateResponse(request=request, name="local.html", context={
        "active_nav": "local",
        "vision_engines": engines.status(),
        "display": display,
        "bare": True,
        "page_styles": [f"{STATIC}/tv.css", *extra_styles],
        # Sections fill the time between games, such as the TV's practice board.
        "page_sections": list(sections),
        "page_scripts": [f"{STATIC}/{name}" for name in scripts],
        **context,
    })


def organiser(request: Request) -> bool:
    return sessions.organiser(request.cookies.get(COOKIE))


def join_page(request: Request, error: str = "", status_code: int = 200, code: str = ""):
    require_enabled()
    return templates.TemplateResponse(request=request, name="tv/join.html", status_code=status_code,
                                      context={"bare": True, "error": error, "code": code})


# The TV screens: the practice board between games, then the look, heatmap and scenes.
SCREEN_SCRIPTS = ["tv.js", "look.js", "scenes.js", "tournament.js"]
SCREEN_STYLES = [f"{STATIC}/looks.css"]


@pages.get("/tv")
async def tv(request: Request):
    """Read-only: whatever game is on, or a practice board between games."""
    return play(request, "tv", ["tv/practice.html", "tv/tournament.html", "tv/scene.html"], SCREEN_SCRIPTS,
                extra_styles=SCREEN_STYLES)


@pages.get("/tv/remote")
async def remote(request: Request):
    """Play for a phone or tablet: choose and run games while the TV shows them."""
    return play(request, "remote")


@pages.get("/tv/kiosk")
async def kiosk(request: Request):
    """The TV for guests: between games it shows a code to scan, beside the practice board."""
    return play(request, "tv", ["tv/kiosk.html", "tv/practice.html", "tv/tournament.html", "tv/scene.html"],
                [*SCREEN_SCRIPTS, "kiosk.js"],
                extra_styles=SCREEN_STYLES, kiosk_name=look.kiosk_name())


@pages.get("/j")
async def join(request: Request, code: str = ""):
    """Typing the TV's code works as well as scanning it."""
    if organiser(request):
        return RedirectResponse(GUEST_PLAY, status_code=303)
    code = re.sub(r"\s", "", code)
    return join_page(request, code=code)


@pages.get("/j/{code}")
async def join_link(code: str, request: Request):
    """The scanned link asks before joining: link previews must not take the session."""
    if organiser(request):
        return RedirectResponse(GUEST_PLAY, status_code=303)
    return join_page(request, code=code)


@pages.post("/j")
async def join_code(request: Request, code: str = Form("")):
    """The join page's button: the first phone organises, invited phones join it."""
    require_enabled()
    code = re.sub(r"\s", "", code)
    if organiser(request):
        return RedirectResponse(GUEST_PLAY, status_code=303)
    try:
        token = sessions.claim(code, public.client(request))
    except PermissionError as cause:
        return join_page(request, str(cause), 429, code)
    if token is None:
        message = ("Someone is already organising. Ask them to invite you from their phone."
                   if sessions.status()["organisers"] else "This code is not valid. Check the code on the TV.")
        return join_page(request, message, 404, code)
    response = RedirectResponse(GUEST_PLAY, status_code=303)
    response.set_cookie(COOKIE, token, max_age=24 * 3600, httponly=True, samesite="lax",
                        secure=request.url.scheme == "https" or public.from_internet(request))
    return response


@pages.get(GUEST_PLAY)
async def guest_play(request: Request):
    """The organiser's Play: games, players and options, with invite and end buttons."""
    if not organiser(request):
        return join_page(request, "This session has ended. Scan the code on the TV to play again.")
    return play(request, "guest", ["tv/guest.html"], ["guest.js"], tournament_href=GUEST_TOURNAMENT,
                players_href=GUEST_PLAYERS)


@pages.get(GUEST_TOURNAMENT)
async def guest_tournament(request: Request):
    require_enabled()
    if not organiser(request):
        return RedirectResponse("/j", status_code=303)
    return templates.TemplateResponse(request=request, name="tournament.html", context={
        "active_nav": "local", "bare": True, "display": "guest",
        "play_href": GUEST_PLAY, "tournament_href": GUEST_TOURNAMENT,
        "page_styles": [f"{STATIC}/tv.css"],
    })


@pages.get(GUEST_PLAYERS)
async def guest_players(request: Request):
    """Players and their statistics for the organiser, without forgetting anyone."""
    require_enabled()
    if not organiser(request):
        return RedirectResponse("/j", status_code=303)
    return templates.TemplateResponse(request=request, name="players.html", context={
        "active_nav": "local", "bare": True, "display": "guest", "play_href": GUEST_PLAY,
        "page_styles": [f"{STATIC}/tv.css"],
    })


@pages.get("/integrations/tv")
async def manage(request: Request):
    return templates.TemplateResponse(request=request, name="tv/manage.html", context={"active_nav": "tv"})


@api.get("/session")
async def session(request: Request):
    """The kiosk's join code, and for an organiser the link that invites a co-organiser."""
    require_enabled()
    base = public_base(request)
    status = sessions.status()
    role = "organiser" if organiser(request) else "ended" if request.cookies.get(COOKIE) else "owner"
    reach = public.load()
    # With public access the code is typed on the home page, from any network.
    home = f"https://{reach.home}" if public.enabled() else ""
    result = {
        **status,
        "role": role,
        "name": look.kiosk_name(),
        "matrix": look.kiosk_matrix(),
        "join_page": home or f"{base}/j",
        "join_url": None if not status["code"] else f"{home}/start?code={status['code']}" if home else f"{base}/j/{status['code']}",
    }
    if role == "organiser":
        result["invite_url"] = f"{f'https://{reach.host}' if home else base}/j/{sessions.invite}"
    return result


@api.post("/session/end")
async def end(request: Request):
    """An organiser or the owner ends the session; the kiosk then shows a new code."""
    require_enabled()
    # A phone whose session already ended only forgets it.
    if organiser(request) or not request.cookies.get(COOKIE):
        sessions.reset()
    response = JSONResponse({"ended": True})
    response.delete_cookie(COOKIE)
    return response


@api.put("/kiosk")
async def set_kiosk_name(body: look.KioskName):
    """The owner names the place; organising phones cannot change it."""
    require_enabled()
    return {"name": look.save_kiosk_name(body)}


class KioskMatrix(BaseModel):
    enabled: bool


@api.put("/kiosk/matrix")
async def set_kiosk_matrix(body: KioskMatrix):
    """The owner chooses whether the LED matrices scroll the join code between games."""
    require_enabled()
    return {"matrix": look.save_kiosk_matrix(body.enabled)}


@api.get("/look")
async def get_look():
    require_enabled()
    return look.load().model_dump()


@api.put("/look")
async def set_look(body: look.TvLook):
    """The owner on the TV view page, or an organising phone, changes how the TV looks."""
    require_enabled()
    return look.save(body).model_dump()
