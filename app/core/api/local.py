"""Local game controls share Oche's origin guards and runtime."""

from fastapi import APIRouter, Request

from app.core.local import LocalCorrection, LocalDart, LocalOptions
from app.services import engines

router = APIRouter(prefix="/api/local")


@router.get("")
async def status(request: Request):
    runtime = request.app.state.runtime
    # Before a game, Play shows whether the chosen vision engine is detecting, as the sidebar does.
    # During one the game's own detector says it, and the page refreshes after every dart:
    # asking the engine then would only delay the dart.
    if not runtime.local.active:
        await runtime.detection.check(engines.process_status())
    async with runtime.local.lock:
        return {**runtime.local_status(), "readiness": runtime.detection.status()}


@router.get("/changes")
async def changes(request: Request, since: int = -1):
    """Answers as soon as the game or the board changes, or after 25 s: pages wait here
    instead of polling, so a dart shows the moment Oche has it."""
    revision = await request.app.state.runtime.local.wait_change(since, 25)
    return {"revision": revision}


@router.get("/live")
async def live(request: Request):
    """The board's darts outside a game; polling keeps the read-only feed open for a practice board."""
    runtime = request.app.state.runtime
    await runtime.detection.check(engines.process_status())
    async with runtime.local.lock:
        runtime.local.monitor()
        return {"board": runtime.local.live, "readiness": runtime.detection.status()}


@router.post("/wake")
async def wake(request: Request):
    """Wake a vision engine in standby, so its cameras are ready by the time a game starts."""
    runtime = request.app.state.runtime
    woke = await runtime.wake_board_engine()
    await runtime.detection.check(engines.process_status())
    return {"woke": woke, "readiness": runtime.detection.status()}


@router.post("/start")
async def start(options: LocalOptions, request: Request):
    return await request.app.state.runtime.start_local(options)


@router.post("/stop")
async def stop(request: Request):
    return await request.app.state.runtime.stop_local()


@router.post("/throw")
async def throw(dart: LocalDart, request: Request):
    local = request.app.state.runtime.local
    async with local.lock:
        local.throw(dart.segment(), coords=dart.coordinates())
        return request.app.state.runtime.local_status()


@router.post("/correct")
async def correct(correction: LocalCorrection, request: Request):
    """Put a dart of the current visit right, or add one detection missed."""
    runtime = request.app.state.runtime
    async with runtime.local.lock:
        forward = runtime.local.correct(correction)
        result = runtime.local_status()
    # Outside the lock: the engine may take a moment to answer.
    if forward:
        await runtime.correct_engine_dart(*forward)
    return result


@router.post("/undo")
async def undo(request: Request):
    local = request.app.state.runtime.local
    async with local.lock:
        local.undo()
        return request.app.state.runtime.local_status()


@router.post("/next")
async def next_turn(request: Request):
    local = request.app.state.runtime.local
    async with local.lock:
        local.next_turn()
        return request.app.state.runtime.local_status()


@router.post("/football/confirm")
async def confirm_football(dart: LocalDart, request: Request):
    local = request.app.state.runtime.local
    async with local.lock:
        local.confirm_football(dart)
        return request.app.state.runtime.local_status()
