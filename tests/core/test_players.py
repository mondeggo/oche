import pytest

from app.core.errors import ConnectionProblem
from app.core.events import Coords, EventBus
from app.core.local import LocalDart, LocalGames, LocalOptions, LocalPlayer
from app.core.players import Players


def hit(game, number, multiplier, coords=None):
    game.throw(LocalDart(number=number, multiplier=multiplier).segment(), coords=coords)


def test_new_names_get_profiles_and_taken_names_must_be_chosen(tmp_path):
    game = LocalGames(tmp_path, None, EventBus())
    game.start(LocalOptions(players=["Ana", {"name": "Bot", "bot": 5}, {"name": "Player 3", "guest": True}],
                            input="manual"))
    profiles = [player.profile for player in game.saved.options.players]
    assert profiles[0] and profiles[1] is None and profiles[2] is None
    game.stop()
    # Typing a name someone already has does not mix their statistics.
    with pytest.raises(ConnectionProblem, match="already has this name"):
        game.start(LocalOptions(players=["ana"], input="manual"))
    game.start(LocalOptions(players=[{"name": "Ana", "profile": profiles[0]}], input="manual"))
    assert game.saved.options.players[0].profile == profiles[0]
    game.stop()
    with pytest.raises(ConnectionProblem, match="same name"):
        game.start(LocalOptions(players=["Zoe", "zoe"], input="manual"))
    assert game.players.named("Zoe") is None


def test_totals_add_up_visits_legs_and_results(tmp_path):
    game = LocalGames(tmp_path, None, EventBus())
    game.start(LocalOptions(players=["Ana", "Bo"], input="manual", starting_score=301, double_out=True))
    ana, bo = (player.profile for player in game.saved.options.players)
    for _ in range(3):
        hit(game, 20, 3, Coords(x=0.0, y=0.6))
    game.next_turn()
    hit(game, 1, 1)
    hit(game, 0, 1)
    hit(game, 5, 1)
    game.next_turn()
    hit(game, 20, 3)
    hit(game, 17, 3)
    hit(game, 5, 2)
    assert game.status()["finished"]
    detail = game.players.detail(ana)
    totals = detail["totals"]
    assert (totals["games"], totals["wins"], totals["x01_visits"], totals["maximums"]) == (1, 1, 2, 1)
    assert totals["best_checkout"] == 121 and totals["legs_won"] == 1 and totals["best_visit"] == 180
    assert detail["average"] == pytest.approx(301 / 6 * 3)
    assert totals["beds"]["T20"] == 4 and sum(totals["heat"].values()) == 3
    assert detail["opponents"] == [{"id": bo, "name": "Bo", "wins": 1, "losses": 0}]
    bo_totals = game.players.detail(bo)["totals"]
    assert (bo_totals["games"], bo_totals["wins"], bo_totals["beds"]["MISS"]) == (1, 0, 1)
    # Counting is once per game, even after a restart reloads the finished game.
    restarted = LocalGames(tmp_path, None, EventBus())
    restarted._save(restarted.saved)
    assert restarted.players.detail(ana)["totals"]["games"] == 1


def test_forgetting_a_player_removes_them_from_opponents(tmp_path):
    players = Players(tmp_path)
    ana, bo = players.resolve([LocalPlayer(name="Ana"), LocalPlayer(name="Bo")])
    players.game("g1", "x01", [ana, bo], 0)
    players.forget(bo)
    assert Players(tmp_path).detail(ana)["opponents"] == []
    assert [row["name"] for row in Players(tmp_path).listing()] == ["Ana"]


def test_solo_practice_counts_as_a_game_but_not_a_win(tmp_path):
    players = Players(tmp_path)
    (ana,) = players.resolve([LocalPlayer(name="Ana")])
    players.game("solo", "countup", [ana], 0)
    totals = players.detail(ana)["totals"]
    assert (totals["games"], totals["versus"], totals["wins"]) == (1, 0, 0)


def test_heat_from_the_older_coarse_grid_moves_to_the_finer_one(tmp_path):
    from app.core.players import HEAT_CELLS, Totals, rescale

    totals = Totals(heat={"0,0": 2, "31,31": 1}, heat_cells=32)
    rescale(totals)
    assert totals.heat_cells == HEAT_CELLS == 64
    assert totals.heat == {"1,1": 2, "63,63": 1}
