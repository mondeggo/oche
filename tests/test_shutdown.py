import time
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.services import notice


@pytest.fixture
def client(tmp_path):
    with patch("app.config.CONFIG_FILE", tmp_path / "settings.json"):
        notice.announce(False)
        app = create_app(Settings(_env_file=None, data_dir=tmp_path / "core"),
                         transport=httpx.MockTransport(lambda request: httpx.Response(503)))
        with TestClient(app) as client:
            yield client


def test_the_power_button_url_shows_the_notice_until_cancelled(client):
    url = client.get("/api/shutdown-button").json()["url"]
    token = url.split("token=")[1]
    assert client.get("/api/notice").json()["shutdown"] is False
    assert client.get("/api/button/shutdown?token=wrong").status_code == 403
    assert client.get(f"/api/button/shutdown?token={token}").json()["shutdown"] is True
    assert client.get("/api/notice").json()["shutdown"] is True
    assert client.get(f"/api/button/shutdown?token={token}&cancel=1").json()["shutdown"] is False
    assert url.split("?")[0].endswith("/api/button/shutdown")
    # A new address retires the old one.
    renewed = client.post("/api/shutdown-button", json={}).json()["url"]
    assert renewed != url and client.get(f"/api/button/shutdown?token={token}").status_code == 403


def test_the_button_works_without_the_access_pin_but_its_setting_does_not(client):
    token = client.get("/api/shutdown-button").json()["url"].split("token=")[1]
    assert client.put("/api/access", json={"pin": "2468"}).status_code == 200
    device = TestClient(client.app)
    assert device.get(f"/api/button/shutdown?token={token}").json()["shutdown"] is True
    assert device.get("/api/notice").json()["shutdown"] is True
    assert device.get("/api/shutdown-button").status_code == 401


def test_the_notice_clears_itself(client, monkeypatch):
    notice.announce(True)
    monkeypatch.setattr(notice.time, "time", lambda: notice._state["since"] + notice.SECONDS + 1)
    assert notice.status()["shutdown"] is False


def test_the_game_button_restarts_asks_and_ends(client):
    url = client.get("/api/shutdown-button").json()["game_url"]
    token = url.split("token=")[1].split("&")[0]
    press = lambda kind: client.get(f"/api/button/reset?token={token}&press={kind}")  # noqa: E731
    assert client.get("/api/button/reset?token=wrong&press=short").status_code == 403
    players = [{"name": "A", "guest": True}, {"name": "B", "guest": True}]
    first = client.post("/api/local/start", json={"input": "manual", "players": players}).json()
    # Before any dart, a short press restarts at once.
    assert press("short").json()["action"] == "restarted"
    client.post("/api/local/throw", json={"number": 20, "multiplier": 3})
    # After a dart, a short press only asks; the long press restarts.
    asked = press("short").json()
    assert asked["action"] == "confirm" and asked["message"]["kind"] == "confirm_restart"
    assert client.get("/api/local").json()["frame"]["gameScores"][0] == 441
    restarted = press("long").json()
    assert restarted["action"] == "restarted" and restarted["message"]["kind"] == "restarted"
    game = client.get("/api/local").json()
    assert game["active"] and game["frame"]["gameScores"] == [501, 501]
    assert game["frame"]["id"] != first["frame"]["id"]
    assert [player["name"] for player in game["options"]["players"]] == ["A", "B"]
    assert press("very_long").json()["action"] == "ended"
    assert not client.get("/api/local").json()["active"]


def test_the_game_button_works_without_the_access_pin(client):
    token = client.get("/api/shutdown-button").json()["url"].split("token=")[1]
    assert client.put("/api/access", json={"pin": "2468"}).status_code == 200
    device = TestClient(client.app)
    # No PIN needed: the token is enough. Without a game, a very long press has nothing to end.
    assert device.get(f"/api/button/reset?token={token}&press=very_long").json()["action"] == "none"


def test_without_a_game_the_button_starts_a_quick_game(client, monkeypatch):
    monkeypatch.setattr("app.services.engines.chosen", lambda: "manual")
    urls = client.get("/api/shutdown-button").json()
    token = urls["url"].split("token=")[1]
    press = lambda kind: client.get(f"/api/button/reset?token={token}&press={kind}")  # noqa: E731
    # A very long press has nothing to end.
    assert press("very_long").json()["action"] == "none"
    started = press("short").json()
    assert started["action"] == "started" and started["message"]["kind"] == "quick_players"
    game = client.get("/api/local").json()
    options = game["options"]
    assert options["mode"] == "x01" and options["starting_score"] == 501
    assert not options["double_out"] and options["legs"] == 1
    assert [player["name"] for player in options["players"]] == ["Player 1", "Player 2"]
    assert all(player["guest"] and not player["profile"] for player in options["players"])
    # With manual darts chosen in Play, the quick game takes manual darts too.
    assert options["input"] == "manual"
    # The end button quits at once; a long press then starts a game against the bot.
    assert urls["end_url"].endswith(f"/api/button/end?token={token}")
    assert client.get("/api/button/end?token=wrong").status_code == 403
    assert client.get(f"/api/button/end?token={token}").json()["action"] == "ended"
    assert client.get(f"/api/button/end?token={token}").json()["action"] == "none"
    assert press("long").json()["message"]["kind"] == "quick_bot"
    players = client.get("/api/local").json()["options"]["players"]
    assert players[0]["name"] == "Player 1" and players[1]["auto"] == "medium"


def test_the_game_button_replays_a_tournament_match(client):
    token = client.get("/api/shutdown-button").json()["url"].split("token=")[1]
    data = client.post("/api/tournament", json={"players": ["A", "B"], "guests": [True, True], "bull_off": "off",
                                                "input": "manual"}).json()["tournament"]
    match_id = data["matches"][0]["id"]
    client.post(f"/api/tournament/matches/{match_id}/start", json={})
    client.post("/api/local/throw", json={"number": 20, "multiplier": 3})
    assert client.get(f"/api/button/reset?token={token}&press=long").json()["action"] == "restarted"
    game = client.get("/api/local").json()
    assert game["tournament"]["match_id"] == match_id and game["frame"]["gameScores"] == [501, 501]


def test_the_power_button_turns_the_lights_off_and_back_on_if_cancelled(client, monkeypatch):
    runtime = client.app.state.runtime
    calls = []

    async def power(on, device_id=None):
        calls.append(on)
        return {"applied": True, "devices": []}

    monkeypatch.setattr(runtime.wled, "power", power)

    def settle(count):
        # The lights change in the background, after the button's answer.
        deadline = time.monotonic() + 2
        while len(calls) < count and time.monotonic() < deadline:
            time.sleep(0.01)

    token = client.get("/api/shutdown-button").json()["url"].split("token=")[1]
    assert client.get(f"/api/button/shutdown?token={token}").json()["shutdown"] is True
    settle(1)
    assert calls == [False] and runtime.lights_marker.exists()
    client.get(f"/api/button/shutdown?token={token}&cancel=1")
    settle(2)
    assert calls == [False, True] and not runtime.lights_marker.exists()
    # Cancelling again does not touch lights the button did not switch off.
    client.get(f"/api/button/shutdown?token={token}&cancel=1")
    settle(3)
    assert calls == [False, True]


def test_lights_switched_off_for_a_shutdown_come_back_at_the_next_start(client, monkeypatch):
    import asyncio

    runtime = client.app.state.runtime
    answers = iter([{"applied": False}, {"applied": True}])
    calls = []

    async def power(on, device_id=None):
        calls.append(on)
        return next(answers)

    async def no_wait(seconds):
        return None

    monkeypatch.setattr(runtime.wled, "power", power)
    monkeypatch.setattr("app.core.runtime.asyncio.sleep", no_wait)
    runtime.lights_marker.parent.mkdir(parents=True, exist_ok=True)
    runtime.lights_marker.touch()
    asyncio.run(runtime.relight_after_shutdown())
    # Retried until the controllers answered, then the note is gone.
    assert calls == [True, True] and not runtime.lights_marker.exists()
