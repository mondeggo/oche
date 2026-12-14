"""One Oche application and lifecycle, including the darts runtime."""

import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from app import __version__
from app.config import DATA_DIR, load_config
from app.core.api.http import create_router as create_core_router
from app.core.api.local import router as local_router
from app.core.api.players import router as players_router
from app.core.api.tournaments import router as tournament_router
from app.core.api.ui import UISettings
from app.core.api.ui import router as ui_router
from app.core.api.websocket import router as events_router
from app.core.api.wled2 import router as lighting_router
from app.core.config import Settings
from app.core.errors import ConnectionProblem, safe_error
from app.core.integrations import registry
from app.core.integrations.wled.simulator import DEMO_URL
from app.core.integrations.wled.simulator import create_app as create_demo_app
from app.core.runtime import Runtime
from app.navigation import home_routes
from app.routers import access, config, engines, notice, panels, system, updates
from app.security import same_origin
from app.services import engines as detection_engines
from app.services import public, system_metrics
from app.services.access import AccessMiddleware
from app.services.local_https import LocalHTTPS
from app.services.metrics_history import HistoryConfig, MetricsHistory
from app.services.updates import manager as update_manager
from app.templating import templates

STATIC = Path(__file__).parent / "static"


def create_app(
    settings: Settings | None = None, transport=None, *, manage_services: bool | None = None
) -> FastAPI:
    if manage_services is None:
        manage_services = settings is None
    settings = settings or Settings(data_dir=DATA_DIR / "core")
    demo = create_demo_app()

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        async with httpx.AsyncClient(
            timeout=settings.request_timeout,
            transport=transport,
            mounts={DEMO_URL: httpx.ASGITransport(app=demo)},
            follow_redirects=False,
            trust_env=False,
        ) as http:
            runtime = Runtime(settings, http, application.state.ui)
            application.state.runtime = runtime
            application.state.local_https = LocalHTTPS()
            history = MetricsHistory(HistoryConfig.model_validate(load_config().get("metrics_history", {})))
            application.state.metrics_history = history
            runtime.start()
            history.start()
            rechecks = None
            try:
                if manage_services:
                    await run_in_threadpool(detection_engines.start_on_boot)
                    await application.state.local_https.restore(application)
                    if os.environ.get("OCHE_LAUNCHER") == "1" and os.environ.get("OCHE_UPDATE_FEED"):
                        rechecks = asyncio.create_task(update_manager.recheck_loop())
                yield
            finally:
                try:
                    if rechecks:
                        rechecks.cancel()
                        await asyncio.gather(rechecks, return_exceptions=True)
                    await history.close()
                    await runtime.close()
                finally:
                    if manage_services:
                        try:
                            # Integrations release what they hold, such as camera controls.
                            for integration in registry.integrations():
                                for shutdown in integration.shutdown:
                                    await shutdown()
                        finally:
                            try:
                                await application.state.local_https.close()
                            finally:
                                await run_in_threadpool(detection_engines.stop_all)

    application = FastAPI(title="Oche", version=__version__, lifespan=lifespan, redoc_url=None)
    # Home serves its own pages and the views integrations register.
    routes = home_routes()
    application.state.ui = UISettings(settings)
    guards = [guard for integration in registry.integrations() for guard in integration.guards]

    @application.middleware("http")
    async def browser_guard(request: Request, call_next):
        for guard in guards:
            if (refused := guard(request)) is not None:
                return refused
        if request.method not in {"GET", "HEAD", "OPTIONS"} and not public.joins_from_home(request, request.method):
            origin = request.headers.get("origin")
            if (
                origin is not None
                and not same_origin(origin, public.scheme(request), request.headers.get("host", ""))
            ) or request.headers.get("sec-fetch-site") == "cross-site":
                return JSONResponse({"detail": "Cross-origin changes are not allowed."}, status_code=403)
            if (
                request.url.path.startswith("/api/")
                and request.method in {"POST", "PUT", "PATCH"}
                and not request.headers.get("content-type", "").startswith("application/json")
            ):
                return JSONResponse({"detail": "Use application/json."}, status_code=415)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers.setdefault(
            "Content-Security-Policy", "frame-ancestors 'self'; base-uri 'self'; object-src 'none'"
        )
        if request.url.path.startswith(("/api/", "/updates/", "/system/")):
            response.headers["Cache-Control"] = "no-store"
        elif (
            request.url.path in routes
            or request.url.path in {"/", "/local", "/local/tournament", "/local/players"}
            or request.url.path.startswith("/static/")
        ):
            response.headers["Cache-Control"] = "no-cache"
        return response

    # The access PIN wraps everything, WebSockets included; without a PIN it lets all through.
    application.add_middleware(AccessMiddleware)

    # Integration files first: the general /static mount would otherwise answer them.
    for integration in registry.integrations():
        if integration.static:
            application.mount(
                f"/static/integrations/{integration.id}",
                StaticFiles(directory=integration.static),
                name=f"static-{integration.id}",
            )
    application.mount("/static", StaticFiles(directory=STATIC), name="static")
    application.mount("/demo-wled", demo)
    core_router = create_core_router()
    for router in (
        core_router,
        local_router,
        players_router,
        tournament_router,
        events_router,
        lighting_router,
        ui_router,
        engines.router,
        access.router,
        notice.router,
        config.router,
        panels.router,
        system.router,
        updates.router,
        *(router for integration in registry.integrations() for router in integration.routers),
    ):
        application.include_router(router)

    @application.exception_handler(ConnectionProblem)
    async def connection_error(request: Request, exc: ConnectionProblem):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @application.exception_handler(httpx.HTTPError)
    @application.exception_handler(OSError)
    async def external_error(request: Request, exc: Exception):
        return JSONResponse({"detail": safe_error(exc)}, status_code=502)

    async def index(request: Request):
        if request.url.path == "/integrations/visual-wled":
            return RedirectResponse("/integrations/wled?view=visual", status_code=307)
        return templates.TemplateResponse(
            request=request,
            name="home.html",
            context={
                "core_page": True,
                "home_page": routes[request.url.path],
                "active_nav": "home",
                "full_width": True,
            },
        )

    for path in routes:
        application.add_api_route(path, index, methods=["GET"], include_in_schema=False)

    @application.get("/", include_in_schema=False)
    async def home():
        return RedirectResponse("/local", status_code=307)

    @application.get("/local")
    async def local_game(request: Request):
        return templates.TemplateResponse(
            request=request,
            name="local.html",
            context={"active_nav": "local", "vision_engines": detection_engines.status()},
        )

    @application.get("/local/players")
    async def players(request: Request):
        return templates.TemplateResponse(request=request, name="players.html", context={"active_nav": "local"})

    @application.get("/local/tournament")
    async def tournament(request: Request):
        return templates.TemplateResponse(
            request=request, name="tournament.html", context={"active_nav": "local"}
        )

    @application.get("/supervisor")
    async def supervisor(request: Request):
        service = request.query_params.get("service")
        if service == "updates":
            return templates.TemplateResponse(
                request=request,
                name="updates.html",
                context={"request": request, "active_nav": "updates", "service": "updates"},
            )
        if service == "cameras":
            return RedirectResponse("/integrations/cameras", status_code=307)
        if service == "system" or service is None:
            return templates.TemplateResponse(
                request=request,
                name="system.html",
                context={
                    "request": request,
                    "active_nav": "system",
                    "service": "system",
                    "system": system_metrics.get_status(),
                },
            )
        # The detection engine pages moved under Integrations.
        return RedirectResponse("/supervisor?service=system", status_code=307)

    @application.get("/healthz")
    async def healthz():
        runtime = getattr(application.state, "runtime", None)
        alive = bool(
            runtime
            and runtime.tasks
            and all(
                not task.done() or (not task.cancelled() and task.exception() is None)
                for task in runtime.tasks
            )
        )
        result = {"ok": alive, "status": "ok" if alive else "starting", "version": __version__}
        if os.environ.get("OCHE_BOOT_ID"):
            result["boot_id"] = os.environ["OCHE_BOOT_ID"]
        return JSONResponse(result, status_code=200 if alive else 503)

    @application.post("/system/restart", status_code=202)
    async def restart():
        if os.environ.get("OCHE_LAUNCHER") != "1":
            raise HTTPException(409, "Restart is available when Oche runs through its launcher.")
        if update_manager.lock.locked() or any(
            item.get("pending") for item in update_manager.status()["modules"]
        ):
            raise HTTPException(409, "Wait for the current update to finish before restarting.")
        import oche_runtime as store

        marker = store.DATA / "state/restart-oche"
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.touch()
        return {"accepted": True}

    return application


app = create_app()
