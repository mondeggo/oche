/* Settings › Access PIN: set, change or remove the PIN. This device stays signed in. */
import { tr } from "./i18n.mjs";
import { $, api } from "./client.mjs";

function render(enabled) {
  $("access-state").textContent = tr(enabled ? "On" : "Off");
  $("access-state").className = `badge ${enabled ? "badge-green" : ""}`.trim();
  $("access-remove").hidden = !enabled;
}

async function run(work, message) {
  $("access-status").textContent = "";
  try {
    render((await work()).enabled);
    $("access-status").textContent = tr(message);
    $("access-new-pin").value = "";
  } catch (cause) {
    $("access-status").textContent = cause.message;
  }
}

$("access-form").addEventListener("submit", event => {
  event.preventDefault();
  run(() => api("/api/access", "PUT", { pin: $("access-new-pin").value }),
    "PIN saved. Other devices need it once; this one stays signed in.");
});
$("access-remove").addEventListener("click", () => {
  if (confirm(tr("Remove the PIN? Every device on your network can open Oche's settings again.")))
    run(() => api("/api/access", "DELETE"), "PIN removed.");
});
api("/api/access").then(result => render(result.enabled)).catch(() => {});
