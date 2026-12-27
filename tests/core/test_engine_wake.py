import json
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.integrations.ochecore.wake import clear_stale_visit, correct, hold_reason, wake
from app.main import create_app


def ochecore(state, calls):
    def handler(request):
        calls.append((request.method, request.url.path))
        if request.url.path == "/api/v1/status":
            return httpx.Response(200, json={"state": state})
        if request.url.path == "/api/v1/command":
            calls.append(("command", json.loads(request.content)["command"]))
            return httpx.Response(200, json={"state": "running"})
        return httpx.Response(200, json={"connected": True, "running": True, "status": "throw", "throws": []})

    return handler


@pytest.mark.parametrize("state,sent,command", [("standby", True, "start"), ("stopped", True, "start"),
                                               ("running", False, "wake")])
async def test_ochecore_starts_only_when_its_cameras_sleep(state, sent, command):
    calls = []
    async with httpx.AsyncClient(transport=httpx.MockTransport(ochecore(state, calls))) as http:
        assert await wake(http, "http://127.0.0.1:5180") is sent
    # A running OcheCore is only told there is activity, so it does not sleep mid-game.
    assert ("command", command) in calls


def test_a_vision_game_wakes_ochecore_only_when_it_is_the_chosen_engine(settings, monkeypatch):
    calls = []
    monkeypatch.setattr("app.services.engines.chosen", lambda: "ochecore")
    with TestClient(create_app(settings, transport=httpx.MockTransport(ochecore("standby", calls)))) as client:
        assert client.post("/api/local/start", json={"input": "manual"}).status_code == 200
        assert ("GET", "/api/v1/status") not in calls  # Manual darts need no cameras.
        client.post("/api/local/stop", json={})
        assert client.post("/api/local/start", json={"input": "autodarts"}).status_code == 200
        assert ("POST", "/api/v1/command") in calls
        client.post("/api/local/stop", json={})
    calls.clear()
    monkeypatch.setattr("app.services.engines.chosen", lambda: "autodarts")
    with TestClient(create_app(settings, transport=httpx.MockTransport(ochecore("standby", calls)))) as client:
        assert client.post("/api/local/start", json={"input": "autodarts"}).status_code == 200
        assert ("GET", "/api/v1/status") not in calls


def test_a_detector_on_another_computer_is_never_woken(settings, monkeypatch):
    calls = []
    monkeypatch.setattr("app.services.engines.chosen", lambda: "ochecore")
    remote = settings.model_copy(update={"local_autodarts_url": "http://192.168.1.50:5180"})
    with TestClient(create_app(remote, transport=httpx.MockTransport(ochecore("standby", calls)))) as client:
        assert client.post("/api/local/start", json={"input": "autodarts"}).status_code == 200
        assert ("POST", "/api/v1/command") not in calls


PHANTOM = {"label": "?", "uncertain": True}


def ochecore_status(statuses, calls):
    """Answers each status poll with the next status; the last one repeats."""
    def handler(request):
        calls.append((request.method, request.url.path, request.content))
        if request.url.path == "/api/v1/status":
            return httpx.Response(200, json=statuses.pop(0) if len(statuses) > 1 else statuses[0])
        return httpx.Response(200, json={"state": "running"})

    return handler


@pytest.mark.parametrize(
    "statuses,sent",
    [
        # The dart OcheCore could not place outlived its restart; the board is empty.
        ([{"state": "running", "physical_darts": 0, "throws": [PHANTOM]}], True),
        # The cameras are still opening, then count an empty board.
        (
            [
                {"state": "standby", "physical_darts": None, "throws": [PHANTOM]},
                {"state": "running", "physical_darts": None, "throws": [PHANTOM]},
                {"state": "running", "physical_darts": 0, "throws": [PHANTOM]},
            ],
            True,
        ),
        # Darts left on the board need a takeout, not a reset.
        ([{"state": "running", "physical_darts": 3, "throws": [PHANTOM] * 3}], False),
        ([{"state": "running", "physical_darts": 0, "throws": []}], False),
        ([{"state": "running", "physical_darts": None, "throws": [PHANTOM]}], False),
    ],
)
async def test_a_new_game_resets_only_darts_ochecore_lists_but_the_board_lacks(statuses, sent):
    calls = []
    async with httpx.AsyncClient(transport=httpx.MockTransport(ochecore_status(statuses, calls))) as http:
        assert await clear_stale_visit(http, "http://127.0.0.1:5180", seconds=1) is sent
    assert (("POST", "/api/v1/command", b'{"command":"reset"}') in calls) is sent


def test_starting_a_vision_game_resets_a_stale_ochecore_visit_and_keeping_it_awake_does_not(
    settings, monkeypatch
):
    calls = []
    monkeypatch.setattr("app.services.engines.chosen", lambda: "ochecore")
    status = [{"state": "running", "physical_darts": 0, "throws": [PHANTOM]}]
    reset = ("POST", "/api/v1/command", b'{"command":"reset"}')
    app = create_app(settings, transport=httpx.MockTransport(ochecore_status(status, calls)))
    with TestClient(app) as client:
        assert client.post("/api/local/start", json={"input": "autodarts"}).status_code == 200
        deadline = time.monotonic() + 2
        while reset not in calls and time.monotonic() < deadline:
            time.sleep(0.02)
        assert calls.count(reset) == 1
        calls.clear()
        assert client.portal.call(app.state.runtime.wake_engine) is False
        assert reset not in calls


def live(**changes):
    """A running OcheCore with two calibrated, streaming cameras and an empty, lit board."""
    snapshot = {
        "state": "running",
        "mode": "live",
        "config": {"cameras": [{"slot": 1, "device": "/dev/video0"}, {"slot": 2, "device": "/dev/video2"}]},
        "cameras": [{"slot": 1, "state": "streaming"}, {"slot": 2, "state": "streaming"}],
        "capabilities": {"vision": True},
        "blind_cameras": [],
        "scene": "empty",
        "physical_darts": 0,
        "throws": [],
    }
    return {**snapshot, **changes}


@pytest.mark.parametrize(
    "snapshot,reason",
    [
        (live(), None),
        # Standby and demo boards are handled elsewhere: the game wakes them.
        (live(state="standby"), "Starting OcheCore's cameras"),
        (live(state="stopped"), "Starting OcheCore's cameras"),
        (live(mode="demo", scene="unknown"), None),
        (live(cameras=[{"slot": 1, "state": "streaming"}, {"slot": 2, "state": "starting"}]), "cameras to start"),
        (live(cameras=[{"slot": 1, "state": "error"}, {"slot": 2, "state": "streaming"}]), "camera has an error"),
        (live(capabilities={"vision": False}), "Calibrate"),
        (live(blind_cameras=[2], scene="unknown", physical_darts=None), "Too dark"),
        (live(scene="unknown", physical_darts=None), "to see the board"),
        (live(scene="darts_present", physical_darts=None), "Clear the board"),
        (live(scene="partial_takeout", physical_darts=1), "Clear the board"),
    ],
)
def test_ochecore_holds_the_first_dart_until_the_board_is_lit_and_empty(snapshot, reason):
    result = hold_reason(snapshot)
    assert result is None if reason is None else reason in result


def sleeping_ochecore(calls, state="standby"):
    """OcheCore in standby: its board API reads stopped, its own status tells why."""
    current = {"state": state}

    def handler(request):
        calls.append((request.method, request.url.path))
        if request.url.path == "/api/v1/status":
            return httpx.Response(200, json=current)
        if request.url.path == "/api/v1/command":
            current["state"] = "running"
            return httpx.Response(200, json=current)
        running = current["state"] == "running"
        return httpx.Response(200, json={"connected": True, "running": running,
                                         "status": "throw" if running else "stopped", "throws": []})

    return handler


def test_standby_reads_as_standby_and_play_can_wake_it(settings, monkeypatch):
    calls = []
    monkeypatch.setattr("app.services.engines.chosen", lambda: "ochecore")
    monkeypatch.setattr("app.services.engines.process_status", lambda: {"status": "running", "pid": 1})
    with TestClient(create_app(settings, transport=httpx.MockTransport(sleeping_ochecore(calls)))) as client:
        readiness = client.get("/api/local").json()["readiness"]
        assert readiness["state"] == "standby" and "wakes when a game starts" in readiness["reason"]
        assert ("POST", "/api/v1/command") not in calls  # Looking at Play does not wake it.
        woke = client.post("/api/local/wake", json={}).json()
        assert woke["woke"] and woke["readiness"]["state"] == "detecting"
        assert client.post("/api/local/wake", json={}).json()["woke"] is False


def test_a_stopped_engine_without_standby_still_reads_as_stopped(settings, monkeypatch):
    calls = []
    monkeypatch.setattr("app.services.engines.chosen", lambda: "ochecore")
    monkeypatch.setattr("app.services.engines.process_status", lambda: {"status": "running", "pid": 1})
    transport = httpx.MockTransport(lambda request: httpx.Response(
        200, json={"state": "running"} if request.url.path == "/api/v1/status"
        else {"connected": True, "running": False, "status": "stopped", "throws": []}))
    with TestClient(create_app(settings, transport=transport)) as client:
        assert client.get("/api/local").json()["readiness"]["state"] == "stopped"


async def test_a_correction_in_play_reaches_ochecore_with_its_revision():
    sent = []

    def handler(request):
        if request.url.path == "/api/v1/status":
            return httpx.Response(200, json={"revision": 7, "session_id": "s", "throws": [{"label": "?"}]})
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        assert await correct(http, "http://127.0.0.1:5180", 1, "T20")
        assert await correct(http, "http://127.0.0.1:5180", 1, "S18", [25.5, 33.2])
        # A dart OcheCore does not have is not sent.
        assert not await correct(http, "http://127.0.0.1:5180", 2, "S5")
    assert sent == [{"command": "correct_throw", "dart": 1, "label": "T20",
                     "expected_revision": 7, "expected_session_id": "s"},
                    {"command": "correct_throw", "dart": 1, "label": "S18", "position": [25.5, 33.2],
                     "expected_revision": 7, "expected_session_id": "s"}]
