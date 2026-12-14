"""Player profiles: the list to pick from, a new name, one player's statistics, forgetting one."""

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/players")


class NewPlayer(BaseModel):
    name: str = Field(min_length=1, max_length=60)


@router.get("")
async def listing(request: Request):
    runtime = request.app.state.runtime
    async with runtime.local.lock:
        return {"players": runtime.local.players.listing()}


@router.post("")
async def create(body: NewPlayer, request: Request):
    runtime = request.app.state.runtime
    async with runtime.local.lock:
        profile = runtime.local.players.create(body.name)
        return runtime.local.players.summary(profile)


@router.get("/{profile_id}")
async def detail(profile_id: str, request: Request):
    runtime = request.app.state.runtime
    async with runtime.local.lock:
        return runtime.local.players.detail(profile_id)


@router.delete("/{profile_id}")
async def forget(profile_id: str, request: Request):
    runtime = request.app.state.runtime
    async with runtime.local.lock:
        runtime.local.players.forget(profile_id)
        return {"players": runtime.local.players.listing()}
