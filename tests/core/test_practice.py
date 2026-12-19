"""The practice games: 121 Checkout, Halve-It and Bull Training."""

import pytest

from app.core import games
from app.core.events import EventBus, Segment
from app.core.local import LocalGames, LocalOptions


def dart(name: str) -> Segment:
    if name == "MISS":
        return Segment(number=0, multiplier=0, name="MISS")
    if name in {"S25", "D25"}:
        return Segment(number=25, multiplier=1 if name == "S25" else 2, name=name)
    ring, number = (name[0], int(name[1:])) if name[0] in "SDT" else ("S", int(name))
    return Segment(number=number, multiplier="SDT".index(ring) + 1, name=f"{ring}{number}")


def options(mode: str, players: int = 1) -> LocalOptions:
    return LocalOptions(mode=mode, input="manual",
                        players=[{"name": f"P{index}", "guest": True} for index in range(players)])


def play(state, opts, player, round, names, final=True):
    return games.score(state, [dart(name) for name in names], player, round, opts, final)


def test_121_raises_the_target_on_a_checkout_and_lowers_it_after_three_visits():
    opts = options("c121")
    state = games.start(opts, 1)
    assert state.scores == [121] and state.goal == [121]
    # T20, T11, D14: 60 + 33 + 28 = 121, finished on a double.
    state, scored = play(state, opts, 0, 0, ["T20", "T11", "D14"])
    assert scored == 121 and state.goal == [122] and state.best == [121] and state.scores == [122]
    # A checkout with the first dart ends the visit at once.
    state.scores[0] = 40
    state, _ = play(state, opts, 0, 1, ["D20"], final=False)
    assert state.visit_over and state.goal == [123]
    # Three visits without a checkout lower the target by one.
    for round in range(2, 5):
        state, _ = play(state, opts, 0, round, ["S1", "S1", "S1"])
    assert state.goal == [122] and state.attempt == [0] and state.scores == [122]


def test_121_busts_restore_the_visit_and_never_go_below_121():
    opts = options("c121")
    state = games.start(opts, 1)
    state, scored = play(state, opts, 0, 0, ["T20", "T20", "S1"], final=False)
    # 121 - 120 leaves 1: a bust restores 121 and ends the visit.
    assert state.bust and state.visit_over and state.scores == [121] and scored == 0
    for round in range(1, 3):
        state, _ = play(state, opts, 0, round, ["S1", "S1", "S1"])
    assert state.goal == [121]


def test_121_the_best_target_wins_after_fifteen_visits(tmp_path):
    opts = options("c121", players=2)
    state = games.start(opts, 2)
    state.best = [125, 123]
    state, _ = play(state, opts, 1, 14, ["S1", "S1", "S1"])
    assert state.finished and state.winner == 0


def test_halve_it_adds_hits_on_the_target_and_halves_a_miss():
    opts = options("halve")
    state = games.start(opts, 1)
    assert state.scores == [40] and games.halve_target(2) == "D" and games.halve_target(8) == "25"
    state, _ = play(state, opts, 0, 0, ["T15", "S15", "S20"])
    assert state.scores == [100]
    state, _ = play(state, opts, 0, 1, ["S15", "S20", "MISS"])
    assert state.scores == [50]
    # Round 3 is any double, the bullseye included; round 6 any treble.
    state, _ = play(state, opts, 0, 2, ["D7", "D25", "S3"])
    assert state.scores == [50 + 14 + 50]
    state, _ = play(state, opts, 0, 5, ["T2"])
    assert state.scores == [114 + 6]


def test_bull_training_counts_only_the_bull():
    opts = options("bulls")
    state = games.start(opts, 1)
    state, _ = play(state, opts, 0, 0, ["S25", "D25", "T20"])
    assert state.scores == [75] and games.target(state, 0, 0, opts) == 25


@pytest.mark.parametrize("mode", ["c121", "halve", "bulls"])
def test_bots_finish_every_practice_game(tmp_path, mode):
    game = LocalGames(tmp_path, None, EventBus(capacity=500))
    game.start(LocalOptions(mode=mode, input="manual",
                            players=[{"name": "A", "difficulty": "medium"}, {"name": "B", "difficulty": "hard"}]))
    for _ in range(3000):
        if game.status()["finished"]:
            break
        game.bot_step(float("inf"))
    assert game.status()["finished"]
    if mode == "halve":
        assert game.status()["targets"]["halve"] in {"15", "16", "D", "17", "18", "T", "19", "20", "25"}
