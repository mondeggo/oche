"""Integration boundaries introduced by the single-application application."""

import re
from html.parser import HTMLParser
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

import oche_runtime as store
from app import __version__
from app.core.config import Settings
from app.main import create_app
from app.navigation import HOME_ROUTES


class Document(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.assets = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        for key in ("href", "src"):
            if attrs.get(key, "").startswith("/static/"):
                self.assets.add(attrs[key].split("#")[0])


@pytest.fixture
def application(tmp_path):
    def offline(request):
        raise AssertionError(f"Unconfigured Oche made an external request: {request.url}")

    return create_app(
        Settings(_env_file=None, data_dir=tmp_path / "core"), transport=httpx.MockTransport(offline)
    )


def test_workspace_assets_and_ids_are_valid_and_core_has_no_second_application(application):
    with TestClient(application) as client:
        page = client.get("/integrations")
        assert page.status_code == 200
        document = Document()
        document.feed(page.text)
        assert len(document.ids) == len(set(document.ids)), "Duplicate IDs break integration controls"
        for asset in document.assets:
            assert client.get(asset).status_code == 200, asset
        assert "app-profile" in document.ids
        assert f"Oche {__version__}" in page.text
        assert not hasattr(application.state.runtime.settings, "port")
        assert not hasattr(application.state.runtime.settings, "host")
        assert client.get("/healthz").json()["ok"] is True
        assert client.get("/api/status").json()["auth"]["state"] == "disconnected"
    assert application.state.runtime.tasks == []


def test_sidebar_reaches_every_page_and_marks_the_current_one(application, tmp_path):
    pages = {
        "/integrations/autodarts/board": "Autodarts",
        "/integrations/cameras": "Camera Enhancer",
        "/supervisor?service=system": "Status",
        "/supervisor?service=updates": "Updates",
        "/config": "Settings",
    }
    with (
        TestClient(application) as client,
        patch("app.config.CONFIG_FILE", tmp_path / "settings.json"),
    ):
        for path, label in pages.items():
            page = client.get(path)
            assert page.status_code == 200, path
            document = Document()
            document.feed(page.text)
            assert len(document.ids) == len(set(document.ids)), path
            sidebar = page.text[page.text.index('<aside id="app-sidebar"') : page.text.index("</aside>")]
            current = re.findall(r'<a [^>]*data-label="([^"]+)"[^>]*aria-current="?page', sidebar)
            assert current == [label], path
            for target in pages:
                assert f'href="{target}"' in sidebar, (path, target)
            assert 'href="/integrations"' in sidebar
            assert 'id="sidebar-board"' not in sidebar
            integrations = sidebar[sidebar.index('href="/integrations"') : sidebar.index('href="/profiles"')]
            # Integrations add their pages under Integrations, not System.
            assert 'id="nav-link-cameras"' in integrations and 'id="nav-link-autodarts"' in integrations
            system = sidebar[sidebar.index('id="sidebar-system"') :]
            assert 'id="nav-link-autodarts"' not in system
            assert '<option value="default" selected>Default</option>' in sidebar
            assert 'data-health="autodarts"' in sidebar
            assert 'data-health="cloud"' not in sidebar and 'data-health="local"' not in sidebar
        assert 'href="/integrations/cameras"' in client.get("/integrations").text.split('id="core-main"')[1]
        # Camera tools and each System page retain their own collapse preferences.
        assert client.post("/config/data", json={"autohide_navbar_on_cameras": True}).status_code == 200
        collapsed = {
            path: 'data-sidebar-default="1"' in client.get(path).text
            for path in ("/integrations/autodarts/board", "/integrations/cameras", "/supervisor?service=system")
        }
        assert collapsed == {
            "/integrations/autodarts/board": False,
            "/integrations/cameras": True,
            "/supervisor?service=system": False,
        }
        # Pages can be hidden one at a time; a section hides with its last page.
        assert client.post("/config/data", json={"show_page_cameras": False}).status_code == 200
        page = client.get("/config").text
        assert re.search(r'id="nav-link-cameras"[^>]*\shidden', page)
        assert 'href="/integrations"' in page
        assert not re.search(r'id="sidebar-system"[^>]*\shidden', page)
        assert (
            client.post(
                "/config/data", json={"show_page_system": False, "show_page_updates": False}
            ).status_code
            == 200
        )
        assert re.search(r'id="sidebar-system"[^>]*\shidden', client.get("/config").text)
        moved = client.get("/autodarts/cameras", follow_redirects=False)
        assert moved.status_code == 307
        assert moved.headers["location"] == "/integrations/cameras"


def test_engine_pages_and_autodarts_nav_have_direct_launch_links(application, tmp_path):
    with (
        TestClient(application) as client,
        patch("app.config.CONFIG_FILE", tmp_path / "settings.json"),
    ):
        autodarts = client.get("/integrations/autodarts/board").text
        assert re.search(
            r'<a id="ad-open"[^>]*href="https://play\.autodarts\.com/"[^>]*target="_blank"',
            autodarts,
        )
        assert re.search(
            r'<a id="ad-local-open"[^>]*href="http://testserver:3180/"[^>]*target="_blank"',
            autodarts,
        )

        ochecore = client.get("/integrations/ochecore").text
        assert re.search(
            r'<a id="oc-open"[^>]*href="http://testserver:5180/"[^>]*target="_blank"',
            ochecore,
        )

        settings_page = client.get("/config").text
        assert 'data-setting="open_autodarts_play_in_new_tab"' in settings_page
        anchor = re.search(r'<a id="nav-link-play".*?</a>', settings_page, re.S).group()
        assert 'href="/play"' in anchor
        assert "target=" not in anchor

        response = client.post("/config/data", json={"open_autodarts_play_in_new_tab": True})
        assert response.status_code == 200
        assert response.json()["open_autodarts_play_in_new_tab"] is True
        page = client.get("/local").text
        anchor = re.search(r'<a id="nav-link-play".*?</a>', page, re.S).group()
        assert 'href="https://play.autodarts.com/"' in anchor
        assert 'target="_blank"' in anchor


def test_football_setup_defaults_and_board_controls(application):
    with TestClient(application) as client:
        page = client.get("/local").text
        for field, value in (
            ("football-format", "rounds"),
            ("kickoff", "inner"),
            ("movement", "beginner"),
            ("own-goals", "on"),
        ):
            assert re.search(rf'name="{field}" value="{value}" checked', page)
        # The reference board's toggle sits beside End game, on the same row.
        bar = page[page.index('class="game-bar"') : page.index('id="local-detector-detail"')]
        assert 'id="local-stop"' in bar and 'id="football-board-toggle"' in bar
        football = page[page.index('id="local-football"') : page.index('id="local-stage"')]
        assert 'id="football-board-toggle"' not in football
        assert 'Display shape: board to pitch' in page


def test_game_modes_share_one_grid_and_every_card_plays(application):
    with TestClient(application) as client:
        page = client.get("/local").text
        modes = page[page.index('id="game-modes"') : page.index('id="local-setup"')]
        assert modes.count('class="game-modes"') == 1
        assert 'class="game-group">Match' not in modes
        for mode in ("x01", "cricket", "atc", "countup", "bobs27", "shanghai", "c121", "halve", "bulls", "football",
                     "golf", "vault", "fleet", "maze", "mines"):
            assert f'data-mode="{mode}"' in modes
        # The arcade games are all playable; no card waits as coming soon.
        assert 'aria-disabled="true"' not in modes
        for mode in ("shanghai", "football", "golf", "vault", "fleet", "maze", "mines"):
            assert f'data-mode="{mode}" data-category="party"' in modes
        # Party and Arcade are one category: games played for fun.
        assert 'data-filter="arcade"' not in modes and 'data-category="arcade"' not in modes


def test_tv_integration_shows_play_without_the_sidebar(application, tmp_path):
    with (
        TestClient(application) as client,
        patch("app.config.CONFIG_FILE", tmp_path / "settings.json"),
    ):
        for path, display in (("/tv", "tv"), ("/tv/remote", "remote")):
            page = client.get(path)
            assert page.status_code == 200, path
            assert 'id="app-sidebar"' not in page.text and "app-bare" in page.text
            assert f'data-display="{display}"' in page.text
            document = Document()
            document.feed(page.text)
            assert len(document.ids) == len(set(document.ids)), path
            for asset in document.assets:
                assert client.get(asset).status_code == 200, asset
        # Only the TV view has the practice board; both keep Play's game list and its filter.
        assert 'id="local-practice"' in client.get("/tv").text
        assert 'id="local-practice"' not in client.get("/tv/remote").text
        assert 'data-filter="practice"' in client.get("/tv/remote").text
        manage = client.get("/integrations/tv").text
        assert 'href="/tv"' in manage and 'href="/tv/remote"' in manage
        assert 'href="/integrations/tv"' in manage[manage.index('<aside id="app-sidebar"') :]
        assert 'data-integration-card="tv"' in client.get("/integrations").text
        assert client.put("/api/integrations/tv", json={"enabled": False}).status_code == 200
        assert client.get("/tv").status_code == 404
        assert client.get("/tv/remote").status_code == 404


def test_kiosk_lets_one_phone_organise_and_invite_others(application, tmp_path):
    from app.core.integrations.tv.guests import COOKIE, sessions

    sessions.reset()
    with (
        TestClient(application) as client,
        patch("app.config.CONFIG_FILE", tmp_path / "settings.json"),
    ):
        kiosk = client.get("/tv/kiosk")
        assert kiosk.status_code == 200
        assert 'id="tv-kiosk"' in kiosk.text and 'id="local-practice"' in kiosk.text
        document = Document()
        document.feed(kiosk.text)
        assert len(document.ids) == len(set(document.ids))
        for asset in document.assets:
            assert client.get(asset).status_code == 200, asset
        owner = client.get("/api/tv/session").json()
        code = owner["code"]
        assert owner["role"] == "owner" and owner["join_url"].endswith(f"/j/{code}")
        assert "invite_url" not in owner

        # Opening the scanned link only asks; joining takes the button.
        phone = TestClient(application)
        assert phone.get(f"/j/{code}").status_code == 200
        assert client.get("/api/tv/session").json()["code"] == code
        assert phone.post("/j", data={"code": "0000" if code != "0000" else "0001"}).status_code == 404
        joined = phone.post("/j", data={"code": code}, follow_redirects=False)
        assert joined.status_code == 303 and joined.headers["location"] == "/tv/guest"
        assert COOKIE in phone.cookies
        page = phone.get("/tv/guest").text
        assert 'data-display="guest"' in page and 'id="tv-guest-bar"' in page
        assert 'href="/tv/guest/tournament"' in page
        assert 'data-tournaments="/tv/guest/tournament"' in phone.get("/tv/guest/tournament").text

        # The code is taken: the kiosk hides it and a second phone cannot use it.
        status = client.get("/api/tv/session").json()
        assert status["code"] is None and status["organisers"] == 1
        other = TestClient(application)
        assert other.post("/j", data={"code": code}).status_code == 404
        assert other.get("/tv/guest").text.count('id="tv-join-title"') == 1

        # The organiser invites a co-organiser with a longer code.
        invite = phone.get("/api/tv/session").json()["invite_url"]
        invite_code = invite.rsplit("/", 1)[1]
        assert 'type="hidden" name="code"' in other.get(f"/j/{invite_code}").text
        assert other.post("/j", data={"code": invite_code}, follow_redirects=False).status_code == 303
        assert client.get("/api/tv/session").json()["organisers"] == 2

        # Organisers run games but not Oche's settings.
        assert phone.post("/api/local/stop", json={}).status_code != 403
        refused = phone.put("/api/integrations/tv", json={"enabled": False})
        assert refused.status_code == 403
        assert client.get("/tv/kiosk").status_code == 200

        # Ending the session forgets every phone and shows a new code.
        assert phone.post("/api/tv/session/end", json={}).json() == {"ended": True}
        assert other.get("/api/tv/session").json()["role"] == "ended"
        assert client.get("/api/tv/session").json()["code"]
        assert client.put("/api/integrations/tv", json={"enabled": False}).status_code == 200
        assert client.get("/tv/kiosk").status_code == 404
        assert client.get("/j").status_code == 404


def test_tv_look_is_shared_by_the_owner_and_an_organising_phone(application, tmp_path):
    from app.core.integrations.tv.guests import sessions

    sessions.reset()
    with (
        TestClient(application) as client,
        patch("app.config.CONFIG_FILE", tmp_path / "settings.json"),
    ):
        assert client.get("/api/tv/look").json() == {"theme": "oche", "board": "look", "heatmap": True, "scenes": True}
        tv = client.get("/tv").text
        assert 'id="tv-scene"' in tv and "/static/integrations/tv/looks.css" in tv and "look.js" in tv
        assert 'id="tv-look-form"' in client.get("/integrations/tv").text
        assert client.put("/api/tv/look", json={"theme": "neon"}).status_code == 422
        phone = TestClient(application)
        code = phone.get("/api/tv/session").json()["code"]
        phone.post("/j", data={"code": code})
        assert 'id="tv-guest-look-dialog"' in phone.get("/tv/guest").text
        changed = phone.put("/api/tv/look", json={"theme": "pop", "board": "neon", "heatmap": False, "scenes": True})
        assert changed.status_code == 200
        assert client.get("/api/tv/look").json()["theme"] == "pop"

        # The owner names the place for the kiosk; an organising phone cannot.
        assert client.get("/api/tv/session").json()["name"] == ""
        assert 'id="tv-kiosk-name-form"' in client.get("/integrations/tv").text
        assert client.put("/api/tv/kiosk", json={"name": "  The Dart Room "}).json() == {"name": "The Dart Room"}
        assert client.put("/api/tv/kiosk", json={"name": "x" * 41}).status_code == 422
        assert phone.put("/api/tv/kiosk", json={"name": "Hacked"}).status_code == 403
        assert phone.get("/api/tv/session").json()["name"] == "The Dart Room"
        # The kiosk shows the name as soon as it loads, before its script runs.
        kiosk = client.get("/tv/kiosk").text
        assert 'id="tv-kiosk-name" class="tv-kiosk-name">The Dart Room</p>' in kiosk


def test_players_page_for_the_owner_and_an_organising_phone(application, tmp_path):
    from app.core.integrations.tv.guests import sessions

    sessions.reset()
    with (
        TestClient(application) as client,
        patch("app.config.CONFIG_FILE", tmp_path / "settings.json"),
    ):
        page = client.get("/local/players")
        assert page.status_code == 200 and 'id="players-list"' in page.text
        document = Document()
        document.feed(page.text)
        for asset in document.assets:
            assert client.get(asset).status_code == 200, asset
        assert 'href="/local/players"' in client.get("/local").text
        ana = client.post("/api/players", json={"name": "Ana"}).json()
        assert client.post("/api/players", json={"name": "ana"}).status_code == 409
        phone = TestClient(application)
        phone.post("/j", data={"code": phone.get("/api/tv/session").json()["code"]})
        assert 'data-display="guest"' in phone.get("/tv/guest/players").text
        assert 'href="/tv/guest/players"' in phone.get("/tv/guest").text
        assert phone.post("/api/players", json={"name": "Bo"}).status_code == 200
        # Only the owner forgets a player.
        assert phone.delete(f"/api/players/{ana['id']}").status_code == 403
        assert client.delete(f"/api/players/{ana['id']}").status_code == 200


def test_guest_session_ends_after_a_quiet_spell():
    from app.core.integrations.tv.guests import IDLE_SECONDS, GuestSessions

    now = [0.0]
    sessions = GuestSessions(clock=lambda: now[0])
    token = sessions.claim(sessions.join)
    assert token and sessions.claim(sessions.join) is None
    now[0] += IDLE_SECONDS - 1
    assert sessions.organiser(token)
    now[0] += IDLE_SECONDS + 1
    assert not sessions.organiser(token)
    assert sessions.status()["code"] == sessions.join


def test_camera_card_and_sidebar_share_persisted_visibility(application, tmp_path):
    with (
        TestClient(application) as client,
        patch("app.config.CONFIG_FILE", tmp_path / "settings.json"),
    ):
        before = client.get("/config/data").json()
        for enabled in (False, True):
            assert client.post("/config/data", json={"show_page_cameras": enabled}).status_code == 200
            page = client.get("/integrations").text
            assert re.search(rf'id="cameras-toggle"[^>]*aria-checked="{str(enabled).lower()}"', page)
            assert bool(re.search(r'id="nav-link-cameras"[^>]*\shidden', page)) != enabled
            assert bool(re.search(r'id="cameras-settings"[^>]*\shidden', page)) != enabled
            saved = client.get("/config/data").json()
            assert saved == {**before, "show_page_cameras": enabled}
            # A fresh page uses the same saved setting as the Integrations card.
            assert (
                bool(re.search(r'id="nav-link-cameras"[^>]*\shidden', client.get("/supervisor").text))
                != enabled
            )


def test_direct_workspace_urls_refresh_and_camera_aliases_remain_available(application):
    with TestClient(application) as client:
        for path in HOME_ROUTES:
            response = client.get(path)
            assert response.status_code == 200, path
            assert 'id="core-main"' in response.text
            assert 'href="/integrations/cameras"' in response.text
            assert 'href="/integrations/caller"' in response.text
            assert response.headers["Cache-Control"] == "no-cache"
        assert "Camera Enhancer" in client.get("/integrations/cameras").text
        for legacy in ("/supervisor?service=cameras", "/autodarts/cameras"):
            response = client.get(legacy, follow_redirects=False)
            assert response.status_code == 307
            assert response.headers["location"] == "/integrations/cameras"


def test_appearance_and_connection_persist_in_the_same_runtime(application):
    with TestClient(application) as client:
        assert client.patch("/api/ui", json={"theme": "dark"}).status_code == 200
        assert 'data-theme="dark"' in client.get("/").text
        assert 'data-theme="dark"' in client.get("/config").text
        assert client.put("/api/autodarts/config", json={"client_id": "oche-test"}).status_code == 200
        assert client.get("/api/autodarts/config").json()["client_id"] == "oche-test"


def test_restart_requires_launcher_and_serializes_with_updates(application, tmp_path):
    with TestClient(application) as client, patch.object(store, "DATA", tmp_path):
        with patch.dict("os.environ", {"OCHE_LAUNCHER": ""}):
            assert client.post("/system/restart").status_code == 409
        with (
            patch.dict("os.environ", {"OCHE_LAUNCHER": "1"}),
            patch.object(store, "ROOT", tmp_path / "modules"),
        ):
            assert client.post("/system/restart", headers={"Origin": "https://other.test"}).status_code == 403
            assert client.post("/system/restart").status_code == 202
            assert (tmp_path / "state/restart-oche").exists()
            store.write_state("oche", {"pending": True, "active": "2.0.1"})
            assert client.post("/system/restart").status_code == 409
            # Oche is listed first, above the modules it updates.
            assert [m["name"] for m in client.get("/updates/status").json()["modules"]] == [
                "oche",
                "autodarts",
            ]


def test_core_configuration_reads_the_oche_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("OCHE_CORE_CLIENT_ID", "current-client")
    assert Settings(_env_file=None, data_dir=tmp_path).client_id == "current-client"
    monkeypatch.delenv("OCHE_CORE_CLIENT_ID")
    assert Settings(_env_file=None, data_dir=tmp_path).client_id == ""


def test_home_opens_play_and_overview_is_removed(application):
    with TestClient(application) as client:
        response = client.get("/", follow_redirects=False)
        assert response.status_code == 307
        assert response.headers["location"] == "/local"
        play = client.get("/")
        assert play.url.path == "/local"
        assert 'class="brand" href="/local"' in play.text
        assert 'data-label="Play" aria-current=page' in play.text
        workspace = client.get("/integrations").text
        assert 'data-view="overview"' not in workspace
        assert 'id="overview-phase"' not in workspace
        assert 'data-view="integrations"' in workspace


def test_the_led_matrices_scroll_where_to_type_the_join_code(application, tmp_path, monkeypatch):
    from app.core.integrations.tv.guests import sessions

    sessions.reset()
    monkeypatch.setattr("app.core.integrations.tv.guests.lan_address", lambda: "10.0.0.9")
    monkeypatch.delenv("OCHE_PORT", raising=False)
    with (
        TestClient(application) as client,
        patch("app.config.CONFIG_FILE", tmp_path / "settings.json"),
    ):
        runtime = application.state.runtime

        def text():
            runtime._join_text = (0.0, None)  # Skip the one-second cache.
            return runtime.join_text()

        code = client.get("/api/tv/session").json()["code"]
        assert text() == f"10.0.0.9/J  {code}"
        # The real state between games reaches a panel's text, not only a made-up idle one.
        from app.core.integrations.wled.service import Matrix, matrix_text

        view = runtime.matrix_view()
        assert view["phase"] in {"idle", "waiting"} and not view["players"]
        assert matrix_text(Matrix(width=16, height=16), view, None) == f"10.0.0.9/J  {code}"
        client.put("/api/public", json={"home": "example.com", "host": "darts.example.com"})
        code = client.get("/api/tv/session").json()["code"]
        assert text() == f"EXAMPLE.COM  {code}"

        # The owner can switch it off on the TV view page.
        assert client.get("/api/tv/session").json()["matrix"] is True
        assert 'id="tv-kiosk-matrix"' in client.get("/integrations/tv").text
        assert client.put("/api/tv/kiosk/matrix", json={"enabled": False}).json() == {"matrix": False}
        assert text() is None
        client.put("/api/tv/kiosk/matrix", json={"enabled": True})

        # Nothing during a game, nor once a phone organises.
        client.post("/api/local/start", json={"input": "manual"})
        assert text() is None
        runtime._join_text = (0.0, None)
        assert runtime.matrix_view()["join_text"] is None
        client.post("/api/local/stop", json={})
        assert text()
        phone = TestClient(application)
        phone.post("/j", data={"code": code})
        assert text() is None
