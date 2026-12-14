/* Player profiles: the list, and one or two players side by side with their statistics, the
   share of their darts in every bed and where their positioned darts landed. */
import { tr } from "./i18n.mjs";
import { $, api } from "./client.mjs";
import { WDF_RINGS, boardMarkup } from "./game.mjs";

const SVG = "http://www.w3.org/2000/svg";
const GUEST = $("players-page").dataset.display === "guest";
let players = [];
let chosen = [];

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function fail(cause) {
  $("players-error").textContent = tr(cause.message);
  $("players-error").hidden = false;
}

const percent = (part, whole) => whole ? `${Math.round(part / whole * 100)}%` : "–";
const number = value => value === null || value === undefined ? "–" : String(value);

function renderList() {
  $("players-empty").hidden = players.length > 0;
  $("players-list").replaceChildren(...players.map(player => {
    const item = element("li");
    const button = element("button", undefined, "players-card");
    button.type = "button";
    button.setAttribute("aria-pressed", String(chosen.includes(player.id)));
    button.append(element("strong", player.name),
      element("span", [tr("{0} games", { 0: player.games }), tr("{0} won", { 0: player.wins }),
        player.average === null ? "" : tr("Avg {0}", { 0: player.average.toFixed(1) })].filter(Boolean).join(" · ")));
    button.addEventListener("click", () => toggle(player.id));
    item.append(button);
    return item;
  }));
}

function toggle(id) {
  chosen = chosen.includes(id) ? chosen.filter(item => item !== id) : [...chosen, id].slice(-2);
  renderList();
  renderCompare();
}

/* The board coloured by the share of darts in each bed, with dots where positioned darts landed. */
function heatBoard(detail) {
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "-131 -131 262 262");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", tr("Heatmap of {0}'s darts", { 0: detail.name }));
  svg.classList.add("players-heat");
  svg.innerHTML = boardMarkup(WDF_RINGS);
  const beds = detail.totals.beds, most = Math.max(1, ...Object.values(beds).filter((_, index) => Object.keys(beds)[index] !== "MISS"));
  for (const path of svg.querySelectorAll("[data-hit]")) {
    const share = (beds[path.dataset.hit] || 0) / most;
    path.style.fill = `color-mix(in srgb, var(--board-hit) ${Math.round(share * 100)}%, var(--board-dark))`;
  }
  const cells = detail.totals.heat, size = 2 * detail.heat_reach * 100 / detail.heat_cells;
  const top = Math.max(1, ...Object.values(cells));
  const layer = document.createElementNS(SVG, "g");
  layer.setAttribute("class", "players-heat-dots");
  for (const [key, count] of Object.entries(cells)) {
    const [column, row] = key.split(",").map(Number);
    const dot = document.createElementNS(SVG, "circle");
    dot.setAttribute("cx", String(-detail.heat_reach * 100 + (column + 0.5) * size));
    dot.setAttribute("cy", String(-detail.heat_reach * 100 + (row + 0.5) * size));
    dot.setAttribute("r", String(size * 0.45));
    dot.setAttribute("opacity", String(0.2 + 0.8 * count / top));
    layer.append(dot);
  }
  svg.querySelector(".board-darts").before(layer);
  return svg;
}

/* Rows of statistics; with two players the better value of each row is marked. */
const ROWS = [
  ["Games", item => item.totals.games, 1],
  ["Wins", item => item.totals.wins, 1],
  ["Win rate", item => item.totals.games ? item.totals.wins / item.totals.games : null, 1, item => percent(item.totals.wins, item.totals.games)],
  ["3-dart average", item => item.average, 1, item => item.average === null ? "–" : item.average.toFixed(1)],
  ["Best visit", item => item.totals.best_visit, 1],
  ["180s", item => item.totals.maximums, 1],
  ["140+", item => item.totals.ton_forties, 1],
  ["100+", item => item.totals.tons, 1],
  ["Best checkout", item => item.totals.best_checkout || null, 1],
  ["Legs won", item => item.totals.legs_won, 1],
  ["Busts", item => item.totals.busts, -1],
  ["Darts thrown", item => item.totals.darts, 0],
  ["Doubles hit", item => item.rates.doubles, 1, item => item.rates.doubles === null ? "–" : `${item.rates.doubles}%`],
  ["Trebles hit", item => item.rates.trebles, 1, item => item.rates.trebles === null ? "–" : `${item.rates.trebles}%`],
  ["Misses", item => item.rates.misses, -1, item => item.rates.misses === null ? "–" : `${item.rates.misses}%`],
  ["Favourite bed", () => null, 0, item => item.favourite || "–"],
];

async function renderCompare() {
  const box = $("players-compare");
  box.hidden = !chosen.length;
  if (!chosen.length) return box.replaceChildren();
  let details;
  try {
    details = await Promise.all(chosen.map(id => api(`/api/players/${encodeURIComponent(id)}`)));
  } catch (cause) { fail(cause); return; }
  const columns = details.map(detail => {
    const column = element("article", undefined, "card players-column");
    const head = element("div", undefined, "card-head");
    head.append(element("h2", detail.name));
    if (!GUEST) {
      const forget = element("button", tr("Forget"), "btn-danger");
      forget.type = "button";
      forget.addEventListener("click", async () => {
        if (!confirm(tr("Forget {0}? Their statistics are deleted for good.", { 0: detail.name }))) return;
        try {
          players = (await api(`/api/players/${encodeURIComponent(detail.id)}`, "DELETE")).players;
          chosen = chosen.filter(id => id !== detail.id);
          renderList(); renderCompare();
        } catch (cause) { fail(cause); }
      });
      head.append(forget);
    }
    column.append(head, heatBoard(detail));
    const table = element("table", undefined, "players-stats");
    for (const [label, value, better, show] of ROWS) {
      const row = element("tr");
      row.append(element("th", tr(label)));
      const own = value(detail);
      const cell = element("td", show ? show(detail) : number(own));
      if (details.length === 2 && better && own !== null) {
        const other = value(details.find(item => item !== detail));
        if (other !== null && (better > 0 ? own > other : own < other)) cell.dataset.better = "true";
      }
      row.append(cell);
      table.append(row);
    }
    column.append(table);
    if (detail.opponents.length) {
      column.append(element("h3", tr("Against")));
      const list = element("ul", undefined, "players-opponents");
      for (const opponent of detail.opponents.slice(0, 8)) list.append(element("li", tr("{0}: {1} won, {2} lost", { 0: opponent.name, 1: opponent.wins, 2: opponent.losses })));
      column.append(list);
    }
    return column;
  });
  box.replaceChildren(...columns);
}

$("players-new").addEventListener("submit", async event => {
  event.preventDefault();
  $("players-error").hidden = true;
  try {
    const created = await api("/api/players", "POST", { name: $("players-new-name").value.trim() });
    $("players-new-name").value = "";
    players = (await api("/api/players")).players;
    chosen = [...chosen, created.id].slice(-2);
    renderList(); renderCompare();
  } catch (cause) { fail(cause); }
});

api("/api/players").then(result => { players = result.players; renderList(); }).catch(fail);
