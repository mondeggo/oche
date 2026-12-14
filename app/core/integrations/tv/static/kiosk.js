/* The kiosk between games: a code to scan, or who is organising once a phone has joined. */
import { $, api } from "/static/js/client.mjs";
import { drawQr } from "./qr.mjs";

let idle = false;

async function refresh() {
  if (!idle || document.hidden) return;
  try {
    render(await api("/api/tv/session"));
  } catch {
    // Keep the last code; Play shows connection problems.
  }
}

function render(session) {
  $("tv-kiosk-name").textContent = session.name || "";
  $("tv-kiosk-name").hidden = !session.name;
  const open = Boolean(session.code);
  $("tv-kiosk-open").hidden = !open;
  $("tv-kiosk-busy").hidden = open;
  if (!open) return;
  drawQr($("tv-kiosk-qr"), session.join_url);
  $("tv-kiosk-address").textContent = session.join_page.replace(/^https?:\/\//, "");
  $("tv-kiosk-code").textContent = session.code;
}

document.addEventListener("oche:local-view", event => {
  const now = event.detail.view === "idle";
  $("tv-kiosk").hidden = !now;
  if (now && !idle) {
    idle = true;
    refresh();
  }
  idle = now;
});
setInterval(refresh, 2000);
