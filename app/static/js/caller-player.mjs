/* Plays the Caller's calls on a screen that shows the game, such as the TV, when the Caller's
   output is the browser. Browsers start sound only after someone touches the page, unless the
   kiosk allows autoplay (Chromium: --autoplay-policy=no-user-gesture-required): until then a
   button offers to turn the sound on, and any touch or key on the page does it too. */
import { tr } from "/static/js/i18n.mjs";
import { api } from "/static/js/client.mjs";

const CHECK_MS = 30000;
const LONGEST_CLIP_S = 12;

export function startCallerPlayer() {
  const AudioContextClass = window.AudioContext || window.webkitAudioContext;
  if (!AudioContextClass) return;
  const context = new AudioContextClass();
  let socket = null, queue = [], playing = false, source = null, generation = 0, wanted = false;

  const button = document.createElement("button");
  button.type = "button";
  button.className = "caller-unmute";
  button.hidden = true;
  button.textContent = `🔊 ${tr("Turn on the Caller's sound")}`;
  document.body.append(button);

  const unlock = () => context.resume().then(showButton, showButton);
  button.addEventListener("click", unlock);
  for (const type of ["pointerdown", "keydown"]) document.addEventListener(type, unlock, { passive: true });
  context.addEventListener("statechange", () => {
    showButton();
    play();
  });

  function showButton() {
    button.hidden = !wanted || context.state === "running";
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
          const response = await fetch(clip.url, { signal: AbortSignal.timeout(10000) });
          if (!response.ok) break;
          const buffer = await context.decodeAudioData(await response.arrayBuffer());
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
    if (socket || !wanted) return;
    const ws = new WebSocket(`${location.protocol === "https:" ? "wss:" : "ws:"}//${location.host}/caller/audio`);
    socket = ws;
    ws.onmessage = event => {
      const item = JSON.parse(event.data);
      if (item.type === "stop") return stop();
      if (item.type !== "play") return;
      // Calls queued while the sound is off would all play at once when it comes on.
      if (context.state !== "running") return;
      if (queue.length >= 16) queue.shift();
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
      wanted = Boolean(status.enabled && ["browser", "both"].includes(status.output));
    } catch {
      return;
    }
    showButton();
    if (wanted) connect();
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
