/* Every page, the TV included, shows when the board computer is shutting down: the power
   button calls the shutdown URL, then the screens say so until the computer is off. */
import { tr } from "./i18n.mjs";

let shown = false;
let box = null;

function render(on) {
  if (on === shown) return;
  shown = on;
  if (!box) {
    box = document.createElement("div");
    box.className = "shutdown-notice";
    box.setAttribute("role", "alertdialog");
    box.setAttribute("aria-live", "assertive");
    const card = document.createElement("div");
    card.className = "shutdown-notice-card";
    const spinner = document.createElement("span");
    spinner.className = "shutdown-notice-spinner";
    spinner.setAttribute("aria-hidden", "true");
    const title = document.createElement("strong");
    title.textContent = tr("Shutting down…");
    const text = document.createElement("p");
    text.textContent = tr("The darts setup is turning off. Wait until the screens go dark before unplugging anything.");
    card.append(spinner, title, text);
    box.append(card);
    document.body.append(box);
  }
  box.hidden = !on;
}

async function refresh() {
  try {
    const response = await fetch("/api/notice", { cache: "no-store", signal: AbortSignal.timeout(3000) });
    if (response.ok) render((await response.json()).shutdown);
  } catch {
    // Once the computer is off nothing answers; the notice stays on screen.
  }
}

refresh();
setInterval(refresh, 3000);
