"""Player profiles with running totals, kept since a player's first game.

Each profile has a unique name, so two people never share statistics: a name already
taken must be picked as that profile or changed. Totals grow visit by visit; nothing
keeps whole games. Bots and generated names (guests) have no profile."""

import json
import math
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from pydantic import BaseModel, Field

from app.core.errors import ConnectionProblem
from app.core.storage import write_private_json

# The heatmap counts darts in square cells across the board, 1.3 board radii each way:
# 64 cells are about 7 mm, fine enough to show where a player's darts gather.
HEAT_CELLS, HEAT_REACH = 64, 1.3
RECENT_GAMES = 50


class Totals(BaseModel):
    games: int = 0
    # Games against someone else; a solo practice game has no winner to count.
    versus: int = 0
    wins: int = 0
    modes: dict[str, list[int]] = Field(default_factory=dict)  # mode -> [games, wins]
    darts: int = 0
    # X01 visits: points and darts for the three-dart average, and the big ones.
    x01_points: int = 0
    x01_darts: int = 0
    x01_visits: int = 0
    best_visit: int = 0
    tons: int = 0  # 100-139
    ton_forties: int = 0  # 140-179
    maximums: int = 0  # 180
    busts: int = 0
    legs_won: int = 0
    best_checkout: int = 0
    beds: dict[str, int] = Field(default_factory=dict)  # "T20", "S25", "MISS" -> darts
    heat: dict[str, int] = Field(default_factory=dict)  # "column,row" -> darts with a position
    heat_cells: int = 32  # The grid the heat was counted on; older totals used 32 cells.
    opponents: dict[str, list[int]] = Field(default_factory=dict)  # profile id -> [wins, losses]


def rescale(totals: Totals) -> None:
    """Move heat counted on an older, coarser grid onto the current one."""
    if totals.heat_cells == HEAT_CELLS:
        return
    factor, heat = HEAT_CELLS / totals.heat_cells, {}
    for key, count in totals.heat.items():
        column, row = (min(HEAT_CELLS - 1, int((int(part) + 0.5) * factor)) for part in key.split(","))
        heat[f"{column},{row}"] = heat.get(f"{column},{row}", 0) + count
    totals.heat, totals.heat_cells = heat, HEAT_CELLS


class Profile(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    name: str = Field(min_length=1, max_length=60)
    created: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    last_played: str | None = None
    totals: Totals = Field(default_factory=Totals)


class Players:
    def __init__(self, directory: Path):
        self.path = directory / "players.json"
        self.profiles: dict[str, Profile] = {}
        # Games already counted, so a restart or a repeated save does not count one twice.
        self.counted: list[str] = []
        try:
            if self.path.exists():
                data = json.loads(self.path.read_text(encoding="utf-8"))
                self.profiles = {item["id"]: Profile.model_validate(item) for item in data.get("profiles", [])}
                self.counted = list(data.get("counted", []))
        except (OSError, ValueError, KeyError, TypeError):
            self.profiles, self.counted = {}, []

    def _save(self) -> None:
        write_private_json(self.path, {
            "profiles": [profile.model_dump(mode="json") for profile in self.profiles.values()],
            "counted": self.counted[-RECENT_GAMES:],
        })

    def named(self, name: str) -> Profile | None:
        key = name.strip().casefold()
        return next((profile for profile in self.profiles.values() if profile.name.casefold() == key), None)

    def create(self, name: str) -> Profile:
        name = name.strip()
        if self.named(name):
            raise ConnectionProblem("A player already has this name. Choose that player or another name.")
        profile = Profile(name=name)
        self.profiles[profile.id] = profile
        self._save()
        return profile

    def forget(self, profile_id: str) -> None:
        if self.profiles.pop(profile_id, None) is None:
            raise ConnectionProblem("This player does not exist.")
        for profile in self.profiles.values():
            profile.totals.opponents.pop(profile_id, None)
        self._save()

    def resolve(self, players: list) -> list[str | None]:
        """Each human player's profile: a chosen one, or a new one for a new name.

        A typed name that belongs to someone else stops the game instead of mixing their
        statistics; guests (generated names) and bots get none."""
        resolved, created = [], []
        for player in players:
            if player.is_bot or player.guest:
                resolved.append(None)
                continue
            if player.profile:
                profile = self.profiles.get(player.profile)
                if not profile:
                    raise ConnectionProblem("This player does not exist anymore. Choose another player.")
                resolved.append(profile.id)
                continue
            if self.named(player.name):
                raise ConnectionProblem("A player already has this name. Choose that player or another name.")
            created.append(player.name)
            resolved.append(None)
        if len({name.casefold() for name in created}) != len(created):
            raise ConnectionProblem("Two new players have the same name. Give each a different name.")
        for index, player in enumerate(players):
            if resolved[index] is None and not (player.is_bot or player.guest):
                resolved[index] = self.create(player.name).id
        return resolved

    def visit(self, profile_id: str | None, mode: str, turn, *, x01_finish: bool) -> None:
        """Add one finished visit to a player's totals."""
        profile = self.profiles.get(profile_id or "")
        if not profile or not turn.throws:
            return
        totals = profile.totals
        rescale(totals)
        totals.darts += len(turn.throws)
        for dart in turn.throws:
            segment = dart.segment
            key = "MISS" if segment.number == 0 or segment.multiplier == 0 else f"{'SDT'[segment.multiplier - 1]}{segment.number}"
            totals.beds[key] = totals.beds.get(key, 0) + 1
            if dart.coords:
                column = math.floor((dart.coords.x + HEAT_REACH) / (2 * HEAT_REACH) * HEAT_CELLS)
                row = math.floor((HEAT_REACH - dart.coords.y) / (2 * HEAT_REACH) * HEAT_CELLS)
                if 0 <= column < HEAT_CELLS and 0 <= row < HEAT_CELLS:
                    cell = f"{column},{row}"
                    totals.heat[cell] = totals.heat.get(cell, 0) + 1
        if mode == "x01":
            points = 0 if turn.busted else max(0, turn.points or 0)
            totals.x01_points += points
            totals.x01_darts += len(turn.throws)
            totals.x01_visits += 1
            totals.busts += int(turn.busted)
            totals.best_visit = max(totals.best_visit, points)
            totals.maximums += int(points == 180)
            totals.ton_forties += int(140 <= points < 180)
            totals.tons += int(100 <= points < 140)
            if x01_finish:
                totals.legs_won += 1
                totals.best_checkout = max(totals.best_checkout, points)
        profile.last_played = datetime.now(UTC).isoformat()
        self._save()

    def game(self, game_id: str, mode: str, profiles: list[str | None], winner: int) -> None:
        """Count a finished game once: games, wins and results against each opponent."""
        if game_id in self.counted:
            return
        self.counted.append(game_id)
        present = [(index, profile_id) for index, profile_id in enumerate(profiles) if profile_id in self.profiles]
        solo = len(profiles) < 2
        for index, profile_id in present:
            totals = self.profiles[profile_id].totals
            won = index == winner and not solo
            totals.games += 1
            totals.versus += int(not solo)
            totals.wins += int(won)
            games, wins = totals.modes.get(mode, [0, 0])
            totals.modes[mode] = [games + 1, wins + int(won)]
            for other, opponent in present:
                if other == index or winner not in (index, other):
                    continue
                record = totals.opponents.get(opponent, [0, 0])
                totals.opponents[opponent] = [record[0] + int(won), record[1] + int(not won)]
        self._save()

    def summary(self, profile: Profile) -> dict:
        totals = profile.totals
        return {
            "id": profile.id,
            "name": profile.name,
            "games": totals.games,
            "wins": totals.wins,
            "average": round(totals.x01_points / totals.x01_darts * 3, 2) if totals.x01_darts else None,
            "last_played": profile.last_played,
        }

    def listing(self) -> list[dict]:
        rows = [self.summary(profile) for profile in self.profiles.values()]
        return sorted(rows, key=lambda row: (row["last_played"] or "", row["name"]), reverse=True)

    def detail(self, profile_id: str) -> dict:
        profile = self.profiles.get(profile_id)
        if not profile:
            raise ConnectionProblem("This player does not exist.")
        totals = profile.totals
        rescale(totals)
        names = {item.id: item.name for item in self.profiles.values()}
        doubles = sum(count for key, count in totals.beds.items() if key.startswith("D"))
        trebles = sum(count for key, count in totals.beds.items() if key.startswith("T"))
        return {
            **self.summary(profile),
            "created": profile.created,
            "totals": totals.model_dump(exclude={"opponents"}),
            "rates": {
                "doubles": round(doubles / totals.darts * 100, 1) if totals.darts else None,
                "trebles": round(trebles / totals.darts * 100, 1) if totals.darts else None,
                "misses": round(totals.beds.get("MISS", 0) / totals.darts * 100, 1) if totals.darts else None,
            },
            "favourite": max(totals.beds, key=totals.beds.get) if totals.beds else None,
            "opponents": sorted(
                ({"id": key, "name": names[key], "wins": record[0], "losses": record[1]}
                 for key, record in totals.opponents.items() if key in names),
                key=lambda row: -(row["wins"] + row["losses"]),
            ),
            "heat_cells": HEAT_CELLS,
            "heat_reach": HEAT_REACH,
        }
