/* The kiosk card: whether a phone is organising, a way for the owner to end its session, and
   the name of the place the kiosk shows. */
import { tr } from "/static/js/i18n.mjs";
import { $, api, poll } from "/static/js/client.mjs";
import { bindLookForm } from "./look-form.mjs";

async function refresh() {
  try {
    const session = await api("/api/tv/session");
    const busy = session.organisers > 0;
    $("tv-session-state").textContent = busy ? tr("{0} organising", { 0: session.organisers }) : tr("Code {0}", { 0: session.code });
    $("tv-session-state").className = `badge ${busy ? "badge-green" : ""}`.trim();
    $("tv-session-end").hidden = !busy;
  } catch {
    $("tv-session-state").textContent = "";
  }
}

$("tv-session-end").addEventListener("click", async () => {
  if (!confirm(tr("End the session? The TV shows a new code for the next players."))) return;
  await api("/api/tv/session/end", "POST", {});
  refresh();
});
// The name saves while typing, so leaving the page right after typing keeps it.
let nameTimer;
async function saveName() {
  clearTimeout(nameTimer);
  try {
    const saved = await api("/api/tv/kiosk", "PUT", { name: $("tv-kiosk-name-input").value });
    if (document.activeElement !== $("tv-kiosk-name-input")) $("tv-kiosk-name-input").value = saved.name;
    $("tv-kiosk-name-status").textContent = tr("Saved. The TV changes in a few seconds.");
  } catch (cause) {
    $("tv-kiosk-name-status").textContent = cause.message;
  }
}
$("tv-kiosk-name-input").addEventListener("input", () => {
  clearTimeout(nameTimer);
  nameTimer = setTimeout(saveName, 600);
});
$("tv-kiosk-name-form").addEventListener("change", saveName);
$("tv-kiosk-name-form").addEventListener("submit", event => event.preventDefault());
$("tv-kiosk-matrix").addEventListener("change", async event => {
  event.stopPropagation();
  try {
    const saved = await api("/api/tv/kiosk/matrix", "PUT", { enabled: $("tv-kiosk-matrix").checked });
    $("tv-kiosk-matrix").checked = saved.matrix;
    $("tv-kiosk-name-status").textContent = tr("Saved. The TV changes in a few seconds.");
  } catch (cause) {
    $("tv-kiosk-name-status").textContent = cause.message;
  }
});
api("/api/tv/session").then(session => {
  $("tv-kiosk-name-input").value = session.name;
  $("tv-kiosk-matrix").checked = session.matrix !== false;
}).catch(() => {});
poll(refresh);
bindLookForm();
