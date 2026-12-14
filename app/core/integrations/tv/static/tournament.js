/* The TV between tournament matches: the next match and how it starts, then the bracket or
   the tables. During a match, a versus banner names the players and guides the bull-off. */
import { tr } from "/static/js/i18n.mjs";
import { $, api } from "/static/js/client.mjs";

const NAMES = { x01: "X01", cricket: "Cricket", atc: "Around the Clock", countup: "Count Up", bobs27: "Bob's 27", shanghai: "Shanghai", football: "Football" };
const STAGES = { upper: "Bracket", lower: "Lower bracket", final: "Grand final", reset: "Grand final reset", third: "Third place" };
let idle = false;
let tournament = null;

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

/* Who plays next, and how they decide who starts. */
function nextCard(saved, names) {
  const card = $("tv-tournament-next");
  if (saved.state === "completed") {
    const trophy = element("img", undefined, "tv-next-trophy");
    trophy.src = "/static/integrations/tv/moments/leg.webp"; trophy.alt = "";
    card.replaceChildren(trophy, element("p", tr("Champion"), "eyebrow"), element("h2", names.get(saved.champion) || "", "tv-next-champion"));
    return;
  }
  const next = saved.matches.find(match => match.ready);
  if (!next) { card.replaceChildren(element("p", tr("Waiting for the next match…"), "subtitle")); return; }
  const [a, b] = next.players.map(id => names.get(id));
  const versus = element("div", undefined, "tv-next-versus");
  versus.append(element("strong", a), element("span", tr("vs"), "tv-versus-vs"), element("strong", b));
  const options = saved.options, mode = options.mode || "x01";
  const start = mode === "football" ? tr("A bull-up decides who kicks off: one dart each at the bull, closest starts.")
    : mode === "x01" && options.bull_off !== "off" ? tr("First, each player throws one dart at the bull. The closest starts.")
    : tr("{0} throws first.", { 0: a });
  card.replaceChildren(element("p", tr("Next match"), "eyebrow"), versus,
    element("p", tr("{0} and {1}, to the oche!", { 0: a, 1: b }), "tv-next-call"),
    element("p", start, "tv-next-start"),
    element("p", tr("Start the match from the organiser's phone or from Play."), "hint"));
}

/* Elimination rounds as columns, like a bracket; tables for leagues, groups and Swiss rounds. */
function board(saved, names) {
  const parts = [];
  for (const group of saved.groups || []) {
    const box = element("section", undefined, "card tv-table");
    box.append(element("h2", group.name ? tr("Group {0}", { 0: group.name }) : tr("League table")));
    const table = element("table");
    group.rows.forEach((row, index) => {
      const line = element("tr");
      line.append(element("td", String(index + 1)), element("td", row.name), element("td", tr("{0} W", { 0: row.wins })), element("td", tr("{0} pts", { 0: row.points })));
      table.append(line);
    });
    box.append(table); parts.push(box);
  }
  if ((saved.options.format || "").startsWith("swiss") && !saved.matches.some(match => match.stage === "upper")) {
    const box = element("section", undefined, "card tv-table");
    box.append(element("h2", tr("Swiss standings")));
    const table = element("table");
    saved.standings.slice(0, 12).forEach((row, index) => {
      const line = element("tr");
      line.append(element("td", String(index + 1)), element("td", row.name), element("td", tr("{0} pts", { 0: row.points })));
      table.append(line);
    });
    box.append(table); parts.push(box);
  }
  for (const stage of Object.keys(STAGES)) {
    const matches = saved.matches.filter(match => match.stage === stage);
    if (!matches.length) continue;
    const box = element("section", undefined, "card tv-bracket");
    box.append(element("h2", tr(STAGES[stage])));
    const rounds = element("div", undefined, "tv-bracket-rounds");
    for (const number of [...new Set(matches.map(match => match.round))]) {
      const column = element("div", undefined, "tv-bracket-round");
      for (const match of matches.filter(item => item.round === number)) {
        const card = element("div", undefined, "tv-bracket-match");
        card.dataset.ready = String(match.ready);
        for (const id of match.players) {
          const line = element("p", id ? names.get(id) : match.completed ? tr("Bye") : "…");
          line.dataset.winner = String(Boolean(id) && id === match.winner);
          card.append(line);
        }
        column.append(card);
      }
      rounds.append(column);
    }
    box.append(rounds); parts.push(box);
  }
  $("tv-tournament-board").replaceChildren(...parts);
}

function render(result) {
  const saved = result.tournament;
  tournament = saved && ["active", "completed"].includes(saved.state) ? saved : null;
  // Only an active tournament, or one that has just finished, takes over the screen.
  const shown = idle && Boolean(tournament);
  $("tv-tournament").hidden = !shown;
  $("game-page").dataset.tournament = String(shown);
  if (!shown) return;
  const names = new Map(saved.players.map(player => [player.id, player.name]));
  $("tv-tournament-name").textContent = saved.options.name;
  $("tv-tournament-meta").textContent = tr(NAMES[saved.options.mode || "x01"]);
  const played = saved.matches.filter(match => match.completed && match.players.every(Boolean)).length;
  $("tv-tournament-progress").textContent = tr("{0} matches played", { 0: played });
  nextCard(saved, names);
  board(saved, names);
}

async function refresh() {
  if (!idle || document.hidden) return;
  try { render(await api("/api/tournament")); } catch { /* Keep the last screen. */ }
}

document.addEventListener("oche:local-view", event => {
  const now = event.detail.view === "idle";
  if (now && !idle) { idle = true; refresh(); }
  idle = now;
  if (!idle) { $("tv-tournament").hidden = true; $("game-page").dataset.tournament = "false"; }
});

/* The versus banner: during a bull-off it names both players and who throws; at the start of
   any other match it shows for a few seconds who plays whom and who throws first. */
let introFor = null, introTimer = null;
document.addEventListener("oche:local-render", event => {
  const state = event.detail, banner = $("tv-versus");
  const frame = state?.active ? state.frame : null;
  if (!frame || frame.players.length !== 2) { banner.hidden = true; return; }
  const [a, b] = frame.players.map(player => player.name);
  $("tv-versus-a").textContent = a; $("tv-versus-b").textContent = b;
  if (state.bullup) {
    const thrown = state.bullup.values.map((value, index) => value !== null || state.bullup.labels[index] !== null);
    const name = frame.players[frame.player].name;
    $("tv-versus-text").textContent = thrown.every(Boolean) ? tr("Remove the darts: the closest starts.")
      : state.bullup.tie ? tr("Tie! {0}, throw again at the bull.", { 0: name })
      : tr("Bull-off: {0}, throw one dart at the bull.", { 0: name });
    banner.dataset.mode = "bulloff";
    banner.hidden = false;
    return;
  }
  const fresh = frame.round === 0 && frame.turns.length === 1 && !frame.turns[0].throws.length && frame.winner < 0;
  if (fresh && introFor !== frame.id) {
    introFor = frame.id;
    $("tv-versus-text").textContent = tr("{0} throws first. Good darts!", { 0: frame.players[frame.player].name });
    banner.dataset.mode = "intro";
    banner.hidden = false;
    clearTimeout(introTimer);
    introTimer = setTimeout(() => { banner.hidden = true; }, 5000);
  } else if (!fresh && banner.dataset.mode === "bulloff") banner.hidden = true;
});
setInterval(refresh, 3000);
