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
