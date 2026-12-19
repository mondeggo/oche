"""The rules of the arcade games: Mini Golf, Crack the Safe, Battleships, Maze and Minesweeper."""

import random

import pytest
from pydantic import ValidationError

from app.core import games
from app.core.bots import ORDER
from app.core.events import EventBus, Segment
from app.core.local import LocalGames, LocalOptions


def dart(name: str) -> Segment:
    if name == "MISS":
        return Segment(number=0, multiplier=0, name="MISS")
    if name in {"S25", "D25"}:
        return Segment(number=25, multiplier=1 if name == "S25" else 2, name=name)
    ring, number = (name[0], int(name[1:])) if name[0] in "SDT" else ("S", int(name))
    return Segment(number=number, multiplier="SDT".index(ring) + 1, name=f"{ring}{number}")


def options(mode: str, players: int = 2) -> LocalOptions:
    return LocalOptions(mode=mode, input="manual",
                        players=[{"name": f"P{index}", "guest": True} for index in range(players)])


def play(state, opts, player, round, names, final=True):
    return games.score(state, [dart(name) for name in names], player, round, opts, final)


def test_mini_golf_counts_the_best_dart_of_each_hole_and_the_fewest_strokes_win():
    opts = options("golf")
    state = games.start(opts, 2, random.Random(1))
    assert games.target(state, 0, 0, opts) == 1 and games.target(state, 0, 8, opts) == 9
    state, strokes = play(state, opts, 0, 0, ["S1", "T1", "D1"])
    assert strokes == 1 and state.holes[0] == [1]
    state, strokes = play(state, opts, 1, 0, ["S2", "MISS", "S20"])
    assert strokes == 5
    # A visit still open counts nothing yet.
    _, strokes = play(state, opts, 0, 1, ["D2"], final=False)
    assert strokes == 0
    for hole in range(1, 9):
        state, _ = play(state, opts, 0, hole, [f"D{hole + 1}"])
        state, _ = play(state, opts, 1, hole, [f"S{hole + 1}"])
    assert state.finished and state.winner == 0 and state.scores == [1 + 8 * 2, 5 + 8 * 3]


def test_safe_cracker_opens_locks_gives_hints_and_keeps_the_combination_hidden():
    opts = options("vault")
    state = games.start(opts, 2, random.Random(2))
    state.code = [20, 3, 11]
    # Hints point at the locks still closed: 7 is two segments from 3, and 1 is far from 3 and 11.
    hot, cold = 7, 1
    state, opened = play(state, opts, 0, 0, ["T20", str(hot), str(cold)])
    assert opened == 1 and state.opened == [20] and state.hints == ["unlocked", "hot", "cold"]
    assert hot in state.hot and cold in state.cold
    seen = games.public_state(state, opts)
    assert seen["code"] == [20, None, None]
    state, _ = play(state, opts, 1, 0, ["S3", "S11"])
    assert state.finished and state.winner == 1 and state.scores == [1, 2]


def test_sea_battle_hits_sink_ships_and_the_last_fleet_afloat_wins():
    opts = options("fleet")
    state = games.start(opts, 2, random.Random(3))
    state.fleets[1] = [{"cells": [20, 1, 18, 4], "hits": 0}, {"cells": [6, 10, 15], "hits": 0},
                       {"cells": [3, 19], "hits": 0}]
    state.scores[1] = 9
    state, damage = play(state, opts, 0, 0, ["T20", "S5", "S25"])
    # A triple hits three times; the bull's radar finds one more part of a ship.
    assert damage == 3 and state.scores[1] == 6 and 20 in state.revealed[1] and len(state.revealed[1]) == 2
    seen = games.public_state(state, opts)["fleets"][1]
    assert seen[0]["size"] == 4 and seen[0]["hits"] == 3 and seen[0]["cells"].count(None) == 2
    assert all(cell is None for cell in seen[2]["cells"])
    state, _ = play(state, opts, 0, 1, ["S1", "T6", "D3"])
    # S1 finishes the four-part ship; T6 and D3 sink the others: the fleet is gone.
    assert state.out[1] and state.scores[1] == 0
    assert state.finished and state.winner == 0


def test_sea_battle_needs_someone_to_play_against():
    with pytest.raises(ValidationError):
        options("fleet", players=1)


def test_maze_collects_gems_and_the_guard_costs_lives_unless_a_bull_powers_the_visit():
    opts = options("maze")
    state = games.start(opts, 2, random.Random(4))
    state.guard = ORDER.index(20)
    state, points = play(state, opts, 0, 0, ["S1", "S1", "T18"])
    assert points == 2 and state.gems[0] == [1, 18]
    # After each visit the guard moves on two segments.
    assert ORDER[state.guard] == ORDER[(ORDER.index(20) + 2) % 20]
    guard = ORDER[state.guard]
    state, _ = play(state, opts, 1, 0, [str(guard)])
    assert state.lives[1] == 2 and guard not in state.gems[1]
    guard = ORDER[state.guard]
    state, points = play(state, opts, 0, 1, ["S25", str(guard)])
    assert points == 3 and state.catches == [0]
    assert games.public_state(state, opts)["guard_number"] == ORDER[state.guard]


def test_maze_ends_when_someone_collects_every_gem():
    opts = options("maze", players=1)
    state = games.start(opts, 1, random.Random(5))
    state.guard = ORDER.index(20)
    state.gems[0] = [number for number in ORDER if number not in (1, 18)]
    state, _ = play(state, opts, 0, 3, ["S1", "S18"], final=False)
    assert state.finished and state.winner == 0


def test_minesweeper_clears_numbers_counts_nearby_mines_and_mines_cost_lives():
    opts = options("mines")
    state = games.start(opts, 2, random.Random(6))
    # Around the board: ... 5, 20, 1, 18, 4, 13 ... Mines on 20 and 4.
    state.mines = [20, 4, 11, 17, 8]
    state, points = play(state, opts, 0, 0, ["T1", "D18", "S1"])
    # A treble and a double clear for three and two points; a number clears once.
    assert points == 5 and state.cleared == [1, 18]
    seen = games.public_state(state, opts)
    # 1 has 20 and 4 within two segments; 18 has both too. The mines stay hidden.
    assert seen["hints"] == {"1": 2, "18": 2} and seen["mines"] == 5
    state, points = play(state, opts, 1, 0, ["S20", "S25"])
    assert points == 0 and state.lives[1] == 2 and state.exploded == [20]
    # The bull's detector flags a hidden mine, which then counts as found.
    assert len(state.flagged) == 1 and state.flagged[0] in state.mines and state.flagged[0] != 20
    seen = games.public_state(state, opts)
    assert seen["exploded"] == [20] and seen["flagged"] == state.flagged


def test_minesweeper_ends_when_every_safe_number_is_cleared():
    opts = options("mines", players=1)
    state = games.start(opts, 1, random.Random(7))
    state.mines = [20, 4, 11, 17, 8]
    safe = [number for number in ORDER if number not in state.mines]
    state.cleared = safe[:-1]
    state, _ = play(state, opts, 0, 2, [f"S{safe[-1]}"], final=False)
    assert state.finished and state.winner == 0


@pytest.mark.parametrize("mode", ["golf", "vault", "fleet", "maze", "mines"])
def test_bots_finish_every_arcade_game(tmp_path, mode):
    game = LocalGames(tmp_path, None, EventBus(capacity=500))
    game.start(LocalOptions(mode=mode, input="manual",
                            players=[{"name": "A", "difficulty": "medium"}, {"name": "B", "difficulty": "hard"}]))
    for _ in range(3000):
        if game.status()["finished"]:
            break
        game.bot_step(float("inf"))
    assert game.status()["finished"]


def test_the_page_state_never_shows_the_secrets(tmp_path):
    game = LocalGames(tmp_path, None, EventBus(capacity=500))
    game.start(options("vault"))
    code = game.saved.game.code
    assert game.status()["targets"]["code"] == [None] * len(code)
    assert game.saved.frame.state["code"] == [None] * len(code)
