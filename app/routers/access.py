"""The access PIN: a sign-in page for devices that do not have it yet, and its setting."""

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, ValidationError

from app.services import access, public
from app.templating import templates

router = APIRouter(include_in_schema=False)


def _local(target: str) -> str:
    # Only this site's own pages, never another host.
    return target if target.startswith("/") and not target.startswith("//") and "\\" not in target else "/local"


def _signed_in(response, request: Request):
    value, age = access.session_cookie()
    response.set_cookie(access.COOKIE, value, max_age=age, httponly=True, samesite="lax",
                        secure=request.url.scheme == "https")
    return response


@router.get("/login")
async def login_page(request: Request, next: str = "/local"):
    if not access.enabled() or access.owner(request):
        return RedirectResponse(_local(next), status_code=303)
    return templates.TemplateResponse(request=request, name="login.html",
                                      context={"bare": True, "next": _local(next), "error": ""})


@router.post("/login")
async def login(request: Request, pin: str = Form(""), next: str = Form("/local")):
    target = _local(next)
    try:
        correct = access.check_pin(pin.strip(), request.client.host if request.client else "")
        error = "" if correct else "Wrong PIN. Try again."
    except PermissionError as cause:
        correct, error = False, str(cause)
    if correct:
        return _signed_in(RedirectResponse(target, status_code=303), request)
    return templates.TemplateResponse(request=request, name="login.html", status_code=401,
                                      context={"bare": True, "next": target, "error": error})


class Pin(BaseModel):
    pin: str


@router.get("/api/access")
async def status():
    return {"enabled": access.enabled()}


@router.put("/api/access")
async def set_pin(body: Pin, request: Request):
    """Only the owner reaches this; this device stays signed in with the new PIN."""
    try:
        access.set_pin(body.pin.strip())
    except ValueError as cause:
        raise HTTPException(422, str(cause)) from cause
    return _signed_in(JSONResponse({"enabled": True}), request)


@router.delete("/api/access")
async def remove_pin():
    access.set_pin(None)
    return {"enabled": False}



class Public(BaseModel):
    home: str = ""
    host: str = ""
    digit: str = "1"


@router.get("/api/public")
async def public_status():
    return public.load().model_dump()


@router.put("/api/public")
async def set_public(body: Public):
    """Only the owner on the local network reaches this: the internet never gets settings."""
    try:
        value = public.PublicAccess(**body.model_dump())
    except ValidationError as cause:
        raise HTTPException(422, cause.errors()[0]["msg"].removeprefix("Value error, ")) from cause
    if bool(value.home) != bool(value.host):
        raise HTTPException(422, "Enter both addresses, or neither.")
    return public.save(value).model_dump()
