/* Themed boards for the arcade games. The board keeps its beds, wires and numbers; arcade.css
   recolours them for each game through data-variant, and this layer, drawn between the beds
   and the darts, adds the game's world: a flag on the hole, a safe's dial and locks, ships on
   the sea, gems and the guard in the maze, a minefield with its counts and craters. */
import { BOARD_ORDER, OCHE_RINGS as R, polar, sector } from "./game.mjs";

const ARCADE = ["golf", "vault", "fleet", "maze", "mines"];
// The middle of the outer single, where icons sit, and the middle of the inner single.
const OUTER = (R.tripleOut + R.doubleIn) / 2;
const INNER = (R.outerBull + R.tripleIn) / 2;

const angle = number => BOARD_ORDER.indexOf(number) * 18;
const point = (number, radius) => polar(radius, angle(number));
const wedge = (number, inner, outer) => sector(inner, outer, angle(number) - 9, angle(number) + 9);
const at = (number, radius, body) => {
  const [x, y] = point(number, radius);
  return `<g transform="translate(${x} ${y})">${body}</g>`;
};

/** Sets the board's theme for the game and redraws its layer; other games get the plain board. */
export function drawArcade(svg, mode, targets, player) {
  const arcade = ARCADE.includes(mode) && targets;
  if (arcade) svg.dataset.variant = mode;
  else delete svg.dataset.variant;
  let layer = svg.querySelector(".arcade-layer");
  if (!layer) {
    layer = document.createElementNS("http://www.w3.org/2000/svg", "g");
    layer.setAttribute("class", "arcade-layer");
    layer.setAttribute("aria-hidden", "true");
    svg.insertBefore(layer, svg.querySelector(".board-darts"));
  }
  layer.innerHTML = arcade ? arcadeLayer(mode, targets, player) : "";
}

/** What the visit's latest dart set off: "boom" for a mine, "dead" when it cost the player's
    last life (a mine, or the Maze's guard), else null. */
export function boardBlast(mode, targets, frame) {
  const last = frame?.turns?.[0]?.throws?.at(-1)?.segment?.number;
  if (!targets || !last || !["mines", "maze"].includes(mode)) return null;
  const dead = Boolean(targets.out?.[frame.player]);
  if (mode === "mines" && targets.exploded.includes(last)) return dead ? "dead" : "boom";
  if (mode === "maze" && dead && last === targets.guard_number) return "dead";
  return null;
}

/** Plays a blast on the board: a burst from the bed that went off, or for a lost game the whole
    board going up, flashing and shaking, then smoke. */
export function playBlast(container, svg, kind, number) {
  svg.querySelector(".arcade-blast-layer")?.remove();
  const [x, y] = kind === "dead" || !number ? [0, 0] : point(number, OUTER);
  const blast = document.createElementNS("http://www.w3.org/2000/svg", "g");
  blast.setAttribute("class", `arcade-blast-layer arcade-blast-${kind}`);
  blast.setAttribute("aria-hidden", "true");
  blast.innerHTML = `<g transform="translate(${x} ${y})"><circle class="arcade-shock" r="10"/><circle class="arcade-fireball" r="10"/>`
    + `<circle class="arcade-fireball-core" r="6"/></g>`
    + (kind === "dead" ? '<circle class="arcade-flash" r="130"/><circle class="arcade-smoke" r="125"/><text class="arcade-boom-word">BOOM!</text>' : "");
  svg.append(blast);
  container.dataset.blast = "";
  void container.offsetWidth;  // Restart the shake when two blasts follow each other.
  container.dataset.blast = kind;
  setTimeout(() => {
    blast.remove();
    if (container.dataset.blast === kind) delete container.dataset.blast;
  }, kind === "dead" ? 3600 : 1500);
}

/** The SVG markup of a game's layer for this player, or "" for a game without one. */
export function arcadeLayer(mode, targets, player) {
  return ARCADE.includes(mode) && targets ? LAYERS[mode](targets, player) : "";
}

const LAYERS = {
  /* Mini Golf: numbers 1 to 9 are the course, the rest is rough; the hole's number flies the
     flag, and the holes played show this player's strokes on the green. */
  golf(targets, player) {
    const hole = targets.target;
    const parts = BOARD_ORDER.filter(number => number > targets.rounds)
      .map(number => `<path class="arcade-rough" d="${wedge(number, R.outerBull, R.doubleOut)}"/>`);
    (targets.holes[player] || []).forEach((strokes, index) => {
      parts.push(at(index + 1, INNER, `<circle class="arcade-ball" r="4.2"/><text class="arcade-strokes">${strokes}</text>`));
    });
    if (hole) {
      parts.push(`<path class="arcade-green" d="${wedge(hole, R.outerBull, R.doubleOut)}"/>`);
      parts.push(at(hole, OUTER, '<path class="arcade-pole" d="M0 6V-13"/><path class="arcade-flag" d="M0 -13L10 -9.5 0 -6Z"/>'
        + '<ellipse class="arcade-cup" cx="0" cy="6.5" rx="3.2" ry="1.3"/>'));
    }
    return parts.join("");
  },

  /* Crack the Safe: a dial with ticks round the board, warm and frosted numbers from the hints,
     open locks on the numbers found, and the safe's lock in the middle. */
  vault(targets) {
    const parts = [];
    for (let tick = 0; tick < 100; tick++) {
      const [ax, ay] = polar(101, tick * 3.6), [bx, by] = polar(tick % 5 ? 104 : 107, tick * 3.6);
      parts.push(`<path class="arcade-tick" d="M${ax} ${ay}L${bx} ${by}"/>`);
    }
    for (const number of targets.cold) {
      if (!targets.opened.includes(number)) parts.push(`<path class="arcade-cold" d="${wedge(number, R.outerBull, R.doubleOut)}"/>`);
    }
    for (const number of targets.hot) {
      if (!targets.opened.includes(number)) parts.push(`<path class="arcade-hot" d="${wedge(number, R.outerBull, R.doubleOut)}"/>`);
    }
    for (const number of targets.opened) parts.push(at(number, OUTER, lock(true)));
    const open = targets.opened.length === targets.code.length;
    parts.push(`<g class="arcade-safe-lock">${lock(open, 1.15)}</g>`);
    return parts.join("");
  },

  /* Battleships: waves on the sea, and the rivals' ships where they were found: grey hulls,
     dark and crossed out once sunk. */
  fleet(targets, player) {
    const parts = [`<circle class="arcade-wave" r="104"/>`, `<circle class="arcade-wave" r="110"/>`];
    targets.fleets.forEach((fleet, owner) => {
      if (owner === player) return;
      for (const ship of fleet) {
        for (const number of ship.cells.filter(Boolean)) {
          parts.push(`<path class="arcade-hull${ship.sunk ? " arcade-sunk" : ""}" d="${wedge(number, R.tripleOut + 3, R.doubleIn - 3)}"/>`);
          if (ship.sunk) parts.push(at(number, OUTER, '<path class="arcade-wreck" d="M-4 -4L4 4M4 -4L-4 4"/>'));
          else if (ship.hits) parts.push(at(number, OUTER, '<circle class="arcade-fire" r="3.4"/><circle class="arcade-fire-core" r="1.6"/>'));
        }
      }
    });
    parts.push('<g class="arcade-radar"><circle r="5"/><circle r="9"/><path d="M0 0L0 -9"/></g>');
    return parts.join("");
  },

  /* Maze: a gem on every number this player has still to collect, the guard where it stands,
     and the power that a bull gives in the middle. */
  maze(targets, player) {
    const guard = targets.guard_number;
    const colours = ["#5EEAD4", "#F472B6", "#FACC15", "#60A5FA", "#A78BFA"];
    const parts = BOARD_ORDER.filter(number => number !== guard && !(targets.gems[player] || []).includes(number))
      .map((number, index) => at(number, OUTER,
        `<path class="arcade-gem" style="fill:${colours[index % colours.length]}" d="M0 -5L4 -1 0 5 -4 -1Z"/><path class="arcade-gem-shine" d="M-1.6 -2.2L0 -3.6 1.2 -2.4"/>`));
    parts.push(at(guard, OUTER, '<g class="arcade-guard"><path d="M-6 6V-1A6 6 0 0 1 6 -1V6Z"/>'
      + '<rect class="arcade-visor" x="-4.4" y="-1.6" width="8.8" height="3.2" rx="1.2"/><circle class="arcade-eye" r="1.5" cx="1.5"/></g>'));
    parts.push('<path class="arcade-power" d="M1.5 -7L-3.5 1H0L-1.5 7L3.5 -1H0Z"/>');
    return parts.join("");
  },

  /* Minesweeper: a sandy minefield; cleared numbers become tiles showing how many mines lie
     near, mines that went off leave a crater, flagged ones a flag, and the bull is the detector. */
  mines(targets) {
    const parts = [];
    for (const [key, near] of Object.entries(targets.hints)) {
      const number = Number(key);
      parts.push(`<path class="arcade-tile" d="${wedge(number, R.outerBull + 2, R.doubleOut)}"/>`);
      if (near) parts.push(at(number, OUTER, `<text class="arcade-count" data-near="${near}">${near}</text>`));
    }
    for (const number of targets.exploded) {
      parts.push(`<path class="arcade-crater" d="${wedge(number, R.outerBull + 2, R.doubleOut)}"/>`);
      parts.push(at(number, OUTER, '<path class="arcade-blast" d="M0 -7L1.8 -2.4 6.6 -3.2 3 0.6 5.4 5.2 0.4 3 -3.6 6 -3 1.2 -7 -1.6 -2 -2.4Z"/>'
        + '<circle class="arcade-mine" r="2.4"/>'));
    }
    for (const number of targets.flagged) {
      parts.push(at(number, OUTER, '<path class="arcade-pole" d="M-1 5V-8"/><path class="arcade-mine-flag" d="M-1 -8L7 -5 -1 -2Z"/>'
        + '<ellipse class="arcade-mound" cx="-1" cy="5.5" rx="4" ry="1.4"/>'));
    }
    parts.push('<g class="arcade-detector"><circle r="5.2"/><path d="M-3 0A3 3 0 0 1 3 0M-1.5 0A1.5 1.5 0 0 1 1.5 0"/></g>');
    return parts.join("");
  },
};

/* A padlock: shut, or with its shackle open. */
function lock(open, scale = 1) {
  const shackle = open ? "M-3 -2V-6A3 3 0 0 1 3 -6V-5" : "M-3 -2V-5A3 3 0 0 1 3 -5V-2";
  return `<g class="arcade-lock${open ? " arcade-lock-open" : ""}" transform="scale(${scale})">`
    + `<path class="arcade-shackle" d="${shackle}"/><rect x="-4.5" y="-2" width="9" height="7.5" rx="1.5"/>`
    + `<circle class="arcade-keyhole" cy="1.6" r="1.1"/></g>`;
}
