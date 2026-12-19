/* Display helpers for local games. Scoring stays in the service. */

// Checkout routes: among routes with the fewest darts, the one with the lowest cost. Costs (in
// tenths) favour big trebles and the doubles players practise; bots.py keeps the same table.
const SETUP_COST = { 20: 0, 19: 1, 18: 3, 17: 3, 16: 4 };
const FINISH_COST = { 20: 0, 16: 0, 8: 3, 18: 3, 12: 3, 10: 3, 4: 5 };
const NUMBERS = Array.from({ length: 20 }, (_, index) => 20 - index);
const SEGMENTS = [
  ...NUMBERS.map(n => [`T${n}`, 3 * n, SETUP_COST[n] ?? 8]),
  ...NUMBERS.map(n => [`${n}`, n, n === 20 ? 5 : n === 19 ? 6 : 7]),
  ["25", 25, 12],
  ...NUMBERS.map(n => [`D${n}`, 2 * n, 15]),
  ["Bull", 50, 20],
];
const DOUBLES = [...NUMBERS.map(n => [`D${n}`, 2 * n, FINISH_COST[n] ?? 8]), ["Bull", 50, 10]];

/* The cheapest darts that score exactly value with that many darts, as [cost, names]. */
function setup(value, darts) {
  let best = null;
  for (const [name, points, cost] of SEGMENTS) {
    if (darts === 1) {
      if (points === value && (!best || cost < best[0])) best = [cost, [name]];
    } else if (points < value) {
      const rest = setup(value - points, darts - 1);
      if (rest && (!best || cost + rest[0] < best[0])) best = [cost + rest[0], [name, ...rest[1]]];
    }
  }
  return best;
}

/** Suggest a finish for an X01 score, or null when none fits: the fewest darts, then the
    route that favours big trebles and common doubles. */
export function checkout(remaining, darts = 3, doubleOut = true) {
  if (!Number.isInteger(remaining) || remaining < 1 || remaining > 180 || darts < 1) return null;
  for (let count = 1; count <= Math.min(darts, 3); count++) {
    let best = null;
    for (const [name, points, cost] of doubleOut ? DOUBLES : SEGMENTS) {
      let route = null;
      if (count === 1) route = points === remaining ? [cost, [name]] : null;
      else if (points < remaining) {
        const rest = setup(remaining - points, count - 1);
        if (rest) route = [cost + rest[0], [...rest[1], name]];
      }
      if (route && (!best || route[0] < best[0])) best = route;
    }
    if (best) return best[1];
  }
  return null;
}

/** The player order for the next game: whoever threw second now throws first, so the
    start moves along by one player each game. */
export function nextStarter(players) {
  return players.length > 1 ? [...players.slice(1), players[0]] : [...players];
}

/** Three-dart average, Cricket marks per round and last visit per player, from completed visits the service retains. */
export function playerStats(frame) {
  return frame.players.map(player => {
    const turns = frame.turns.filter(turn => turn.playerId === player.id && turn.throws.length && turn.finishedAt);
    const darts = turns.reduce((total, turn) => total + turn.throws.length, 0);
    const points = turns.reduce((total, turn) => total + (turn.busted ? 0 : turn.points), 0);
    const marks = turns.reduce((total, turn) => total + cricketMarks(turn), 0);
    const last = turns[0];
    return {
      average: darts ? (points / darts) * 3 : null,
      marks: darts ? (marks / darts) * 3 : null,
      last: last ? (last.busted ? null : last.points) : undefined,
      busted: Boolean(last?.busted),
    };
  });
}

/* Target games: Cricket, Around the Clock, Bob's 27 and Shanghai. Scoring stays in the service. */
export const CRICKET = [15, 16, 17, 18, 19, 20, 25];

/** Marks a visit put on the Cricket numbers: a single is one, a double two and a treble three. */
export function cricketMarks(turn) {
  return turn.throws.reduce((total, dart) => total + (CRICKET.includes(dart.segment.number) ? dart.segment.multiplier : 0), 0);
}

/** How a target reads in a dart slot or on a card: 7, D7, T7 or Bull. */
export function targetLabel(number, ring = "any") {
  if (number === 25) return "Bull";
  return `${{ any: "", single: "", double: "D", triple: "T" }[ring]}${number}`;
}

/** The current target number for the player, or null when the game has none. */
function currentTarget(mode, targets, player) {
  if (mode === "atc") return targets.sequence[targets.progress[player]] ?? null;
  return ["bobs27", "shanghai", "golf"].includes(mode) ? targets.target : null;
}

/** What the remaining darts of the visit aim for, one label per dart, or null. */
export function targetHints(mode, targets, player, throws, ring = "any") {
  const left = 3 - throws.length;
  if (left < 1) return null;
  // 121 suggests the checkout route for what is left, as X01 does.
  if (mode === "c121") return checkout(targets.scores[player], left, true);
  if (mode === "bulls") return Array(left).fill("Bull");
  if (mode === "atc") {
    // Each hit moves on, so the next darts aim at the following numbers.
    const from = targets.progress[player];
    return targets.sequence.slice(from, from + left).map(number => targetLabel(number, ring));
  }
  const number = currentTarget(mode, targets, player);
  if (number === null) return null;
  if (mode === "bobs27") return Array(left).fill(targetLabel(number, "double"));
  // A treble is a hole in one.
  if (mode === "golf") return Array(left).fill(targetLabel(number, "triple"));
  if (mode === "shanghai") {
    // A Shanghai needs the single, double and treble of the number in one visit.
    const thrown = new Set(throws.filter(dart => dart.segment.number === number).map(dart => dart.segment.multiplier));
    const missing = [["triple", 3], ["double", 2], ["single", 1]].filter(([, multiplier]) => !thrown.has(multiplier));
    const names = missing.map(([bed]) => targetLabel(number, bed));
    return names.length ? names.slice(0, left) : Array(left).fill(targetLabel(number));
  }
  return null;
}

/** The data-hit keys of the beds the current player aims for. */
export function targetBeds(mode, targets, player, ring = "any") {
  const every = number => ["S", "D", "T"].map(bed => `${bed}${number}`);
  // Crack the Safe: numbers that were hot. Battleships: rivals' ship parts found and still afloat.
  if (mode === "vault") return targets.hot.filter(number => !targets.opened.includes(number)).flatMap(every);
  if (mode === "fleet") {
    return targets.fleets.flatMap((fleet, owner) => owner === player || targets.out[owner] ? []
      : fleet.filter(ship => !ship.sunk).flatMap(ship => ship.cells.filter(Boolean))).flatMap(every);
  }
  if (mode === "maze" || mode === "mines" || mode === "c121") return [];
  if (mode === "bulls") return ["S25", "D25"];
  // Halve-It: the round's number, any double, any treble or the bull.
  if (mode === "halve") {
    const numbers = Array.from({ length: 20 }, (_, index) => index + 1);
    if (targets.halve === "D") return [...numbers.map(number => `D${number}`), "D25"];
    if (targets.halve === "T") return numbers.map(number => `T${number}`);
    if (targets.halve === "25") return ["S25", "D25"];
    return every(targets.halve);
  }
  if (mode === "cricket") {
    // Every number the player has still to close.
    return CRICKET.filter((_, index) => targets.marks[player][index] < 3)
      .flatMap(number => number === 25 ? ["S25", "D25"] : ["S", "D", "T"].map(bed => `${bed}${number}`));
  }
  const number = currentTarget(mode, targets, player);
  if (number === null) return [];
  if (number === 25) return mode === "bobs27" ? ["D25"] : ["S25", "D25"];
  if (mode === "bobs27") return [`D${number}`];
  if (mode === "atc" && ring !== "any") return [`${ring === "double" ? "D" : "T"}${number}`];
  return ["S", "D", "T"].map(bed => `${bed}${number}`);
}

const ADJECTIVES = ["Lucky", "Sneaky", "Fluffy", "Grumpy", "Turbo", "Wobbly", "Sleepy", "Cheeky", "Mighty", "Dizzy",
  "Jolly", "Fancy", "Spicy", "Bouncy", "Sassy", "Clumsy", "Brave", "Zippy", "Funky", "Cosmic"];
const ANIMALS = ["Otter", "Badger", "Llama", "Penguin", "Walrus", "Hedgehog", "Panda", "Alpaca", "Moose", "Gecko",
  "Narwhal", "Koala", "Raccoon", "Flamingo", "Yak", "Platypus", "Sloth", "Ferret", "Puffin", "Capybara"];
export const BOT_PREFIX = "[Bot] ";

/** A playful default name that no listed player uses yet; bots get a [Bot] prefix. */
export function funnyName(taken = [], bot = false, random = Math.random) {
  const used = new Set(taken.map(name => name.replace(BOT_PREFIX, "").trim()));
  const names = ADJECTIVES.flatMap(adjective => ANIMALS.map(animal => `${adjective} ${animal}`));
  const free = names.filter(name => !used.has(name));
  const pool = free.length ? free : names;
  const name = pool[Math.floor(random() * pool.length)];
  return bot ? `${BOT_PREFIX}${name}` : name;
}

/* Dartboard drawing: 100 units is the outer edge of the double ring, as in dart coordinates. */
export const BOARD_ORDER = [20, 1, 18, 4, 13, 6, 10, 15, 2, 17, 3, 19, 7, 16, 8, 11, 14, 9, 12, 5];
const MM = value => Number((value / 170 * 100).toFixed(2));
/* The rings Oche scores bots and football with. */
export const OCHE_RINGS = { bull: MM(6.35), outerBull: MM(15.9), tripleIn: MM(99), tripleOut: MM(107), doubleIn: MM(162), doubleOut: 100 };
/* WDF rings between wire centres, 9.7 mm wide, as OcheCore draws and scores them. X01 shows the
   darts a vision engine scored, so its board is drawn like OcheCore's. */
export const WDF_RINGS = { bull: MM(6.35), outerBull: MM(15.9), tripleIn: MM(97.7), tripleOut: MM(107.4), doubleIn: MM(160.3), doubleOut: 100 };

export function polar(radius, degrees) {
  const angle = degrees * Math.PI / 180;
  return [radius * Math.sin(angle), -radius * Math.cos(angle)].map(value => Number(value.toFixed(2)));
}

export function sector(inner, outer, from, to) {
  const [ax, ay] = polar(outer, from), [bx, by] = polar(outer, to);
  const [cx, cy] = polar(inner, to), [dx, dy] = polar(inner, from);
  return `M${ax} ${ay}A${outer} ${outer} 0 0 1 ${bx} ${by}L${cx} ${cy}A${inner} ${inner} 0 0 0 ${dx} ${dy}Z`;
}

/** Static SVG content for the board; segments carry data-hit keys such as T20, S25 or D25.
    Wires are drawn once over the beds, as rings and spokes, like OcheCore's live board. */
export function boardMarkup(RING = OCHE_RINGS) {
  // OcheCore's proportions: a 222 mm surround with the numbers at 199 mm.
  const parts = [`<circle r="${MM(222)}" class="board-surround"/>`];
  BOARD_ORDER.forEach((number, index) => {
    const from = index * 18 - 9, to = from + 18;
    const [single, ring] = index % 2 ? ["light", "green"] : ["dark", "red"];
    parts.push(
      `<path d="${sector(RING.outerBull, RING.tripleIn, from, to)}" class="board-${single}" data-hit="S${number}" data-region="I${number}"/>`,
      `<path d="${sector(RING.tripleIn, RING.tripleOut, from, to)}" class="board-${ring}" data-hit="T${number}" data-region="T${number}"/>`,
      `<path d="${sector(RING.tripleOut, RING.doubleIn, from, to)}" class="board-${single}" data-hit="S${number}" data-region="O${number}"/>`,
      `<path d="${sector(RING.doubleIn, RING.doubleOut, from, to)}" class="board-${ring}" data-hit="D${number}" data-region="D${number}"/>`,
    );
  });
  parts.push(`<circle r="${RING.outerBull}" class="board-green" data-hit="S25" data-region="OB"/>`,
    `<circle r="${RING.bull}" class="board-red" data-hit="D25" data-region="B"/>`);
  const wires = Object.values(RING).map(radius => `<circle r="${radius}"/>`);
  BOARD_ORDER.forEach((_, index) => {
    const [ax, ay] = polar(RING.outerBull, index * 18 - 9), [bx, by] = polar(RING.doubleOut, index * 18 - 9);
    wires.push(`<path d="M${ax} ${ay}L${bx} ${by}"/>`);
  });
  parts.push(`<g class="board-wires">${wires.join("")}</g>`);
  BOARD_ORDER.forEach((number, index) => {
    const [x, y] = polar(MM(199), index * 18);
    parts.push(`<text x="${x}" y="${y}" class="board-number">${number}</text>`);
  });
  parts.push('<g class="board-darts"></g>');
  return parts.join("");
}

/** The data-region of a scored dart: its single half from the position, split in the middle of
    the treble as OcheCore does, so it suits either ring set. Null for a miss or an unplaced single. */
export function hitRegion(segment, coords) {
  const { number, multiplier } = segment || {};
  if (!number || !multiplier) return null;
  if (number === 25) return multiplier === 2 ? "B" : "OB";
  if (multiplier !== 1) return `${multiplier === 3 ? "T" : "D"}${number}`;
  if (!coords) return null;
  return `${Math.hypot(coords.x, coords.y) * 170 < 102.5 ? "I" : "O"}${number}`;
}

/** The data-hit key of a scored segment, or null for a miss. */
export function hitKey(segment) {
  if (!segment?.number || !segment.multiplier) return null;
  return `${"SDT"[segment.multiplier - 1]}${segment.number}`;
}

/** SVG position of dart coordinates (y up), kept inside the drawn board. */
export function boardPoint(coords) {
  const x = coords.x * 100, y = -coords.y * 100;
  const scale = Math.min(1, 120 / (Math.hypot(x, y) || 1));
  return [Number((x * scale).toFixed(2)), Number((y * scale).toFixed(2))];
}

/* Seats players clockwise around the board, as player indexes listed top to bottom per side:
   player 1 at the top left, then down the right side and back up the left. */
export function seats(count) {
  if (count < 2) return { left: count ? [0] : [], right: [] };
  const right = Math.ceil(count / 2);
  return {
    left: [0, ...Array.from({ length: count - 1 - right }, (_, index) => count - 1 - index)],
    right: Array.from({ length: right }, (_, index) => index + 1),
  };
}
