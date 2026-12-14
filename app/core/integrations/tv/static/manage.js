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
$("tv-kiosk-name-form").addEventListener("change", async () => {
  try {
    const saved = await api("/api/tv/kiosk", "PUT", { name: $("tv-kiosk-name-input").value });
    $("tv-kiosk-name-input").value = saved.name;
    $("tv-kiosk-name-status").textContent = tr("Saved. The TV changes in a few seconds.");
  } catch (cause) {
    $("tv-kiosk-name-status").textContent = cause.message;
  }
});
$("tv-kiosk-name-form").addEventListener("submit", event => event.preventDefault());
api("/api/tv/session").then(session => { $("tv-kiosk-name-input").value = session.name; }).catch(() => {});
poll(refresh);
bindLookForm();
