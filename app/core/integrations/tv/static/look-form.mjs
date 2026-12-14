/* Saves the TV's look as soon as a choice changes; the TV picks it up within seconds. */
import { tr } from "/static/js/i18n.mjs";
import { $, api } from "/static/js/client.mjs";

const fields = { theme: "tv-look-theme", board: "tv-look-board", heatmap: "tv-look-heatmap", scenes: "tv-look-scenes" };

function show(look) {
  for (const [key, id] of Object.entries(fields)) {
    if ($(id).type === "checkbox") $(id).checked = look[key];
    else $(id).value = look[key];
  }
}

export async function bindLookForm() {
  if (!$("tv-look-form")) return;
  try { show(await api("/api/tv/look")); } catch { /* The form keeps its defaults. */ }
  $("tv-look-form").addEventListener("change", async () => {
    const look = Object.fromEntries(Object.entries(fields).map(([key, id]) =>
      [key, $(id).type === "checkbox" ? $(id).checked : $(id).value]));
    try {
      show(await api("/api/tv/look", "PUT", look));
      $("tv-look-status").textContent = tr("Saved. The TV changes in a few seconds.");
    } catch (cause) {
      $("tv-look-status").textContent = cause.message;
    }
  });
}
