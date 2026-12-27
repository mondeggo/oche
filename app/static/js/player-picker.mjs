/* Player profiles in a roster: a list of the registered players opens under a name and narrows
   with each letter typed, so a regular picks their own profile instead of creating another;
   a name that is already taken must be claimed ("it's me") or changed, so two people never
   share statistics. */
import { tr } from "./i18n.mjs";
import { api } from "./client.mjs";

const SHOWN = 8;
let profiles = [];
const rows = new Set();

/* Lower case without accents, for matching what is typed: "joao" finds "João". */
const plain = text => text.normalize("NFKD").replace(/\p{M}/gu, "").toLocaleLowerCase().trim();

export async function loadProfiles() {
  try {
    profiles = (await api("/api/players")).players;
  } catch {
    profiles = [];
  }
  for (const row of rows) row.update();
}

/* The one list shown under the name being edited. */
let menu = null;
function list() {
  if (!menu) {
    menu = document.createElement("ul");
    menu.className = "player-menu";
    menu.id = "oche-player-menu";
    menu.setAttribute("role", "listbox");
    menu.hidden = true;
    // Clicking the list must not take the focus from the name first.
    menu.addEventListener("pointerdown", event => event.preventDefault());
    document.body.append(menu);
  }
  return menu;
}

/** Link a roster row's name to a profile. guest() tells a generated name, which has no profile. */
export function attachPicker(row, input, guest = () => false) {
  input.setAttribute("autocomplete", "off");
  input.setAttribute("role", "combobox");
  input.setAttribute("aria-autocomplete", "list");
  input.setAttribute("aria-expanded", "false");
  input.setAttribute("aria-controls", "oche-player-menu");
  const claim = document.createElement("button");
  claim.type = "button";
  claim.className = "player-claim";
  claim.hidden = true;
  input.after(claim);
  let options = [], active = -1;
  const match = () => profiles.find(profile => plain(profile.name) === plain(input.value));
  const link = profile => { row.dataset.profile = profile.id; input.value = profile.name; update(); close(); };

  /* Players already in another row of the roster are not offered again. */
  function taken() {
    return new Set([...document.querySelectorAll("[data-profile]")]
      .filter(other => other !== row).map(other => other.dataset.profile));
  }

  function choices() {
    const typed = plain(input.value), used = taken();
    const free = profiles.filter(profile => !used.has(profile.id) && profile.id !== row.dataset.profile);
    if (!typed) return free.slice(0, SHOWN);
    const starts = free.filter(profile => plain(profile.name).startsWith(typed));
    const within = free.filter(profile => !starts.includes(profile) && plain(profile.name).includes(typed));
    return [...starts, ...within].slice(0, SHOWN);
  }

  function open() {
    if (guest() || input.disabled || input.readOnly) return close();
    options = choices();
    const menu = list();
    if (!options.length) return close();
    active = Math.min(active, options.length - 1);
    menu.replaceChildren(...options.map((profile, index) => {
      const item = document.createElement("li");
      item.setAttribute("role", "option");
      item.id = `oche-player-option-${index}`;
      item.setAttribute("aria-selected", String(index === active));
      item.textContent = profile.name;
      item.addEventListener("click", () => link(profile));
      return item;
    }));
    const box = input.getBoundingClientRect();
    menu.style.left = `${box.left}px`;
    menu.style.top = `${box.bottom + 4}px`;
    menu.style.minWidth = `${box.width}px`;
    menu.dataset.owner = row.dataset.slot || "";
    menu.hidden = false;
    menu.owner = input;
    input.setAttribute("aria-expanded", "true");
    if (active >= 0) input.setAttribute("aria-activedescendant", `oche-player-option-${active}`);
    else input.removeAttribute("aria-activedescendant");
  }

  function close() {
    if (menu && menu.owner === input) {
      menu.hidden = true;
      menu.owner = null;
    }
    active = -1;
    input.setAttribute("aria-expanded", "false");
    input.removeAttribute("aria-activedescendant");
  }

  function update() {
    const found = match();
    if (row.dataset.profile && found?.id !== row.dataset.profile) delete row.dataset.profile;
    const linked = Boolean(row.dataset.profile), taken = Boolean(found) && !linked && !guest();
    claim.hidden = !linked && !taken;
    claim.disabled = linked;
    claim.dataset.state = linked ? "linked" : "taken";
    claim.textContent = linked ? tr("✓ Profile") : tr("Taken — it's me");
    claim.title = linked ? tr("Statistics go to this player's profile.")
      : tr("This name belongs to a player. Tap if it is you, or change the name.");
    input.setAttribute("aria-invalid", String(taken));
  }

  claim.addEventListener("click", () => { const found = match(); if (found) link(found); });
  input.addEventListener("input", () => { active = -1; update(); open(); });
  input.addEventListener("focus", open);
  input.addEventListener("blur", close);
  input.addEventListener("keydown", event => {
    const shown = menu && menu.owner === input && !menu.hidden;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      if (!shown) return open();
      event.preventDefault();
      active = (active + (event.key === "ArrowDown" ? 1 : -1) + options.length + 1) % (options.length + 1);
      if (active === options.length) active = -1;
      open();
    } else if (event.key === "Enter" && shown && active >= 0) {
      event.preventDefault();
      link(options[active]);
    } else if (event.key === "Escape" && shown) {
      event.preventDefault();
      close();
    }
  });
  const entry = { update };
  rows.add(entry);
  new MutationObserver(() => {
    if (!row.isConnected) {
      rows.delete(entry);
      close();
    }
  }).observe(document.body, { childList: true, subtree: true });
  update();
  return entry;
}

// The list follows its name when the page scrolls or resizes, and closes when it scrolls away.
for (const type of ["scroll", "resize"]) {
  addEventListener(type, () => {
    if (!menu || menu.hidden || !menu.owner) return;
    const box = menu.owner.getBoundingClientRect();
    if (box.bottom < 0 || box.top > innerHeight) menu.owner.blur();
    else {
      menu.style.left = `${box.left}px`;
      menu.style.top = `${box.bottom + 4}px`;
    }
  }, { passive: true, capture: true });
}
