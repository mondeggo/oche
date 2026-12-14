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

/* Settings › Power button: the secret shutdown address, to copy into the button's firmware. */
async function showButton(method = "GET") {
  try {
    const urls = await api("/api/shutdown-button", method, method === "POST" ? {} : undefined);
    $("shutdown-url").textContent = urls.url;
    $("game-button-url").textContent = `${urls.game_url}short`;
  } catch (cause) {
    $("shutdown-status").textContent = cause.message;
  }
}
$("shutdown-copy").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(`${$("game-button-url").textContent}\n${$("shutdown-url").textContent}`);
    $("shutdown-status").textContent = tr("Address copied.");
  } catch {
    $("shutdown-status").textContent = tr("Select and copy the address above.");
  }
});
$("shutdown-renew").addEventListener("click", async () => {
  if (!confirm(tr("Make a new secret token? The old addresses stop working, so update the buttons too."))) return;
  await showButton("POST");
  $("shutdown-status").textContent = tr("New addresses ready. Update the buttons' firmware.");
});
showButton();
