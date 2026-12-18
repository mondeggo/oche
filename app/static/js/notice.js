/* Every page, the TV included, shows what the physical buttons do: the power button's
   shutdown notice until the computer is off, and the game button's short messages, such as
   the question to hold the button to confirm a restart. */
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

/* The game button's messages: a question with a draining bar, or a short confirmation. */
const MESSAGES = {
  confirm_restart: () => [tr("Restart the game?"), tr("Hold the button for 4 seconds to confirm.")],
  restarted: () => [tr("Game restarted"), tr("Same players, same settings. Good darts!")],
  ended: () => [tr("Game ended"), tr("Choose the next game.")],
  quick_players: () => [tr("Quick game"), tr("501 for two players. Player 1 throws first.")],
  quick_bot: () => [tr("Quick game"), tr("501 against the bot. You throw first.")],
};
let toast = null, shownMessage = "";
function message(value) {
  const id = value ? value.id : "";
  if (id === shownMessage) return;
  shownMessage = id;
  if (!toast) {
    toast = document.createElement("div");
    toast.setAttribute("role", "status");
    toast.setAttribute("aria-live", "polite");
    document.body.append(toast);
  }
  toast.hidden = !value || !MESSAGES[value.kind];
  if (toast.hidden) return;
  const [title, text] = MESSAGES[value.kind]();
  toast.className = `button-notice${value.kind === "confirm_restart" ? " button-notice-ask" : ""}`;
  const strong = document.createElement("strong"), line = document.createElement("p");
  strong.textContent = title; line.textContent = text;
  toast.replaceChildren(strong, line);
  if (value.kind === "confirm_restart") {
    // The bar drains while the question waits for the long press.
    const bar = document.createElement("span");
    bar.className = "button-notice-bar";
    bar.style.animationDuration = `${value.remaining}s`;
    toast.append(bar);
  }
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { toast.hidden = true; }, value.remaining * 1000);
}

async function refresh() {
  try {
    const response = await fetch("/api/notice", { cache: "no-store", signal: AbortSignal.timeout(3000) });
    if (!response.ok) return;
    const state = await response.json();
    render(state.shutdown);
    message(state.message);
  } catch {
    // Once the computer is off nothing answers; the notice stays on screen.
  }
}

refresh();
setInterval(refresh, 1500);
