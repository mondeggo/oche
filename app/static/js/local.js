import { tr } from "./i18n.mjs";
import { $, api } from "./client.mjs";
import { READINESS, READY_TONE, dartSlot, renderBoard } from "./board-view.mjs";
import { attachPicker, loadProfiles } from "./player-picker.mjs";
import { boardBlast, drawArcade, playBlast } from "./arcade-board.mjs";
import { startCallerPlayer } from "./caller-player.mjs";
import { createLoupe, loadCameraViews } from "./camera-loupe.mjs";
import { HALF_MM, flattenedPicture } from "./board-photo.mjs";
import { CRICKET, WDF_RINGS, boardMarkup, checkout, cricketMarks, funnyName, nextStarter, playerStats, seats, targetBeds, targetHints, targetLabel } from "./game.mjs";

import { cellDart } from "./football-pitch.mjs";
import { dartRegion, regionLabel, renderFootball } from "./football.mjs";

let selectedMode = "x01";
let footballKeypad = false;
let footballBoard = true;
const maxPlayers = () => selectedMode === "football" ? 2 : 8;
const DETECTOR = { stopped: "Stopped", waiting: "Waiting", waiting_for_clear: "Clear the board",
  not_ready: "Not ready", connected: "Connected", unavailable: "Unavailable" };
const AUTO = { easy: "Easy", medium: "Medium", hard: "Hard" };
// Bots outside X01 play by the game's rules at a fixed difficulty; switching modes keeps them close.
const DIFFICULTY_LEVEL = { easy: 3, medium: 6, hard: 9 };
const levelDifficulty = level => level <= 4 ? "easy" : level <= 8 ? "medium" : "hard";
const isBot = player => Boolean(player?.bot || player?.auto || player?.difficulty);
const ROUND_MODES = ["countup", "bobs27", "shanghai", "c121", "halve", "bulls", "golf", "vault", "fleet", "maze", "mines"];

/* The title, setup line and rules of each mode. */
function modeInfo(mode) {
  return {
    x01: ["X01", tr("Legs and sets · Saved on this device"),
      tr("Each player starts on 501 (or 301 or 701) and subtracts every visit's points. Reach exactly zero to win the leg; with double out the last dart must be a double or the bull, and going below zero is a bust that cancels the visit. Options: double in, legs and sets, and a bull-off for who starts.")],
    football: [tr("Football"), tr("Two players · Three darts per turn · Saved on this device"),
      tr("Move the shared ball between neighbouring regions. Player 1 attacks D6; Player 2 attacks D11. After a goal, the conceding player kicks off with three fresh darts.")],
    cricket: ["Cricket", tr("15 to 20 and the bull · Saved on this device"),
      tr("Three marks close a number: a single is one mark, a double two and a treble three; the outer bull is one and the bullseye two. Close every number with the best score to win.")],
    atc: [tr("Around the Clock"), tr("1 to 20 in order · Saved on this device"),
      tr("Hit each number in turn; each hit moves you to the next one. The first player to finish wins.")],
    countup: [tr("Count Up"), tr("Eight rounds · Saved on this device"),
      tr("Every dart scores its points. The highest total after eight rounds wins.")],
    bobs27: ["Bob's 27", tr("D1 to D20, then the bull · Saved on this device"),
      tr("Start on 27. Each round, every hit on its double adds the double's value; miss it with all three darts and lose that value. A player below zero is out.")],
    shanghai: ["Shanghai", tr("Seven rounds · Saved on this device"),
      tr("Only the round's number scores. A single, double and treble of it in one visit is a Shanghai and wins at once; otherwise the highest total after seven rounds wins.")],
    c121: ["121", tr("Double out · Saved on this device"),
      tr("Check out 121 within nine darts, three visits, finishing on a double or the bullseye. A checkout raises your target by one; nine darts without one lower it by one, never below 121. A bust ends the visit and restores its score. After fifteen visits, the highest target checked out wins.")],
    halve: ["Halve-It", tr("Nine targets · Saved on this device"),
      tr("Start on 40. Each round has a target: 15, 16, any double, 17, 18, any treble, 19, 20, then the bull. Darts on the target add their points; a visit that misses it halves your score. The highest score after nine rounds wins.")],
    bulls: [tr("Bull Training"), tr("Ten rounds · Saved on this device"),
      tr("Only the bull scores: 25 for the outer bull, 50 for the bullseye. The highest total after ten rounds wins.")],
    golf: [tr("Mini Golf"), tr("Nine holes · Saved on this device"),
      tr("Hole 1 is the 1, hole 2 the 2, up to hole 9. Each visit, your best dart on the hole's number counts: a treble is a hole in one, a double two strokes, a single three; missing the number costs five. The fewest strokes after nine holes win.")],
    vault: [tr("Crack the Safe"), tr("Three hidden numbers · Saved on this device"),
      tr("The safe hides a combination of three numbers. Hit one to open its lock and score a point. Any other number gives a hint: hot when it is within two segments of a hidden number, cold otherwise. The game ends when every lock is open, or after ten rounds; the most locks win.")],
    fleet: [tr("Battleships"), tr("Hidden fleets · Saved on this device"),
      tr("Each player has a hidden fleet of three ships on neighbouring numbers: four, three and two segments long. Your darts hit your rivals' ships: a single hits once, a double twice, a treble three times, and a ship sinks after as many hits as its length. The bull is a radar that shows part of a ship; the bullseye shows two. A sunk fleet is out; the last fleet afloat wins, or after fifteen rounds the one with the most left.")],
    maze: [tr("Maze"), tr("Twenty gems · Saved on this device"),
      tr("Every number holds a gem: hit a number to collect its gem for a point. A guard walks around the board, two segments after every visit; hitting its number costs one of your three lives. A bull powers the rest of your visit: then hitting the guard catches it for three points and sends it to the far side. Collect all twenty gems to win at once; otherwise the most points after twelve rounds win.")],
    mines: [tr("Minesweeper"), tr("Five hidden mines · Saved on this device"),
      tr("Five mines hide among the twenty numbers. Hit a safe number to clear it for points: a single scores one, a double two, a treble three. A cleared number shows how many mines lie within two segments on either side. Hitting a mine sets it off and costs one of your three lives. The bull is a detector that flags a hidden mine; the bullseye flags two. The game ends when every safe number is cleared, or after ten rounds; the most points win.")],
  }[mode];
}
const TONE = { connected: "badge-green", waiting: "badge-yellow", waiting_for_clear: "badge-yellow",
  not_ready: "badge-yellow", stopped: "badge-red", unavailable: "badge-red" };
// The board's halo shows detection: red when stopped, yellow while waiting, green when scoring.
const HALO = { connected: "green", waiting: "yellow", waiting_for_clear: "yellow", not_ready: "yellow",
  stopped: "red", unavailable: "red" };

// An integration can show Play as a TV view (read-only; the integration fills the time between games)
// or as a remote for a phone or tablet, both without the sidebar.
const DISPLAY = $("game-page").dataset.display || "";
// The TV plays the Caller itself (tv.js); other screens offer a "Sound here" switch.
if (DISPLAY !== "tv") startCallerPlayer({ optIn: true, mount: document.querySelector("#local-foot .game-chips") });
// An organiser's phone (guest) is a remote too.
const TV = DISPLAY === "tv", REMOTE = DISPLAY === "remote" || DISPLAY === "guest";
let state = null;
let working = false;
let revision = "";
let generation = 0;
let choosing = false;
// The vision engine's readiness before a game, such as standby.
let engineReadiness = null;
// The dart whose blast already played, so a redraw does not set it off again.
let lastBlast = null;
let prefilled = false;
// The roster row whose bot level the dialog changes, or null to add a bot.
let editingBot = null;

const radio = name => document.querySelector(`input[name="${name}"]:checked`)?.value;
const setRadio = (name, value) => {
  const input = document.querySelector(`input[name="${name}"][value="${value}"]`);
  if (input) input.checked = true;
};

let shownView = null;
function show(view) {
  // Opening a game collapses the sidebar for room; leaving the game restores it.
  if (!DISPLAY && view !== shownView && (view === "match" || shownView === "match" || shownView === null)) window.ocheSidebar?.game(view === "match");
  shownView = view;
  $("game-page").dataset.view = view;
  $("game-modes").hidden = view !== "modes";
  $("local-setup").hidden = view !== "setup";
  $("local-match").hidden = view !== "match";
  // A display such as the TV view fills the time between games itself.
  document.dispatchEvent(new CustomEvent("oche:local-view", { detail: { view, state } }));
}

/* Players */
function addPlayer(name = newName(), bot = null, auto = null, difficulty = null) {
  const rows = $("local-players");
  if (rows.children.length >= maxPlayers()) return null;
  const row = $("local-player-row").content.firstElementChild.cloneNode(true);
  const input = row.querySelector("input");
  input.value = name;
  // Generated names follow the Player names setting until the user types one.
  row.dataset.auto = "true";
  input.addEventListener("input", () => delete row.dataset.auto);
  row.querySelector(".game-remove").addEventListener("click", () => { row.remove(); renderRoster(); });
  row.querySelector(".game-bot-level").addEventListener("click", () => openBots(row));
  rows.append(row);
  // A typed name is a player profile; generated names and bots are guests.
  attachPicker(row, input, () => Boolean(row.dataset.auto) || rowIsBot(row));
  setBot(row, bot, auto, difficulty);
  return input;
}

/* An X01 bot has a fixed level or, as an auto bot, a difficulty relative to the players.
   Other games' bots have a fixed difficulty. */
function setBot(row, level, auto = null, difficulty = null) {
  if (level) row.dataset.bot = String(level);
  else delete row.dataset.bot;
  if (auto) row.dataset.autoBot = auto;
  else delete row.dataset.autoBot;
  if (difficulty) row.dataset.difficulty = difficulty;
  else delete row.dataset.difficulty;
  const chip = row.querySelector(".game-bot-level");
  chip.hidden = !level && !auto && !difficulty;
  if (difficulty) {
    chip.textContent = tr(AUTO[difficulty]);
    chip.setAttribute("aria-label", tr("Change bot difficulty, currently {0}", { 0: tr(AUTO[difficulty]) }));
  } else if (auto) {
    chip.textContent = tr("Auto · {0}", { 0: tr(AUTO[auto]) });
    chip.setAttribute("aria-label", tr("Change bot level, currently auto ({0})", { 0: tr(AUTO[auto]) }));
  } else if (level) {
    chip.textContent = `${tr("Level {0}", { 0: level })} · ${10 + 10 * level}+`;
    chip.setAttribute("aria-label", tr("Change bot level, currently level {0}", { 0: level }));
  }
  renderRoster();
}

function renderRoster() {
  const rows = [...$("local-players").children];
  rows.forEach((row, index) => {
    const input = row.querySelector("input");
    const label = rowIsBot(row) ? tr("Bot {0}", { 0: index + 1 }) : tr("Player {0}", { 0: index + 1 });
    input.placeholder = label;
    input.setAttribute("aria-label", label);
    if (row.dataset.auto && !randomNames()) input.value = label;
    const remove = row.querySelector(".game-remove");
    remove.disabled = rows.length === 1;
    remove.setAttribute("aria-label", tr("Remove player {0}", { 0: index + 1 }));
  });
  $("local-add-player").disabled = $("local-add-bot").disabled = rows.length >= maxPlayers();
  $("local-player-count").textContent = tr("{0} of {1}", { 0: rows.length, 1: maxPlayers() });
}

const rowIsBot = row => Boolean(row.dataset.bot || row.dataset.autoBot || row.dataset.difficulty);

function openBots(row = null) {
  editingBot = row;
  $("local-bot-dialog").returnValue = "";
  const x01 = selectedMode === "x01";
  $("local-bot-levels").hidden = !x01;
  $("local-bot-difficulty").hidden = x01;
  const current = row?.dataset.difficulty ? `difficulty-${row.dataset.difficulty}`
    : row?.dataset.autoBot ? `auto-${row.dataset.autoBot}` : row?.dataset.bot;
  for (const button of $("local-bot-dialog").querySelectorAll("button[name=level]")) {
    button.setAttribute("aria-pressed", String(Boolean(row) && button.value === current));
  }
  showAuto(x01 && Boolean(row?.dataset.autoBot));
  $("local-bot-dialog").showModal();
}

/* Auto opens the difficulty choices under the play speed instead of closing the dialog. */
function showAuto(open) {
  $("local-bot-auto").hidden = !open;
  $("local-bot-auto-open").setAttribute("aria-pressed", String(open));
}

function closeBots() {
  const value = $("local-bot-dialog").returnValue;
  const row = editingBot;
  editingBot = null;
  const auto = value.startsWith("auto-") ? value.slice(5) : null;
  const difficulty = value.startsWith("difficulty-") ? value.slice(11) : null;
  const level = auto || difficulty ? null : Number(value);
  if (!(auto in AUTO) && !(difficulty in AUTO) && !(Number.isInteger(level) && level >= 1)) return;
  if (row?.isConnected) setBot(row, level, auto, difficulty);
  else addPlayer(newName(true), level, auto, difficulty);
}

const randomNames = () => radio("names") === "random";

/* A playful name, or an empty one that renderRoster numbers. */
function newName(bot = false) {
  if (!randomNames()) return "";
  return funnyName([...$("local-players").querySelectorAll("input")].map(input => input.value), bot);
}

function renameGenerated() {
  const rows = [...$("local-players").querySelectorAll("li[data-auto]")];
  for (const row of rows) row.querySelector("input").value = "";
  for (const row of rows) row.querySelector("input").value = newName(rowIsBot(row));
  renderRoster();
}

/* An organiser's phone keeps the setup short: the main settings, then the rest folded under
   "More options" with Play's usual defaults. */
const moreOptions = DISPLAY === "guest" ? (() => {
  const fold = document.createElement("details");
  fold.className = "game-more";
  const summary = document.createElement("summary");
  summary.textContent = tr("More options");
  fold.append(summary, ...document.querySelectorAll(".game-options [data-advanced]"));
  document.querySelector(".game-options").append(fold);
  return fold;
})() : null;

function configureMode(mode) {
  selectedMode = mode;
  const football = mode === "football", x01 = mode === "x01";
  if (football) footballBoard = true;
  const [title, description, rules] = modeInfo(mode);
  $("local-setup-title").textContent = title;
  $("local-setup-description").textContent = description;
  for (const id of ["score", "in", "out", "legs", "bulloff"]) $("local-" + id + "-option").hidden = !x01;
  $("local-board-option").hidden = football;
  $("local-cricket-option").hidden = mode !== "cricket";
  for (const id of ["ring", "bull"]) $("local-" + id + "-option").hidden = mode !== "atc";
  for (const id of ["goals", "kickoff", "movement", "own-goals", "format", "rounds", "tiebreak", "stoppage"]) $("local-" + id + "-option").hidden = !football;
  footballSettings();
  $("local-rules").hidden = !rules;
  $("local-rules").textContent = rules;
  // X01 bots have levels; the other games' bots have a difficulty.
  for (const row of $("local-players").children) {
    if (!x01 && (row.dataset.bot || row.dataset.autoBot)) setBot(row, null, null, row.dataset.autoBot || levelDifficulty(Number(row.dataset.bot)));
    else if (x01 && row.dataset.difficulty) setBot(row, DIFFICULTY_LEVEL[row.dataset.difficulty]);
  }
  if (moreOptions) moreOptions.hidden = ![...moreOptions.querySelectorAll(".game-option")].some(option => !option.hidden);
  while ($("local-players").children.length > maxPlayers()) $("local-players").lastElementChild.remove();
  while ($("local-players").children.length < (football ? 2 : 1)) addPlayer();
  renderRoster();
}

function prefill(value) {
  if (prefilled) return;
  prefilled = true;
  const options = value.options;
  // A fresh setup starts with numbered names; Rematch keeps the previous roster.
  setRadio("names", "numbered");
  $("local-players").replaceChildren();
  addPlayer();
  setRadio("score", options.starting_score);
  setRadio("out", options.double_out ? "double" : "straight");
  setRadio("in", options.double_in ? "double" : "straight");
  $("local-legs").value = options.legs || 1;
  $("local-sets").value = options.sets || 0;
  setRadio("bulloff", options.bull_off || "off");
  setRadio("speed", options.bot_speed);
  setRadio("board", options.show_board ? "show" : "hide");
  setRadio("goals", options.goals_to_win || 5);
  setRadio("football-format", options.football_format || "goals");
  setRadio("football-rounds", [10, 16].includes(options.football_rounds || 10) ? String(options.football_rounds || 10) : "custom");
  $("football-custom-rounds").value = options.football_rounds || 10;
  setRadio("football-tiebreak", options.football_tiebreak || "penalties");
  setRadio("football-stoppage", options.football_stoppage ? "on" : "off");
  footballSettings();
  setRadio("kickoff", options.football_kickoff || "outer");
  setRadio("movement", options.football_beginner ? "beginner" : "strict");
  setRadio("own-goals", options.football_own_goals ? "on" : "off");
  setRadio("cricket-scoring", options.cricket_scoring || "standard");
  setRadio("atc-ring", options.atc_ring || "any");
  setRadio("atc-bull", options.atc_bull ? "on" : "off");
  configureMode(options.mode || "x01");
  renderInput();
}

// Play's vision engine comes from the integrations; any engine that scores speaks the
// Autodarts-compatible board API, so the game reads it as board input.
const engineChoice = () => radio("engine") || "manual";
function renderInput() {
  $("local-detection").hidden = engineChoice() === "manual";
  // The folded engine choice names the engine beside its icon; manual has no detection dot.
  const label = document.querySelector('input[name="engine"]:checked + span')?.textContent || tr("Manual");
  $("game-engine-label").textContent = label;
  $("game-engine-dot").hidden = engineChoice() === "manual";
}

/* Detection */
/* What the player must do before detection scores their visit, such as turning on the
   light. It takes the place of "{0} to throw"; bots and finished games do not wait. */
function detectionHold(value) {
  const frame = value.frame;
  if (!value.active || value.options.input === "manual" || value.detector.armed || value.finished
    || !frame || isBot(value.options.players[frame.player])) return "";
  return tr(value.detector.error || "Clear the board. Detection connects automatically.");
}

function renderDetector(value) {
  const detector = value.detector;
  const manual = value.options.input === "manual" && value.active;
  const label = manual ? tr("Manual input") : tr(DETECTOR[detector.state] || "Waiting");
  $("local-detector").textContent = label;
  $("local-detector").className = `badge ${manual ? "badge-green" : TONE[detector.state] || ""}`.trim();
  // The game's detector only reads the board during a game, so setup shows the engine's readiness.
  const ready = value.readiness;
  engineReadiness = ready?.state;
  $("local-engine-wake").hidden = value.active || ready?.state !== "standby";
  const setup = value.active || !ready ? [label, TONE[detector.state], ""]
    : [tr(READINESS[ready.state] || "Waiting"), READY_TONE[ready.state], tr(ready.reason)];
  $("local-setup-detector").textContent = setup[0];
  $("local-setup-detector").className = `badge ${setup[1] || ""}`.trim();
  $("local-setup-detector").title = setup[2];
  $("game-engine-dot").className = `game-engine-dot ${setup[1] || ""}`.trim();
  $("game-engine-dot").parentElement.title = `${tr("Choose vision engine")} · ${setup[0]}`;
  const board = $("local-board");
  board.dataset.halo = manual || !value.active ? "" : HALO[detector.state] || "";
  board.title = manual || !value.active ? "" : tr("Local detection: {0}", { 0: label });
  // The phase line shows a hold on the player's visit; other problems keep this line.
  const detail = value.error || (detectionHold(value) ? "" : detector.error);
  $("local-detector-detail").textContent = detail ? tr(detail) : "";
  $("local-detector-detail").hidden = !$("local-detector-detail").textContent;
}

/* Game screen */
function playerCard(player, index, frame, stats, won, setup, value) {
  const mode = value.options.mode, targets = value.targets;
  const card = document.createElement("article");
  card.className = "game-player";
  // Rows without the board list players in turn order; the sides seat them clockwise.
  card.style.setProperty("--seat", String(index));
  card.dataset.active = String(!won && index === frame.player);
  card.dataset.winner = String(frame.winner === index);
  const name = document.createElement("p");
  name.className = "game-player-name";
  name.textContent = player.name;
  if (isBot(setup)) {
    const tag = document.createElement("span");
    tag.className = "game-tag";
    tag.textContent = setup.difficulty ? tr("Bot · {0}", { 0: tr(AUTO[setup.difficulty]) })
      : setup.auto ? tr("Bot · Auto · {0}", { 0: tr(AUTO[setup.auto]) })
      : tr("Bot · {0}+", { 0: 10 + 10 * setup.bot });
    name.append(" ", tag);
  }
  const score = document.createElement("strong");
  score.className = "game-player-score";
  score.textContent = frame.gameScores[index];
  const meta = document.createElement("p");
  meta.className = "game-player-meta";
  const { average, last, busted, marks } = stats[index];
  const bullup = value.bullup;
  if (bullup) {
    // The bull-up shows each distance, or with PDC rules the bed: Bull, 25 or the miss.
    const distance = bullup.values[index], label = bullup.labels[index];
    const thrown = distance !== null || label !== null;
    score.textContent = !thrown ? "–" : bullup.rule === "pdc" || distance === null ? tr(label) : distance.toFixed(1);
    const leader = bullupLeader(bullup);
    card.dataset.winner = String(leader === index);
    if (leader !== null) card.dataset.active = "false";
    meta.textContent = !thrown ? tr("Throw at the bull") : bullup.rule === "pdc" || distance === null ? "" : tr("mm from the bull");
    card.append(name, score, meta);
    return card;
  }
  const parts = [mode === "cricket" ? tr("MPR {0}", { 0: marks === null ? "–" : marks.toFixed(1) })
    : tr("Avg {0}", { 0: average === null ? "–" : average.toFixed(1) })];
  // X01 matches of several legs or sets count them on each card.
  const match = mode === "x01" ? frame.state : null;
  if (match?.setsToWin) parts.unshift(tr("Sets {0}", { 0: match.sets[index] }));
  if (match && (match.setsToWin || match.legsToWin > 1)) parts.unshift(tr("Legs {0}", { 0: match.legs[index] }));
  if (mode === "atc") {
    // The next target is the big number; a finished player shows a tick.
    const next = targets.sequence[targets.progress[index]];
    score.textContent = next === undefined ? "✓" : tr(targetLabel(next, value.options.atc_ring));
    parts.splice(0, 1, tr("{0} of {1} hit", { 0: targets.progress[index], 1: targets.sequence.length }));
  }
  // Bob's 27 gains and loses doubles, so an average says nothing.
  if (mode === "bobs27") parts.splice(0, 1);
  if (mode === "c121") {
    parts.splice(0, 1, tr("Target {0}", { 0: targets.goal[index] }), tr("Visit {0} of 3", { 0: targets.attempt[index] + 1 }));
    if (targets.best[index]) parts.push(tr("Best {0}", { 0: targets.best[index] }));
  }
  if (mode === "halve" || mode === "bulls") parts.splice(0, 1);
  // The arcade games show their own progress instead of an average.
  if (mode === "golf") parts.splice(0, 1, tr("{0} of {1} holes", { 0: targets.holes[index].length, 1: targets.rounds }));
  if (mode === "vault") parts.splice(0, 1, tr("{0} of {1} locks", { 0: frame.gameScores[index], 1: targets.code.length }));
  if (mode === "fleet") {
    const afloat = targets.fleets[index].filter(ship => !ship.sunk).length;
    parts.splice(0, 1, tr("Ships afloat: {0}", { 0: afloat }));
  }
  if (mode === "maze") parts.splice(0, 1, tr("Gems: {0}", { 0: targets.gems[index].length }), "♥".repeat(targets.lives[index]));
  if (mode === "mines") parts.splice(0, 1, "♥".repeat(targets.lives[index]) || tr("Out"));
  if (targets?.out[index]) {
    card.dataset.out = "true";
    parts.push(tr("Out"));
  } else if (busted) parts.push(tr("Last: bust"));
  else if (last !== undefined) parts.push(tr("Last: {0}", { 0: mode === "bobs27" && last > 0 ? `+${last}` : last }));
  meta.textContent = parts.join(" · ");
  card.append(name, score);
  if (mode === "cricket") card.append(cricketRow(targets.marks[index]));
  card.append(meta);
  return card;
}

/* Cricket marks: a slash, a cross, then a circled cross once a number is closed. */
function cricketRow(marks) {
  const row = document.createElement("ol");
  row.className = "game-marks";
  CRICKET.forEach((number, position) => {
    const item = document.createElement("li");
    const count = Math.min(marks[position], 3);
    item.dataset.closed = String(count === 3);
    item.setAttribute("aria-label", tr("{0}: {1} of 3 marks", { 0: number === 25 ? tr("Bull") : number, 1: count }));
    const label = document.createElement("span");
    label.textContent = number === 25 ? "B" : String(number);
    const mark = document.createElement("strong");
    mark.setAttribute("aria-hidden", "true");
    mark.textContent = ["", "/", "X", "Ⓧ"][count];
    item.append(label, mark);
    row.append(item);
  });
  return row;
}

/* Players sit on both sides of the board. In X01 the current visit is a line above the board,
   beside End game, as on OcheCore's live board. In football it stays below, and a single player keeps it under
   their card so the board can use the full height. */
let boardRings = null;
function placeStage(count, board, football) {
  const rings = football ? "oche" : "wdf";
  if (rings !== boardRings) {
    boardRings = rings;
    $("local-board-svg").innerHTML = boardMarkup(football ? undefined : WDF_RINGS);
    revision = "";
  }
  const stage = $("local-stage");
  stage.dataset.board = String(board);
  stage.dataset.count = String(count);
  $("local-board").hidden = !board;
  // The scoreboard sits beside End game; without the reference board the visit joins it, so the pitch keeps its size.
  stage.hidden = football && !board;
  const solo = board && count === 1;
  $("local-match").dataset.solo = String(solo);
  const turn = $("local-turn"), guidance = $("football-guidance");
  const scoreboard = document.querySelector(".football-scoreboard");
  scoreboard.hidden = !football;
  if (football && scoreboard.parentElement !== $("local-bar-visit")) $("local-bar-visit").prepend(scoreboard);
  if (!football || !board) {
    if (turn.parentElement !== $("local-bar-visit")) $("local-bar-visit").append(turn);
    // Without the board, the guidance is one line beside who is throwing.
    if (football && guidance.parentElement !== $("local-turn-head")) $("local-turn-head").append(guidance);
    return;
  }
  if (guidance.parentElement !== $("local-center")) $("local-center").prepend(guidance);
  const home = solo ? $("local-side-left") : $("local-center");
  if (turn.parentElement !== home || turn.previousElementSibling?.id === "football-guidance") home.append(turn);
}

let dartsRevision = "";
/* A game won while this page watches gets a big trophy and confetti first, then the win banner.
   A page opened on a game already won shows the banner alone. */
let winSeen;
function celebrateWin(won, frameId) {
  const key = won ? frameId : null;
  if (winSeen === undefined || key === winSeen) {
    winSeen = key;
    return;
  }
  winSeen = key;
  if (!key) return;
  document.querySelector(".game-celebration")?.remove();
  const layer = document.createElement("div");
  layer.className = "game-celebration";
  layer.setAttribute("aria-hidden", "true");
  const trophy = document.createElement("span");
  trophy.className = "game-celebration-trophy";
  trophy.textContent = "🏆";
  layer.append(trophy);
  const pieces = ["🎉", "🎊", "✨", "⭐", "🎯"];
  for (let index = 0; index < 40; index++) {
    const piece = document.createElement("span");
    piece.className = "game-celebration-piece";
    piece.textContent = pieces[index % pieces.length];
    piece.style.left = `${(index * 37) % 100}%`;
    piece.style.animationDelay = `${(index % 10) * 0.22}s`;
    piece.style.animationDuration = `${2.6 + (index % 5) * 0.3}s`;
    layer.append(piece);
  }
  document.body.append(layer);
  // The banner waits for the trophy, then comes in with its own bounce.
  document.body.dataset.celebrating = "true";
  setTimeout(() => delete document.body.dataset.celebrating, 4400);
  setTimeout(() => layer.remove(), 5000);
}
let entryVisit = null;
// A dart being put right, or added because detection missed it: the visit and its place.
let correcting = null;
/* What the keypad is entering for: a dart to correct, else the next manual dart. */
function entryKey(value) {
  if (correcting) return value?.frame?.turns[0]?.id === correcting.turnId ? `fix:${correcting.turnId}:${correcting.index}` : "stale";
  return manualEntry(value);
}
/* Darts this screen may put right: any dart of the visit, and with detection also the next
   one, for a dart the cameras missed. Football and bull-ups place darts on the board instead. */
function editableDarts(value) {
  if (TV || !value?.active || value.finished || value.frame.winner >= 0 || value.bullup || value.football
    || isBot(value.options.players[value.frame.player])) return null;
  const turn = value.frame.turns[0];
  return { turn, add: value.options.input !== "manual" && !turn.finishedAt && turn.throws.length < 3 };
}
function manualEntry(value) {
  if (TV) return null;
  if (value?.football?.pending) return JSON.stringify(value.football.pending);
  // A bull-up dart is placed by tapping the board, not with the keypad.
  if (value?.bullup || value?.football?.phase === "finished") return null;
  if (!value?.active || value.options.input !== "manual" || value.finished || value.frame.winner >= 0
    || isBot(value.options.players[value.frame.player])) return null;
  const turn = value.frame.turns[0];
  if (turn.finishedAt || turn.throws.length >= 3) return null;
  return JSON.stringify([value.frame.id, turn.id, turn.playerId, turn.round, turn.throws]);
}

/* The game's details beside its title, as short badges; an empty one is hidden. */
function renderChips(value) {
  const { options, frame, targets } = value, mode = options.mode;
  const chips = {
    score: mode === "x01" ? [String(options.starting_score), options.double_in ? tr("Double in") : ""].filter(Boolean).join(" · ")
      : mode === "football" ? (options.football_format === "rounds" ? tr("{0} rounds", { 0: options.football_rounds }) : tr("First to {0} goals", { 0: options.goals_to_win }))
      : mode === "cricket" ? tr(options.cricket_scoring === "cutthroat" ? "Cut-throat" : "Standard")
      : mode === "atc" ? tr({ any: "Any", double: "Doubles", triple: "Trebles" }[options.atc_ring])
      : mode === "c121" ? tr("Double out")
      : mode === "halve" ? tr("Target: {0}", { 0: tr(HALVE_LABELS[targets.halve] || targets.halve) })
      : mode === "golf" ? tr("{0} holes", { 0: targets.rounds })
      // The combination, with the locks still closed as question marks.
      : mode === "vault" ? targets.code.map(number => number ?? "?").join(" · ")
      : mode === "maze" ? tr("Guard on {0}", { 0: targets.guard_number })
      : mode === "mines" ? tr("{0} mines · {1} found", { 0: targets.mines, 1: targets.exploded.length + targets.flagged.length })
      : tr("{0} rounds", { 0: targets.rounds }),
    out: mode === "x01" ? tr(options.double_out ? "Double out" : "Straight out")
      : mode === "football" ? tr(options.football_beginner ? "Beginner" : "Strict")
      : mode === "atc" && options.atc_bull ? tr("Bull finish") : "",
    round: mode === "football" && options.football_format === "rounds" ? value.football.clock
      : mode === "golf" ? tr("Hole {0} of {1}", { 0: Math.min(frame.round + 1, targets.rounds), 1: targets.rounds })
      : ROUND_MODES.includes(mode) ? tr("Round {0} of {1}", { 0: Math.min(frame.round + 1, targets.rounds), 1: targets.rounds })
      : [options.sets ? tr("Set {0}", { 0: frame.set + 1 }) : "", options.sets || options.legs > 1 ? tr("Leg {0}", { 0: frame.leg + 1 }) : "",
        tr("Round {0}", { 0: frame.round + 1 })].filter(Boolean).join(" · "),
  };
  for (const [id, text] of Object.entries(chips)) {
    $("local-chip-" + id).textContent = text;
    $("local-chip-" + id).parentElement.hidden = !text;
  }
}

/* Who won, or how a game without a winner ended. Solo practice games report the result. */
function resultText(value) {
  const { frame, options, targets } = value, mode = options.mode;
  const solo = frame.players.length === 1 && targets;
  const name = index => frame.players[index].name;
  if (solo) {
    const darts = frame.turns.reduce((total, turn) => total + turn.throws.length, 0);
    if (targets.out[0]) return tr("{0} is out", { 0: name(0) });
    if (mode === "golf") return tr("{0} finished in {1} strokes", { 0: name(0), 1: frame.gameScores[0] });
    if (mode === "c121") return tr("{0} reached {1}", { 0: name(0), 1: targets.best[0] || 120 });
    return ["atc", "cricket"].includes(mode) ? tr("{0} finished in {1} darts", { 0: name(0), 1: darts })
      : tr("{0} scored {1}", { 0: name(0), 1: frame.gameScores[0] });
  }
  if (frame.winner >= 0) return tr("{0} wins!", { 0: name(frame.winner) });
  return targets?.out.every(Boolean) ? tr("Everyone is out") : tr("Draw");
}

/* Once everyone has thrown: who starts, -1 for a tie, or null while darts are missing.
   PDC counts the bull over the outer bull only; otherwise the closest dart wins. */
function bullupLeader(bullup) {
  const thrown = bullup.values.map((value, index) => value !== null || bullup.labels[index] !== null);
  if (!thrown.every(Boolean)) return null;
  const rank = label => label === "Bull" ? 2 : label === "25" ? 1 : 0;
  const scores = bullup.rule === "pdc" ? bullup.labels.map(rank)
    : bullup.values.map((value, index) => -(value ?? { 2: 3.2, 1: 11 }[rank(bullup.labels[index])] ?? 999));
  const best = Math.max(...scores), leaders = scores.filter(score => Math.abs(score - best) <= 0.01);
  return leaders.length === 1 && (bullup.rule !== "pdc" || best > 0) ? scores.indexOf(best) : -1;
}

/* Who throws the bull-up dart now, where the last one landed, and who starts. */
function bullupText(value) {
  const { frame, bullup } = value, turn = frame.turns[0];
  const name = frame.players[frame.player].name;
  const leader = bullupLeader(bullup);
  if (leader === -1) return tr("Tie — both throw again");
  if (leader !== null) return tr("{0} wins the bull-off and starts", { 0: frame.players[leader].name });
  const distance = bullup.values[frame.player], label = bullup.labels[frame.player];
  if (turn.finishedAt && distance !== null && bullup.rule !== "pdc") return tr("{0} is {1} mm from the bull", { 0: name, 1: distance.toFixed(1) });
  if (turn.finishedAt && label) return tr("{0} hit {1}", { 0: name, 1: tr(label) });
  return bullup.tie ? tr("Bull-up tied — throw again") : tr("{0}: throw one dart at the bull", { 0: name });
}

/* Outlines the beds the current player aims for, like football's legal targets; in the Maze,
   the guard's number is marked as the one to avoid. */
function markTargets(value) {
  for (const node of $("local-board-svg").querySelectorAll("[data-danger]")) delete node.dataset.danger;
  if (!value.targets || value.finished) return;
  const beds = targetBeds(value.options.mode, value.targets, value.frame.player, value.options.atc_ring);
  for (const key of beds) {
    for (const node of $("local-board-svg").querySelectorAll(`[data-hit="${key}"]`)) node.dataset.target = "true";
  }
  if (value.options.mode === "maze") {
    for (const bed of ["S", "D", "T"]) {
      for (const node of $("local-board-svg").querySelectorAll(`[data-hit="${bed}${value.targets.guard_number}"]`)) node.dataset.danger = "true";
    }
  }
}

const HALVE_LABELS = { D: "Any double", T: "Any treble", 25: "Bull" };

/* The Crack the Safe's hint for the last dart, and where the Maze's guard stands. */
const VAULT_HINTS = { unlocked: "Lock opened!", hot: "Hot!", cold: "Cold", open: "Already open" };
function arcadeHint(value) {
  const { options, targets, frame } = value;
  if (!targets || value.finished) return "";
  if (options.mode === "vault" && frame.turns[0].throws.length && targets.hints.length) {
    return ` · ${tr(VAULT_HINTS[targets.hints.at(-1)] || "")}`;
  }
  if (options.mode === "maze") return ` · ${tr("Avoid {0}", { 0: targets.guard_number })}`;
  if (options.mode === "mines" && frame.turns[0].throws.length) {
    // A mine that went off this visit, or how many mines surround the number just cleared.
    const last = frame.turns[0].throws.at(-1).segment.number;
    if (targets.exploded.includes(last)) return ` · ${tr("Boom!")}`;
    if (last in targets.hints) return ` · ${tr("{0}: {1} mines near", { 0: last, 1: targets.hints[last] })}`;
  }
  return "";
}

function renderMatch(value) {
  const frame = value.frame;
  const mode = value.options.mode;
  const football = mode === "football";
  // Football's bull-up uses the X01 screen and board; the pitch opens once a player starts.
  const bullup = Boolean(value.bullup);
  $("local-match").dataset.variant = bullup ? "bullup" : mode;
  $("football-guidance").hidden = !football || bullup;
  $("football-board-toggle").hidden = $("football-help").hidden = !football || bullup || REMOTE;
  $("local-match-title").textContent = modeInfo(mode)[0];
  $("local-single-bed").hidden = !football || !footballKeypad || radio("ring") !== "1";
  $("football-input-board").hidden = !football || footballKeypad;
  $("local-rings").hidden = $("local-keys").hidden = football && !footballKeypad;
  $("football-input-toggle").hidden = !football;
  $("football-input-toggle").textContent = tr(footballKeypad ? "Use round board" : "Use keypad");
  $("local-history-score-label").textContent = football ? tr("Goals") : mode === "x01" ? tr("Remaining")
    : mode === "cricket" ? tr("Marks") : mode === "atc" ? tr("Hits") : mode === "golf" ? tr("Strokes")
    : mode === "c121" ? tr("Remaining") : tr("Total");
  const turn = frame.turns[0];
  const manual = value.options.input === "manual";
  const won = value.finished;
  if (value.tournament) $("local-tournament-return").href = `${$("game-page").dataset.tournaments}?id=${encodeURIComponent(value.tournament.id)}`;
  $("local-tournament-return").hidden = $("local-tournament-continue").hidden = !value.tournament;
  $("local-rematch").hidden = $("local-new").hidden = Boolean(value.tournament);
  const player = frame.players[frame.player];
  const bot = !won && isBot(value.options.players[frame.player]);
  renderChips(value);
  $("local-winner").hidden = !won;
  // The remote leaves the board to the TV, except for tapping the bull-up dart.
  const boardShown = bullup || (!REMOTE && (football ? footballBoard : value.options.show_board));
  placeStage(frame.players.length, boardShown, football && !bullup);
  $("local-football").parentElement.dataset.reference = String(!football || footballBoard);
  $("football-board-toggle").textContent = tr(footballBoard ? "Hide dartboard" : "Show dartboard");
  $("football-board-toggle").setAttribute("aria-pressed", String(footballBoard));
  $("local-turn").hidden = $("local-turn-head").hidden = won;
  const entry = manualEntry(value);
  if ($("local-manual").open && entryKey(value) !== entryVisit) $("local-manual").close();
  // The remote keeps dart entry open below the visit instead of in a popup.
  if (REMOTE && entry !== null && !$("local-manual").open && !working) openEntry(tr("Enter dart {0}", { 0: turn.throws.length + 1 }), false);
  // With the board shown, its halo replaces the detection badge.
  $("local-detector").parentElement.hidden = boardShown && !manual;
  $("local-next").title = manual || bot ? ""
    : tr("Detected visits advance when you remove the darts. Next turn passes the visit on now; the next one starts once the board is clear.");
  if (won) $("local-winner-name").textContent = resultText(value);
  celebrateWin(won, frame.id);
  // Who starts the rematch; with detection, their first dart starts it.
  const rematch = won ? value.rematch : null;
  $("local-winner-next").hidden = !rematch;
  if (rematch) $("local-winner-next").textContent = rematch.by_dart && rematch.bot
    ? tr("Throw a dart to start the rematch; {0} throws first", { 0: rematch.player })
    : rematch.by_dart
      ? tr("{0}, throw a dart to start the rematch", { 0: rematch.player })
      : tr("{0} starts the rematch", { 0: rematch.player });
  // A manual bull-up dart is placed by tapping the board where it landed.
  $("local-board").dataset.pick = String(bullup && manual && !bot && !turn.finishedAt && !working);
  const hold = detectionHold(value);
  // A won leg that does not end the match waits for the next leg.
  const legWon = !won && frame.gameWinner >= 0;
  $("local-phase").textContent = hold || (bullup && (turn.finishedAt || !bot) ? bullupText(value)
    : legWon ? tr("{0} wins the leg! Remove the darts for the next leg.", { 0: frame.players[frame.gameWinner].name })
    : bot ? tr(turn.busted ? "{0} · Bust" : "{0} is throwing…", { 0: player.name })
    : turn.busted ? tr("{0} · Bust — remove darts", { 0: player.name })
    : tr("{0} to throw", { 0: player.name })) + arcadeHint(value);
  if (placing && turn.id !== placing.turnId) stopPlacing();
  if (placing) $("local-phase").textContent = tr(loupe ? "Put the pink cross on the dart's tip in the cameras' pictures and click. The wheel zooms; Esc cancels."
    : zoomed ? "Tap exactly where the dart is. Esc cancels." : "Tap near the dart to zoom in.");
  $("local-phase").dataset.bust = String(Boolean(turn.busted));
  $("local-phase").dataset.hold = String(Boolean(hold));
  // X01 suggests a checkout; target games show what to aim for next.
  const route = football || bullup || turn.finishedAt || won ? null
    : value.targets ? targetHints(mode, value.targets, frame.player, turn.throws, value.options.atc_ring)
    // Before a double opens a double-in leg, aim at double 20.
    : value.options.double_in && frame.gameScores[frame.player] === value.options.starting_score
      ? Array(3 - turn.throws.length).fill("D20")
      : checkout(frame.gameScores[frame.player], 3 - turn.throws.length, value.options.double_out);
  const removable = !TV && manual && !bot && !(won && Boolean(value.tournament));
  const editable = editableDarts(value);
  const dartsSignature = JSON.stringify([turn.throws, entry, route, football, removable, Boolean(editable), editable?.add]);
  if (dartsSignature !== dartsRevision) {
    dartsRevision = dartsSignature;
    $("local-darts").replaceChildren(...(bullup || value.football?.phase === "penalties" ? [0] : [0, 1, 2]).map(index => dartSlot(turn.throws[index], index,
      index === turn.throws.length - 1, entry !== null && index === turn.throws.length,
      route?.[index - turn.throws.length], football, bullup,
      removable && index === turn.throws.length - 1, value.targets ? tr("Target") : tr("Suggested"))));
    if (editable) markEditable(editable);
  }
  for (const button of $("local-darts").querySelectorAll("button")) button.disabled = working;
  $("local-visit").textContent = turn.busted ? tr("Bust") : turn.points;
  $("local-next").disabled = working || won || bot || !turn.throws.length || Boolean(value.football?.pending);
  $("local-stop").disabled = $("local-rematch").disabled = $("local-new").disabled = working;
  // A finished visit can still have a dart put right before it is passed on.
  const closed = working || bot || ((won || Boolean(turn.finishedAt)) && !value.football?.pending && !correcting);
  const triple = radio("ring") === "3";
  for (const key of $("local-keys").querySelectorAll("button")) {
    if (key.dataset.number === "25") key.textContent = football ? tr(radio("ring") === "1" ? "Outer bull" : "Bullseye") : tr("Bull");
    key.disabled = closed || (triple && key.dataset.number === "25");
  }
  const signature = JSON.stringify([frame, value.football]);
  renderBoardView(value);
  if (signature === revision) return;
  revision = signature;
  refreshPhoto(signature);
  // Only redraw on changes so the blinking animation is not restarted by every poll.
  renderBoard(turn, $("local-board-svg"));
  renderFootball(value);
  if (REMOTE) $("local-football").hidden = true;
  markTargets(value);
  drawArcade($("local-board-svg"), mode, value.targets, frame.player);
  // A mine going off, or a player losing their last life, blasts the board once.
  const blast = boardBlast(mode, value.targets, frame);
  const blastKey = blast && `${frame.id}:${turn.id}:${turn.throws.length}`;
  if (blast && blastKey !== lastBlast) playBlast($("local-board"), $("local-board-svg"), blast, turn.throws.at(-1).segment.number);
  lastBlast = blastKey || lastBlast;
  const stats = playerStats(frame);
  const cards = frame.players.map((item, index) =>
    playerCard(item, index, frame, stats, won, value.options.players[index], value));
  const { left, right } = seats(cards.length);
  // Keep the visit line when it sits under a single player's card.
  $("local-side-left").replaceChildren(...left.map(index => cards[index]), ...$("local-side-left").querySelectorAll("#local-turn"));
  $("local-side-right").replaceChildren(...right.map(index => cards[index]));
  const visits = frame.turns.filter(item => item.throws.length);
  $("local-history-empty").hidden = visits.length > 0;
  $("local-history").replaceChildren(...visits.map(item => {
    const row = document.createElement("tr");
    const owner = frame.players.find(candidate => candidate.id === item.playerId);
    for (const text of [item.round + 1, owner?.name || "", item.throws.map(dart => football && dartRegion(dart) ? regionLabel(dartRegion(dart)) : dart.segment.name).join(" · "),
      item.busted ? tr("Bust") : item.points, mode === "cricket" ? cricketMarks(item) : item.score]) {
      const cell = document.createElement("td");
      cell.textContent = text;
      row.append(cell);
    }
    return row;
  }));
}

/* Sizes the board so the game screen fits the window without scrolling. Phones, and windows too
   short for a 300 px board, still scroll. */
let fitted = "";
function fitBoard(force = false) {
  const board = $("local-board");
  const root = document.documentElement;
  const wide = matchMedia("(min-width: 901px)").matches;
  const key = [innerWidth, innerHeight, $("main").clientWidth, $("local-match").hidden, board.hidden,
    $("local-winner").hidden, $("local-detector-detail").hidden, $("local-stage").dataset.count, state?.football?.phase, state?.football?.pending, state?.football?.event, state?.frame?.turns[0]?.finishedAt].join();
  if (!force && key === fitted) return;
  fitted = key;
  if (state?.options.mode === "football" && state.football?.phase !== "bullup" && !$("local-match").hidden) {
    const arena = $("local-football").parentElement;
    const available = innerHeight - arena.getBoundingClientRect().top - scrollY - parseFloat(getComputedStyle($("main")).paddingBottom)
      - $("local-foot").offsetHeight - 4;
    const compact = innerWidth <= 700;
    const extra = $("local-football").offsetHeight - $("local-football").querySelector(".football-field").offsetHeight;
    const controls = compact ? $("local-stage").offsetHeight + 8 : 0;
    arena.style.setProperty("--football-field-height", `${Math.max(90, available - extra - controls)}px`);
    arena.style.setProperty("--football-board-size", `${Math.max(100, Math.min(250, available - 155))}px`);
    board.style.removeProperty("--board-fit");
    return;
  }
  if ($("local-match").hidden || board.hidden || !wide) {
    board.style.removeProperty("--board-fit");
    return;
  }
  board.style.setProperty("--board-fit", "10000px");
  const overflow = root.scrollHeight - root.clientHeight;
  const size = board.getBoundingClientRect().width;
  board.style.setProperty("--board-fit", `${Math.max(300, Math.floor(size - Math.max(0, overflow)))}px`);
}

function render(value) {
  state = value;
  prefill(value);
  renderDetector(value);
  if (value.active) {
    choosing = false;
    show("match");
    renderMatch(value);
    fitBoard();
  } else {
    revision = "";
    if ($("local-manual").open) $("local-manual").close();
    show(TV ? "idle" : choosing ? "setup" : "modes");
  }
  $("local-start").disabled = working;
  // Displays such as the TV draw extras over the game, like the heatmap and the scenes.
  document.dispatchEvent(new CustomEvent("oche:local-render", { detail: value }));
}

/* Actions */
function fail(cause) {
  $("local-error").textContent = tr(cause.message);
  $("local-error").hidden = false;
  if ($("local-manual").open) {
    $("local-manual-error").textContent = tr(cause.message);
    $("local-manual-error").hidden = false;
  }
}

async function action(run) {
  if (working) return;
  working = true;
  generation++;
  if (state) render(state);
  $("local-error").hidden = true;
  try {
    state = await run();
  } catch (cause) {
    fail(cause);
  } finally {
    working = false;
    generation++;
    if (state) render(state);
  }
}
const post = (path, body = {}) => api(`/api/local/${path}`, "POST", body);

function setupOptions() {
  return {
    mode: selectedMode,
    goals_to_win: Number(radio("goals")),
    football_format: radio("football-format"),
    football_rounds: radio("football-rounds") === "custom" ? Number($("football-custom-rounds").value) : Number(radio("football-rounds")),
    football_tiebreak: radio("football-tiebreak"),
    football_stoppage: radio("football-stoppage") === "on",
    football_kickoff: radio("kickoff"),
    football_beginner: radio("movement") === "beginner",
    football_own_goals: radio("own-goals") === "on",
    cricket_scoring: radio("cricket-scoring"),
    atc_ring: radio("atc-ring"),
    atc_bull: radio("atc-bull") === "on",
    players: [...$("local-players").children].map((row, index) => {
      const bot = Number(row.dataset.bot) || null;
      const auto = row.dataset.autoBot || null;
      const difficulty = row.dataset.difficulty || null;
      const name = row.querySelector("input").value.trim()
        || (rowIsBot(row) ? tr("Bot {0}", { 0: index + 1 }) : tr("Player {0}", { 0: index + 1 }));
      if (difficulty) return { name, difficulty };
      if (bot) return { name, bot };
      if (auto) return { name, auto };
      return { name, guest: Boolean(row.dataset.auto), ...(row.dataset.profile ? { profile: row.dataset.profile } : {}) };
    }),
    starting_score: Number(radio("score")),
    double_in: radio("in") === "double",
    double_out: radio("out") === "double",
    legs: Math.min(11, Math.max(1, Math.round(Number($("local-legs").value)) || 1)),
    sets: Math.min(7, Math.max(0, Math.round(Number($("local-sets").value)) || 0)),
    bull_off: radio("bulloff"),
    input: engineChoice() === "manual" ? "manual" : "autodarts",
    bot_speed: radio("speed"),
    show_board: selectedMode === "football" || radio("board") === "show",
    random_names: randomNames(),
  };
}

/* The engine menu opens below its button, aligned to the button's right edge. When the
   buttons wrap under the title, that would push it under the sidebar, so it then aligns to
   the button's left edge, and it never runs past the content area. */
function placeEngineMenu() {
  const menu = document.querySelector("#game-engine > .game-engines");
  if (!menu || !$("game-engine").open) return;
  Object.assign(menu.style, { left: "", right: "", width: "" });
  const area = $("main").getBoundingClientRect();
  if (menu.getBoundingClientRect().left < area.left + 16) Object.assign(menu.style, { left: "0", right: "auto" });
  const box = menu.getBoundingClientRect();
  if (box.right > area.right - 16) menu.style.width = `${Math.max(240, area.right - 16 - box.left)}px`;
}
$("game-engine").addEventListener("toggle", placeEngineMenu);
addEventListener("resize", placeEngineMenu);

// An engine in standby wakes once a game is chosen, so its cameras are ready when it starts.
async function wakeEngine() {
  try {
    await api("/api/local/wake", "POST");
  } catch {
    // The game start wakes it too.
  }
  await refresh();
}
$("local-engine-wake").addEventListener("click", async () => {
  $("local-engine-wake").disabled = true;
  await wakeEngine();
  $("local-engine-wake").disabled = false;
});

document.querySelectorAll("[data-mode]").forEach(button => button.addEventListener("click", () => {
  if (engineReadiness === "standby" && engineChoice() !== "manual") wakeEngine();
  configureMode(button.dataset.mode);
  choosing = true;
  show("setup");
  $("local-players").querySelector("input")?.select();
}));
/* A category pill shows only its games; pressing it again shows every game. Remembered in this browser. */
function filterModes(category) {
  for (const pill of document.querySelectorAll(".game-filter")) pill.setAttribute("aria-pressed", String(pill.dataset.filter === category));
  $("game-modes").querySelector(".game-filters").dataset.active = String(Boolean(category));
  for (const card of $("game-modes").querySelectorAll(".game-mode-wrap")) card.hidden = Boolean(category) && card.dataset.category !== category;
  try { localStorage.setItem("oche.play.category", category); } catch (_) { /* Keep it for this visit. */ }
}
let savedCategory = "";
try { savedCategory = localStorage.getItem("oche.play.category") || ""; } catch (_) { /* Show every game. */ }
// Arcade joined Party; a browser that remembered Arcade now shows Party.
if (savedCategory === "arcade") savedCategory = "party";
filterModes(document.querySelector(`.game-filter[data-filter="${savedCategory}"]`) ? savedCategory : "");
for (const pill of document.querySelectorAll(".game-filter")) {
  pill.addEventListener("click", () => filterModes(pill.getAttribute("aria-pressed") === "true" ? "" : pill.dataset.filter));
}
// Folded panels, such as the engine choice and the pitch help, close when you click elsewhere.
document.addEventListener("click", event => {
  for (const panel of document.querySelectorAll("details.game-engine[open], details.football-help[open]")) {
    if (!panel.contains(event.target)) panel.open = false;
  }
});
$("local-back").addEventListener("click", () => { choosing = false; show("modes"); });
/* The "i" on a game card: its rules, and a button to set it up. */
let rulesMode = null;
for (const button of document.querySelectorAll("[data-rules]")) {
  button.addEventListener("click", () => {
    rulesMode = button.dataset.rules;
    const [title, setup, rules] = modeInfo(rulesMode);
    $("local-rules-title").textContent = title;
    $("local-rules-setup").textContent = setup;
    $("local-rules-text").textContent = rules;
    $("local-rules-dialog").showModal();
  });
}
$("local-rules-dialog").addEventListener("close", () => {
  if ($("local-rules-dialog").returnValue === "play" && rulesMode) document.querySelector(`[data-mode="${rulesMode}"]`)?.click();
  $("local-rules-dialog").returnValue = "";
});
$("local-add-player").addEventListener("click", () => addPlayer()?.select());
$("local-add-bot").addEventListener("click", () => openBots());
$("local-bot-dialog").addEventListener("close", closeBots);
$("local-bot-auto-open").addEventListener("click", () => {
  showAuto(true);
  $("local-bot-auto").querySelector("button[value=auto-medium]").focus();
});
$("local-history-open").addEventListener("click", () => $("local-history-dialog").showModal());
let startingEngine = false;
function renderEngineStart(data) {
  const engine = data.engines.find(item => item.name === engineChoice());
  const button = $("local-engine-start");
  button.hidden = !engine || !engine.enabled || !engine.installed || engine.status === "running";
  button.disabled = startingEngine;
  button.textContent = startingEngine ? tr("Starting…") : tr("Start {name}", { name: engine?.label || "" });
}
$("local-engine-start").addEventListener("click", async () => {
  if (startingEngine || engineChoice() === "manual") return;
  startingEngine = true;
  $("local-engine-start").disabled = true;
  $("local-engine-start").textContent = tr("Starting…");
  const error = $("game-engine-error");
  error.hidden = true;
  try {
    renderEngineStart(await api(`/api/engines/${engineChoice()}/use`, "POST"));
    window.ocheSidebar?.refresh();
  } catch (cause) { error.textContent = cause.message; error.hidden = false; }
  finally { startingEngine = false; $("local-engine-start").disabled = false; await refresh({ engines: true }); }
});
let engineSaved = engineChoice();
document.querySelectorAll('input[name="engine"]').forEach(input => input.addEventListener("change", async () => {
  const error = $("game-engine-error");
  error.hidden = true;
  renderInput();
  try {
    // Choosing an engine starts it and stops the other one, which shares the cameras.
    await api(`/api/engines/${engineChoice()}/use`, "POST");
    engineSaved = engineChoice();
    window.ocheSidebar?.refresh();
    await refresh({ engines: true });
  } catch (cause) {
    setRadio("engine", engineSaved);
    renderInput();
    error.textContent = cause.message;
    error.hidden = false;
  }
}));
document.querySelectorAll('input[name="names"]').forEach(input => input.addEventListener("change", renameGenerated));
$("local-setup").addEventListener("submit", event => {
  event.preventDefault();
  if (selectedMode === "football" && $("local-players").children.length !== 2) {
    fail(new Error(tr("Football requires exactly two players."))); return;
  }
  action(() => post("start", setupOptions())).then(() => {
    if (state?.active) $("local-match").scrollIntoView({ block: "start" });
    // New names are players now; link their rows for the rematch and the next game.
    loadProfiles().then(() => {
      for (const [index, row] of [...$("local-players").children].entries()) {
        const profile = state?.options.players[index]?.profile;
        if (profile && !row.dataset.profile) { row.dataset.profile = profile; row.querySelector("input").dispatchEvent(new Event("input")); }
      }
    });
  });
});
/* Each dart of the visit becomes a button that opens the keypad to put it right; with
   detection, the next slot adds a dart the cameras missed. */
function markEditable({ turn, add }) {
  [...$("local-darts").children].forEach((slot, index) => {
    const filled = index < turn.throws.length;
    if ((!filled && !(add && index === turn.throws.length)) || slot.querySelector("button")) return;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "game-dart-fix";
    button.dataset.index = String(index);
    if (filled) {
      button.title = tr("Tap to correct this dart");
      button.setAttribute("aria-label", tr("Correct dart {0}", { 0: index + 1 }));
      button.append(...slot.childNodes);
    } else {
      button.dataset.add = "true";
      button.title = tr("Add a dart the cameras missed");
      button.setAttribute("aria-label", tr("Add dart {0}", { 0: index + 1 }));
      const plus = document.createElement("span");
      plus.textContent = "+";
      button.append(plus);
    }
    slot.replaceChildren(button);
  });
}
$("local-darts").addEventListener("click", event => {
  const button = event.target.closest(".game-dart-fix");
  if (!button || working || !state?.frame) return;
  const index = Number(button.dataset.index);
  correcting = { turnId: state.frame.turns[0].id, index };
  openEntry(tr(button.dataset.add ? "Add dart {0}" : "Correct dart {0}", { 0: index + 1 }));
});
$("local-manual").addEventListener("close", () => { correcting = null; });

/* With OcheCore, the board can show a camera's picture flattened onto it, as OcheCore's live
   board does: the drawn board or camera 1, 2, 3. A picture is taken when the visit changes
   (a dart lands, a turn begins), not streamed. The choice is kept in this browser. */
const BOARD_VIEW = "oche.play.board-view";
let boardView = "drawn", cameraViews = [], viewsAsked = 0, photoUrl = null, photoBusy = false, photoWanted = "";
try { boardView = localStorage.getItem(BOARD_VIEW) || "drawn"; } catch (_) { /* The drawn board. */ }
async function loadBoardViews() {
  viewsAsked = Date.now();
  try {
    const response = await fetch("/ochecore/views", { cache: "no-store" });
    cameraViews = response.ok ? (await response.json()).cameras || [] : [];
  } catch (_) {
    cameraViews = [];
  }
  if (state) {
    renderBoardView(state);
    refreshPhoto(revision);
  }
}
const cameraShown = () => cameraViews.find(view => String(view.slot) === boardView) || null;
function renderBoardView(value) {
  const detected = value.active && value.options.input !== "manual";
  if (detected && Date.now() - viewsAsked > 30000) loadBoardViews();
  const box = $("local-board-view");
  box.hidden = !detected || !cameraViews.length;
  if (box.hidden) {
    showPhoto(null);
    return;
  }
  const shown = cameraShown() ? boardView : "drawn";
  const items = [["drawn", tr("Board"), ""], ...cameraViews.map(view => [String(view.slot), tr("Camera {0}", { 0: view.slot }), String(view.slot)])];
  const key = JSON.stringify([items, shown]);
  if (box.dataset.key === key) return;
  box.dataset.key = key;
  // One group, collapsed to the view shown, as on OcheCore's live board: hovering, the
  // keyboard or a tap on the view shown lists the others.
  box.replaceChildren(...items.map(([view, label, number]) => {
    const button = document.createElement("button");
    button.type = "button";
    button.setAttribute("role", "radio");
    button.setAttribute("aria-checked", String(view === shown));
    button.setAttribute("aria-label", label);
    button.title = label;
    button.dataset.view = view;
    button.innerHTML = view === "drawn" ? BOARD_ICON : CAMERA_ICON;
    if (number) button.append(number);
    return button;
  }));
  if (shown === "drawn") showPhoto(null);
}
const BOARD_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.5"/></svg>';
const CAMERA_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 8h3l2-2.5h6L17 8h3v11H4z"/><circle cx="12" cy="13" r="3.5"/></svg>';
$("local-board-view").addEventListener("click", event => {
  const button = event.target.closest("[data-view]");
  const box = $("local-board-view");
  if (!button) return;
  if (button.getAttribute("aria-checked") === "true") {
    box.classList.toggle("is-open");
    return;
  }
  box.classList.remove("is-open");
  boardView = button.dataset.view;
  try { localStorage.setItem(BOARD_VIEW, boardView); } catch (_) { /* Kept for this visit. */ }
  if (!state) return;
  renderBoardView(state);
  // The previous camera's picture is not this one's: the drawn board shows until it arrives.
  showPhoto(null);
  refreshPhoto(revision);
});
/* Shows a flattened picture over the drawn board's beds, wires and numbers, under the darts;
   null shows the drawn board again. Clicks go through to the beds. */
function showPhoto(url) {
  const svg = $("local-board-svg");
  let photo = svg.querySelector(".board-photo");
  if (!url) {
    photo?.remove();
    if (photoUrl) URL.revokeObjectURL(photoUrl);
    photoUrl = null;
    return;
  }
  if (!photo) {
    const SVG = "http://www.w3.org/2000/svg";
    const clip = document.createElementNS(SVG, "clipPath");
    clip.id = "board-photo-clip";
    const circle = document.createElementNS(SVG, "circle");
    circle.setAttribute("r", String(222 / 1.7));
    clip.append(circle);
    photo = document.createElementNS(SVG, "image");
    photo.setAttribute("class", "board-photo");
    const half = HALF_MM / 1.7;
    for (const [name, value] of [["x", -half], ["y", -half], ["width", 2 * half], ["height", 2 * half]]) photo.setAttribute(name, String(value));
    photo.setAttribute("clip-path", "url(#board-photo-clip)");
    const group = document.createElementNS(SVG, "g");
    group.setAttribute("class", "board-photo-layer");
    group.append(clip, photo);
    svg.insertBefore(group, svg.querySelector(".board-darts"));
    photo = group.querySelector(".board-photo");
  }
  photo.setAttribute("href", url);
  if (photoUrl && photoUrl !== url) URL.revokeObjectURL(photoUrl);
  photoUrl = url;
}
/* The newest dart's mark waits for the picture that shows the dart, so the two appear
   together; at most PHOTO_WAIT ms, should the picture be slow or fail. */
const PHOTO_WAIT = 2000;
let photoWait = null;
function awaitPhoto(waiting) {
  clearTimeout(photoWait);
  const svg = $("local-board-svg");
  if (waiting) {
    svg.dataset.awaitingPhoto = "true";
    photoWait = setTimeout(() => delete svg.dataset.awaitingPhoto, PHOTO_WAIT);
  } else delete svg.dataset.awaitingPhoto;
}
async function refreshPhoto(key) {
  const view = cameraShown();
  if (!view || $("local-board-view").hidden || $("local-board").hidden) return awaitPhoto(false);
  photoWanted = key;
  awaitPhoto(true);
  if (photoBusy) return;
  photoBusy = true;
  try {
    // As many pixels as the board shows, not more: the picture is ready sooner on phones and TVs.
    const shownPx = $("local-board-svg").getBoundingClientRect().width * (window.devicePixelRatio || 1);
    const size = Math.round(Math.min(720, Math.max(360, shownPx * (2 * HALF_MM / 1.7) / 262)));
    const url = await flattenedPicture(view, `/ochecore/cameras/${view.slot}/snapshot`, size);
    if (url && cameraShown() === view) {
      // Decoded before the swap, so the old picture stays until the new one can be drawn.
      const decoded = new Image();
      decoded.src = url;
      await decoded.decode();
      showPhoto(url);
    } else if (url) URL.revokeObjectURL(url);
  } catch (_) {
    /* The next change of the visit tries again. */
  } finally {
    photoBusy = false;
  }
  if (photoWanted !== key) refreshPhoto(photoWanted);
  else awaitPhoto(false);
}

/* Putting a dart right by tapping the board where it is: the first tap zooms in around it,
   the second places the dart. Its position goes with the correction, so the vision engine
   can keep it with its pictures for later study. */
let placing = null, zoomed = false, loupe = null;
function boardVisible() {
  return $("local-board-svg").getBoundingClientRect().width > 0;
}
function stopPlacing() {
  placing = null;
  zoomed = false;
  loupe?.remove();
  loupe = null;
  $("local-board-svg").style.transform = $("local-board-svg").style.transformOrigin = "";
  delete $("local-board").dataset.placing;
  if (state) renderMatch(state);
}
$("local-fix-board").addEventListener("click", () => {
  if (!correcting) return;
  placing = { ...correcting };
  $("local-manual").close();
  zoomed = false;
  $("local-board").dataset.placing = "true";
  renderMatch(state);
  // With OcheCore, a mouse over the board shows the cameras' own pictures under it.
  if (state.options.input !== "manual") {
    const asked = placing;
    loadCameraViews("/ochecore/views", slot => `/ochecore/cameras/${slot}/snapshot`).then(views => {
      if (placing !== asked || !views.length) return;
      loupe = createLoupe(views, slot => tr("Camera {0}", { 0: slot }));
      renderMatch(state);
    }).catch(() => {});
  }
});
/* The board point under the pointer, in mm with y towards the 20. */
function boardPoint(event) {
  const svg = $("local-board-svg");
  const point = new DOMPoint(event.clientX, event.clientY).matrixTransform(svg.getScreenCTM().inverse());
  return { point, x: point.x * 1.7, y: -point.y * 1.7 };
}
$("local-board-svg").addEventListener("pointermove", event => {
  if (!placing || !loupe || event.pointerType !== "mouse") return;
  const { x, y } = boardPoint(event);
  loupe.show(x, y, event.clientX, event.clientY);
});
$("local-board-svg").addEventListener("pointerleave", () => loupe?.hide());
$("local-board-svg").addEventListener("wheel", event => {
  if (!placing || !loupe) return;
  event.preventDefault();
  loupe.zoom(event.deltaY);
}, { passive: false });
$("local-board-svg").addEventListener("click", event => {
  if (!placing || working) return;
  event.stopImmediatePropagation();
  const svg = $("local-board-svg");
  const point = new DOMPoint(event.clientX, event.clientY).matrixTransform(svg.getScreenCTM().inverse());
  // A mouse with the camera loupe places at once; a finger zooms in first.
  if (!zoomed && !(loupe && event.pointerType !== "touch")) {
    const box = svg.viewBox.baseVal;
    svg.style.transformOrigin = `${((point.x - box.x) / box.width) * 100}% ${((point.y - box.y) / box.height) * 100}%`;
    svg.style.transform = "scale(3)";
    zoomed = true;
    renderMatch(state);
    return;
  }
  // 100 board units are the double ring's outer edge, 170 mm from the centre; y points up.
  const hit = event.target.closest("[data-hit]")?.dataset.hit;
  const mm = units => Math.max(-300, Math.min(300, Number((units * 1.7).toFixed(1))));
  const fix = placing;
  stopPlacing();
  action(() => post("correct", { turn_id: fix.turnId, index: fix.index,
    number: hit ? Number(hit.slice(1)) : 0, multiplier: hit ? "SDT".indexOf(hit[0]) + 1 : 1,
    x_mm: mm(point.x), y_mm: mm(-point.y) }));
});
document.addEventListener("keydown", event => { if (placing && event.key === "Escape") stopPlacing(); });
function openEntry(title, modal = !REMOTE) {
  entryVisit = entryKey(state);
  $("local-fix-board").hidden = !correcting || !boardVisible();
  if (entryVisit === null && !state?.football?.pending) return;
  setRadio("ring", "1");
  $("local-manual-title").textContent = title;
  $("local-manual-error").hidden = true;
  if (modal) { renderMatch(state); $("local-manual").showModal(); } else $("local-manual").show();
}
$("local-darts").addEventListener("click", event => {
  if (!event.target.closest(".game-dart-entry") || working) return;
  openEntry(tr("Enter dart {0}", { 0: state.frame.turns[0].throws.length + 1 }));
});
$("local-keys").addEventListener("click", event => {
  const key = event.target.closest("button[data-number]");
  if (!key || key.disabled || !$("local-manual").open || entryKey(state) !== entryVisit) return;
  const multiplier = key.dataset.number === "0" ? 1 : Number(radio("ring"));
  submitManualDart({ number: Number(key.dataset.number), multiplier,
    bed: state.options.mode === "football" && multiplier === 1 && Number(key.dataset.number) < 21 && Number(key.dataset.number) > 0 ? radio("single-bed") : null });
});
function submitManualDart(dart) {
  $("local-manual-error").hidden = true;
  action(async () => {
    const result = correcting
      ? await post("correct", { turn_id: correcting.turnId, index: correcting.index, number: dart.number, multiplier: dart.multiplier })
      : await post(state.football?.pending ? "football/confirm" : "throw", dart);
    $("local-manual").close();
    return result;
  }).then(() => {
    if (!$("local-manual").open) {
      const target = state.finished ? $(state.tournament ? "local-tournament-continue" : "local-rematch")
        : $("local-darts").querySelector(".game-dart-entry") || $("local-next");
      target.focus();
    }
  });
}
$("football-input-svg").innerHTML = boardMarkup();
$("football-input-svg").addEventListener("click", event => {
  const cell = event.target.closest("[data-region]")?.dataset.region;
  if (cell && !working && $("local-manual").open && manualEntry(state) === entryVisit) submitManualDart(cellDart(cell));
});
document.querySelectorAll('input[name="ring"]').forEach(input => input.addEventListener("change", () => {
  if (state?.active) renderMatch(state);
}));
$("local-darts").addEventListener("click", event => {
  if (event.target.closest(".game-dart-remove") && !working) action(() => post("undo"));
});
$("local-next").addEventListener("click", () => action(() => post("next")));
$("local-stop").addEventListener("click", () => {
  const message = state?.tournament && state.frame.winner < 0
    ? tr("Abandon this match and replay it from the start? Use Tournament to leave the match in progress.")
    : tr("End this game? The score is kept until you start another game.");
  if (confirm(message)) action(() => post("stop"));
});
$("local-new").addEventListener("click", () => action(async () => {
  const result = await post("stop");
  configureMode(state.options.mode || "x01");
  choosing = true;
  return result;
}));
$("local-rematch").addEventListener("click", () => action(async () => {
  // The start alternates: the player who threw second begins the rematch.
  const options = { ...state.options, players: nextStarter(state.options.players) };
  await post("stop");
  return post("start", options);
}));

async function refresh({ engines = false } = {}) {
  if (working || document.hidden) return false;
  const currentGeneration = generation;
  try {
    const [value, list] = await Promise.all([api("/api/local"), engines ? api("/api/engines") : null]);
    if (list) renderEngineStart(list);
    if (working || currentGeneration !== generation) return false;
    render(value);
    document.dispatchEvent(new CustomEvent("oche:local-change"));
    return true;
  } catch (cause) {
    fail(cause);
    return false;
  }
}

// Oche answers /api/local/changes the moment a dart arrives or the game changes, so the page
// waits there and updates at once; the slower refresh catches anything else, such as the engines.
let seenChange = -1;
async function followChanges() {
  for (;;) {
    if (document.hidden) {
      await new Promise(resolve => setTimeout(resolve, 1000));
      continue;
    }
    try {
      const next = (await api(`/api/local/changes?since=${seenChange}`, "GET", undefined, { timeout: 35000 })).revision;
      // While an action of this page runs, its own answer renders; look again shortly.
      if (next !== seenChange && await refresh()) seenChange = next;
      else if (next !== seenChange) await new Promise(resolve => setTimeout(resolve, 250));
    } catch {
      await new Promise(resolve => setTimeout(resolve, 2000));
    }
  }
}
$("local-board-svg").innerHTML = boardMarkup();
loadProfiles();
setInterval(() => refresh({ engines: true }), 5000);
followChanges();
document.addEventListener("visibilitychange", () => refresh({ engines: true }));
addEventListener("resize", () => fitBoard(true));
// Also refit when the content width changes, such as when the sidebar collapses.
new ResizeObserver(() => fitBoard()).observe($("main"));
refresh({ engines: true });

function footballSettings() {
  const football = selectedMode === "football", rounds = radio("football-format") === "rounds";
  $("local-goals-option").hidden = !football || rounds;
  for (const id of ["rounds", "tiebreak", "stoppage"]) $("local-" + id + "-option").hidden = !football || !rounds;
  $("football-custom-rounds").parentElement.hidden = radio("football-rounds") !== "custom";
}
for (const name of ["football-format", "football-rounds"]) document.querySelectorAll(`input[name="${name}"]`).forEach(input => input.addEventListener("change", footballSettings));
$("local-board-svg").addEventListener("click", event => {
  if ($("local-board").dataset.pick !== "true" || working) return;
  // 100 board units are the double ring's outer edge, 170 mm from the centre; y points up.
  const point = new DOMPoint(event.clientX, event.clientY).matrixTransform($("local-board-svg").getScreenCTM().inverse());
  const hit = event.target.closest("[data-hit]")?.dataset.hit;
  const mm = units => Math.max(-300, Math.min(300, Number((units * 1.7).toFixed(1))));
  action(() => post("throw", { number: hit ? Number(hit.slice(1)) : 0, multiplier: hit ? "SDT".indexOf(hit[0]) + 1 : 1,
    x_mm: mm(point.x), y_mm: mm(-point.y) }));
});
$("football-confirm").addEventListener("click", () => openEntry(tr("Confirm hit near wire"), true));

$("football-input-toggle").addEventListener("click", () => { footballKeypad = !footballKeypad; renderMatch(state); });
$("football-input-miss").addEventListener("click", () => {
  if (!working && $("local-manual").open && manualEntry(state) === entryVisit) submitManualDart({ number: 0, multiplier: 1 });
});

$("football-board-toggle").addEventListener("click", () => { footballBoard = !footballBoard; renderMatch(state); fitBoard(true); });
