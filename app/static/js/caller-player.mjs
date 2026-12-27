/* Plays the Caller's calls on a screen that shows the game when the Caller's output is the
   browser. The TV plays them on its own: browsers start sound only after someone touches the
   page, unless the kiosk allows autoplay (Chromium: --autoplay-policy=no-user-gesture-required),
   so until then a button offers to turn the sound on, and any touch or key does it too.
   Elsewhere (optIn), a "Sound here" switch plays them on this browser, remembered on it. */
import { tr } from "/static/js/i18n.mjs";
import { api } from "/static/js/client.mjs";

const CHECK_MS = 30000;
const LONGEST_CLIP_S = 12;
const HERE = "oche-caller-here";
const KEPT_CLIPS = 300;
const EFFECTS = ["win", "bust", "miss"].map(name => `/static/sounds/${name}.wav`);

function remembered() {
  try {
    return localStorage.getItem(HERE) === "on";
  } catch {
    return false;
  }
}

export function startCallerPlayer({ optIn = false, mount = null } = {}) {
  const AudioContextClass = window.AudioContext || window.webkitAudioContext;
  if (!AudioContextClass) return;
  const context = new AudioContextClass();
  let socket = null, queue = [], playing = false, source = null, generation = 0, available = false;
  let here = !optIn || remembered();
  const wanted = () => available && here;
  // Decoded clips by URL, so a call plays without fetching and decoding it again.
  const clips = new Map();
  function load(url) {
    if (!clips.has(url)) {
      if (clips.size >= KEPT_CLIPS) clips.delete(clips.keys().next().value);
      clips.set(url, fetch(url, { signal: AbortSignal.timeout(10000) })
        .then(response => response.ok ? response.arrayBuffer() : Promise.reject(new Error(response.statusText)))
        .then(data => context.decodeAudioData(data))
        .catch(cause => { clips.delete(url); throw cause; }));
    }
    return clips.get(url);
  }

  const button = document.createElement("button");
  button.type = "button";
  button.className = optIn ? "badge caller-here" : "caller-unmute";
  button.hidden = true;
  // Among a page's own controls when it has a place for it, else floating in a corner.
  if (mount) {
    const item = document.createElement("li");
    item.className = "caller-here-item";
    item.append(button);
    mount.append(item);
  } else document.body.append(button);

  const unlock = () => context.resume().then(showButton, showButton);
  button.addEventListener("click", () => {
    // Switched on but still waiting for the browser: this click only lets the sound start.
    if (optIn && !(here && context.state !== "running")) {
      here = !here;
      try {
        localStorage.setItem(HERE, here ? "on" : "off");
      } catch {
        // Not remembered in a private window; it still works on this page.
      }
      follow();
    }
    unlock();
  });
  for (const type of ["pointerdown", "keydown"]) document.addEventListener(type, () => wanted() && unlock(), { passive: true });
  context.addEventListener("statechange", () => {
    showButton();
    play();
  });

  function showButton() {
    if (optIn) {
      button.hidden = !available;
      const on = here && context.state === "running";
      button.setAttribute("aria-pressed", String(on));
      button.textContent = `${on ? "🔊" : "🔇"} ${tr("Caller sound here")}`;
      button.title = on ? tr("The Caller plays on this browser. Click to stop.") : tr("Click to play the Caller on this browser.");
    } else {
      button.hidden = !wanted() || context.state === "running";
      button.textContent = `🔊 ${tr("Turn on the Caller's sound")}`;
    }
  }

  function stop() {
    generation++;
    queue = [];
    source?.stop();
    source = null;
  }

  async function play() {
    if (playing || context.state !== "running") return;
    playing = true;
    try {
      while (queue.length) {
        const item = queue.shift(), version = generation;
        for (const clip of item.clips) {
          if (version !== generation || item.expires_at * 1000 < Date.now()) break;
          const buffer = await load(clip.url);
          if (version !== generation) break;
          const node = context.createBufferSource(), gain = context.createGain();
          source = node;
          node.buffer = buffer;
          gain.gain.value = item.volume;
          node.connect(gain).connect(context.destination);
          await new Promise(resolve => {
            node.onended = resolve;
            node.start();
            node.stop(context.currentTime + Math.min(buffer.duration, LONGEST_CLIP_S));
          });
          if (source === node) source = null;
        }
      }
    } catch {
      stop();
    } finally {
      playing = false;
    }
  }

  function connect() {
    if (socket || !wanted()) return;
    const ws = new WebSocket(`${location.protocol === "https:" ? "wss:" : "ws:"}//${location.host}/caller/audio`);
    socket = ws;
    ws.onopen = () => EFFECTS.forEach(url => load(url).catch(() => {}));
    ws.onmessage = event => {
      const item = JSON.parse(event.data);
      if (item.type === "stop") return stop();
      if (item.type !== "play") return;
      // Calls queued while the sound is off would all play at once when it comes on.
      if (context.state !== "running") return;
      if (queue.length >= 16) queue.shift();
      // All of a call's clips start loading at once, not each after the one before.
      for (const clip of item.clips) load(clip.url).catch(() => {});
      queue.push(item);
      play();
    };
    ws.onclose = () => {
      if (socket !== ws) return;
      socket = null;
      stop();
      setTimeout(connect, 3000);
    };
  }

  async function check() {
    try {
      const status = await api("/api/caller/status");
      available = Boolean(status.enabled && ["browser", "both"].includes(status.output));
    } catch {
      return;
    }
    follow();
  }

  function follow() {
    showButton();
    if (wanted()) connect();
    else if (socket) {
      const old = socket;
      socket = null;
      stop();
      old.close();
    }
  }

  check();
  setInterval(check, CHECK_MS);
}
