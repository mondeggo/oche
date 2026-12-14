from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.core.config import Settings
from app.main import create_app
from app.services import access

# Cloudflare adds this header to every request its tunnel forwards.
TUNNEL = {"cf-connecting-ip": "203.0.113.7"}


@pytest.fixture
def application(tmp_path):
    def offline(request):
        raise AssertionError(f"Unconfigured Oche made an external request: {request.url}")

    from app.core.integrations.tv.guests import sessions

    with patch("app.config.CONFIG_FILE", tmp_path / "settings.json"):
        access._failures.clear()
        sessions.reset()
        yield create_app(Settings(_env_file=None, data_dir=tmp_path / "core"), transport=httpx.MockTransport(offline))


def internet(application, **headers) -> TestClient:
    return TestClient(application, headers={**TUNNEL, **headers})


def test_the_owner_sets_public_access_and_the_kiosk_points_at_the_home_page(application):
    with TestClient(application) as owner:
        assert owner.get("/api/public").json() == {"home": "", "host": "", "digit": "1"}
        assert 'id="public-form"' in owner.get("/config").text
        local = owner.get("/api/tv/session").json()
        assert local["code"].startswith("1") and len(local["code"]) == 4
        assert local["join_page"].endswith("/j")

        assert owner.put("/api/public", json={"home": "example.com", "host": ""}).status_code == 422
        assert owner.put("/api/public", json={"home": "not a domain", "host": "darts.example.com"}).status_code == 422
        assert owner.put("/api/public", json={"home": "example.com", "host": "darts.example.com", "digit": "12"}).status_code == 422
        saved = owner.put("/api/public", json={"home": "https://Example.com/", "host": "darts.example.com", "digit": "3"})
        assert saved.json() == {"home": "example.com", "host": "darts.example.com", "digit": "3"}

        session = owner.get("/api/tv/session").json()
        code = session["code"]
        assert code.startswith("3") and len(code) == 4
        assert session["join_page"] == "https://example.com"
        assert session["join_url"] == f"https://example.com/start?code={code}"


def test_the_internet_reaches_only_joining_and_the_organisers_pages(application):
    with TestClient(application) as owner:
        owner.put("/api/public", json={"home": "example.com", "host": "darts.example.com"})
        code = owner.get("/api/tv/session").json()["code"]

        guest = internet(application)
        # Without the code, only the join page answers; the address leads there.
        assert guest.get("/", follow_redirects=False).headers["location"] == "/j"
        for path in ("/config", "/local", "/tv", "/tv/kiosk", "/tv/remote", "/integrations/tv", "/api/status",
                     "/api/tv/session", "/api/local", "/api/public", "/login", "/tv/guest", "/healthz"):
            assert guest.get(path).status_code == 404, path
        assert guest.put("/api/public", json={"home": "", "host": ""}).status_code == 404
        assert guest.get("/j").status_code == 200
        assert guest.get(f"/j/{code}").status_code == 200
        assert guest.get("/static/css/style.css").status_code == 200
        with pytest.raises(WebSocketDisconnect):
            with guest.websocket_connect("/events") as socket:
                socket.receive_json()

        # The code opens the organiser's pages, and nothing more.
        joined = guest.post("/j", data={"code": code}, follow_redirects=False)
        assert joined.status_code == 303 and joined.headers["location"] == "/tv/guest"
        assert "secure" in joined.headers["set-cookie"].lower()
        guest.cookies.set("oche_guest", joined.cookies["oche_guest"])
        for path in ("/tv/guest", "/tv/guest/tournament", "/tv/guest/players", "/api/local", "/api/tv/session",
                     "/api/tournament", "/api/players"):
            assert guest.get(path).status_code == 200, path
        assert guest.post("/api/local/stop", json={}).status_code not in (401, 403, 404)
        assert guest.get("/api/tv/session").json()["invite_url"].startswith("https://darts.example.com/j/")
        for path in ("/config", "/tv", "/tv/kiosk", "/integrations/tv", "/api/status", "/api/public"):
            assert guest.get(path).status_code == 404, path
        assert guest.put("/api/tv/kiosk", json={"name": "x"}).status_code == 404
        assert guest.put("/api/integrations/tv", json={"enabled": False}).status_code == 404

        # The owner's PIN cookie means nothing from the internet.
        assert owner.put("/api/access", json={"pin": "2468"}).status_code == 200
        guest.cookies.set(access.COOKIE, owner.cookies[access.COOKIE])
        assert guest.get("/config").status_code == 404
        assert guest.get("/api/status").status_code == 404


def test_the_public_address_counts_as_the_internet_without_cloudflare(application):
    with TestClient(application) as owner:
        owner.put("/api/public", json={"home": "example.com", "host": "darts.example.com"})
        other_tunnel = TestClient(application, base_url="https://darts.example.com")
        assert other_tunnel.get("/config").status_code == 404
        assert other_tunnel.get("/j").status_code == 200
        # The local network is unchanged.
        assert owner.get("/config").status_code == 200


def test_wrong_codes_wait_a_minute_and_then_renew_the_code(application):
    from app.core.integrations.tv import guests

    with TestClient(application) as owner:
        code = owner.get("/api/tv/session").json()["code"]
        wrong = "1000" if code != "1000" else "1001"
        guest = internet(application)
        for _ in range(guests.ATTEMPTS - 1):
            assert guest.post("/j", data={"code": wrong}).status_code == 404
        assert guest.post("/j", data={"code": wrong}).status_code == 404
        # Locked out, even with the right code.
        assert guest.post("/j", data={"code": code}).status_code == 429
        # Other phones keep trying until the TV shows a new code.
        for index in range(guests.RENEW_AFTER - guests.ATTEMPTS):
            internet(application, **{"cf-connecting-ip": f"198.51.100.{index}"}).post("/j", data={"code": wrong})
        # The count starts again once the TV has a new code.
        assert guests.sessions.wrong == 0


def test_the_home_page_joins_from_its_own_origin_only(application):
    with TestClient(application) as owner:
        code = owner.get("/api/tv/session").json()["code"]
        home = {"origin": "https://example.com", "sec-fetch-site": "same-site"}
        # Before public access is set, another site cannot join.
        assert internet(application, **home).post("/j", data={"code": code}).status_code == 403
        owner.put("/api/public", json={"home": "example.com", "host": "darts.example.com"})
        other = internet(application, origin="https://evil.example")
        assert other.post("/j", data={"code": code}).status_code == 403
        # Only joining: the home page's origin changes nothing else.
        assert internet(application, **home).post("/api/local/stop", json={}).status_code in (403, 404)
        joined = internet(application, **home).post("/j", data={"code": code}, follow_redirects=False)
        assert joined.status_code == 303 and joined.headers["location"] == "/tv/guest"


def test_the_organisers_pages_can_change_things_through_the_tunnel(application):
    # The tunnel ends HTTPS: Oche sees http://darts.example.com, the browser https://.
    with TestClient(application) as owner:
        owner.put("/api/public", json={"home": "example.com", "host": "darts.example.com"})
        code = owner.get("/api/tv/session").json()["code"]
        tunnel = {"x-forwarded-proto": "https", "host": "darts.example.com"}
        own = {**tunnel, "origin": "https://darts.example.com", "sec-fetch-site": "same-origin"}
        guest = internet(application, **own)
        joined = guest.post("/j", data={"code": code}, follow_redirects=False)
        assert joined.status_code == 303
        guest.cookies.set("oche_guest", joined.cookies["oche_guest"])
        assert guest.post("/api/local/stop", json={}).status_code not in (401, 403, 404)
        # Another site still cannot, and neither can a page claiming plain HTTP.
        evil = internet(application, **{**tunnel, "origin": "https://evil.example"})
        assert evil.post("/j", data={"code": code}).status_code == 403
        downgraded = internet(application, **{**own, "x-forwarded-proto": "http"})
        assert downgraded.post("/j", data={"code": code}).status_code == 403
        # On the local network the header changes nothing.
        local = TestClient(application, headers={"x-forwarded-proto": "https", "origin": "https://testserver"})
        assert local.post("/api/local/stop", json={}).status_code == 403
