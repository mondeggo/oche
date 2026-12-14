/* The dartboard and a visit's dart slots, shared by Play and the TV view. */
import { tr } from "./i18n.mjs";
import { boardPoint, hitKey, hitRegion } from "./game.mjs";
import { dartRegion, regionLabel } from "./football.mjs";

const SVG = "http://www.w3.org/2000/svg";

// Before a game: whether the chosen vision engine is detecting.
export const READINESS = { detecting: "Ready", starting: "Starting", calibrating: "Calibrating", waiting: "Waiting",
  stopped: "Stopped", unavailable: "Unavailable" };
export const READY_TONE = { detecting: "badge-green", starting: "badge-yellow", calibrating: "badge-yellow",
  waiting: "badge-yellow", stopped: "badge-red", unavailable: "badge-red" };

/* A plain monochrome dart marks a slot still to throw; it takes the text colour. */
const DART_ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
  // Point, barrel and shaft run from the top right; the flights spread at the back, bottom left.
  + '<path d="M21.5 2.5 17.5 6.5" stroke-width="1.3"/><path d="M17.5 6.5l-5.5 5.5" stroke-width="3.6"/>'
  + '<path d="M12 12 7.5 16.5" stroke-width="1.3"/>'
  + '<path d="M8.5 15.5 2 16.8l4.4.8zM8.5 15.5 7.2 22l-.8-4.4z" fill="currentColor" stroke-width="1.2"/></svg>';

function dartIcon() {
  const icon = document.createElement("span");
  icon.className = "game-dart-icon";
  icon.innerHTML = DART_ICON;
  return icon;
}

export function dartSlot(dart, index, latest, next = false, hint = null, football = false, bullup = false, removable = false, caption = tr("Suggested")) {
  const slot = document.createElement("li");
  slot.className = "game-dart";
  if (!dart) {
    slot.dataset.empty = "true";
    slot.replaceChildren(dartIcon());
    slot.setAttribute("aria-label", tr("Dart {0}: not thrown", { 0: index + 1 }));
    if (next) {
      slot.dataset.next = "true";
      const button = document.createElement("button");
      button.type = "button";
      button.className = "game-dart-entry";
      button.setAttribute("aria-label", tr("Enter dart {0}", { 0: index + 1 }));
      button.setAttribute("aria-haspopup", "dialog");
      button.setAttribute("aria-controls", "local-manual");
      if (hint) {
        const number = document.createElement("span");
        number.textContent = tr(hint);
        button.append(number);
      } else button.append(dartIcon());
      if (hint) {
        const label = document.createElement("small");
        label.textContent = caption;
        button.append(label);
      }
      slot.replaceChildren(button);
    }
    if (hint) {
      slot.dataset.hint = "true";
      slot.setAttribute("aria-label", tr("Dart {0}: suggested {1}", { 0: index + 1, 1: tr(hint) }));
      if (next) slot.firstElementChild.setAttribute("aria-label",
        tr("Enter dart {0}, suggested {1}", { 0: index + 1, 1: tr(hint) }));
      else {
        const label = document.createElement("span"); label.textContent = tr(hint);
        const small = document.createElement("small"); small.textContent = caption;
        slot.replaceChildren(label, small);
      }
    }
    return slot;
  }
  const name = bullup && dart.coords ? (Math.hypot(dart.coords.x, dart.coords.y) * 170).toFixed(1) : football ? (dartRegion(dart) ? regionLabel(dartRegion(dart)) : tr("Miss")) : dart.segment.name === "MISS" ? tr("Miss")
    : dart.segment.number === 25 ? (dart.segment.multiplier === 2 ? tr("Bull") : "25") : dart.segment.name;
  const points = document.createElement("small");
  points.textContent = bullup ? "mm" : football ? "" : String(dart.segment.number * dart.segment.multiplier);
  const label = document.createElement("span");
  label.textContent = name;
  slot.append(label, points);
  slot.dataset.latest = String(latest);
  if (removable) {
    // Manual darts are taken back by tapping the last one; there is no separate undo button.
    const button = document.createElement("button");
    button.type = "button";
    button.className = "game-dart-remove";
    button.title = tr("Tap to take this dart back");
    button.setAttribute("aria-label", tr("Take back dart {0}: {1}", { 0: index + 1, 1: name }));
    button.append(label, points);
    slot.replaceChildren(button);
  }
  return slot;
}

/* Marks the visit's darts like OcheCore's live board: each dart's bed is tinted, and a dart
   with coordinates is a small dot in its own colour with its number above. The newest one pulses. */
export function renderBoard(turn, board) {
  for (const path of board.querySelectorAll("[data-state]")) delete path.dataset.state;
  const marks = [];
  turn.throws.forEach((dart, index) => {
    const state = index === turn.throws.length - 1 ? "latest" : "hit";
    const region = hitRegion(dart.segment, dart.coords);
    const key = hitKey(dart.segment);
    const beds = region ? board.querySelectorAll(`[data-region="${region}"]`)
      : key ? board.querySelectorAll(`[data-hit="${key}"]`) : [];
    // Without a position, the blinking bed is the only sign of the newest dart.
    for (const path of beds) path.dataset.state = dart.coords ? "hit" : state;
    if (!dart.coords) return;
    const [x, y] = boardPoint(dart.coords);
    const mark = document.createElementNS(SVG, "g");
    mark.setAttribute("class", "game-dart-mark");
    mark.dataset.state = state;
    mark.dataset.dart = String(index % 3 + 1);
    mark.setAttribute("transform", `translate(${x} ${y})`);
    const pulse = document.createElementNS(SVG, "circle");
    pulse.setAttribute("class", "game-dart-pulse");
    pulse.setAttribute("r", "2.2");
    // About the size of a dart's barrel, so it marks a spot within a ring.
    const dot = document.createElementNS(SVG, "circle");
    dot.setAttribute("class", "game-dart-dot");
    dot.setAttribute("r", "2.2");
    const label = document.createElementNS(SVG, "text");
    label.setAttribute("y", "-5.6");
    label.textContent = String(index + 1);
    mark.append(pulse, dot, label);
    marks.push(mark);
  });
  board.querySelector(".board-darts").replaceChildren(...marks);
}
