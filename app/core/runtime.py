import asyncio
import os
import time
from collections.abc import Callable

import httpx

from app.core.api.ui import UISettings
from app.core.board.detection import BOARD_URL, LocalDetection
from app.core.config import Settings
from app.core.errors import ConnectionProblem
from app.core.events import EventBus, RawEventRecorder
from app.core.integrations import registry
from app.core.integrations.caller.service import Caller
from app.core.integrations.registry import Engine
from app.core.integrations.sources import integration_view
from app.core.integrations.wled.service import WLED
from app.core.integrations.wled2.service import WLED2
from app.core.integrations.wled2.service import Layout as WLED2Layout
from app.core.local import LocalGames, LocalOptions
from app.core.profiles import Profiles
from app.core.tournaments import Tournaments
from app.services import engines


class Runtime:
    def __init__(self, settings: Settings, http: httpx.AsyncClient, ui: UISettings | None = None):
        self.settings = settings
        self.http = http
        self.debug = RawEventRecorder(settings.data_dir / "debug")
        self.bus = EventBus(recorder=self.debug)
        self.tasks: list[asyncio.Task] = []
        self.lock = asyncio.Lock()
        self.local = LocalGames(
            settings.data_dir, http, self.bus, self.board_url, gated=self.engine_gates_first_dart
        )
        self.tournaments = Tournaments(settings.data_dir, self.local)
        self.detection = LocalDetection(http, self.board_url, self.engine_asleep_check)
        # Game sources come from switched-on integrations, such as Autodarts Play.
        self.sources: dict = {}
        self.source_tasks: dict[str, asyncio.Task] = {}
        self._create_sources()
        self._join_text: tuple[float, str | None] = (0.0, None)
        self.wled = WLED(settings.data_dir / "wled.json", http, self.bus, self.matrix_view)
        self.caller = Caller(
            settings.data_dir,
            http,
            self.bus,
            lambda: integration_view(self.caller.config, self.game_state()),
        )
        self.profiles = Profiles(
            settings.data_dir / "profiles.json", self.wled, self.caller, ui or UISettings(settings)
        )
        self.wled2 = WLED2(self.wled, self.profiles)
        # Written when the power button turned the lights off before shutting down, so the
        # next start turns them back on: Oche never wakes a switched-off WLED by itself.
        self.lights_marker = settings.data_dir / "lights-off-for-shutdown"

    def board_url(self) -> str:
        """The board API local games read: the vision engine Play uses, on its own port.

        A detector set with OCHE_CORE_LOCAL_AUTODARTS_URL, such as one on another
        computer, serves every engine choice instead.
        """
        configured = self.settings.local_autodarts_url
        if configured != BOARD_URL:
            return configured
        engine = registry.get(engines.chosen())
        return f"http://127.0.0.1:{engine.port}" if engine and engine.port else configured

    def game_state(self) -> dict:
        if self.local.active:
            return self.local.game_state()
        for source in self.sources.values():
            return source.game_state()
        return self.local.game_state()

    def matrix_view(self) -> dict:
        """The game for the LED panels, with the kiosk's join code to scroll between games.

        Between games the state reads "waiting" (no game to follow) or "idle" (a cloud board
        with no match), and lists no players; during any game it lists them."""
        view = self.game_state()
        between = view.get("phase") in {"idle", "waiting"} and not view.get("players")
        return {**view, "join_text": self.join_text() if between else None}

    def join_text(self) -> str | None:
        """Where to type the kiosk's code, and the code, for panels to scroll when no screen
        shows the QR code: "TNQ.CH  1234" with public access, else "192.168.1.99/J  1234".
        None during a game, once a phone organises, or when the TV view setting is off. Read
        at most once a second, as panels redraw often while text scrolls."""
        checked, text = self._join_text
        now = time.monotonic()
        if now - checked < 1:
            return text
        text = None
        if not self.local.active and registry.enabled("tv"):
            from app.core.integrations.tv import look
            from app.core.integrations.tv.guests import lan_address, sessions
            from app.services import public

            code = sessions.status()["code"]
            if code and look.kiosk_matrix():
                if public.enabled():
                    where = public.load().home
                elif address := lan_address():
                    port = os.environ.get("OCHE_PORT", "80")
                    where = f"{address}{'' if port in {'', '80'} else ':' + port}/j"
                else:
                    where = "code"
                text = f"{where.upper()}  {code}"
        self._join_text = (now, text)
        return text

    def start_sources(self) -> None:
        if self.local.active:
            for source in self.sources.values():
                source.pause()
            return
        self.tasks = [task for task in self.tasks if not task.done()]
        for name, source in self.sources.items():
            source.normalizer.resync()
            task = asyncio.create_task(source.run(), name=f"{name}-source")
            self.source_tasks[name] = task
            self.tasks.append(task)

    async def _stop_sources(self) -> None:
        tasks = [task for task in self.source_tasks.values() if not task.done()]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self.source_tasks.clear()

    async def start_local(self, options: LocalOptions) -> dict:
        async with self.lock, self.local.lock:
            self.tournaments.sync()
            if self.local.active:
                raise ConnectionProblem("End the current local game before starting another.")
            await self._stop_sources()
            try:
                self.local.start(options)
            except Exception:
                self.start_sources()
                raise
            for source in self.sources.values():
                source.pause()
            status = self.local.status()
        # Outside the locks: the engine may take a moment to answer.
        await self.wake_engine(new_game=True)
        return status

    def board_engine(self) -> tuple[Engine | None, str]:
        """The chosen vision engine and its URL, if Oche runs it on this machine.

        Only an engine Oche runs is driven, never a detector set with
        OCHE_CORE_LOCAL_AUTODARTS_URL.
        """
        item = registry.get(engines.chosen())
        url = self.board_url()
        if not item or not item.engine or not item.port or url != f"http://127.0.0.1:{item.port}":
            return None, url
        return item.engine, url

    def local_engine(self) -> tuple[Engine | None, str]:
        """The chosen vision engine and its URL while a game reads it, if Oche runs it."""
        if not (self.local.active and self.local.saved.options.input == "autodarts"):
            return None, ""
        return self.board_engine()

    def engine_asleep_check(self) -> Callable | None:
        engine = self.board_engine()[0]
        return engine.asleep if engine else None

    async def wake_board_engine(self) -> bool:
        """Wake the chosen engine before a game, such as when a game is chosen in Play."""
        engine, url = self.board_engine()
        if engine is None or engine.wake is None:
            return False
        try:
            woke = bool(await engine.wake(self.http, url))
        except (httpx.HTTPError, ValueError):
            woke = False
        self.detection.stale()
        return woke

    async def correct_engine_dart(self, dart: int, label: str, position: list[float] | None = None) -> bool:
        """Pass a dart corrected in Play on to the vision engine; best effort."""
        engine, url = self.local_engine()
        if engine is None or engine.correct is None:
            return False
        try:
            return bool(await engine.correct(self.http, url, dart, label, position))
        except (httpx.HTTPError, ValueError):
            return False

    def engine_gates_first_dart(self) -> bool:
        engine = self.local_engine()[0]
        return bool(engine and engine.hold)

    async def wake_engine(self, *, new_game: bool = False) -> bool:
        """Wake the chosen vision engine while a game reads it, if the engine can sleep.

        A new game also lets the engine drop a visit left from before it. Best effort:
        a failure leaves detection as it is.
        """
        engine, url = self.local_engine()
        if engine is None:
            return False
        try:
            woke = bool(engine.wake and await engine.wake(self.http, url))
        except (httpx.HTTPError, ValueError):
            woke = False
        if new_game and engine.prepare:
            # The cameras may still be opening; the game starts meanwhile.
            self.tasks = [task for task in self.tasks if not task.done()]
            self.tasks.append(asyncio.create_task(self._prepare_engine(engine.prepare, url), name="engine-prepare"))
        return woke

    async def _prepare_engine(self, prepare, url: str) -> None:
        try:
            await prepare(self.http, url)
        except (httpx.HTTPError, ValueError):
            pass

    async def watch_engine(self) -> None:
        """Ask the engine what to fix while a game waits for its first dart."""
        while True:
            await asyncio.sleep(0.5)
            engine, url = self.local_engine()
            if not (engine and engine.hold) or self.local.armed:
                continue
            try:
                hold = await engine.hold(self.http, url)
            except (httpx.HTTPError, ValueError):
                # Without an answer, detection behaves as it did before engines reported one.
                hold = None
            async with self.local.lock:
                if self.local_engine()[0] is engine and not self.local.armed:
                    try:
                        self.local.engine_checked(hold)
                    except ConnectionProblem as exc:
                        self.local.detector_error = str(exc)

    async def keep_engine_awake(self) -> None:
        # During a game the engine never falls into standby, and one that stopped (such as
        # after a restart) is started again within seconds.
        while True:
            await asyncio.sleep(5)
            await self.wake_engine()

    async def stop_local(self) -> dict:
        async with self.lock, self.local.lock:
            self.tournaments.sync()
            if self.local.active:
                self.local.stop()
                self.start_sources()
            return self.local.status()

    async def restart_local(self) -> dict:
        """The game again from the start, with the same players and settings; a tournament
        match is replayed. Used by a physical game button."""
        async with self.lock, self.local.lock:
            saved = self.local.saved
            if not saved:
                raise ConnectionProblem("There is no game to restart.")
            options, match = saved.options, saved.tournament_match_id if saved.tournament_id else None
        await self.stop_local()
        if match:
            return await self.start_tournament_match(match)
        return await self.start_local(options)

    def local_started(self) -> bool:
        """Whether the current game has had a dart, so restarting it would lose something."""
        saved = self.local.saved
        return bool(saved and self.local.active and any(turn.throws for turn in saved.frame.turns))

    def local_status(self) -> dict:
        self.tournaments.sync()
        return self.local.status()

    async def start_tournament_match(self, match_id: str) -> dict:
        async with self.lock, self.local.lock:
            options = self.tournaments.match_options(match_id)
            tournament = self.tournaments.saved
            game = self.local.saved
            if self.local.active:
                over = self.local.status()["finished"]
                if game.tournament_id == tournament.id and game.tournament_match_id == match_id and not over:
                    return self.local_status()
                # A finished match, or a drawn one that plays again.
                if game.tournament_id == tournament.id and (game.frame.winner >= 0 or over):
                    self.local.stop()
                else:
                    raise ConnectionProblem("End the current local game before starting another.")
            await self._stop_sources()
            try:
                self.local.start(options, tournament_id=tournament.id, tournament_match_id=match_id)
            except Exception:
                self.start_sources()
                raise
            for source in self.sources.values():
                source.pause()
            status = self.local_status()
        await self.wake_engine(new_game=True)
        return status

    async def cancel_tournament(self) -> dict:
        async with self.lock, self.local.lock:
            self.tournaments.sync()
            saved = self.tournaments.saved
            if (
                saved and saved.state == "active" and self.local.active
                and self.local.saved.tournament_id == saved.id
            ):
                self.local.stop()
                self.start_sources()
            self.tournaments.cancel()
            return self.tournaments.status()

    async def configure_wled2(self, layout: WLED2Layout) -> None:
        await self.wled2.configure(layout)

    def _create_sources(self) -> None:
        self.sources = {item.id: item.source(self) for item in registry.active() if item.source}

    async def lights_for_shutdown(self, off: bool) -> None:
        """The power button's sign that it was heard: the lights go off as the board computer
        shuts down, and come back on if the shutdown is called off or at the next start."""
        try:
            if off:
                self.lights_marker.parent.mkdir(parents=True, exist_ok=True)
                self.lights_marker.touch()
                await self.wled.power(False)
            elif self.lights_marker.exists():
                await self.wled.power(True)
                self.lights_marker.unlink(missing_ok=True)
        except (ConnectionProblem, OSError):
            pass  # No lights, or unreachable: the screens still show the notice.

    async def relight_after_shutdown(self) -> None:
        """Turns the lights the power button switched off back on, once the controllers answer."""
        for _ in range(12):
            if not self.lights_marker.exists():
                return
            try:
                result = await self.wled.power(True)
            except ConnectionProblem:
                result = {"applied": False}
            if result.get("applied"):
                self.lights_marker.unlink(missing_ok=True)
                return
            await asyncio.sleep(10)

    def start(self) -> None:
        self.tasks = [
            asyncio.create_task(self.local.run(), name="autodarts-local"),
            asyncio.create_task(self.local.run_bots(), name="local-bots"),
            asyncio.create_task(self.keep_engine_awake(), name="engine-wake"),
            asyncio.create_task(self.watch_engine(), name="engine-watch"),
        ]
        if self.lights_marker.exists():
            self.tasks.append(asyncio.create_task(self.relight_after_shutdown(), name="relight"))
        self.start_sources()
        self.wled.start()
        self.caller.start()

    async def close(self, *, stop_debug: bool = True) -> None:
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        self.local.reset_detector()
        self.tasks.clear()
        await self.wled.close()
        await self.caller.close()
        self.source_tasks.clear()
        for source in self.sources.values():
            await source.close()
        if stop_debug:
            await self.debug.stop()

    async def restart(self, change=None) -> None:
        """Stop, apply a change (such as new account settings), then start fresh sources."""
        async with self.lock:
            await self.close(stop_debug=False)
            if change:
                await change()
            self.bus.clear()
            self._create_sources()
            self.start()

    def status(self) -> dict:
        sources = {}
        for source in self.sources.values():
            sources.update(source.status())
        normalizers = [source.normalizer for source in self.sources.values()]
        return {
            **sources,
            "local_detection": self.detection.status(),
            "local": {
                "active": self.local.active,
                "input": self.local.saved.options.input if self.local.saved else None,
                "detector": self.local.status()["detector"],
                "feed": self.local.status()["feed"],
            },
            "events": {
                "received": self.bus.raw_received,
                "subscribers": len(self.bus.normalized_queues),
                "raw_subscribers": len(self.bus.raw_queues),
                "dropped_deliveries": self.bus.dropped,
                "raw_dropped_deliveries": self.bus.raw_dropped,
                "normalized": sum(item.emitted for item in normalizers) + self.local.normalizer.emitted,
                "invalid_match_states": sum(item.invalid_states for item in normalizers),
                "debug": self.debug.status(),
            },
        }
