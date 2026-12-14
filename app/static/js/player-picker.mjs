/* Player profiles in a roster: suggestions from the existing players, and a name that is
   already taken must be claimed ("it's me") or changed, so two people never share statistics. */
import { tr } from "./i18n.mjs";
import { api } from "./client.mjs";

let profiles = [];
const rows = new Set();

function datalist() {
  let list = document.getElementById("oche-player-profiles");
  if (!list) {
    list = document.createElement("datalist");
    list.id = "oche-player-profiles";
    document.body.append(list);
  }
  return list;
}

export async function loadProfiles() {
  try {
    profiles = (await api("/api/players")).players;
  } catch {
    profiles = [];
  }
  datalist().replaceChildren(...profiles.map(profile => new Option(profile.name)));
  for (const row of rows) row.update();
}

/** Link a roster row's name to a profile. guest() tells a generated name, which has no profile. */
export function attachPicker(row, input, guest = () => false) {
  input.setAttribute("list", "oche-player-profiles");
  const claim = document.createElement("button");
  claim.type = "button";
  claim.className = "player-claim";
  claim.hidden = true;
  input.after(claim);
  const match = () => profiles.find(profile => profile.name.toLocaleLowerCase() === input.value.trim().toLocaleLowerCase());
  const link = profile => { row.dataset.profile = profile.id; input.value = profile.name; update(); };
  function update(event) {
    const found = match();
    if (row.dataset.profile && found?.id !== row.dataset.profile) delete row.dataset.profile;
    // Picking a suggestion is choosing that player.
    if (found && !row.dataset.profile && event?.inputType === "insertReplacementText") return link(found);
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
  input.addEventListener("input", update);
  const entry = { update };
  rows.add(entry);
  new MutationObserver(() => { if (!row.isConnected) rows.delete(entry); }).observe(document.body, { childList: true, subtree: true });
  update();
  return entry;
}
