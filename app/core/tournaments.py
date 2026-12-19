"""Saved local tournaments. Match slots form a bracket; Swiss rounds use standings."""

import json
import math
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.errors import ConnectionProblem
from app.core.local import LocalGames, LocalOptions, LocalPlayer
from app.core.storage import write_private_json

Format = Literal["single", "double", "swiss", "swiss_elimination", "league", "groups"]
GROUP_NAMES = "ABCDEFGH"
LEAGUE_PLAYERS = 16


# Settings of the other games a tournament can play, as Play names them.
GAME_OPTIONS = {
    "goals_to_win", "football_format", "football_rounds", "football_tiebreak", "football_stoppage",
    "football_beginner", "football_kickoff", "football_own_goals", "cricket_scoring", "atc_ring", "atc_bull",
}


class TournamentOptions(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(default="Local tournament", min_length=1, max_length=80)
    players: list[str] = Field(min_length=2, max_length=32)
    # The profile each player picked, in the same order; none for a new name.
    profiles: list[str | None] = Field(default_factory=list, max_length=32)
    # Generated names, such as Player 3, play as guests without statistics.
    guests: list[bool] = Field(default_factory=list, max_length=32)
    format: Format = "single"
    # Every game in Play can be a tournament; X01's settings are the fields below.
    mode: Literal["x01", "cricket", "atc", "countup", "bobs27", "shanghai", "football",
                  "c121", "halve", "bulls", "golf", "vault", "fleet", "maze", "mines"] = "x01"
    game_options: dict = Field(default_factory=dict)
    swiss_rounds: int = Field(default=3, ge=1, le=10, strict=True)
    finalists: int = Field(default=2, ge=2, le=32, strict=True)
    starting_score: Literal[301, 501, 701] = 501
    double_in: bool = False
    double_out: bool = True
    legs: int = Field(default=1, ge=1, le=11, strict=True)
    sets: int = Field(default=0, ge=0, le=7, strict=True)
    bull_off: Literal["off", "normal", "pdc"] = "off"
    # The semi-final losers play for third place in an elimination bracket of four or more.
    third_place: bool = False
    # League and groups: everyone in a table plays everyone, twice with a return round.
    return_round: bool = False
    group_size: int = Field(default=4, ge=3, le=8, strict=True)
    # The top players of each group go through to the knockout bracket.
    group_qualifiers: int = Field(default=2, ge=1, le=4, strict=True)
    input: Literal["autodarts", "manual"] = "manual"

    @field_validator("players")
    @classmethod
    def names(cls, values):
        names = [name.strip() for name in values]
        if any(not name or len(name) > 60 for name in names):
            raise ValueError("Enter a name of 1–60 characters for every player.")
        if len({name.casefold() for name in names}) != len(names):
            raise ValueError("Player names must be different.")
        return names

    @model_validator(mode="after")
    def format_settings(self):
        if self.format.startswith("swiss") and self.swiss_rounds >= len(self.players):
            raise ValueError("Choose fewer Swiss rounds than players.")
        if self.format == "swiss_elimination" and (
            self.finalists > len(self.players) or self.finalists & (self.finalists - 1)
        ):
            raise ValueError("The final bracket needs 2, 4, 8, 16 or 32 qualifying players.")
        if set(self.game_options) - GAME_OPTIONS:
            raise ValueError("Unknown game settings.")
        # A match needs a winner: football tournaments settle a draw on penalties.
        if self.mode == "football" and self.game_options.get("football_tiebreak") == "draw":
            raise ValueError("Tournament football matches need a winner; choose penalties or golden goal.")
        LocalOptions(players=["A", "B"], mode=self.mode, **self.game_options)
        if self.format == "league" and len(self.players) > LEAGUE_PLAYERS:
            raise ValueError("A league has at most 16 players; use groups for more.")
        if self.format == "groups":
            sizes = group_sizes(len(self.players), self.group_size)
            if len(sizes) < 2 or len(sizes) > len(GROUP_NAMES):
                raise ValueError("Groups need at least 2 and at most 8 groups; change the group size.")
            if self.group_qualifiers >= min(sizes):
                raise ValueError("Fewer players must go through than play in the smallest group.")
        return self


class Entrant(BaseModel):
    id: str
    name: str
    seed: int
    # The player's profile for statistics; tournaments from earlier releases have none.
    profile: str | None = None
    # A withdrawn player loses their remaining matches by walkover.
    withdrawn: bool = False


class Slot(BaseModel):
    kind: Literal["player", "winner", "loser"] = "player"
    ref: str | None = None


class TournamentMatch(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    stage: Literal["swiss", "upper", "lower", "final", "reset", "third", "league"]
    round: int
    # League and group matches: the group's index; a league is group 0.
    group: int | None = None
    slots: list[Slot] = Field(min_length=2, max_length=2)
    completed: bool = False
    winner: str | None = None


class SavedTournament(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    options: TournamentOptions
    players: list[Entrant]
    matches: list[TournamentMatch] = Field(default_factory=list)
    state: Literal["active", "completed", "cancelled"] = "active"
    champion: str | None = None


def participants(
    match: TournamentMatch, matches: dict[str, TournamentMatch]
) -> tuple[bool, list[str | None]]:
    """Unresolved sources differ from resolved empty slots (byes)."""
    players = []
    for slot in match.slots:
        if slot.kind == "player":
            players.append(slot.ref)
            continue
        source = matches[slot.ref]
        if not source.completed:
            return False, []
        if slot.kind == "winner":
            players.append(source.winner)
        else:
            _, pair = participants(source, matches)
            players.append(next((player for player in pair if player and player != source.winner), None))
    return True, players


def standings(saved: SavedTournament) -> list[dict]:
    rows = {
        player.id: {
            **player.model_dump(),
            "points": 0,
            "played": 0,
            "wins": 0,
            "losses": 0,
            "byes": 0,
            "opponents": [],
        }
        for player in saved.players
    }
    matches = {match.id: match for match in saved.matches}
    for match in saved.matches:
        if match.stage != "swiss" or not match.completed:
            continue
        _, pair = participants(match, matches)
        for player in filter(None, pair):
            row = rows[player]
            opponent = next((other for other in pair if other and other != player), None)
            row["points"] += int(match.winner == player)
            if opponent:
                row["played"] += 1
                row["wins" if match.winner == player else "losses"] += 1
                row["opponents"].append(opponent)
            else:
                row["byes"] += 1
    for row in rows.values():
        row["buchholz"] = sum(rows[opponent]["points"] for opponent in row["opponents"])
    return sorted(rows.values(), key=lambda row: (-row["points"], -row["buchholz"], row["seed"]))


def swiss_pairs(rows: list[dict]) -> list[list[str | None]]:
    """Prefer close scores without repeat opponents. Bound search for larger fields."""
    rows = list(rows)
    pairs = []
    if len(rows) % 2:
        bye = min(reversed(rows), key=lambda row: row["byes"])
        rows.remove(bye)
        pairs.append([bye["id"], None])
    budget = 20000

    def search(pool):
        nonlocal budget
        if not pool:
            return []
        budget -= 1
        if budget < 0:
            return None
        first, *rest = pool
        candidates = sorted(rest, key=lambda row: abs(first["points"] - row["points"]))
        for other in candidates:
            if other["id"] in first["opponents"]:
                continue
            result = search([row for row in rest if row is not other])
            if result is not None:
                return [[first["id"], other["id"]], *result]
        return None

    result = search(rows)
    if result is None:
        # A repeat can be unavoidable; still prefer unplayed opponents with similar scores.
        result = []
        while rows:
            first = rows.pop(0)
            other = min(
                rows, key=lambda row: (row["id"] in first["opponents"], abs(first["points"] - row["points"]))
            )
            rows.remove(other)
            result.append([first["id"], other["id"]])
    return [*result, *pairs]


def add_swiss_round(saved: SavedTournament, number: int) -> None:
    for pair in swiss_pairs([row for row in standings(saved) if not row["withdrawn"]]):
        saved.matches.append(
            TournamentMatch(stage="swiss", round=number, slots=[Slot(ref=player) for player in pair])
        )


def add_bracket(
    saved: SavedTournament, seeds: list[str], *, double: bool = False, third: bool = False
) -> None:
    size = 1 << (len(seeds) - 1).bit_length()
    order = [1, 2]
    while len(order) < size:
        total = len(order) * 2 + 1
        order = [value for seed in order for value in (seed, total - seed)]
    slots = [Slot(ref=seeds[seed - 1] if seed <= len(seeds) else None) for seed in order]

    def round_matches(stage, number, entries):
        matches = [
            TournamentMatch(stage=stage, round=number, slots=entries[i : i + 2])
            for i in range(0, len(entries), 2)
        ]
        saved.matches.extend(matches)
        return matches

    def source(match, kind="winner"):
        return Slot(kind=kind, ref=match.id)

    upper = [round_matches("upper", 1, slots)]
    for number in range(2, int(math.log2(size)) + 1):
        upper.append(round_matches("upper", number, [source(match) for match in upper[-1]]))
    if not double:
        if third and len(upper) >= 2:
            # Listed before the final, so it is played first.
            (match,) = round_matches("third", 1, [source(match, "loser") for match in upper[-2]])
            saved.matches.remove(match)
            saved.matches.insert(saved.matches.index(upper[-1][0]), match)
        return
    if size == 2:
        lower_champion = source(upper[0][0], "loser")
    else:
        lower = round_matches("lower", 1, [source(match, "loser") for match in upper[0]])
        for number, upper_round in enumerate(upper[1:], start=2):
            drops = list(reversed(upper_round))
            lower = round_matches(
                "lower",
                2 * number - 2,
                [
                    slot
                    for match, drop in zip(lower, drops, strict=True)
                    for slot in (source(match), source(drop, "loser"))
                ],
            )
            if number < len(upper):
                lower = round_matches("lower", 2 * number - 1, [source(match) for match in lower])
        lower_champion = source(lower[0])
    round_matches("final", 1, [source(upper[-1][0]), lower_champion])


def group_sizes(players: int, size: int) -> list[int]:
    """Groups of about ``size`` players, differing by at most one."""
    count = max(1, round(players / size))
    return [players // count + (index < players % count) for index in range(count)]


def make_groups(seeds: list[str], size: int) -> list[list[str]]:
    """Seeds snake across the groups, so every group gets a fair share of strong players."""
    sizes = group_sizes(len(seeds), size)
    groups: list[list[str]] = [[] for _ in sizes]
    order = list(range(len(sizes)))
    index = 0
    while index < len(seeds):
        for group in order:
            if len(groups[group]) < sizes[group] and index < len(seeds):
                groups[group].append(seeds[index])
                index += 1
        order.reverse()
    return groups


def add_round_robin(saved: SavedTournament, players: list[str], group: int, twice: bool) -> None:
    """Everyone plays everyone (the circle method), and again with home and away swapped."""
    entries: list[str | None] = list(players) + ([None] if len(players) % 2 else [])
    rounds = []
    for _ in range(len(entries) - 1):
        half = len(entries) // 2
        rounds.append([(entries[i], entries[-1 - i]) for i in range(half)])
        entries = [entries[0], entries[-1], *entries[1:-1]]
    if twice:
        rounds += [[(b, a) for a, b in pairs] for pairs in rounds]
    for number, pairs in enumerate(rounds, start=1):
        for a, b in pairs:
            if a and b:
                saved.matches.append(TournamentMatch(
                    stage="league", round=number, group=group, slots=[Slot(ref=a), Slot(ref=b)]
                ))


def table(saved: SavedTournament, group: int) -> list[dict]:
    """A league or group table: wins, then the result between two tied players, then seed."""
    matches = {match.id: match for match in saved.matches}
    games = [match for match in saved.matches if match.stage == "league" and match.group == group]
    members = {player for match in games for player in participants(match, matches)[1] if player}
    seeds = {player.id: player for player in saved.players}
    rows = {player: {**seeds[player].model_dump(), "played": 0, "wins": 0, "losses": 0, "points": 0}
            for player in members}
    beaten: set[tuple[str, str]] = set()
    for match in games:
        if not match.completed:
            continue
        pair = participants(match, matches)[1]
        loser = next(player for player in pair if player != match.winner)
        if match.winner:
            rows[match.winner]["wins"] += 1
            rows[match.winner]["points"] += 2
            beaten.add((match.winner, loser))
        for player in pair:
            rows[player]["played"] += 1
        rows[loser]["losses"] += 1
    ranked = sorted(rows.values(), key=lambda row: (-row["points"], row["seed"]))
    # Two players level on points: the winner of their match goes first.
    for index in range(len(ranked) - 1):
        first, second = ranked[index], ranked[index + 1]
        level = first["points"] == second["points"]
        others = [row for row in ranked if row["points"] == first["points"]]
        if level and len(others) == 2 and (second["id"], first["id"]) in beaten:
            ranked[index], ranked[index + 1] = second, first
    return ranked


def group_count(saved: SavedTournament) -> int:
    return len({match.group for match in saved.matches if match.stage == "league"})


def advance(saved: SavedTournament) -> None:
    """Resolve byes and stage transitions; explicit completed flags make this idempotent."""
    if saved.state != "active":
        return
    withdrawn = {player.id for player in saved.players if player.withdrawn}
    while True:
        changed = False
        matches = {match.id: match for match in saved.matches}
        for match in saved.matches:
            ready, pair = participants(match, matches)
            # Byes and walkovers: the player still in the tournament goes through.
            if ready and not match.completed and (None in pair or withdrawn & set(pair)):
                match.completed = True
                match.winner = next((player for player in pair if player and player not in withdrawn), None)
                changed = True
        swiss = [match for match in saved.matches if match.stage == "swiss"]
        upper = [match for match in saved.matches if match.stage == "upper"]
        league = [match for match in saved.matches if match.stage == "league"]
        if league and all(match.completed for match in league) and not upper:
            if saved.options.format == "groups":
                # Group winners first, then runners-up, so they meet only later in the bracket.
                tables = [table(saved, group) for group in range(group_count(saved))]
                seeds = [
                    rows[place]["id"]
                    for place in range(saved.options.group_qualifiers)
                    for rows in tables
                    if place < len(rows)
                ]
                add_bracket(saved, seeds, third=saved.options.third_place)
                changed = True
                continue
            ranked = [row for row in table(saved, 0) if not row["withdrawn"]] or table(saved, 0)
            saved.state, saved.champion = "completed", ranked[0]["id"]
            return
        if swiss and all(match.completed for match in swiss) and not upper:
            number = max(match.round for match in swiss)
            if number < saved.options.swiss_rounds:
                add_swiss_round(saved, number + 1)
                changed = True
            elif saved.options.format == "swiss_elimination":
                ranked = [row["id"] for row in standings(saved) if not row["withdrawn"]]
                add_bracket(saved, ranked[: saved.options.finalists], third=saved.options.third_place)
                changed = True
            else:
                ranked = [row for row in standings(saved) if not row["withdrawn"]] or standings(saved)
                saved.state, saved.champion = "completed", ranked[0]["id"]
                return
        if upper:
            # The third-place match is played beside the final; the champion waits for both.
            last = next(match for match in reversed(saved.matches) if match.stage != "third")
            third_open = any(match.stage == "third" and not match.completed for match in saved.matches)
            if last.completed and not (third_open and last.stage == "upper"):
                if last.stage == "final" and last.winner == participants(last, matches)[1][1]:
                    # The upper winner's first loss requires a reset: everyone gets two losses.
                    saved.matches.append(
                        TournamentMatch(
                            stage="reset",
                            round=1,
                            slots=[Slot(ref=player) for player in participants(last, matches)[1]],
                        )
                    )
                    changed = True
                else:
                    saved.state, saved.champion = "completed", last.winner
                    return
        if not changed:
            return


class Tournaments:
    def __init__(self, directory: Path, local: LocalGames):
        self.path = directory / "tournament.json"
        self.local = local
        self.saved: SavedTournament | None = None
        self.history: list[SavedTournament] = []
        self.error: str | None = None
        try:
            if self.path.exists():
                data = json.loads(self.path.read_text(encoding="utf-8"))
                # Older installations saved a single tournament in this file.
                records = data["tournaments"] if "tournaments" in data else [data]
                self.history = [SavedTournament.model_validate(record) for record in records]
                if len({item.id for item in self.history}) != len(self.history):
                    raise ValueError("Duplicate tournament IDs")
                if any(item.state == "active" for item in self.history[:-1]):
                    raise ValueError("An older tournament is still active")
                for saved in self.history:
                    matches = {match.id: match for match in saved.matches}
                    for match in saved.matches:
                        participants(match, matches)
                self.saved = self.history[-1] if self.history else None
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            self.saved = None
            self.history = []
            self.error = "Cannot load the saved tournament. Restore tournament.json before continuing."

    def _save(self, saved: SavedTournament) -> None:
        history = [item for item in self.history if item.id != saved.id] + [saved]
        write_private_json(self.path, {"tournaments": [item.model_dump(mode="json") for item in history]})
        self.history = history
        self.saved = saved

    def create(self, options: TournamentOptions) -> None:
        self.sync()
        if self.error:
            raise ConnectionProblem(self.error)
        if self.saved and self.saved.state == "active":
            raise ConnectionProblem("Finish or end the current tournament before creating another.")
        if self.local.active:
            raise ConnectionProblem("End the current local game before starting another.")
        count = len(options.players)
        chosen = (options.profiles + [None] * count)[:count]
        guests = (options.guests + [False] * count)[:count]
        profiles = self.local.players.resolve([
            LocalPlayer(name=name, profile=profile, guest=guest)
            for name, profile, guest in zip(options.players, chosen, guests, strict=True)
        ])
        saved = SavedTournament(
            options=options,
            players=[
                Entrant(id=str(uuid4()), name=name, seed=index + 1, profile=profiles[index])
                for index, name in enumerate(options.players)
            ],
        )
        if options.format.startswith("swiss"):
            add_swiss_round(saved, 1)
        elif options.format in ("league", "groups"):
            seeds = [player.id for player in saved.players]
            groups = make_groups(seeds, options.group_size) if options.format == "groups" else [seeds]
            for index, members in enumerate(groups):
                add_round_robin(saved, members, index, options.return_round)
        else:
            add_bracket(
                saved,
                [player.id for player in saved.players],
                double=options.format == "double",
                third=options.third_place and options.format == "single",
            )
        advance(saved)
        self._save(saved)

    def sync(self) -> None:
        """Recover results directly from the durable game, including after a process restart."""
        if not self.saved or self.saved.state != "active":
            return
        game = self.local.saved
        if not game or game.tournament_id != self.saved.id or game.frame.winner < 0:
            return
        saved = self.saved.model_copy(deep=True)
        match = next((match for match in saved.matches if match.id == game.tournament_match_id), None)
        if not match or match.completed:
            return
        ready, pair = participants(match, {match.id: match for match in saved.matches})
        if not ready or None in pair or game.frame.winner >= len(pair):
            raise ConnectionProblem("The tournament match no longer matches the saved game.")
        match.completed, match.winner = True, pair[game.frame.winner]
        advance(saved)
        self._save(saved)

    def match_options(self, match_id: str) -> LocalOptions:
        self.sync()
        if not self.saved or self.saved.state != "active":
            raise ConnectionProblem("There is no active tournament.")
        match = next((match for match in self.saved.matches if match.id == match_id), None)
        if not match or match.completed:
            raise ConnectionProblem("This tournament match is not available.")
        ready, pair = participants(match, {match.id: match for match in self.saved.matches})
        if not ready or None in pair:
            raise ConnectionProblem("Finish the preceding matches first.")
        entrants = {player.id: player for player in self.saved.players}
        options = self.saved.options
        return LocalOptions(
            mode=options.mode,
            **options.game_options,
            players=[
                LocalPlayer(name=entrants[player].name, profile=entrants[player].profile,
                            guest=entrants[player].profile is None)
                for player in pair
            ],
            starting_score=options.starting_score,
            double_in=options.double_in,
            double_out=options.double_out,
            legs=options.legs,
            sets=options.sets,
            bull_off=options.bull_off,
            input=options.input,
        )

    def withdraw(self, player_id: str) -> None:
        """The player's remaining matches go to their opponents by walkover."""
        self.sync()
        if not self.saved or self.saved.state != "active":
            raise ConnectionProblem("There is no active tournament.")
        saved = self.saved.model_copy(deep=True)
        player = next((player for player in saved.players if player.id == player_id), None)
        if not player or player.withdrawn:
            raise ConnectionProblem("This player is not in the tournament.")
        game = self.local.saved
        if game and game.active and game.tournament_id == saved.id:
            match = next((match for match in saved.matches if match.id == game.tournament_match_id), None)
            _, pair = participants(match, {match.id: match for match in saved.matches}) if match else (False, [])
            if player_id in pair:
                raise ConnectionProblem("End this player's match in Play before withdrawing them.")
        player.withdrawn = True
        advance(saved)
        self._save(saved)

    def cancel(self) -> None:
        self.sync()
        if not self.saved or self.saved.state != "active":
            raise ConnectionProblem("There is no active tournament.")
        saved = self.saved.model_copy(deep=True)
        saved.state = "cancelled"
        self._save(saved)

    def listing(self) -> dict:
        self.sync()
        return {
            "tournaments": [
                {
                    "id": saved.id,
                    "name": saved.options.name,
                    "format": saved.options.format,
                    "players": len(saved.players),
                    "state": saved.state,
                    "champion": next(
                        (player.name for player in saved.players if player.id == saved.champion), None
                    ),
                }
                for saved in reversed(self.history)
            ],
            "error": self.error,
        }

    def status(self, tournament_id: str | None = None) -> dict:
        self.sync()
        saved = (
            self.saved
            if tournament_id is None
            else next((item for item in self.history if item.id == tournament_id), None)
        )
        if not saved:
            return {"tournament": None, "error": self.error}
        matches = {match.id: match for match in saved.matches}
        game = self.local.saved
        result = saved.model_dump(mode="json")
        result["standings"] = standings(saved)
        # League and group tables, by group: a league has one.
        result["groups"] = [
            {"name": GROUP_NAMES[group] if saved.options.format == "groups" else None, "rows": table(saved, group)}
            for group in range(group_count(saved))
        ]
        for item, match in zip(result["matches"], saved.matches, strict=True):
            ready, pair = participants(match, matches)
            item["players"] = pair if ready else [None, None]
            item["ready"] = ready and None not in pair and not match.completed and saved.state == "active"
            item["running"] = bool(
                game
                and game.active
                and saved.state == "active"
                and game.tournament_id == saved.id
                and game.tournament_match_id == match.id
                and not match.completed
            )
            # A game that ended level gives no winner: the match plays again.
            item["drawn"] = item["running"] and self.local.status()["finished"]
        return {"tournament": result, "error": self.error}
