/* Big moments on the TV: a 180, a ton, a bust, a visit without a point, a won leg.
   Each plays once, when its visit ends; the look's Scenes switch turns them off. */
import { tr } from "/static/js/i18n.mjs";
import { $ } from "/static/js/client.mjs";
import { look } from "./look.js";

const SECONDS = 2.8;
// A few lines per moment; one is picked at random so the evening does not repeat itself.
const MOMENTS = {
  leg: { emoji: "🏆", title: () => tr("GAME SHOT"), lines: () => [tr("{0} wins the leg!", { 0: momentName })] },
  max: { emoji: "🔥", title: () => "180", lines: () => [tr("Maximum!"), tr("The perfect visit!"), tr("Three in the treble twenty!")] },
  ton40: { emoji: "🎯", title: points => String(points), lines: () => [tr("Ton-forty!"), tr("Big scoring!")] },
  ton: { emoji: "💯", title: points => String(points), lines: () => [tr("Ton-plus!"), tr("Nice visit!")] },
  bust: { emoji: "💥", title: () => tr("BUST"), lines: () => [tr("Too much!"), tr("So close…"), tr("Back to where you were.")] },
  zero: { emoji: "😬", title: () => "0", lines: () => [tr("Oops!"), tr("Wrong board?"), tr("The wall says thanks.")] },
  bull: { emoji: "🤯", title: () => tr("BULL"), lines: () => [tr("Right in the middle!"), tr("Bullseye!")] },
};
let momentName = "";
let seen = null;
let timer = null;

function moment(state, turn) {
  const frame = state.frame;
  if (frame.gameWinner >= 0 && frame.winner < 0) return "leg";
  if (turn.busted) return "bust";
  if (turn.points === 180) return "max";
  if (state.options.mode !== "x01") return null;
  if (turn.points >= 140) return "ton40";
  if (turn.points >= 100) return "ton";
  if (turn.throws.length === 3 && turn.points === 0) return "zero";
  if (turn.throws.some(dart => dart.segment.number === 25 && dart.segment.multiplier === 2)) return "bull";
  return null;
}

function play(name, turn, frame) {
  const scene = MOMENTS[name];
  const player = frame.players.find(item => item.id === turn.playerId);
  momentName = player?.name || "";
  const lines = scene.lines();
  // Animated Noto emoji (CC BY 4.0, see moments/README.md); the plain emoji if it cannot load.
  const image = $("tv-scene-image");
  image.hidden = false;
  $("tv-scene-emoji").hidden = true;
  image.onerror = () => { image.hidden = true; $("tv-scene-emoji").hidden = false; };
  image.src = `/static/integrations/tv/moments/${name}.webp`;
  $("tv-scene-emoji").textContent = scene.emoji;
  $("tv-scene-title").textContent = scene.title(turn.points);
  $("tv-scene-caption").textContent = name === "leg" ? lines[0] : `${momentName} · ${lines[Math.floor(Math.random() * lines.length)]}`;
  const box = $("tv-scene");
  box.dataset.moment = name;
  box.hidden = false;
  // Restart the animation when moments follow each other closely.
  box.classList.remove("tv-scene-play");
  void box.offsetWidth;
  box.classList.add("tv-scene-play");
  clearTimeout(timer);
  timer = setTimeout(() => { box.hidden = true; }, SECONDS * 1000);
}

document.addEventListener("oche:local-render", event => {
  const state = event.detail;
  const frame = state?.active ? state.frame : null;
  if (!frame) return;
  const finished = frame.turns.filter(turn => turn.finishedAt).map(turn => turn.id);
  // Moments from before this page opened are not replayed.
  if (seen === null) { seen = new Set(finished); return; }
  const turn = frame.turns[0];
  if (!turn?.finishedAt || seen.has(turn.id)) return;
  seen.add(turn.id);
  const name = look.scenes ? moment(state, turn) : null;
  if (name) play(name, turn, frame);
});
