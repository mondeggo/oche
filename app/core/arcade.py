"""Arcade games played on the target-game screen: Mini Golf, Crack the Safe, Battleships, Maze
and Minesweeper.

Each visit is replayed from the state at its start, as in the other target games, so undo and
detector corrections are exact. Random set-ups (the safe's combination, the fleets, where the
maze's guard starts) are drawn once when the game starts and kept in the state; ``visible``
hides what players must not see, such as the combination and unseen ships.
"""

import random

from app.core.bots import ORDER
from app.core.events import Segment

MODES = ("golf", "vault", "fleet", "maze", "mines")
VARIANTS = {"golf": "Mini Golf", "vault": "Crack the Safe", "fleet": "Battleships", "maze": "Maze",
            "mines": "Minesweeper"}
# The longest each game lasts, in rounds; most end sooner.
ROUNDS = {"golf": 9, "vault": 10, "fleet": 15, "maze": 12, "mines": 10}
# Mini Golf: strokes for the visit's best dart on the hole's number.
STROKES = {3: 1, 2: 2, 1: 3}
MISSED_HOLE = 5
LOCKS = 3
# Crack the Safe: a miss this close to a hidden number, in segments around the board, is hot.
HOT = 2
SHIPS = (4, 3, 2)
LIVES = 3
CATCH = 3
GUARD_STEP = 2
# Minesweeper: mines hidden among the twenty numbers; a cleared number counts the mines among
# its neighbours this far round the board on either side.
MINES = 5
NEAR = 2


def _number(segment: Segment) -> int | None:
    """The board number a dart hit, 1 to 20, or None for the bull and misses."""
    return segment.number if 1 <= segment.number <= 20 and segment.multiplier else None


def _distance(a: int, b: int) -> int:
    """Segments between two numbers around the board."""
    steps = abs(ORDER.index(a) - ORDER.index(b))
    return min(steps, 20 - steps)


def start(state, mode: str, count: int, rng: random.Random) -> None:
    """Draw the game's set-up into a fresh state."""
    if mode == "golf":
        state.holes = [[] for _ in range(count)]
    elif mode == "vault":
        state.code = rng.sample(range(1, 21), LOCKS)
    elif mode == "fleet":
        state.fleets = [_fleet(rng) for _ in range(count)]
        state.revealed = [[] for _ in range(count)]
        state.scores = [_health(fleet) for fleet in state.fleets]
    elif mode == "maze":
        state.gems = [[] for _ in range(count)]
        state.lives = [LIVES] * count
        state.guard = rng.randrange(20)
    elif mode == "mines":
        state.mines = rng.sample(range(1, 21), MINES)
        state.lives = [LIVES] * count


def _fleet(rng: random.Random) -> list[dict]:
    """Ships on neighbouring numbers around the board, none sharing a number."""
    while True:
        taken: set[int] = set()
        ships = []
        for size in SHIPS:
            first = rng.randrange(20)
            cells = [ORDER[(first + step) % 20] for step in range(size)]
            if taken & set(cells):
                break
            taken |= set(cells)
            ships.append({"cells": cells, "hits": 0})
        else:
            return ships


def _health(fleet: list[dict]) -> int:
    return sum(len(ship["cells"]) - ship["hits"] for ship in fleet)


def target(state, mode: str, player: int, round: int) -> int | None:
    """Mini Golf's hole is the round's number; the other games have no single target."""
    return round + 1 if mode == "golf" and round < ROUNDS["golf"] else None


def score(state, mode: str, darts: list[Segment], player: int, round: int, close: bool) -> int:
    """Play a visit into ``state`` (a copy of the visit's start); returns the visit's points.

    ``close`` ends the visit, as three darts or the next turn do."""
    return {"golf": _golf, "vault": _vault, "fleet": _sea, "maze": _maze, "mines": _mines}[mode](
        state, darts, player, round, close)


def _golf(state, darts, player, round, close) -> int:
    if not close:
        return 0
    hole = round + 1
    best = min((STROKES[dart.multiplier] for dart in darts if dart.number == hole and dart.multiplier in STROKES),
               default=MISSED_HOLE)
    state.scores[player] += best
    state.holes[player].append(best)
    return best


def _vault(state, darts, player, round, close) -> int:
    opened = 0
    state.hints = []
    for dart in darts:
        number = _number(dart)
        if number is None or number in state.opened:
            state.hints.append("cold" if number is None else "open")
            continue
        if number in state.code:
            state.opened.append(number)
            state.scores[player] += 1
            opened += 1
            state.hints.append("unlocked")
            if len(state.opened) == len(state.code):
                state.finished, state.winner = True, _most(state.scores, state.out)
                break
            continue
        hidden = [code for code in state.code if code not in state.opened]
        hot = min(_distance(number, code) for code in hidden) <= HOT
        state.hints.append("hot" if hot else "cold")
        (state.hot if hot else state.cold).append(number)
    return opened


def _sea(state, darts, player, round, close) -> int:
    damage = 0
    rivals = [p for p in range(len(state.scores)) if p != player and not state.out[p]]
    for dart in darts:
        number = _number(dart)
        if dart.number == 25 and dart.multiplier:
            # The bull is a radar: it shows one unseen part of a rival's ship, the bullseye two.
            for _ in range(dart.multiplier):
                _radar(state, rivals)
        elif number is not None:
            for rival in rivals:
                for ship in state.fleets[rival]:
                    size = len(ship["cells"])
                    if number in ship["cells"] and ship["hits"] < size:
                        dealt = min(dart.multiplier, size - ship["hits"])
                        ship["hits"] += dealt
                        damage += dealt
                        if number not in state.revealed[rival]:
                            state.revealed[rival].append(number)
                state.scores[rival] = _health(state.fleets[rival])
                state.out[rival] = state.scores[rival] == 0
            rivals = [rival for rival in rivals if not state.out[rival]]
        standing = [p for p in range(len(state.scores)) if not state.out[p]]
        if len(standing) == 1:
            state.finished, state.winner = True, standing[0]
            break
    return damage


def _radar(state, rivals: list[int]) -> None:
    for rival in rivals:
        for ship in state.fleets[rival]:
            if ship["hits"] >= len(ship["cells"]):
                continue
            unseen = [cell for cell in ship["cells"] if cell not in state.revealed[rival]]
            if unseen:
                state.revealed[rival].append(unseen[0])
                return


def _maze(state, darts, player, round, close) -> int:
    begin = state.scores[player]
    powered = False
    for dart in darts:
        guard = ORDER[state.guard]
        number = _number(dart)
        if dart.number == 25 and dart.multiplier:
            # A bull powers the rest of the visit: the guard can be caught.
            powered = True
        elif number == guard:
            if powered:
                state.scores[player] += CATCH
                state.catches.append(player)
                # Caught, the guard flees to the far side of the board.
                state.guard = (state.guard + 10) % 20
            else:
                state.lives[player] -= 1
                if state.lives[player] <= 0:
                    state.out[player] = True
                    break
        elif number is not None and number not in state.gems[player]:
            state.gems[player].append(number)
            state.scores[player] += 1
            if len(state.gems[player]) == 20:
                state.finished, state.winner = True, player
                break
    standing = [p for p in range(len(state.scores)) if not state.out[p]]
    if not state.finished and len(state.scores) > 1 and len(standing) <= 1:
        state.finished, state.winner = True, standing[0] if standing else _most(state.scores, state.out)
    if close and not state.finished:
        state.guard = (state.guard + GUARD_STEP) % 20
    return state.scores[player] - begin


def _mines(state, darts, player, round, close) -> int:
    begin = state.scores[player]
    for dart in darts:
        number = _number(dart)
        if dart.number == 25 and dart.multiplier:
            # The bull is a detector: it flags a hidden mine, the bullseye two.
            for _ in range(dart.multiplier):
                hidden = [mine for mine in ORDER if mine in state.mines and mine not in state.exploded + state.flagged]
                if hidden:
                    state.flagged.append(hidden[0])
        elif number is None or number in state.cleared or number in state.exploded + state.flagged:
            continue
        elif number in state.mines:
            state.exploded.append(number)
            state.lives[player] -= 1
            if state.lives[player] <= 0:
                state.out[player] = True
                break
        else:
            # Cleared: a double or treble clears it for more points.
            state.cleared.append(number)
            state.scores[player] += dart.multiplier
            if len(state.cleared) == 20 - len(state.mines):
                state.finished, state.winner = True, _most(state.scores, state.out)
                break
    standing = [p for p in range(len(state.scores)) if not state.out[p]]
    if not state.finished and (not standing or (len(state.scores) > 1 and len(standing) == 1)):
        state.finished, state.winner = True, standing[0] if standing else -1
    return state.scores[player] - begin


def _near(number: int, mines: list[int]) -> int:
    """How many mines lie within ``NEAR`` segments of a number, on either side."""
    return sum(1 for mine in mines if mine != number and _distance(number, mine) <= NEAR)


def winner(state, mode: str) -> int:
    """Who wins when the rounds run out: the fewest strokes in Mini Golf, else the most points
    (Battleships: the most of a fleet still afloat); -1 for a tie."""
    if mode == "golf":
        scores = state.scores
        best = min(scores)
        return scores.index(best) if scores.count(best) == 1 else -1
    return _most(state.scores, state.out)


def _most(scores: list[int], out: list[bool]) -> int:
    standing = [score for score, gone in zip(scores, out, strict=True) if not gone]
    if not standing or standing.count(max(standing)) > 1:
        return -1
    return next(p for p, score in enumerate(scores) if score == max(standing) and not out[p])


def visible(data: dict, mode: str) -> dict:
    """The state as players may see it: the safe shows only opened locks, fleets only the parts
    hit or found by radar, with each ship's size and damage."""
    if mode == "vault":
        data["code"] = [number if number in data["opened"] else None for number in data["code"]]
    elif mode == "fleet":
        data["fleets"] = [
            [{"size": len(ship["cells"]), "hits": ship["hits"], "sunk": ship["hits"] >= len(ship["cells"]),
              "cells": [cell if cell in data["revealed"][index] else None for cell in ship["cells"]]}
             for ship in fleet]
            for index, fleet in enumerate(data["fleets"])
        ]
    elif mode == "maze":
        data["guard_number"] = ORDER[data["guard"]]
    elif mode == "mines":
        # Players see the mines that went off or were flagged, and each cleared number's count.
        data["hints"] = {str(number): _near(number, data["mines"]) for number in data["cleared"]}
        data["mines"] = len(data["mines"])
    return data


def bot_target(state, mode: str, player: int, round: int, darts: list[Segment], rng: random.Random) -> str:
    """Where a bot aims, as a name that ``bots.throw`` understands."""
    if mode == "golf":
        return f"T{round + 1}"
    if mode == "vault":
        known = set(state.opened) | set(state.cold)
        near = [number for hot in state.hot for number in ORDER
                if _distance(number, hot) <= HOT and number not in known and number not in state.hot]
        untried = [number for number in ORDER if number not in known and number not in state.hot]
        return str(rng.choice(near or untried or list(ORDER)))
    if mode == "fleet":
        rivals = [p for p in range(len(state.scores)) if p != player and not state.out[p]]
        seen = [cell for rival in rivals for ship in state.fleets[rival] if ship["hits"] < len(ship["cells"])
                for cell in ship["cells"] if cell in state.revealed[rival]]
        if seen:
            return f"T{seen[0]}"
        return str(rng.choice(ORDER))
    if mode == "mines":
        known = set(state.cleared) | set(state.exploded) | set(state.flagged)
        open_numbers = [number for number in ORDER if number not in known]
        # Next to a cleared number with no mine around, every number is safe.
        safe = [number for number in open_numbers
                if any(_distance(number, clear) <= NEAR and _near(clear, state.mines) == 0 for clear in state.cleared)]
        return f"T{rng.choice(safe)}" if safe else str(rng.choice(open_numbers)) if open_numbers else "Bull"
    if mode == "maze":
        guard = ORDER[state.guard]
        left = [number for number in ORDER if number not in state.gems[player] and _distance(number, guard) > 1]
        return str(rng.choice(left)) if left else "Bull"
    return "T20"
