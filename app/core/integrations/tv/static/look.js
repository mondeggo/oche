/* The TV's look: the theme and dartboard style from /api/tv/look, kept current so an
   organising phone's change shows within seconds, and the heatmap of the throwing player. */
import { $, api } from "/static/js/client.mjs";
import { boardPoint } from "/static/js/game.mjs";

const SVG = "http://www.w3.org/2000/svg";
const HEAT_DARTS = 120;
export let look = { theme: "oche", board: "look", heatmap: true, scenes: true };
let lastState = null;

function apply(value) {
  look = value;
  document.documentElement.dataset.tvLook = value.theme;
  document.documentElement.dataset.tvBoard = value.board;
  document.dispatchEvent(new CustomEvent("oche:tv-look", { detail: value }));
  heatmap(lastState);
}

async function refresh() {
  if (document.hidden) return;
  try {
    const value = await api("/api/tv/look");
    if (JSON.stringify(value) !== JSON.stringify(look) || !document.documentElement.dataset.tvLook) apply(value);
  } catch {
    // Keep the current look.
  }
}

/* Earlier darts of the player at the board this game, drawn faintly under the visit's darts. */
let heatSignature = "";
function heatmap(state) {
  const board = $("local-board-svg");
  if (!board) return;
  // Play redraws the board when its rings change, which takes the layer with it.
  let layer = board.querySelector(".board-heat");
  if (!layer) {
    layer = document.createElementNS(SVG, "g");
    layer.setAttribute("class", "board-heat");
    board.querySelector(".board-darts")?.before(layer);
    heatSignature = "";
  }
  const frame = state?.active && look.heatmap && state.options.mode !== "football" && !state.bullup ? state.frame : null;
  const player = frame?.players[frame.player]?.id;
  const darts = frame ? frame.turns.slice(1).filter(turn => turn.playerId === player)
    .flatMap(turn => turn.throws).filter(dart => dart.coords).slice(0, HEAT_DARTS) : [];
  const signature = JSON.stringify([player, darts.map(dart => dart.id)]);
  if (signature === heatSignature) return;
  heatSignature = signature;
  layer.replaceChildren(...darts.map(dart => {
    const [x, y] = boardPoint(dart.coords);
    const dot = document.createElementNS(SVG, "circle");
    dot.setAttribute("cx", x); dot.setAttribute("cy", y); dot.setAttribute("r", "1.8");
    return dot;
  }));
}

document.addEventListener("oche:local-render", event => {
  lastState = event.detail;
  heatmap(lastState);
});
refresh();
setInterval(refresh, 4000);
