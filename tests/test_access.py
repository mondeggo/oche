from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.core.config import Settings
from app.main import create_app
from app.services import access


@pytest.fixture
def application(tmp_path):
    def offline(request):
        raise AssertionError(f"Unconfigured Oche made an external request: {request.url}")

    from app.core.integrations.tv.guests import sessions

    with patch("app.config.CONFIG_FILE", tmp_path / "settings.json"):
        access._failures.clear()
        # The kiosk's session lives in memory, so another test may have left an organiser.
        sessions.reset()
        yield create_app(Settings(_env_file=None, data_dir=tmp_path / "core"), transport=httpx.MockTransport(offline))


def test_without_a_pin_everyone_is_the_owner(application):
    with TestClient(application) as client:
        assert client.get("/api/access").json() == {"enabled": False}
        assert client.get("/config").status_code == 200
        assert client.get("/login", follow_redirects=False).headers["location"] == "/local"


def test_a_pin_keeps_other_devices_to_the_tv_and_the_kiosk(application, tmp_path):
    with TestClient(application) as owner:
        assert owner.put("/api/access", json={"pin": "12"}).status_code == 422
        assert owner.put("/api/access", json={"pin": "2468"}).json() == {"enabled": True}
        # The PIN stays out of settings and is not stored in clear.
        assert "2468" not in (tmp_path / "access.json").read_text()
        assert owner.get("/config").status_code == 200

        guest = TestClient(application)
        page = guest.get("/config", follow_redirects=False)
        assert page.status_code == 303 and page.headers["location"] == "/login?next=/config"
        assert guest.get("/api/status").status_code == 401
        assert guest.put("/api/access", json={"pin": "1111"}).status_code == 401
        assert guest.delete("/api/access").status_code == 401
        assert guest.get("/tv/remote", follow_redirects=False).status_code == 303
        for path in ("/tv", "/tv/kiosk", "/j", "/api/local", "/api/tv/session", "/static/css/style.css", "/login"):
            assert guest.get(path).status_code == 200, path
        with pytest.raises(WebSocketDisconnect):
            with guest.websocket_connect("/events") as socket:
                socket.receive_json()

        # The kiosk still lets a guest organise, and only games and tournaments.
        code = guest.get("/api/tv/session").json()["code"]
        assert guest.post("/j", data={"code": code}, follow_redirects=False).status_code == 303
        assert guest.get("/tv/guest").status_code == 200
        assert guest.post("/api/local/stop", json={}).status_code not in (401, 403)
        assert guest.put("/api/integrations/tv", json={"enabled": False}).status_code == 401

        # Signing in with the PIN opens everything, and the page it came from.
        assert guest.post("/login", data={"pin": "1357", "next": "/config"}).status_code == 401
        signed = guest.post("/login", data={"pin": "2468", "next": "/config"}, follow_redirects=False)
        assert signed.status_code == 303 and signed.headers["location"] == "/config"
        assert guest.get("/api/status").status_code == 200
        assert guest.post("/login", data={"pin": "2468", "next": "//evil.example"},
                          follow_redirects=False).headers["location"] == "/local"

        # A new PIN signs other devices out; removing it opens Oche again.
        assert owner.put("/api/access", json={"pin": "97531"}).status_code == 200
        assert guest.get("/api/status").status_code == 401
        assert owner.delete("/api/access").json() == {"enabled": False}
        assert guest.get("/api/status").status_code == 200


def test_wrong_pins_lock_the_device_out(application):
    with TestClient(application) as owner:
        owner.put("/api/access", json={"pin": "2468"})
        guest = TestClient(application)
        for _ in range(access.ATTEMPTS):
            assert guest.post("/login", data={"pin": "0000"}).status_code == 401
        locked = guest.post("/login", data={"pin": "2468"})
        assert locked.status_code == 401 and "Wait 30 seconds" in locked.text
