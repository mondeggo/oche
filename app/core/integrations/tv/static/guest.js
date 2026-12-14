/* The organiser's phone: invite a co-organiser, end the session, and notice when it ends. */
import { tr } from "/static/js/i18n.mjs";
import { $, api } from "/static/js/client.mjs";
import { drawQr } from "./qr.mjs";
import { bindLookForm } from "./look-form.mjs";

let ended = false;

function end() {
  if (ended) return;
  ended = true;
  for (const dialog of document.querySelectorAll("dialog[open]")) dialog.close();
  for (const element of $("game-page").children) if (element.id !== "tv-guest-ended") element.inert = true;
  $("tv-guest-ended").hidden = false;
}

async function refresh() {
  if (ended || document.hidden) return;
  try {
    const session = await api("/api/tv/session");
    if (session.role !== "organiser") end();
    return session;
  } catch {
    return null;
  }
}

$("tv-guest-invite").addEventListener("click", async () => {
  const session = await refresh();
  if (!session?.invite_url) return;
  drawQr($("tv-guest-qr"), session.invite_url);
  $("tv-guest-dialog").showModal();
});
$("tv-guest-end").addEventListener("click", async () => {
  if (!confirm(tr("End the session? The TV shows a new code for the next players."))) return;
  try {
    await api("/api/tv/session/end", "POST", {});
  } finally {
    end();
  }
});
setInterval(refresh, 5000);
document.addEventListener("visibilitychange", refresh);
$("tv-guest-look").addEventListener("click", () => $("tv-guest-look-dialog").showModal());
$("tv-guest-look-dialog").querySelector("[data-close]").addEventListener("click", () => $("tv-guest-look-dialog").close());
bindLookForm();
