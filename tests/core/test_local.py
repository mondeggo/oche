import asyncio
import json
import random
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core import bots
from app.core.errors import ConnectionProblem
from app.core.events import Coords, EventBus, Segment
from app.core.integrations.caller.service import CallerConfig, call_parts
from app.core.local import LocalCorrection, LocalDart, LocalGames, LocalOptions
from app.main import create_app


@pytest.fixture
def local(tmp_path):
    game = LocalGames(tmp_path, None, EventBus(capacity=500))
    game.start(LocalOptions(players=["Alice", "Bob"], input="manual", starting_score=301))
    return game


def hit(game, number=20, multiplier=3):
    game.throw(LocalDart(number=number, multiplier=multiplier).segment())


def events(game, name):
    return [event for event in game.bus.normalized_history if event.event == name]


def board(*darts, status="Throw", event="Throw detected"):
    return {
        "status": status,
        "event": event,
        "numThrows": len(darts),
        "throws": [{"segment": {"number": n, "multiplier": m}} for n, m in darts],
    }


def test_scoring_normalized_visit_and_caller_contract(local):
    for _ in range(3):
        hit(local)
    assert local.game_state()["remaining"] == 121
    assert local.game_state()["phase"] == "takeout"
    throws = events(local, "throw")
    assert len(throws) == 3
    assert [e.data["dart"]["position"] for e in throws] == [1, 2, 3]
    assert all(e.data["player"]["is_local"] for e in throws)
    end = events(local, "turn_end")[-1]
    assert end.data["score"] == 180
    assert call_parts(end, CallerConfig()) == [["180"]]
    local.next_turn()
    assert local.game_state()["player"]["name"] == "Bob"
    assert local.game_state()["remaining"] == 301
    assert local.game_state()["phase"] == "ready"
    assert len(events(local, "takeout_started")) == len(events(local, "takeout_finished")) == 1
    assert events(local, "turn_started")[-1].data["player"]["name"] == "Bob"


def test_bust_restores_whole_visit_and_undo_reopens_it(local):
    # 301 -> 121 -> 1 is a bust in double out.
    for _ in range(3):
        hit(local)
    local.next_turn()
    hit(local, 0, 1)
    local.next_turn()
    hit(local)
    hit(local)
    assert local.game_state()["remaining"] == 121
    assert events(local, "bust")[-1].data["score"] == 0
    with pytest.raises(ConnectionProblem):
        hit(local)
    local.undo()
    assert local.game_state()["remaining"] == 61
    assert not local.saved.frame.turns[0].busted
    assert events(local, "throw_removed")


@pytest.mark.parametrize(
    "double_out,finish,winner", [(True, (1, 1), -1), (False, (1, 1), 0), (True, (25, 2), 0)]
)
def test_checkout_rules_and_win_events(tmp_path, double_out, finish, winner):
    game = LocalGames(tmp_path, None, EventBus())
    game.start(LocalOptions(input="manual", starting_score=301, double_out=double_out))
    if finish == (25, 2):
        visits = [[(20, 3)] * 3, [(17, 3), (20, 1)]]  # 301 -> 121 -> 50
    else:
        visits = [[(20, 3)] * 3, [(20, 3), (20, 3)]]  # Straight out allows 1.
        if double_out:
            visits[-1] = [(20, 3), (19, 3), (1, 1)]  # Leave 3, then invalid single 3 below.
            finish = (3, 1)
    for visit in visits:
        for number, multiplier in visit:
            hit(game, number, multiplier)
        game.next_turn()
    hit(game, *finish)
    assert game.saved.frame.winner == winner
    if winner >= 0:
        assert [e.event for e in game.bus.normalized_history][-3:] == ["checkout", "leg_win", "match_win"]
        assert game.game_state()["remaining"] == 0
        game.undo()
        assert game.saved.frame.winner == -1
    else:
        assert events(game, "bust")


def test_saved_game_restores_silently_and_completed_game_does_not_resume(local, tmp_path):
    hit(local)
    restored = LocalGames(tmp_path, None, EventBus())
    assert restored.active
    assert restored.game_state()["remaining"] == 241
    assert restored.game_state()["phase"] == "ready"
    assert not restored.bus.normalized_history
    restored.stop()
    assert not LocalGames(tmp_path, None, EventBus()).active


def test_failed_save_does_not_change_scores_or_emit(local, monkeypatch):
    before = local.status()
    count = len(local.bus.normalized_history)

    def fail(*args, **kwargs):
        raise ConnectionProblem("Disk full")

    monkeypatch.setattr("app.core.local.write_private_json", fail)
    with pytest.raises(ConnectionProblem):
        hit(local)
    assert local.status() == before
    assert len(local.bus.normalized_history) == count


def test_corrupt_saved_frame_is_reported_and_replaceable(local, tmp_path):
    data = local.saved.model_dump(mode="json", by_alias=True)
    data["frame"]["turns"] = []
    local.path.write_text(json.dumps(data), encoding="utf-8")
    game = LocalGames(tmp_path, None, EventBus())
    assert not game.active
    assert game.error
    game.start(LocalOptions(input="manual"))
    assert game.active and not game.error


def test_round_wrap_and_short_visit(local):
    for _ in range(2):
        hit(local, 0, 1)
        local.next_turn()
    assert local.saved.frame.round == 1
    assert local.saved.frame.player == 0
    assert len(events(local, "turn_end")) == 2


@pytest.mark.parametrize("number,multiplier", [(21, 1), (24, 2), (25, 3)])
def test_invalid_segments(local, number, multiplier):
    with pytest.raises(ConnectionProblem):
        hit(local, number, multiplier)


@pytest.mark.parametrize(
    "options",
    [
        {"players": [""]},
        {"players": []},
        {"players": ["x"] * 9},
        {"players": ["x" * 61]},
        {"starting_score": 999},
    ],
)
def test_invalid_options(options):
    with pytest.raises(ValidationError):
        LocalOptions(**options)


@pytest.fixture
def detected(tmp_path):
    game = LocalGames(tmp_path, None, EventBus(capacity=500))
    game.start(LocalOptions(starting_score=301))
    return game


def test_detector_requires_empty_baseline_and_deduplicates(detected):
    detected.consume_board(board((20, 3)))
    assert not events(detected, "throw")
    detected.consume_board(board(event="Takeout finished"))
    assert detected.armed
    for count in range(1, 4):
        detected.consume_board(board(*([(20, 3)] * count)))
        detected.consume_board(board(*([(20, 3)] * count)))
    assert len(events(detected, "throw")) == 3
    detected.consume_board(board(*([(20, 3)] * 3), status="Takeout", event="Takeout started"))
    # Removal snapshots must not undo the already scored visit.
    detected.consume_board(board((20, 3), status="Takeout", event="Takeout started"))
    detected.consume_board(board(event="Takeout finished"))
    detected.consume_board(board(event="Takeout finished"))
    assert detected.saved.frame.game_scores == [121]
    assert len(detected.saved.frame.turns) == 2
    assert len(events(detected, "turn_end")) == 1
    assert len(events(detected, "takeout_finished")) == 1


def test_detector_correction_is_an_edit_not_an_extra_throw(detected):
    detected.consume_board(board())
    detected.consume_board(board((20, 3)))
    detected.consume_board(board((5, 1)))
    assert detected.saved.frame.game_scores == [296]
    assert len(events(detected, "throw")) == 1
    assert len(events(detected, "throw_corrected")) == 1


def test_detector_counts_miss_and_rejects_manual_mutations(detected):
    detected.consume_board(board())
    detected.consume_board(board((0, 0), (20, 3)))
    assert len(events(detected, "throw")) == 2
    assert detected.saved.frame.game_scores == [241]
    with pytest.raises(ConnectionProblem):
        hit(detected)
    with pytest.raises(ConnectionProblem):
        detected.undo()


def test_next_turn_with_darts_still_on_the_board_waits_for_a_clear_board(detected):
    detected.consume_board(board())
    detected.consume_board(board((20, 3), (20, 3)))
    # The third dart was not seen: the visit is passed on with the darts still in.
    detected.next_turn()
    assert len(detected.saved.frame.turns) == 2 and not detected.armed
    detected.consume_board(board((20, 3), (20, 3)))
    assert detected.saved.frame.turns[0].throws == []
    detected.consume_board(board(event="Takeout finished"))
    assert detected.armed and len(detected.saved.frame.turns) == 2
    detected.consume_board(board((1, 1)))
    assert [dart.segment.name for dart in detected.saved.frame.turns[0].throws] == ["S1"]


def correction(game, index, number, multiplier=1):
    return LocalCorrection(turn_id=game.saved.frame.turns[0].id, index=index, number=number, multiplier=multiplier)


def test_a_detected_dart_put_right_stays_right_and_is_passed_on(detected):
    detected.consume_board(board())
    detected.consume_board(board((0, 0)))
    assert detected.correct(correction(detected, 0, 20, 3)) == (1, "T20", None)
    assert detected.saved.frame.game_scores == [241]
    # The detector still reports a miss, then its next dart: the correction holds.
    detected.consume_board(board((0, 0), (5, 1)))
    assert [dart.segment.name for dart in detected.saved.frame.turns[0].throws] == ["T20", "S5"]
    assert detected.saved.frame.game_scores == [236]
    # The engine took the correction: its report now agrees.
    detected.consume_board(board((20, 3), (5, 1)))
    assert [dart.segment.name for dart in detected.saved.frame.turns[0].throws] == ["T20", "S5"]
    assert detected.correct(correction(detected, 1, 25, 2)) == (2, "DB", None)
    assert detected.correct(correction(detected, 1, 0)) == (2, "MISS", None)
    # Placed on the board: the dart keeps where it is, and the engine is told.
    placed = correction(detected, 0, 18, 1).model_copy(update={"x_mm": 25.5, "y_mm": 33.2})
    assert detected.correct(placed) == (1, "S18", [25.5, 33.2])
    assert detected.saved.frame.turns[0].throws[0].coords.x == pytest.approx(25.5 / 170)
    detected.consume_board(board((0, 0), (5, 2)))
    assert detected.saved.frame.turns[0].throws[0].coords.y == pytest.approx(33.2 / 170)


def test_a_dart_detection_missed_can_be_added_and_later_darts_follow_it(detected):
    detected.consume_board(board())
    detected.consume_board(board((20, 1)))
    # Dart 2 was not seen: added by hand. The engine does not know it.
    assert detected.correct(correction(detected, 1, 19, 3)) is None
    detected.consume_board(board((20, 1), (5, 1)))
    assert [dart.segment.name for dart in detected.saved.frame.turns[0].throws] == ["S20", "T19", "S5"]
    assert detected.saved.frame.game_scores == [301 - 20 - 57 - 5]
    # Putting right the engine's second dart (S5) tells it about dart 2.
    assert detected.correct(correction(detected, 2, 1, 1)) == (2, "S1", None)
    with pytest.raises(ConnectionProblem):
        detected.correct(correction(detected, 0, 1, 1).model_copy(update={"turn_id": "old"}))


def test_manual_darts_can_be_put_right_too(local):
    hit(local, 20, 3)
    hit(local, 5, 1)
    assert local.correct(correction(local, 0, 19, 3)) is None
    assert [dart.segment.name for dart in local.saved.frame.turns[0].throws] == ["T19", "S5"]
    with pytest.raises(ConnectionProblem):
        local.correct(correction(local, 2, 20, 1))


def test_unexpected_reset_and_reconnect_do_not_replay_darts(detected):
    detected.consume_board(board())
    detected.consume_board(board((20, 3)))
    detected.consume_board(board(event="Started"))
    assert not detected.armed
    detected.consume_board(board((20, 3), (20, 3)))
    assert len(events(detected, "throw")) == 1
    detected.consume_board(board())
    detected.next_turn()
    detected.consume_board(board((20, 3)))
    assert len(events(detected, "throw")) == 2
    assert detected.saved.frame.game_scores == [181]


def test_detector_reset_removes_its_darts_and_keeps_scoring(detected):
    detected.consume_board(board())
    detected.consume_board(board((20, 3)))
    detected.consume_board(board(event="Manual reset"))
    assert detected.armed
    assert detected.saved.frame.game_scores == [301]
    assert detected.saved.frame.turns[0].throws == []
    assert len(detected.saved.frame.turns) == 1
    assert len(events(detected, "manual_reset")) == len(events(detected, "throw_removed")) == 1
    detected.consume_board(board((19, 1)))
    assert detected.saved.frame.game_scores == [282]


def test_stopped_detector_preserves_visit_and_requires_running_detection(detected):
    detected.consume_board(board())
    detected.consume_board(board((20, 3)))
    detected.consume_board({"status": "Stopped", "event": "Stopped", "running": False, "numThrows": 0})
    assert detected.detector_state == "stopped"
    assert detected.detector_error == "Local detection is stopped."
    assert not detected.armed
    assert not detected.game_state()["available"]
    assert detected.saved.frame.game_scores == [241]
    assert len(events(detected, "throw")) == 1
    # Starting detection restores transport readiness, while the interrupted
    # visit still needs explicit acceptance before the next player's throws.
    detected.consume_board({"status": "Throw", "event": "Started", "running": True, "numThrows": 0})
    assert not detected.armed
    detected.next_turn()
    assert detected.armed
    assert detected.saved.frame.game_scores == [241]


@pytest.mark.parametrize(
    "payload",
    [
        None,
        {},
        {"status": "Throw", "numThrows": 1},
        {"status": "Throw", "numThrows": 2, "throws": []},
        board((25, 3)),
        board((21, 1)),
    ],
)
def test_invalid_or_unsupported_detector_never_scores(detected, payload):
    with pytest.raises((ConnectionProblem, ValidationError)):
        detected.consume_board(payload)
    assert detected.saved.frame.game_scores == [301]
    assert not events(detected, "throw")


async def test_polling_only_calls_loopback_and_stops_cleanly(tmp_path, monkeypatch):
    monkeypatch.setattr("app.core.board.local.connect", AsyncMock(side_effect=OSError))
    requests = []
    received = asyncio.Event()

    def respond(request):
        requests.append(str(request.url))
        received.set()
        return httpx.Response(200, json=board())

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
        game = LocalGames(tmp_path, http, EventBus())
        game.start(LocalOptions())
        task = asyncio.create_task(game.run())
        async with asyncio.timeout(2):
            await received.wait()
        assert game.armed
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        assert requests == ["http://127.0.0.1:3180/api/state"]


async def test_inflight_detector_response_cannot_score_the_next_player(tmp_path, monkeypatch):
    monkeypatch.setattr("app.core.board.local.connect", AsyncMock(side_effect=OSError))
    received, release, processed = asyncio.Event(), asyncio.Event(), asyncio.Event()

    async def respond(request):
        received.set()
        await release.wait()
        return httpx.Response(200, json=board((20, 3)))

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
        game = LocalGames(tmp_path, http, EventBus())
        game.start(LocalOptions(players=["Alice", "Bob"]))
        game.consume_board(board())
        game.consume_board(board((20, 3)))
        game.consume_board(board(event="Started"))
        assert not game.armed
        task = asyncio.create_task(game.run())
        try:
            await asyncio.wait_for(received.wait(), 2)
            # User clears the board and advances while an older request is in flight.
            game.next_turn()
            game.consume_board = lambda data: processed.set()
            release.set()
            # A later poll uses the new visit; only that poll may consume a response.
            await asyncio.wait_for(processed.wait(), 2)
            assert game.saved.frame.game_scores == [441, 501]
            assert len(events(game, "throw")) == 1
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


def test_local_api_offline_source_switch_and_persistence(settings):
    def unexpected(request):
        pytest.fail(f"Offline game contacted {request.url}")

    app = create_app(settings, transport=httpx.MockTransport(unexpected))
    with TestClient(app) as client:
        assert client.get("/local").status_code == 200
        assert client.post("/api/local/throw", json={"number": 20, "multiplier": 3}).status_code == 409
        result = client.post("/api/local/start", json={"input": "manual", "players": ["Alice", "Bob"]})
        assert result.status_code == 200
        assert client.get("/api/status").json()["cloud"]["state"] == "paused_for_local_game"
        assert client.post("/api/local/start", json={"input": "manual"}).status_code == 409
        for _ in range(3):
            assert client.post("/api/local/throw", json={"number": 20, "multiplier": 3}).status_code == 200
        assert client.get("/api/game").json()["remaining"] == 321
        assert client.get("/api/game").json()["source"] == "local"
        assert client.get("/readyz").status_code == 200
        assert client.post("/api/local/next", json={}).status_code == 200
        assert client.get("/api/game").json()["player"]["name"] == "Bob"
    with TestClient(create_app(settings, transport=httpx.MockTransport(unexpected))) as client:
        assert client.get("/api/local").json()["active"]
        assert not client.get("/api/events").json()
        assert client.post("/api/local/stop", json={}).status_code == 200
        assert client.get("/api/game").json().get("source") != "local"


def test_play_setup_reports_the_engine_readiness_before_a_game(settings, monkeypatch):
    # Before a game the board feed is closed, so Play reads the engine's readiness instead.
    def detector(request):
        assert request.url.path == "/api/state"
        return httpx.Response(200, json={"connected": True, "running": True, "status": "throw", "throws": []})

    monkeypatch.setattr("app.services.engines.process_status", lambda: {"status": "running", "pid": 7})
    with TestClient(create_app(settings, transport=httpx.MockTransport(detector))) as client:
        local = client.get("/api/local").json()
        assert not local["active"]
        assert local["detector"]["state"] != "connected"
        assert local["readiness"]["state"] == "detecting"
    monkeypatch.setattr("app.services.engines.process_status", lambda: {"status": "stopped", "pid": None})
    with TestClient(create_app(settings, transport=httpx.MockTransport(detector))) as client:
        assert client.get("/api/local").json()["readiness"]["state"] == "stopped"


def test_practice_board_reads_darts_without_scoring(tmp_path):
    game = LocalGames(tmp_path, None, EventBus())
    game.read_live(
        {
            "status": "throw",
            "throws": [
                {"segmentNumber": 20, "multiplier": 3, "bed": "Triple", "coordsX": 0.01, "coordsY": 0.6},
                {"segmentNumber": 5, "multiplier": 0, "bed": "Outside"},
            ],
        }
    )
    assert [dart["segment"]["name"] for dart in game.live["darts"]] == ["T20", "MISS"]
    assert game.live["darts"][0]["coords"] == {"x": 0.01, "y": 0.6}
    assert not game.bus.normalized_history
    game.read_live({"status": "throw", "numThrows": 2, "throws": []})
    assert game.live["darts"] == [] and game.live["error"]


def test_live_api_keeps_the_feed_open_for_a_practice_board(settings):
    with TestClient(create_app(settings)) as client:
        local = client.app.state.runtime.local
        assert not local.wants_feed()
        live = client.get("/api/local/live").json()
        assert live["board"] is None and "state" in live["readiness"]
        assert local.wants_feed()


def test_local_api_validation_and_origin_guards(settings):
    with TestClient(create_app(settings)) as client:
        assert client.post("/api/local/start", json={"input": "manual", "players": []}).status_code == 422
        assert (
            client.post("/api/local/start", json={}, headers={"Origin": "https://evil.example"}).status_code
            == 403
        )
        assert client.post("/api/local/start", content="{}").status_code == 415
        assert client.post("/api/local/start", json={"input": "manual"}).status_code == 200
        assert client.post("/api/local/throw", json={"number": 25, "multiplier": 3}).status_code == 409
        assert client.post("/api/local/throw", json={"number": "20", "multiplier": 3}).status_code == 422


def test_detector_restart_silently_restores_scores_and_requires_clear(detected, tmp_path):
    detected.consume_board(board())
    detected.consume_board(board((20, 3)))
    game = LocalGames(tmp_path, None, EventBus())
    game.consume_board(board((20, 3)))
    assert not game.armed
    assert game.saved.frame.game_scores == [241]
    assert not game.bus.normalized_history


def test_bust_detector_extra_physical_darts_cannot_score_or_crash(detected):
    detected.consume_board(board())
    detected.consume_board(board(*([(20, 3)] * 3)))
    detected.consume_board(board(event="Takeout finished"))
    detected.consume_board(board((20, 3), (20, 3), (20, 3)))
    assert detected.saved.frame.turns[0].busted
    detected.consume_board(board((20, 3), (20, 3), (19, 3)))
    assert detected.saved.frame.game_scores == [121]
    assert len(detected.saved.frame.turns[0].throws) == 2


def test_bot_board_geometry_routes_and_levels():
    assert bots.segment_at(0, 103).name == "T20"
    assert bots.segment_at(0, 0).name == "D25"
    assert bots.segment_at(0, 12).name == "S25"
    assert bots.segment_at(166, 0).name == "D6"
    assert bots.segment_at(0, 200).name == "MISS"
    assert bots.target(501, 3, True) == "T20"
    assert bots.target(40, 1, True) == "D20"
    assert bots.target(170, 3, True) == "T20"
    assert bots.target(3, 1, True) == "1"  # No one-dart finish: set up a double.
    assert bots.target(3, 1, False) == "3"  # A single 3 is easier than treble 1.
    rng = random.Random(7)

    def average(level):
        darts = [bots.throw("T20", level, rng)[0] for _ in range(4000)]
        return 3 * sum(dart.number * dart.multiplier for dart in darts) / 4000

    weak, strong = average(1), average(11)
    assert 15 < weak < 35
    assert 110 < strong < 140


def test_bot_visits_play_themselves_and_block_manual_input(tmp_path):
    game = LocalGames(tmp_path, None, EventBus(capacity=500))
    game.random = random.Random(3)
    options = LocalOptions(players=["Alice", {"name": "Robo", "bot": 11}], input="manual", bot_speed="fast")
    assert options.players[0].bot is None
    game.start(options)
    hit(game)
    game.next_turn()
    assert game.bot_level == 11
    with pytest.raises(ConnectionProblem):
        hit(game)
    with pytest.raises(ConnectionProblem):
        game.next_turn()
    now = 0.0
    while game.bot_level is not None:
        now += 0.1
        game.bot_step(now)
    assert now >= 3 * bots.SPEEDS["fast"][0] + bots.SPEEDS["fast"][1]
    bot_turn = game.saved.frame.turns[1]
    assert len(bot_turn.throws) == 3 or bot_turn.busted
    assert game.saved.frame.player == 0
    assert game.status()["options"]["players"][1] == {"name": "Robo", "bot": 11, "auto": None, "difficulty": None, "profile": None, "guest": False}


def test_bot_turn_ignores_detection_and_counts_as_available(tmp_path):
    game = LocalGames(tmp_path, None, EventBus(capacity=500))
    game.start(LocalOptions(players=[{"name": "Robo", "bot": 3}]))
    assert game.scoring_key() is None
    assert game.game_state()["available"]


@pytest.mark.parametrize("bot", [0, 12, "5"])
def test_invalid_bot_levels(bot):
    with pytest.raises(ValidationError):
        LocalOptions(players=[{"name": "Robo", "bot": bot}])


@pytest.mark.parametrize("player", [{"auto": "insane"}, {"auto": "easy", "bot": 3}])
def test_invalid_auto_bots(player):
    with pytest.raises(ValidationError):
        LocalOptions(players=[{"name": "Robo", **player}])


def test_auto_bot_level_follows_the_players_average():
    # Before anyone throws, an auto bot plays near the starting average.
    assert bots.auto_level("medium", []) == pytest.approx(3.0)
    visits = [60] * 30
    easy, medium, hard = (bots.auto_level(mode, visits) for mode in ("easy", "medium", "hard"))
    average = (bots.PRIOR_AVERAGE * bots.PRIOR_VISITS + sum(visits)) / (bots.PRIOR_VISITS + len(visits))
    assert medium == pytest.approx((average - 15) / 10)
    assert easy < medium < hard
    assert bots.auto_level("easy", [0] * 50) == 1
    assert bots.auto_level("hard", [180] * 50) == 11
    assert bots.spread(4) == bots.SPREAD[4] and bots.spread(11) == pytest.approx(bots.SPREAD[11])
    assert bots.SPREAD[5] < bots.spread(4.5) < bots.SPREAD[4]
    rng = random.Random(11)
    darts = [bots.throw("T20", 4.5, rng)[0] for _ in range(6000)]
    # Between whole levels the bot still scores about 10 * level + 15 per visit.
    assert 54 < 3 * sum(dart.number * dart.multiplier for dart in darts) / 6000 < 66


def test_auto_bot_matches_human_visits_only(tmp_path):
    game = LocalGames(tmp_path, None, EventBus(capacity=500))
    game.random = random.Random(5)
    players = ["Alice", {"name": "Robo", "auto": "hard"}, {"name": "Max", "bot": 11}]
    game.start(LocalOptions(players=players, input="manual", bot_speed="fast"))
    assert game.bot_level is None
    for _ in range(3):
        hit(game)
    game.next_turn()
    assert game.human_visits() == [180]
    assert game.bot_level == pytest.approx(bots.auto_level("hard", [180]))
    now = 0.0
    while game.saved.frame.player != 0:
        now += 0.1
        game.bot_step(now)
    # The other bots' visits do not move the auto bot.
    assert game.human_visits() == [180]
    assert game.status()["options"]["players"][1] == {"name": "Robo", "bot": None, "auto": "hard", "difficulty": None, "profile": None, "guest": False}


def test_dart_positions_from_detector_and_bots_are_kept_for_the_board(detected, tmp_path):
    detected.consume_board(board())
    state = board((20, 3), (19, 1))
    state["throws"][0]["coords"] = {"x": -0.01, "y": 0.6}
    state["throws"][1]["coords"] = {"x": "far", "y": None}
    detected.consume_board(state)
    first, second = detected.saved.frame.turns[0].throws
    assert first.coords.model_dump() == {"x": -0.01, "y": 0.6}
    assert second.coords is None
    assert detected.status()["options"]["show_board"] is True
    assert detected.status()["options"]["random_names"] is False

    segment, coords = bots.throw("T20", 11, random.Random(1))
    assert bots.segment_at(coords.x * bots.DOUBLE[1], coords.y * bots.DOUBLE[1]) == segment


def flat(bed, multiplier, name, number, x=0.0, y=0.5, failed=False):
    """A throw as Autodarts 2.1.1 and OcheCore list it."""
    return {
        "bed": bed, "bouncer": False, "coordsX": x, "coordsY": y, "failed": failed,
        "method": "UnanimousCam", "multiplier": multiplier, "segmentName": name, "segmentNumber": number,
    }


def flat_board(event, status, *throws):
    return {"connected": True, "event": event, "running": True, "status": status, "throws": list(throws)}


def test_autodarts_211_visit_scores_and_advances(detected):
    # One visit as the installed board sent it on 2026-11-05, including the first dart
    # listed under the preceding reset and the reset after the takeout.
    t20 = flat("Triple", 3, "T20", 20, -0.0098, 0.5761)
    s20 = flat("SingleInner", 1, "S20", 20, -0.0389, 0.5516)
    s20b = flat("SingleInner", 1, "S20", 20, -0.0004, 0.5131)
    for state in (
        flat_board("calibrationFinished", "throw"),
        flat_board("manualReset", "throw"),
        flat_board("manualReset", "throw", t20),
        flat_board("throwDetected", "throw", t20),
        flat_board("throwDetected", "throw", t20, s20),
        flat_board("throwDetected", "takeout", t20, s20, s20b),
        flat_board("takeoutStarted", "takeoutInProgress", t20, s20, s20b),
        flat_board("takeoutFinished", "throw"),
        flat_board("manualReset", "throw"),
    ):
        detected.consume_board(state)
    assert detected.saved.frame.game_scores == [201]
    assert len(detected.saved.frame.turns) == 2
    assert [dart.segment.name for dart in detected.saved.frame.turns[1].throws] == ["T20", "S20", "S20"]
    assert detected.saved.frame.turns[1].throws[0].coords == Coords(x=-0.0098, y=0.5761)
    assert len(events(detected, "throw")) == 3
    assert len(events(detected, "takeout_started")) == len(events(detected, "takeout_finished")) == 1
    assert not events(detected, "manual_reset")
    assert detected.armed and detected.board["numThrows"] == 0


def test_ochecore_bulls_and_misses_score(detected):
    detected.consume_board(flat_board("calibrationFinished", "throw"))
    darts = [
        flat("SingleBull", 1, "S25", 25, 0.0, 0.05),
        flat("DoubleBull", 2, "D25", 25, 0.0, 0.0),
        flat("Outside", 0, "M3", 3, 0.1, -1.1),
    ]
    for count in range(1, 4):
        detected.consume_board(flat_board("throwDetected", "throw" if count < 3 else "takeout", *darts[:count]))
    unplaced = {**flat("Outside", 0, "M0", 0, failed=True), "coordsX": None, "coordsY": None}
    detected.consume_board(flat_board("takeoutStarted", "takeoutInProgress", *darts))
    detected.consume_board(flat_board("takeoutFinished", "throw"))
    detected.consume_board(flat_board("throwDetected", "throw", unplaced))
    visit, current = detected.saved.frame.turns[1], detected.saved.frame.turns[0]
    assert [dart.segment.name for dart in visit.throws] == ["S25", "D25", "MISS"]
    assert detected.saved.frame.game_scores == [226]
    assert current.throws[0].segment.name == "MISS" and current.throws[0].coords is None


def test_ochecore_takeout_before_arming_is_not_the_first_visit_takeout(detected):
    # OcheCore keeps takeoutFinished in its state until the next dart, so a game that
    # arms after a takeout keeps reading it; that takeout belongs to no turn of the game.
    t20 = flat("Triple", 3, "T20", 20, -0.0098, 0.5761)
    detected.consume_board(flat_board("takeoutStarted", "takeoutInProgress", t20))
    for _ in range(3):
        detected.consume_board(flat_board("takeoutFinished", "throw"))
    assert detected.armed
    assert detected.game_state()["phase"] == "ready"
    assert not events(detected, "takeout_finished")
    detected.consume_board(flat_board("throwDetected", "throw", t20))
    detected.consume_board(flat_board("takeoutStarted", "takeoutInProgress", t20))
    detected.consume_board(flat_board("takeoutFinished", "throw"))
    assert len(detected.saved.frame.turns) == 2
    assert len(events(detected, "takeout_finished")) == 1
    assert detected.game_state()["phase"] == "ready"


def test_flat_throws_need_a_consistent_count(detected):
    four = [flat("Triple", 3, "T20", 20)] * 4
    with pytest.raises(ConnectionProblem):
        detected.consume_board(flat_board("throwDetected", "throw", *four))
    with pytest.raises(ConnectionProblem):
        detected.consume_board({**flat_board("throwDetected", "throw"), "throws": [{"bed": "Triple"}]})
    assert not events(detected, "throw")


def test_autodarts_reset_after_a_takeout_drops_a_quick_dart(detected):
    # Captured on 2026-11-05: a bull 1.6 s after a takeout, still under takeoutFinished,
    # then the board's reset 2.06 s after the takeout clears it. Oche follows the count.
    s6, bull = flat("SingleInner", 1, "S6", 6, 0.154, 0.006), flat("Single", 1, "25", 25, -0.008, 0.07)
    next_bull, s10 = flat("Single", 1, "25", 25, 0.045, -0.055), flat("SingleInner", 1, "S10", 10, 0.171, -0.065)
    double = flat("Double", 2, "Bull", 25, -0.014, -0.02)
    for state in (
        flat_board("manualReset", "throw"),
        flat_board("throwDetected", "throw", s6),
        flat_board("takeoutStarted", "takeoutInProgress", s6),
        flat_board("takeoutFinished", "throw"),
        flat_board("takeoutFinished", "throw", bull),
        flat_board("throwDetected", "throw", bull),
        flat_board("manualReset", "throw"),
        flat_board("manualReset", "throw", next_bull),
        flat_board("throwDetected", "throw", next_bull, double),
        flat_board("throwDetected", "takeout", next_bull, double, s10),
        flat_board("takeoutStarted", "takeoutInProgress", next_bull, double, s10),
        flat_board("takeoutFinished", "throw"),
    ):
        detected.consume_board(state)
    assert detected.armed and detected.detector_error is None
    assert [[dart.segment.name for dart in turn.throws] for turn in reversed(detected.saved.frame.turns)] == [
        ["S6"], ["S25", "D25", "S10"], [],
    ]
    assert detected.saved.frame.game_scores == [301 - 6 - 85]
    assert len(events(detected, "throw_removed")) == len(events(detected, "manual_reset")) == 1


def test_an_engine_hold_keeps_the_first_dart_waiting_until_it_clears(tmp_path):
    game = LocalGames(tmp_path, None, EventBus(capacity=500), gated=lambda: True)
    game.start(LocalOptions(starting_score=301))
    # OcheCore's board API reports a throw before it has looked at the board.
    game.consume_board(flat_board("calibrationFinished", "throw"))
    assert not game.armed and game.detector_state == "not_ready"
    assert game.detector_error == "Checking the board…"
    game.engine_checked("Too dark. Turn on the light so OcheCore's cameras can see the board.")
    assert not game.armed and game.detector_error.startswith("Too dark")
    # The board API sends nothing new when the light comes on; the engine's answer arms.
    game.engine_checked(None)
    assert game.armed and game.detector_state == "connected" and game.detector_error is None
    game.consume_board(flat_board("throwDetected", "throw", flat("Triple", 3, "T20", 20, 0, 0.6)))
    assert len(events(game, "throw")) == 1


def test_an_engine_hold_never_arms_a_board_with_darts(tmp_path):
    game = LocalGames(tmp_path, None, EventBus(capacity=500), gated=lambda: True)
    game.start(LocalOptions(starting_score=301))
    game.consume_board(flat_board("throwDetected", "throw", flat("Triple", 3, "T20", 20, 0, 0.6)))
    game.engine_checked(None)
    assert not game.armed and game.detector_state == "waiting_for_clear"


def test_engines_without_a_hold_arm_on_the_board_api_alone(detected):
    detected.consume_board(flat_board("calibrationFinished", "throw"))
    assert detected.armed


def checkout_visit(game, darts):
    for number, multiplier in darts:
        hit(game, number, multiplier)


def test_legs_and_sets_decide_the_x01_match(tmp_path):
    game = LocalGames(tmp_path, None, EventBus(capacity=500))
    game.start(LocalOptions(players=["Alice", "Bob"], input="manual", starting_score=301, legs=2, sets=2))
    assert game.saved.frame.state["legsToWin"] == 2 and game.saved.frame.state["setsToWin"] == 2

    def win_leg(player_name):
        # The other player misses until the winner checks out 301 in two visits.
        while game.saved.frame.players[game.saved.frame.player].name != player_name:
            hit(game, 0, 1)
            game.next_turn()
        checkout_visit(game, [(20, 3), (20, 3), (20, 3)])
        game.next_turn()
        while game.saved.frame.players[game.saved.frame.player].name != player_name:
            hit(game, 0, 1)
            game.next_turn()
        checkout_visit(game, [(20, 3), (17, 3), (5, 2)])

    win_leg("Alice")
    frame = game.saved.frame
    assert frame.game_winner == 0 and frame.winner == -1 and not game.status()["finished"]
    assert frame.state["legs"] == [1, 0]
    assert len(events(game, "leg_win")) == 1 and not events(game, "match_win")
    with pytest.raises(ConnectionProblem):
        hit(game)
    game.next_turn()
    # The next leg starts afresh and Bob throws first.
    frame = game.saved.frame
    assert frame.leg == 1 and frame.game_scores == [301, 301] and frame.players[frame.player].name == "Bob"
    win_leg("Alice")
    assert game.saved.frame.state["sets"] == [1, 0] and game.saved.frame.winner == -1
    game.next_turn()
    frame = game.saved.frame
    assert (frame.set, frame.leg) == (1, 0) and game.saved.sets_won == [1, 0] and game.saved.legs_won == [0, 0]
    win_leg("Alice")
    game.next_turn()
    win_leg("Alice")
    assert game.saved.frame.winner == 0 and game.status()["finished"]
    assert len(events(game, "match_win")) == 1 and len(events(game, "leg_win")) == 4


def test_double_in_scores_only_after_a_double(tmp_path):
    game = LocalGames(tmp_path, None, EventBus(capacity=500))
    game.start(LocalOptions(players=["Alice"], input="manual", starting_score=501, double_in=True))
    checkout_visit(game, [(20, 3), (20, 1), (20, 2)])
    assert game.saved.frame.game_scores == [461]
    game.next_turn()
    # Once open, every dart scores.
    hit(game, 20, 3)
    assert game.saved.frame.game_scores == [401]


def test_saved_games_from_before_legs_load_as_one_leg(local, tmp_path):
    data = json.loads((tmp_path / "local-game.json").read_text())
    for key in ("legs_won", "sets_won", "leg_starter"):
        data.pop(key)
    (tmp_path / "local-game.json").write_text(json.dumps(data))
    restored = LocalGames(tmp_path, None, EventBus(capacity=500))
    assert restored.saved.legs_won == [0, 0]
    checkout_visit(restored, [(20, 3)])
    assert restored.saved.frame.game_scores[0] == 241


def bull_dart(game, number, multiplier, mm=None):
    game.throw(LocalDart(number=number, multiplier=multiplier).segment(),
               coords=None if mm is None else Coords(x=0, y=mm / 170))


@pytest.mark.parametrize(("rule", "first", "second", "starter"), [
    ("normal", (25, 1, 12.0), (25, 1, 8.0), "Bob"),
    ("normal", (20, 1, 60.0), (25, 2, 2.0), "Bob"),
    ("pdc", (25, 2, 5.0), (25, 1, 1.0), "Alice"),
    ("pdc", (25, 1, 14.0), (3, 1, 2.0), "Alice"),
])
def test_bull_off_decides_who_starts_without_scoring(tmp_path, rule, first, second, starter):
    game = LocalGames(tmp_path, None, EventBus(capacity=500))
    game.start(LocalOptions(players=["Alice", "Bob"], input="manual", bull_off=rule))
    assert game.status()["bullup"]["rule"] == rule
    bull_dart(game, *first)
    with pytest.raises(ConnectionProblem):
        bull_dart(game, *first)
    game.next_turn()
    bull_dart(game, *second)
    assert game.saved.frame.game_scores == [501, 501]
    game.next_turn()
    frame = game.saved.frame
    assert game.status()["bullup"] is None
    assert frame.players[frame.player].name == starter
    assert len(frame.turns) == 1 and frame.round == 0
    hit(game)
    assert frame.game_scores != [501, 501] or game.saved.frame.game_scores[frame.player] == 441


def test_a_tied_bull_off_throws_again(tmp_path):
    game = LocalGames(tmp_path, None, EventBus(capacity=500))
    game.start(LocalOptions(players=["Alice", "Bob"], input="manual", bull_off="pdc"))
    bull_dart(game, 20, 1)
    game.next_turn()
    bull_dart(game, 5, 1)
    game.next_turn()
    bullup = game.status()["bullup"]
    assert bullup["tie"] and bullup["labels"] == [None, None]
    assert game.saved.frame.players[game.saved.frame.player].name == "Alice"


def test_bots_throw_their_bull_off_dart_at_the_bull(tmp_path):
    game = LocalGames(tmp_path, None, EventBus(capacity=500))
    game.random = random.Random(4)
    game.start(LocalOptions(players=[{"name": "Bot", "bot": 9}, "Alice"], input="manual", bull_off="normal"))
    game.bot_step(0)
    game.bot_step(10)
    assert game.saved.bull_off[0] is not None and game.saved.bull_off[0].mm is not None
    assert game.saved.frame.game_scores == [501, 501]


def test_bot_and_screen_checkouts_agree_for_every_score():
    import subprocess
    from pathlib import Path

    script = (
        "import('./app/static/js/game.mjs').then(({checkout}) => {"
        "const out = {}; for (let r = 1; r <= 180; r++) for (const d of [1, 2, 3]) for (const o of [true, false])"
        " out[`${r},${d},${o}`] = checkout(r, d, o); console.log(JSON.stringify(out)); })"
    )
    root = Path(__file__).resolve().parents[2]
    routes = json.loads(subprocess.run(["node", "-e", script], cwd=root, capture_output=True, text=True,
                                       check=True).stdout)
    for key, route in routes.items():
        remaining, darts, double_out = key.split(",")
        assert bots.checkout(int(remaining), int(darts), double_out == "true") == route, key


def detected_visit(game, *darts):
    """One detected visit, then its darts taken out."""
    for count in range(1, len(darts) + 1):
        game.consume_board(board(*darts[:count]))
    game.consume_board(board(event="Takeout finished"))


def test_a_dart_after_a_detected_win_starts_the_rematch_with_the_other_player(tmp_path):
    game = LocalGames(tmp_path, None, EventBus(capacity=500))
    game.start(LocalOptions(players=["Alice", "Bob"], starting_score=301, double_out=False))
    game.consume_board(board())
    detected_visit(game, (20, 3), (20, 3), (20, 3))
    detected_visit(game, (1, 1))
    finish = [(20, 3), (17, 3), (5, 2)]
    for count in range(1, 4):
        game.consume_board(board(*finish[:count]))
    assert game.status()["finished"]
    assert game.status()["rematch"] == {"player": "Bob", "by_dart": True, "bot": False}
    # The winning darts come out, then Bob throws.
    game.consume_board(board(event="Takeout finished"))
    assert game.status()["finished"]
    game.consume_board(board((19, 1)))
    status = game.status()
    assert not status["finished"] and status["rematch"] is None
    assert [player.name for player in game.saved.options.players] == ["Bob", "Alice"]
    assert [dart.segment.name for dart in game.saved.frame.turns[0].throws] == ["S19"]
    assert game.saved.frame.game_scores == [282, 301]


def test_no_rematch_by_dart_in_manual_games_or_for_a_bot(tmp_path):
    game = LocalGames(tmp_path, None, EventBus(capacity=500))
    game.start(LocalOptions(players=["Alice", "Bob"], input="manual", starting_score=301, double_out=False))
    for visit in (((20, 3),) * 3, ((1, 1),), ((20, 3), (17, 3), (5, 2))):
        for number, multiplier in visit:
            game.throw(LocalDart(number=number, multiplier=multiplier).segment())
        if not game.status()["finished"]:
            game.next_turn()
    assert game.status()["rematch"] == {"player": "Bob", "by_dart": False, "bot": False}
    game.stop()
    assert game.status()["rematch"] is None


def finish_bot_visit(game):
    """Plays the bot's visit at once and hands over, as run_bots does over time."""
    clock = 0.0
    while game.bot_level is not None and not game._over(game.saved):
        game.bot_step(clock)
        clock += 100.0


def test_a_dart_starts_a_rematch_a_bot_begins_and_stays_the_persons_first_dart(tmp_path):
    game = LocalGames(tmp_path, None, EventBus(capacity=500))
    game.start(LocalOptions(players=["Alice", {"name": "Bot 2", "auto": "medium"}], starting_score=301,
                            double_out=False))
    game.consume_board(board())
    game.saved.frame.game_scores[0] = 60
    game.saved.visit_start = 60
    game.consume_board(board((20, 3)))
    assert game.status()["finished"]
    assert game.status()["rematch"] == {"player": "Bot 2", "by_dart": True, "bot": True}
    game.consume_board(board(event="Takeout finished"))
    game.consume_board(board((19, 1)))
    status = game.status()
    assert not status["finished"] and [p.name for p in game.saved.options.players] == ["Bot 2", "Alice"]
    # The bot throws first; Alice's dart is not the bot's, and stays on the board for her.
    assert game.saved.frame.turns[0].throws == [] and game.detector_state == "connected"
    game.consume_board(board((19, 1)))
    finish_bot_visit(game)
    turn = game.saved.frame.turns[0]
    assert game.saved.frame.player == 1, "Alice's turn"
    assert [dart.segment.name for dart in turn.throws] == ["S19"]
    assert game.armed
    # She goes on with her second and third darts, without taking the first out.
    game.consume_board(board((19, 1), (20, 1)))
    game.consume_board(board((19, 1), (20, 1), (5, 1)))
    assert [dart.segment.name for dart in game.saved.frame.turns[0].throws] == ["S19", "S20", "S5"]
    assert game.saved.frame.player == 1


def test_a_rematch_dart_taken_out_while_the_bot_throws_lets_the_person_start_afresh(tmp_path):
    game = LocalGames(tmp_path, None, EventBus(capacity=500))
    game.start(LocalOptions(players=["Alice", {"name": "Bot 2", "auto": "medium"}], starting_score=301,
                            double_out=False))
    game.consume_board(board())
    game.saved.frame.game_scores[0] = 60
    game.saved.visit_start = 60
    game.consume_board(board((20, 3)))
    game.consume_board(board(event="Takeout finished"))
    game.consume_board(board((19, 1)))
    game.consume_board(board(event="Takeout finished"))
    finish_bot_visit(game)
    assert game.saved.frame.player == 1 and game.saved.frame.turns[0].throws == []
    game.consume_board(board((20, 1)))
    assert [dart.segment.name for dart in game.saved.frame.turns[0].throws] == ["S20"]


def test_a_dart_after_the_bot_wins_starts_the_rematch(tmp_path, monkeypatch):
    game = LocalGames(tmp_path, None, EventBus(capacity=500))
    game.start(LocalOptions(players=["Alice", {"name": "Bot 2", "auto": "medium"}], starting_score=301,
                            double_out=False))
    game.consume_board(board())
    for count in range(1, 4):
        game.consume_board(board(*[(1, 1)] * count))
    game.saved.frame.game_scores[1] = 40
    game.consume_board(board(event="Takeout finished"))
    monkeypatch.setattr(bots, "throw", lambda aim, level, rng: (Segment(number=20, multiplier=1, name="S20"), None))
    finish_bot_visit(game)
    assert game.status()["finished"] and game.saved.frame.winner == 1
    # The finished game is the bot's turn, yet the board is still read for the rematch.
    assert game.scoring_key() is not None
    game.consume_board(board((1, 1)))
    assert not game.status()["finished"]
    assert [p.name for p in game.saved.options.players] == ["Bot 2", "Alice"]
    # While the bot throws the rematch's first visit, the board is read for Alice's dart.
    assert game.bot_level is not None and game.scoring_key() is not None
