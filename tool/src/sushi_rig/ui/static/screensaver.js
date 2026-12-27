// The visualiser as a screensaver (#176): the DOM and the timing. After
// `idle` seconds with no pointer, touch or key on the page, while a rig is
// running and the window is wide enough, a visualisation fills the window
// and moves with the guitar; any input puts the page back, and that input
// reaches nothing under it. Its settings are a line at the foot of the page,
// kept in this browser.
//
// Loaded beside app.js and apart from it: app.js only tells it, after each
// poll, whether a rig is running (the "sushi-rig:health" event), and after
// each pw-top sample how many xruns the rig has had (the "sushi-rig:xruns"
// event). The drawing (visualiser.js and butterchurn) is loaded the first
// time it starts. The decisions are rig.js's.
//
// While the agent brings a rig up (#230: a restart's or a switch's
// silence, or a Start; `R.visualiserRestarting`), it shows at once, if it
// is on and can run here, and hears nothing: it draws its look on silence.
// The rig's output is silent then by definition, and the guitar's input
// may go and come back as the interface is let go and wired again, so no
// capture is opened, no tap asked for, and nothing is added to the graph
// the start is wiring. One that was showing and listening lets its input
// go and draws on. When the command ends, however it ended, the desk comes
// back at once, so a failure is shown on it, never hidden; and after
// `R.VISUALISER.restartMax` seconds whatever happens, so a hang is not
// either. Any input brings the desk back as ever, and it does not show
// again for that start.
//
// The desk (#desk) hides the foot line and shows the same settings in its
// panel's Help (the plan's pull request 12, its third part). After each
// draw of the line this says what it holds (the "sushi-rig:visualiser"
// event: `{settings, devices, note, phase, why}`, `why` the gate's reason
// it cannot start, or null: the Load plate's key reads it), and a change there comes back
// as "sushi-rig:visualiser-set" (`{update}`, `{show: true}` or `{inputs:
// true}`), made by the same functions as the line's own, so the one
// setting, kept once, shows on both.

import * as R from "./rig.js";
import * as T from "./visualiser-tap.js";

const KEY = "sushi-rig.visualiser";
// Checked this often whether the page has been left long enough.
const CHECK_MS = 500;
// After the press that put the page back, nothing under the visualiser is
// given anything until no button or key is held and this long has passed
// with no press: the press's own release and click land on the visualiser.
const QUIET_MS = 350;
// And never longer than this after it went, whatever is held: a key whose
// release went to another window (Alt+Tab, Ctrl+T, Super) is never seen to
// come up, and the invisible visualiser would otherwise take every click
// until a reload (found in review).
const CLOSING_MAX_MS = 1500;

function readSettings() {
  try { return R.visualiserSettings(localStorage.getItem(KEY)); } catch { return R.visualiserSettings(null); }
}
function writeSettings(s) {
  try { localStorage.setItem(KEY, JSON.stringify(s)); } catch { /* kept until a reload */ }
}

const reduced = matchMedia("(prefers-reduced-motion: reduce)");

const state = {
  settings: readSettings(),
  running: false,          // a rig, as the page's last poll said
  last: performance.now(), // the last input
  pointer: null,           // where the pointer last was, for R.pointerMoved
  phase: "off",            // off | starting | shown | closing
  held: new Set(),         // buttons and keys down while it is shown or closing
  quietTimer: null,
  closingSince: null,      // when it last went, for CLOSING_MAX_MS
  probe: null,             // {webgl, renderer}, once asked
  permission: null,        // the microphone's permission state, once asked
  roles: null,             // GET /machine/roles's roles, once answered
  session: null,           // visualiser.js's, once made
  loaded: false,
  why: null,
  pick: null,
  error: null,
  generation: 0,           // a start is abandoned when this moves on
  due: 0,                  // how often the timer found the page left long enough: for the tests
  attempts: 0,             // how often the gate was asked because it was due: for the tests
  xruns: null,             // the last sample's {count, run}, from app.js
  base: null,              // that, when the capture was opened: {count, run}
  tripped: null,           // why it stopped itself, until reloaded or switched on again
  broken: null,            // why it cannot be made here, the same
  lost: 0,                 // WebGL contexts the browser took away
  reopened: 0,             // inputs heard again after one ended: for the tests
  kept: null,              // the last frame drawn before it went: {canvas, at (Date.now)}, for a cover (#228)
  covers: 0,               // frames given for a cover: for the tests
  restarting: false,       // the agent is bringing a rig up (#230), as the last poll said
  restartSince: null,      // when that began (ms)
  restartLeft: false,      // the player put the desk back during it: not shown again for it
  cause: null,             // why it is up: "idle", "now" (Show now) or "restart"
  restartShows: 0,         // how often it was shown for one: for the tests
};

// ---------------------------------------------------------------- what the page is

// WebGL 2 and its renderer's name, asked once, on a canvas of its own that
// is let go at once.
function probe() {
  if (state.probe) return state.probe;
  let gl = null;
  try { gl = document.createElement("canvas").getContext("webgl2"); } catch { gl = null; }
  if (!gl) return (state.probe = { webgl: false, renderer: null });
  const info = gl.getExtension("WEBGL_debug_renderer_info");
  const renderer = String(gl.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER));
  const lose = gl.getExtension("WEBGL_lose_context");
  if (lose) lose.loseContext();
  return (state.probe = { webgl: true, renderer });
}

async function permission() {
  if (state.permission) return state.permission;
  try {
    const status = await navigator.permissions.query({ name: "microphone" });
    state.permission = status.state;
    // Allowed or refused later, in the browser's site settings: the reason,
    // and so the key's fading, is read again (#333's review).
    status.onchange = () => { state.permission = status.state; refreshWhy(); };
  } catch {
    state.permission = "unknown";
  }
  return state.permission;
}

// The gate as it stands. `full` asks WebGL and the permission too: when it
// would start, and on a page wide enough for it with it on (`refreshWhy`).
async function gate(full, restart = false) {
  const p = full ? probe() : state.probe || {};
  return (restart ? R.visualiserRestartGate : R.visualiserGate)({
    on: state.settings.on, stopped: state.tripped || state.broken, reducedMotion: reduced.matches,
    running: state.running, width: window.innerWidth, secure: window.isSecureContext,
    media: !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia),
    webgl: p.webgl, renderer: p.renderer,
    permission: full ? await permission() : state.permission,
  });
}

async function guitar() {
  if (!state.roles) {
    try {
      const response = await fetch("/machine/roles");
      const body = await response.json();
      if (response.ok && body && Array.isArray(body.roles)) state.roles = body.roles;
    } catch { /* no machine file to read: the browser's choice, said on the line */ }
  }
  return R.guitarInput(state.roles);
}

// ---------------------------------------------------------------- the visualiser

// The seed of the looks' order and variations, for the browser tests only,
// which set `window.sushiRigVisualiserSeed` before the page loads; otherwise
// none, and the session picks its own.
function testSeed() {
  const seed = window.sushiRigVisualiserSeed;
  return Number.isInteger(seed) ? seed : undefined;
}

const overlay = document.createElement("div");
overlay.className = "visualiser";
overlay.hidden = true;
overlay.setAttribute("aria-hidden", "true");
let canvas = document.createElement("canvas");
const hint = document.createElement("p");
hint.className = "visualiser-hint";
hint.textContent = "Touch, move or press a key to come back";
overlay.append(canvas, hint);

// A new canvas for butterchurn in place of the one it had, whose WebGL
// context is lost or given back.
function freshCanvas() {
  const fresh = document.createElement("canvas");
  canvas.replaceWith(fresh);
  canvas = fresh;
}

// The browser took the drawing away (the WebGL context of butterchurn's
// canvas, or the 2D one of the equaliser looks', lost: `kind` says which):
// the session has disposed of itself, whichever look was showing. The
// next start makes another on a fresh canvas, after another idle spell, as
// after any failure (so what happened stays on the line meanwhile: it used
// to start again within half a second, the error cleared before anyone
// could read it, and a test caught it so in CI); a second loss in the
// page's life leaves it off until a reload.
function lostContext(kind = "WebGL") {
  state.session = null;
  state.lost += 1;
  state.last = performance.now();
  freshCanvas();
  if (state.lost >= 2) {
    state.broken = `Off: the browser took the visualiser's graphics away twice (${kind} context lost). Reload the page to try again.`;
  } else {
    state.error = `The browser took the visualiser's graphics away (${kind} context lost): it starts afresh next time.`;
  }
  close(true);
  refreshWhy();
}

// Hear the input and draw, for start, for a tab shown again and for an input
// that ended. The rig's output is asked of the agent first (visualiser-tap.js),
// and given back if it is not what was chosen. False if the visualiser went
// meanwhile (the stream and the tap are let go then).
async function listenAndRun(V, generation) {
  const output = R.visualiserWantsTap(state.settings, T.offeredLabel()) ? await T.acquire() : null;
  // Gone while the agent answered: the close that moved the generation on
  // gave the tap back (a later start may hold it now). Hidden: a hidden tab
  // hears nothing, so the tap is given back here (shown again, it asks again).
  if (generation !== state.generation) return false;
  if (document.hidden) { T.release(); return false; }
  // A rig began to be brought up while the agent answered: the tap goes
  // with it, and the showing draws on silence (#333's review).
  if (state.restarting) { T.release(); return unheard(generation); }
  const opened = await V.listen(state.settings, await guitar(), output);
  if (opened.pick.how !== "output") T.release();
  if (generation !== state.generation || !state.session || document.hidden || state.restarting) {
    for (const t of opened.stream.getTracks()) t.stop();
    if (generation === state.generation) T.release();
    // Begun while the input opened: none is attached, as above.
    if (generation === state.generation && state.session && !document.hidden && state.restarting) return unheard(generation);
    return false;
  }
  // An input that goes while it is heard (the tap stopped, the interface
  // unplugged) ends its track: choose again and hear that, not silence.
  for (const t of opened.stream.getAudioTracks()) t.addEventListener("ended", () => reheard(generation), { once: true });
  state.pick = opened.pick;
  state.permission = "granted";
  state.session.attach(opened);
  state.base = state.xruns;
  await state.session.run();
  return generation === state.generation;
}

// A showing begun to hear, while a rig is brought up: drawn on silence.
async function unheard(generation) {
  state.pick = null;
  if (state.session) await state.session.run();
  return generation === state.generation;
}

function reheard(generation) {
  if (generation !== state.generation || state.phase !== "shown" || document.hidden || !state.session) return;
  // A rig being brought up: the input went with it, and none is opened then.
  if (state.restarting) return;
  state.reopened += 1;
  import("./visualiser.js").then((V) => listenAndRun(V, generation)).catch((error) => {
    state.error = `The visualiser lost its input and could not hear another: ${error && error.message || error}`;
    close(true);
  });
}

// `cause`: "idle" (the page left long enough), "now" (Show now) or
// "restart" (a rig being brought up, which hears nothing).
async function start(now = false, cause = now ? "now" : "idle") {
  if (state.phase !== "off") return;
  const restart = cause === "restart";
  const g = await gate(true, restart);
  if (!restart) state.why = g.why;
  if (state.phase !== "off") return;
  if (restart && !(state.restarting && !state.restartLeft)) return;
  if (!now && !restart && !R.idleDue(state.last, performance.now(), state.settings.idle)) { drawSettings(); return; }
  if (!restart) state.attempts += 1;
  if (!g.ok) {
    drawSettings();
    // Asked for now (Show now, the desk's key) and refused: said on the
    // desk's line at the first press, not left to the key's fading.
    if (cause === "now") document.dispatchEvent(new CustomEvent("sushi-rig:visualiser-refused", { detail: { why: g.why } }));
    return;
  }
  const generation = ++state.generation;
  state.cause = cause;
  if (restart) state.restartShows += 1;
  state.phase = "starting";
  state.error = null;
  catchAll(true);
  if (!document.body.contains(overlay)) document.body.append(overlay);
  overlay.hidden = false;
  overlay.classList.remove("closing");
  overlay.classList.add("showing");
  try {
    const V = await import("./visualiser.js");
    state.loaded = true;
    if (generation !== state.generation) return;
    if (!state.session) state.session = await V.create(canvas, lostContext, { seed: testSeed() });
    if (generation !== state.generation) return;
    state.session.resize(window.innerWidth, window.innerHeight);
    state.session.choose(state.settings.look);
    state.phase = "shown";
    if (state.restarting) {
      // Hears nothing while a rig is brought up (above): draws on silence.
      if (!document.hidden) await state.session.run();
      if (generation !== state.generation) return;
    } else if (!document.hidden && !(await listenAndRun(V, generation))) return;
    requestAnimationFrame(() => { if (generation === state.generation) overlay.classList.add("in"); });
  } catch (error) {
    // Said on the line, and not tried again until the page has been left
    // for another idle spell: a refused permission is not asked for every
    // half second. One that cannot be made here at all is not tried again
    // until a reload or Visualiser is switched off and on again.
    state.error = `The visualiser could not start: ${error && error.name ? `${error.name}: ` : ""}${error && error.message || error}`;
    if (error && error.name === "NotAllowedError") state.permission = "denied";
    if (error && error.hard) {
      state.broken = `Off: ${error.message}. Reload the page, or switch Visualiser off and on again in Help, to try again.`;
      state.error = null;
      // Its WebGL context, if it got one, was given back: the next try needs
      // a canvas that can have another.
      freshCanvas();
    }
    state.last = performance.now();
    await close(true);
    refreshWhy();
  }
  drawSettings();
}

// ---------------------------------------------------------------- a take's cover (#228)
// When a take stops, app.js asks for a frame ("sushi-rig:cover", `{since,
// reply}`). The visualiser drawing now gives the frame it draws. Gone (the
// player came back to the page, most often to press Stop, which is a press
// the visualiser itself takes), it gives the last frame it drew before it
// went, if that was during the take (`since`, by Date.now). Nothing is drawn
// for it that was not already on the screen: a visualiser that did not show
// during the take, or is switched off, gives none, and there is no cover.
// Only a frame drawn as it heard the input is one: a showing for a rig being
// brought up (#230) draws on silence, after the take that the restart
// finished, so it gives none, and one that was listening as the restart
// began keeps its frame from then (the "sushi-rig:health" handler).

function drawing() {
  return state.phase === "shown" && !!state.session && state.session.stats().drawing;
}

// Drawing what it hears: not a rig being brought up, nor a showing for one.
function hearing() {
  return drawing() && !state.restarting && state.cause !== "restart" && state.session.stats().listening;
}

// The frame showing, kept as the visualiser goes (a close, a tab hidden, a
// restart beginning).
function keepFrame() {
  if (!hearing()) return;
  try {
    const canvas = state.session.snapshot(R.COVER_SIDE);
    if (canvas) state.kept = { canvas, at: Date.now() };
  } catch { /* no frame to keep: no cover from it */ }
}

function coverFrame(since) {
  if (!state.settings.on) return null;
  if (hearing()) {
    try {
      const canvas = state.session.snapshot(R.COVER_SIDE);
      if (canvas) return canvas;
    } catch { /* the kept one, if any */ }
  }
  const kept = state.kept;
  return kept && Number.isFinite(since) && kept.at >= since ? kept.canvas : null;
}

document.addEventListener("sushi-rig:cover", (event) => {
  const d = event.detail || {};
  if (typeof d.reply !== "function") return;
  const frame = coverFrame(d.since);
  if (frame) state.covers += 1;
  d.reply(frame);
});

// Put the page back. `atOnce`: no press to wait out.
async function close(atOnce = false) {
  keepFrame();
  state.generation += 1;
  if (state.phase === "off") return;
  // Put away during a start: not shown again for it.
  if (state.restarting) state.restartLeft = true;
  if (state.phase !== "closing") state.closingSince = performance.now();
  state.phase = "closing";
  overlay.classList.remove("in", "showing");
  overlay.classList.add("closing");
  if (atOnce) finish(); else quiet();
  T.release();
  if (state.session) await state.session.stop();
}

function finish() {
  clearTimeout(state.quietTimer);
  state.quietTimer = null;
  if (state.phase !== "closing") return;
  overlay.hidden = true;
  overlay.classList.remove("closing");
  state.phase = "off";
  state.cause = null;
  state.held.clear();
  state.closingSince = null;
  catchAll(false);
  drawSettings();
}

function quiet() {
  clearTimeout(state.quietTimer);
  state.quietTimer = setTimeout(() => {
    const ceiling = state.closingSince != null && performance.now() - state.closingSince >= CLOSING_MAX_MS - QUIET_MS;
    if (state.held.size === 0 || ceiling) finish(); else quiet();
  }, QUIET_MS);
}

// ---------------------------------------------------------------- input

const PRESSES = ["pointerdown", "mousedown", "touchstart", "keydown"];
const RELEASES = ["pointerup", "pointercancel", "mouseup", "touchend", "touchcancel", "keyup", "lostpointercapture"];
const AFTER = ["click", "dblclick", "auxclick", "contextmenu", "keypress", "wheel", "pointermove", "mousemove", "touchmove"];
const ACTIVITY = ["pointerdown", "pointermove", "keydown", "wheel", "touchstart"];

function swallow(event) {
  if (event.cancelable) event.preventDefault();
  event.stopImmediatePropagation();
}

function heldKey(event) {
  if (event.type.startsWith("key")) return `key:${event.code || event.key}`;
  return "pointer";
}

// A move to where the pointer already was is not input (R.pointerMoved).
// Asked once an event: both listeners below see a move, and the second to
// ask would find the pointer already there.
let lastAsked = { event: null, moved: false };
function moved(event) {
  if (event.type !== "pointermove" && event.type !== "mousemove") return true;
  if (event === lastAsked.event) return lastAsked.moved;
  const at = { x: event.screenX, y: event.screenY };
  const yes = R.pointerMoved(state.pointer, at);
  state.pointer = at;
  lastAsked = { event, moved: yes };
  return yes;
}

// Always listening, and passive, so scrolling and touch are never held up:
// only when the page was last touched.
function activity(event) {
  if (moved(event)) state.last = performance.now();
}
for (const type of ACTIVITY) window.addEventListener(type, activity, { capture: true, passive: true });

// While the visualiser is up (starting, shown or closing): everything, so
// nothing under it is given anything, and the first input of all puts the
// page back. Added only then, since a listener that can cancel a touch or a
// wheel makes the browser wait on the page before scrolling.
function caught(event) {
  if (!moved(event)) return;
  state.last = performance.now();
  swallow(event);
  if (PRESSES.includes(event.type)) state.held.add(heldKey(event));
  if (RELEASES.includes(event.type)) {
    if (event.type.startsWith("key")) state.held.delete(heldKey(event));
    else if (!event.type.startsWith("touch") || event.touches.length === 0) state.held.delete("pointer");
  }
  if (state.phase === "shown" || state.phase === "starting") close();
  // A press or release keeps it catching a while more; moving does not, so a
  // pointer kept moving cannot hold the page behind it.
  else if (PRESSES.includes(event.type) || RELEASES.includes(event.type) || event.type === "click") quiet();
}

let catching = false;
function catchAll(on) {
  if (on === catching) return;
  catching = on;
  for (const type of [...PRESSES, ...RELEASES, ...AFTER]) {
    if (on) window.addEventListener(type, caught, { capture: true, passive: false });
    else window.removeEventListener(type, caught, { capture: true });
  }
}

// Whatever was held, its release will not come here: the window lost the
// keyboard and pointer, or the tab went.
function letGo() {
  state.held.clear();
  if (state.phase === "closing") quiet();
}
window.addEventListener("blur", letGo);

setInterval(() => {
  // Shown for a start long enough: the desk back, whatever the start does.
  if (state.restarting && R.visualiserRestartOver(state.restartSince, performance.now())) {
    if (state.phase === "starting" || state.phase === "shown") close(true);
    state.restartLeft = true;
  }
  if (state.phase === "off" && !document.hidden && R.idleDue(state.last, performance.now(), state.settings.idle)) {
    state.due += 1;
    start();
  }
}, CHECK_MS);

// A hidden tab draws nothing and hears nothing: the capture is let go, and
// opened again when the tab is shown.
document.addEventListener("visibilitychange", () => {
  if (document.hidden) letGo();
  if (!state.session || state.phase !== "shown") return;
  if (document.hidden) { keepFrame(); T.release(); state.session.stop(); return; }
  if (state.restarting) { state.session.run(); return; }
  const generation = state.generation;
  import("./visualiser.js").then((V) => listenAndRun(V, generation)).catch((error) => {
    state.error = `The visualiser could not hear the input again: ${error && error.message || error}`;
    close(true);
  });
});

window.addEventListener("resize", () => {
  if (state.phase !== "shown") { refreshWhy(); return; }
  if (window.innerWidth < R.VISUALISER.minWidth) { close(true); return; }
  state.session.resize(window.innerWidth, window.innerHeight);
});

reduced.addEventListener("change", () => { if (reduced.matches) close(true); refreshWhy(); });

document.addEventListener("sushi-rig:health", (event) => {
  const running = !!(event.detail && event.detail.running);
  const restarting = !!(event.detail && event.detail.restarting);
  if (restarting && !state.restarting) {
    // Its frame as it last heard the input, for the take the restart
    // finished: what it draws from now is silence.
    keepFrame();
    state.restarting = true;
    state.restartSince = performance.now();
    state.restartLeft = false;
    // Showing and listening: the input goes with the rig, so it is let go
    // now, and the look drawn on silence (above).
    if (state.session && (state.phase === "shown" || state.phase === "starting")) {
      state.session.unhear();
      T.release();
      state.pick = null;
    }
  } else if (!restarting && state.restarting) {
    state.restarting = false;
    state.restartSince = null;
    // Up, back, or failed: the desk at once, to show which, and for a whole
    // idle spell before it can show again.
    state.last = performance.now();
    close(true);
  }
  if (running !== state.running) {
    state.running = running;
    if (!running && !state.restarting) close(true);
    refreshWhy();
  }
  if (state.restarting && !state.restartLeft && state.phase === "off" && !document.hidden) start(true, "restart");
});

// The rig's xruns, after each pw-top sample. If they rise while the capture
// is open, the capture and the visualiser stop and stay stopped: the
// capture stream is a node in Sushi's cycle (visualiser.js says how), so a
// glitch while it listens is taken as its doing, whether or not it was.
document.addEventListener("sushi-rig:xruns", (event) => {
  const seen = event.detail && typeof event.detail.count === "number" ? { count: event.detail.count, run: event.detail.run } : null;
  state.xruns = seen;
  if (!seen || !(state.phase === "shown" || state.phase === "starting") || !state.session || !state.session.stats().listening) return;
  const why = R.visualiserTripped(state.base, seen, T.isHolding());
  if (why === "rebase") { state.base = seen; return; }
  if (why) {
    T.release(true);  // the tap too, at once: the cause the safeguard can remove
    state.tripped = why;
    close(true);
    refreshWhy();
  }
});

// ---------------------------------------------------------------- the settings line

const footer = document.createElement("footer");
footer.className = "visualiser-settings";
footer.setAttribute("aria-label", "Visualiser");
const onBox = Object.assign(document.createElement("input"), { type: "checkbox", id: "visualiser-on" });
const idleBox = Object.assign(document.createElement("input"), {
  type: "number", id: "visualiser-idle", min: R.VISUALISER.idleMin, max: R.VISUALISER.idleMax, step: 1,
});
const inputPick = Object.assign(document.createElement("select"), { id: "visualiser-input" });
const channelPick = Object.assign(document.createElement("select"), { id: "visualiser-channel" });
const showNow = Object.assign(document.createElement("button"), { type: "button", className: "visualiser-now", textContent: "Show now" });
const lookPick = Object.assign(document.createElement("select"), { id: "visualiser-look" });
for (const { value, text } of R.lookChoices()) lookPick.append(Object.assign(document.createElement("option"), { value, textContent: text }));
const note = Object.assign(document.createElement("span"), { className: "note visualiser-note" });
note.setAttribute("aria-live", "polite");

function label(text, control, after = "") {
  const el = document.createElement("label");
  el.append(text ? `${text} ` : "", control, after ? ` ${after}` : "");
  return el;
}
for (const [value, text] of [["", "both channels"], ["0", "left channel"], ["1", "right channel"]]) {
  channelPick.append(Object.assign(document.createElement("option"), { value, textContent: text }));
}
footer.append(label("", onBox, "Visualiser"), label("after", idleBox, "s without a touch"),
  label("listening to", inputPick), channelPick, showNow, label("look", lookPick), note);

let devices = [];

// The browser's inputs, by name: it gives names only once this page may
// hear one, so until the visualiser has run once the list is "automatic".
async function fillInputs() {
  try {
    const all = await navigator.mediaDevices.enumerateDevices();
    devices = all.filter((d) => d.kind === "audioinput").map((d) => ({ deviceId: d.deviceId, label: d.label }));
  } catch { /* the list stays as it was */ }
  drawSettings();
}

// The line's reason, again, after anything it depends on changed.
// On a page wide enough for it, with it on, WebGL is probed (once, on a
// canvas let go at once) and the microphone's permission asked of
// `navigator.permissions` (which never prompts), so that a software
// renderer, no WebGL 2 or a refused microphone fades the key with its
// reason from the start, not after a first press that said nothing (#333's
// review). Narrower, or off, they wait for a start, as before.
function refreshWhy() {
  const full = state.settings.on && window.innerWidth >= R.VISUALISER.minWidth;
  gate(full).then((g) => { state.why = g.why; drawSettings(); });
}

function drawSettings() {
  const s = state.settings;
  onBox.checked = s.on;
  if (document.activeElement !== idleBox) idleBox.value = String(s.idle);
  const options = [["", "automatic"], ...devices.filter((d) => d.label).map((d) => [d.deviceId, d.label])];
  if (s.input && !options.some(([id]) => id === s.input.deviceId)) options.push([s.input.deviceId, s.input.label || "the input chosen before"]);
  const shownKey = JSON.stringify(options);
  if (inputPick.dataset.options !== shownKey) {
    inputPick.replaceChildren(...options.map(([value, text]) => Object.assign(document.createElement("option"), { value, textContent: text })));
    inputPick.dataset.options = shownKey;
  }
  inputPick.value = s.input ? s.input.deviceId : "";
  channelPick.value = s.channel == null ? "" : String(s.channel);
  channelPick.disabled = !s.input;
  lookPick.value = s.look;
  // A few words (#209): why it will not start, or what it heard last; the
  // whole reason on hover.
  const why = state.error || state.why || "";
  const words = [];
  if (state.cause === "restart" && state.phase === "shown") words.push("Shown while the rig starts");
  else if (why) words.push(R.visualiserShort(why));
  if (state.pick) words.push(`Heard: ${R.inputWords(state.pick)}`);
  note.textContent = words.join(" · ");
  note.title = why;
  footer.dataset.phase = state.phase;
  document.dispatchEvent(new CustomEvent("sushi-rig:visualiser", { detail: {
    settings: { ...s }, devices: devices.map((d) => ({ ...d })), note: { text: note.textContent, title: why }, phase: state.phase,
    why: state.why || null } }));
}

function changed(update) {
  state.settings = { ...state.settings, ...update };
  writeSettings(state.settings);
  state.error = null;
  state.last = performance.now();
  refreshWhy();
}

// Each setting changed, from the line or the desk's Help, by what it now is.
const setOn = (on) => {
  // Switched on again: what stopped it is forgiven, as a reload would.
  if (on) { state.tripped = null; state.broken = null; state.lost = 0; }
  changed({ on });
  if (!on) close(true);
};
// A number of seconds as typed: kept where it is one, else the setting stays.
const setIdle = (typed) => {
  const idle = R.visualiserIdle(typed);
  if (idle != null) changed({ idle, idleSet: true }); else drawSettings();
};
const setInput = (deviceId) => {
  const d = devices.find((x) => x.deviceId === deviceId);
  changed(deviceId ? { input: { deviceId, label: d ? d.label : "" } } : { input: null, channel: null });
};
const setChannel = (value) => changed({ channel: value === "" ? null : Number(value) });
// Random, a random selection, or one look by name, which holds it: taken up
// the next time it starts.
const setLook = (value) => changed({ look: R.lookChoice(value) });
// After the click is over, so its own release does not put the page back.
const showSoon = () => setTimeout(() => start(true), QUIET_MS);

onBox.addEventListener("change", () => setOn(onBox.checked));
idleBox.addEventListener("change", () => {
  setIdle(idleBox.value);
  idleBox.value = String(state.settings.idle);
});
inputPick.addEventListener("focus", fillInputs);
inputPick.addEventListener("change", () => setInput(inputPick.value));
channelPick.addEventListener("change", () => setChannel(channelPick.value));
lookPick.addEventListener("change", () => setLook(lookPick.value));
showNow.addEventListener("click", showSoon);

// The desk's Help: the same changes, asked by event. `{}` only asks for the
// settings to be said again (the desk drawn after this loaded).
document.addEventListener("sushi-rig:visualiser-set", (event) => {
  const d = event.detail || {};
  const u = d.update || {};
  if ("on" in u) setOn(!!u.on);
  else if ("idle" in u) setIdle(u.idle);
  else if ("input" in u) setInput(u.input || "");
  else if ("channel" in u) setChannel(u.channel == null ? "" : String(u.channel));
  else if ("look" in u) setLook(u.look);
  else if (d.show) showSoon();
  else if (d.inputs) fillInputs();
  // Said again at once, so the desk shows what is kept now (the line's own
  // handlers read it straight from `state`); the reason follows (`refreshWhy`).
  drawSettings();
});

document.body.append(footer);
refreshWhy();

// For the browser tests: what it is doing. Read-only, and nothing else.
window.sushiRigVisualiser = () => ({
  phase: state.phase, why: state.why, error: state.error, loaded: state.loaded, running: state.running,
  idle: state.settings.idle, on: state.settings.on, look: state.settings.look, pick: state.pick, held: [...state.held],
  due: state.due, attempts: state.attempts, tripped: state.tripped, broken: state.broken, lost: state.lost,
  reopened: state.reopened, restarting: state.restarting, restartLeft: state.restartLeft, cause: state.cause,
  restartShows: state.restartShows, tap: { holding: T.isHolding(), reason: T.reason(), page: T.page },
  kept: state.kept ? { at: state.kept.at, side: state.kept.canvas.width } : null, covers: state.covers,
  session: state.session ? state.session.stats() : null,
});
