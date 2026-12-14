/* The TV view between games: a practice board with the darts on the board, like OcheCore's
   live view. Play renders the game itself and tells this script which view it shows. */
import { tr } from "/static/js/i18n.mjs";
import { $, api } from "/static/js/client.mjs";
import { READINESS, READY_TONE, dartSlot, renderBoard } from "/static/js/board-view.mjs";
import { WDF_RINGS, boardMarkup } from "/static/js/game.mjs";

let idle = false;
let revision = "";

function render(live) {
  const ready = live.readiness;
  $("local-practice-state").textContent = tr(READINESS[ready?.state] || "Waiting");
  $("local-practice-state").className = `badge ${READY_TONE[ready?.state] || ""}`.trim();
  $("local-practice-state").title = ready ? tr(ready.reason) : "";
  const darts = (live.board?.darts || []).map((dart, index) => ({ id: String(index), ...dart }));
  const signature = JSON.stringify(darts);
  if (signature === revision) return;
  revision = signature;
  renderBoard({ throws: darts }, $("local-practice-svg"));
  $("local-practice-darts").replaceChildren(...[0, 1, 2].map(index => dartSlot(darts[index], index, index === darts.length - 1)));
  $("local-practice-total").textContent = darts.reduce((total, dart) => total + dart.segment.number * dart.segment.multiplier, 0);
}

// Polling the board's darts keeps the read-only feed open for the practice board.
async function refresh() {
  if (!idle || document.hidden) return;
  try {
    render(await api("/api/local/live"));
  } catch {
    // Play shows connection problems; the board keeps its last darts.
  }
}

document.addEventListener("oche:local-view", event => {
  const now = event.detail.view === "idle";
  $("local-practice").hidden = !now;
  if (now && !idle) {
    idle = true;
    refresh();
  }
  idle = now;
});
$("local-practice-svg").innerHTML = boardMarkup(WDF_RINGS);
setInterval(refresh, 1000);
