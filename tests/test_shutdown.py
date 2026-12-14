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
    assert client.get("/api/shutdown?token=wrong").status_code == 403
    assert client.get(f"/api/shutdown?token={token}").json()["shutdown"] is True
    assert client.get("/api/notice").json()["shutdown"] is True
    assert client.get(f"/api/shutdown?token={token}&cancel=1").json()["shutdown"] is False
    # The button's own path does the same; the old one stays for buttons set up with 0.5.0.
    assert url.split("?")[0].endswith("/api/button/shutdown")
    assert client.get(f"/api/button/shutdown?token={token}").json()["shutdown"] is True
    assert client.get(f"/api/button/shutdown?token={token}&cancel=1").json()["shutdown"] is False
    # A new address retires the old one.
    renewed = client.post("/api/shutdown-button", json={}).json()["url"]
    assert renewed != url and client.get(f"/api/shutdown?token={token}").status_code == 403


def test_the_button_works_without_the_access_pin_but_its_setting_does_not(client):
    token = client.get("/api/shutdown-button").json()["url"].split("token=")[1]
    assert client.put("/api/access", json={"pin": "2468"}).status_code == 200
    device = TestClient(client.app)
    assert device.get(f"/api/shutdown?token={token}").json()["shutdown"] is True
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
    assert press("short").status_code == 409  # Nothing to restart yet.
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
    assert device.get(f"/api/button/reset?token={token}&press=very_long").json()["action"] == "ended"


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
