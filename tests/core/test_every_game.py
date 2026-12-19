"""Every game in Play reaches its end with random darts, alone and against someone."""

import random

import pytest

from app.core.events import EventBus
from app.core.local import LocalDart, LocalGames, LocalOptions

MODES = ["x01", "cricket", "atc", "countup", "bobs27", "shanghai", "c121", "halve", "bulls", "football", "golf", "vault", "fleet", "maze", "mines"]
# Games that need someone to play against.
TWO_OR_MORE = {"football", "fleet"}


def random_dart(rng):
    number = rng.choice([*range(21), 25])
    multiplier = 1 if number in (0,) else rng.choice([1, 1, 2, 3]) if number != 25 else rng.choice([1, 2])
    return LocalDart(number=number, multiplier=multiplier,
                     x_mm=rng.uniform(-150, 150), y_mm=rng.uniform(-150, 150))


CASES = [(mode, players) for mode in MODES for players in ((2,) if mode in TWO_OR_MORE else (1, 2))]


@pytest.mark.parametrize(("mode", "players"), [*CASES, ("cricket", 4), ("fleet", 3), ("maze", 3), ("mines", 3)])
def test_every_game_finishes(tmp_path, mode, players):
    rng = random.Random(f"{mode}{players}")
    game = LocalGames(tmp_path, None, EventBus(capacity=500))
    extra = {"starting_score": 301, "double_out": False} if mode == "x01" else {}
    game.start(LocalOptions(mode=mode, input="manual",
                            players=[{"name": f"P{index}", "guest": True} for index in range(players)], **extra))
    for _ in range(5000):
        if game.status()["finished"]:
            break
        if game.saved.football_pending:
            game.confirm_football(LocalDart(number=0, multiplier=1))
            continue
        turn = game.saved.frame.turns[0]
        if turn.finished_at:
            game.next_turn()
            continue
        game.throw(random_dart(rng).segment(), coords=random_dart(rng).coordinates())
    assert game.status()["finished"], f"{mode} with {players} players did not finish"


def test_football_against_a_bot_finishes(tmp_path):
    game = LocalGames(tmp_path, None, EventBus(capacity=500))
    game.random = random.Random(1)
    game.start(LocalOptions(mode="football", input="manual",
                            players=[{"name": "Me", "guest": True}, {"name": "Bot", "difficulty": "medium"}]))
    rng, now = random.Random(2), 0.0
    for _ in range(20000):
        if game.status()["finished"]:
            break
        if game.bot_level is not None:
            now += 5
            game.bot_step(now)
        elif game.saved.football_pending:
            game.confirm_football(LocalDart(number=0, multiplier=1))
        elif game.saved.frame.turns[0].finished_at:
            game.next_turn()
        else:
            dart = random_dart(rng)
            game.throw(dart.segment(), coords=dart.coordinates())
    assert game.status()["finished"]
