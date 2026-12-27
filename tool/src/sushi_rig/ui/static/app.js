// The web UI's DOM and network (#31). Every decision is rig.js's; this file
// asks the agent, hands the answers to rig.js, and draws what comes back.
// One screen, the desk (step 14), at every width: `/`, and `#rack`,
// `#stage` and `#new-rig` put back to `/` (`R.deskAddress`).

import * as R from "./rig.js";

// The poll, once a second: /health, the log and Undo every time. /live, a
// full read of Sushi, once a second only while the agent's push stream is
// down or silent; with it open and heard on, every LIVE_STREAM_MS (5 s), since the agent pushes
// each change it makes or sees (GET /events, #139), a CC Sushi maps
// included, and the page reads /live at once on a push (the rig review of
// 4 Dec 2026, A3; `R.pollReadsLive`). See `listen`.
const POLL_MS = 1000;
// The pushed changes' stream (#139): an EventSource reconnects by itself
// after a dropped connection, at the agent's `retry`; one the agent refused
// (503 past its limit, 403) is closed for good, and opened again this long after.
const EVENTS_PATH = "/events";
// How long after its own last write the page reads a change pushed meanwhile
// (`pushed`): long enough for it to have finished with the answer.
const PUSH_HELD_MS = 300;
// A push reads the whole rig (/live, a full read of Sushi) at most once this
// often (`pushed`): a pedal swept or a knob dragged elsewhere is two reads a
// second on each page, not one after another.
const PUSH_LIVE_MS = 500;
// The page's three fonts (#139, style.css, preloaded by index.html) are
// asked for before its first draw, so it is not laid out in the system's
// fonts and again a moment later in its own: they are the agent's files, a
// few ms away. It draws after this long whatever has arrived.
const FONTS_MS = 500;
const FONTS = ["600 16px Newsreader", "400 16px 'Instrument Sans'", "400 16px 'Geist Mono'"];
// GET /rig/load this long after the last answer, and only while a rig is up:
// each is a pw-top run of about a second on the rig, so slower than /live,
// and load and xruns move slowly enough to read at this rate (#111).
const LOAD_MS = 2000;
// A failed read of which plugin each processor is, or of the profiles, is
// asked again this often, not on every poll: a session read is heavy.
const RETRY_MS = 10000;
// How often GET /rig/reload is read (#142): the running rig's file against
// what plays, for "File changed". The agent compiles only when the file or
// the run has changed since it last looked.
const RELOAD_MS = 3000;
// How long "Stop now" stays offered after Stop: stopping cuts the sound, so
// it takes two taps, and a first tap left alone is forgotten.
const CONFIRM_MS = 8000;
// How long the first tap on "Locked" stays armed: unlocking takes two taps
// inside this, so a pocket or a stray palm cannot do it (S6: deliberate).
// A test may lengthen it, never shorten it, by setting
// `window.SUSHI_TEST_UNLOCK_MS` before the page's scripts run (an init
// script: test_ui_desk.py's `desk_page`), so a slow machine cannot let a
// first press go between a test's two presses. The page never sets it.
const UNLOCK_MS = Math.max(4000, Number(globalThis.SUSHI_TEST_UNLOCK_MS) || 0);
const LOCK_KEY = "sushi-rig.locked";
// The rack's open tab, kept in this browser (#135): `R.tabToRemember`'s record.
const TAB_KEY = "sushi-rig.tab";
// The setlists (GET /setlists, and the one open) are read again this often
// while the desk's Setlists tab is shown, and at once when the
// playing song, the Undo's next step or the rigs change (`setlistsDue`).
const SETLISTS_MS = 3000;
// amp/models is listed again this often while the page is open, so a model
// copied in shows in the picker without a reload; a failed listing is asked
// for again after RETRY_MS.
const MODELS_MS = 30000;
// The running take's elapsed time is redrawn this often between polls.
const TICK_MS = 250;
// The meters (#139): GET /record/levels this long after the last answer,
// only while the stage shows a take running and the page is in view. The
// recorder measures only while asked (recorder.METER_LEASE_S), so no page
// showing them is no measuring.
const METER_MS = 100;
// Colours for a unit's swatch, from the mockups; chosen by the plugin, so a
// plugin keeps its colour wherever it sits. Decoration, nothing more.
const SWATCHES = ["#D9C04E", "#F08A50", "#B59CF2", "#8FC25A", "#A98BF0", "#6FC6D1", "#E07A73"];

// The lock is remembered in this browser only (it is the page's lock, see
// rig.js). Storage can be absent or refuse; then the page starts locked,
// which is the side to err on.
function readLocked() {
  try { return localStorage.getItem(LOCK_KEY) !== "off"; } catch { return true; }
}
function writeLocked(locked) {
  try { localStorage.setItem(LOCK_KEY, locked ? "on" : "off"); } catch { /* the page still works */ }
}

// The rack's open tab is remembered in this browser only, as the lock is: a
// phone and a laptop each keep their own. Storage can be absent or refuse;
// then nothing is remembered and the rack opens on the first channel.
function readTab() {
  try { return localStorage.getItem(TAB_KEY); } catch { return null; }
}
function writeTab(text) {
  try { localStorage.setItem(TAB_KEY, text); } catch { /* the page still works */ }
}
function readLastRig() {
  try { return R.deskLastRigRead(localStorage.getItem(R.DESK_LAST_RIG_KEY)); } catch { return null; }
}
let lastRig = readLastRig();
function noteLastRig(health) {
  const next = R.deskLastRig(lastRig, health);
  if (next === lastRig) return;
  lastRig = next;
  try { localStorage.setItem(R.DESK_LAST_RIG_KEY, next); } catch { /* kept for this page only */ }
}
// A copy of the playing setlist this page kept for a while, before the agent
// kept it itself (/health's `rig.kept_setlist`): dropped, so nothing reads a
// stale one.
try { localStorage.removeItem("sushi-rig.last-setlist"); } catch { /* none to drop */ }

// The problems dismissed in this browser (#261), as R.readDismissed reads
// them: hidden until they happen again, kept across reloads, as the lock
// is. Read afresh before each change, and on another tab's ("storage"), so
// two tabs of the page do not undo each other's. Storage absent or refusing
// keeps them for this page's life only.
function readDismissedNow() {
  try { return R.readDismissed(localStorage.getItem(R.DISMISSED_KEY)); } catch { return null; }
}
function writeDismissed(dismissed) {
  state.dismissed = dismissed;
  try { localStorage.setItem(R.DISMISSED_KEY, JSON.stringify(dismissed)); } catch { /* kept for this page only */ }
}

// What this browser kept for the page once and no longer reads
// (`R.RETIRED_KEYS`): the Undos of deletes, kept across reloads until #189.
// Removed as the page loads, so an old record neither lingers nor comes back.
for (const key of R.RETIRED_KEYS) {
  try { localStorage.removeItem(key); } catch { /* storage refused: there is nothing of it to read either */ }
}

const state = {
  health: null, live: null, liveRun: null, log: null,
  plugins: null, pluginsFor: null, pluginsRig: null, pluginsError: null, pluginsAt: 0,
  reading: null,             // another rig's plugins being read: {rig, since}; its chain is held back meanwhile
  switches: null,            // the live switches seen in the log (R.switchesSeen), for `rigIdentity`
  ampPlace: null,            // the amp's tab, decided once a run: see placeAmp
  profiles: null, profilesError: null, profilesAt: 0, profileProblems: [],
  names: null, namesAt: 0,   // plugin names by URI, from /library: decoration, so a failure is not shown
  library: null, libraryError: null,  // GET /library's body, for the Library drawer (#130); its failure is said there
  locked: readLocked(), armed: false, armTimer: null,
  dismissed: readDismissedNow() || {},  // the problems hidden by their × (#261): {key: from}
  load: null, loadView: null, xruns: null, xrunsFor: null, loadTimer: null,  // GET /rig/load, every LOAD_MS
  rigs: null, rigsAt: 0,     // GET /rigs: kept once it answers, read again after a lifecycle command
  amp: null,                 // GET /amp, with /live: what the agent last sent Carla
  command: null,             // the agent's command, for the visualiser (R.visualiserCommand, #230)
  ampModels: null, ampModelsAt: 0,  // GET /amp/models: kept once it answers, read again after a model change
  ampChoice: null,           // the model picked in the amp card, awaiting its confirm
  // The amp card's Add amp (#246), for a rig whose file has no amp: open
  // (the model picker shown), the model chosen (awaiting "Restart?"), and
  // the add in flight.
  ampAdd: { open: false, model: null, pending: false },
  ampPending: null,          // the model change in flight
  // Each channel's own amp (#128, ADR-0003): GET /channels/<name>/amp, with
  // /live, for every channel /health names one for (`R.deskChannelAmps`);
  // and its model change in flight, `{channel, model}`.
  channelAmps: {},
  channelAmpPending: null,
  ampUpdaters: [],           // the amp region's own, emptied whenever it is rebuilt
  masterUpdaters: [],        // the master fader's, made once with each screen's header
  chosen: null,              // the rig picked in the picker; null follows the running rig
  // Deleting a rig from the rack's picker (#129): the delete in flight, a
  // refusal (until dismissed), and where the focus goes after. No confirm
  // and no Undo of its own: the one Undo puts a rig back (#209).
  bin: { pending: false, said: null, focus: null, note: null },  // `note`: the setlists a delete left a missing song in (#224)
  rigsRunKey: null,          // the run GET /rigs was last read for (`R.runKeyOf`): its `running` follows the run
  pending: null,             // this page's lifecycle command in flight: {op, name}
  saving: null,              // this page's save in flight: {name}, null for the running rig's own file
  saveAsOpen: false, saveAsName: "",  // the Save as… form, and what is typed in it
  saveResult: null,          // what the last save or revert from this page said (R.saveOutcome, R.revertOutcome)
  saveRestartConfirm: false, // the restart a save-as offers (its file waits for one, #192), asked again before it runs
  revert: { open: false, rig: null, list: null, choice: null, pending: false, drop: null, restart: null },  // Revert…: GET /rigs/<rig>/saves, the point reverted to, the "Drop changes?" and "Restart?" asked
  confirming: false, confirmTimer: null,  // Stop's second tap
  record: null, recordBase: null,  // GET /record, with /live; and {elapsed, at} of the take running
  // The take last seen running ({name, elapsed, at}, as recordBase), kept
  // through an answer that failed, so its stop is seen by the next that
  // says so (R.takeEnded); and its cover's send (#228): {name, status, code}.
  takeRunning: null, cover: null,
  takesOpen: { pending: false, result: null },  // the rack's Open folder (#189): in flight, and what it said
  takeName: "",              // what the player typed in the record bar's name; "" while it shows the agent's default
  recordPending: null,       // "start" or "stop", from this page, in flight
  recordResult: null,        // what the last start or stop from this page said (R.recordOutcome)
  // The meters (#139): each stem's step (R.meterStep), the read in flight
  // and its timer, and whether the last read failed (drawn faded, not said:
  // the record bar says what is wrong with the recorder).
  meter: { steps: null, timer: null, reading: false, stale: false, gen: 0 },
  // The guitar's tuner (#58): GET /tuner's last answer, the read in flight
  // and its timer. Asked ten times a second while a tuner is on screen.
  tuner: { answer: null, shown: false, timer: null, reading: false },
  // Takes (#139): the player open, GET /takes's answer, the take chosen, a
  // read in flight. Read when it opens, never polled.
  player: { open: false, answer: null, chosen: null, pending: false, failed: null, again: false },
  // The New rig screen and the rack's channel edits (the rig files):
  roles: null, rolesAt: 0, rolesFor: null, rolesRun: null,  // GET /machine/roles; read again when the run changes
  rigChannels: {},           // GET /rigs/<rig>/channels, by rig: "start from", and the running rig's inputs
  newRig: { name: "", channels: [], touched: false, pending: false, result: null, addRefused: null },
  wiring: freshWiring(),     // the rack's channel edits: see freshWiring
  // Pedals (#192): GET /midi, kept by run and read again after an assignment;
  // and the rack's pedal menus: the one open (a target's key), the move it
  // asks to confirm, the assignment in flight, what the last one said (and
  // the restart it offers), the device chosen when the machine has several,
  // a Blend row's half-picked choice (#222, `blendDraft`: `{key, other,
  // control}`), and each control's light (`R.pedalLights`).
  midi: null, midiAt: 0, midiFor: null,
  pedalUi: { open: null, confirm: null, pending: null, result: null, device: null, blendDraft: null,
    lights: {}, refused: null, row: null },
  // A strip's Load… panel (#208): a channel of another rig onto this one.
  // `pending` and `result` name the channel and rig the load was for, so an
  // answer is shown in its own strip's panel only.
  loadUi: { channel: null, choice: null, pending: null, result: null, rig: null },
  // A strip's Remove (#190): the ask open on `channel` of `rig`, the removal
  // in flight, what it said there (a refusal, its offer), and `done`, said
  // at the strips' foot once the channel has gone.
  removeUi: { channel: null, rig: null, pending: null, result: null, done: null },
  // A reload (#142): GET /rig/reload's answer (`look`, read every RELOAD_MS
  // on the rack and the stage, at once after an edit), the reload in flight,
  // what it said (`result`) and its "Restart?" (`ask`: what it will send),
  // each for the rig it was asked for.
  reloadUi: { look: null, lookAt: 0, pending: null, result: null, ask: null },
  all: new Set(),            // units whose All is on, showing what their profile hides (R.unitPanel's `hidden`), by name
  // The desk's panel over its rack (the plan's pull request 7): what it
  // shows (`open`, `{kind, name, tab, run}`: a plugin's controls, by its
  // name, never its place, or a channel's input, order, load and remove,
  // `kind` "channel"; `R.deskPanelKept`), and the plugins whose All is on in
  // it. The desk's own: never the rack's `open` or `all` above.
  deskPanel: { open: null, all: new Set() },
  // A channel's panel (the plan's pull request 9): the channel, the input
  // and width chosen for Apply (`draft`, from its file once read), and the
  // channel chosen to Load onto it. Reset each time a channel's opens.
  deskChannel: { name: null, draft: null, choice: null },
  // What screensaver.js last said of the visualiser (its settings, the
  // inputs it knows, its note, its phase), for the desk's Help; null until it has.
  visualiser: null,
  // The desk's key armed for its second press (`R.deskArmPress`): `{key,
  // what, offer, at}`, its question's words `what` ("sure", "restart",
  // "midi", "discard"), what the second press sends (`offer`), and when.
  deskArm: null,
  // The amp in the panel (the plan's pull request 12): the model chosen in
  // its picker (`choice`), and, for a rig with no amp, the model chosen to
  // add in its channel's panel (`add`). Reset as the panels open.
  // And `own`, the model chosen for a channel's own Add amp (ADR-0003),
  // with `file`, the running rig's file as GET /rigs/{rig}/layout read it
  // (`{rig, answer}`), whose channels' amps the channel panel's Add amp
  // and Remove amp change.
  deskAmp: { choice: null, add: null, own: null, file: null },
  // The library in the panel (the plan's pull request 10): what is typed in
  // Save as's name, the Rigs tab's part open under its row of keys ("new",
  // "saveas", "revert" or null: `R.deskRigOpen`), the rig chosen to add
  // as a song, the place on the chain a plugin is added at (the plugin it
  // follows, kept with the chain and run it was chosen on, or null for the
  // end: `R.deskAddChosen`), the plugins' search, and a revert's
  // question the agent asked while another tab showed (`deskRevert`).
  // `pluginsRun`: the run the Plugins tab was opened on (RUNGUARD, `R.deskPluginsRun`).
  deskLib: { saveAs: "", rigOpen: null, addRig: "", place: null, query: "", revertAsk: null, pluginsRun: null },
  // The rack's tabs and rows (#135):
  tab: { rig: null, id: null },  // the tab the player chose (or the one remembered), and the rig it is for
  rackParts: null,           // the centre column's parts, made with the rack's frame: see chainRegion
  unitUpdaters: new Map(),   // the rack's units' updaters, by unit: each row is rebuilt on its own
  // The chain edits (#130):
  editsRun: null,            // the rig shown (`shownRun`) the three below belong to: see settleEdits
  unplaced: [],              // answers of adds and removes that came while /health did not answer: see placeAnswer
  adding: new Map(),         // "track\u0000slot" -> {shown, done?, at}: an add from that slot in flight, or confirmed and not drawn yet
  addRefused: new Map(),     // "track\u0000slot" -> {reason}: an add from there refused, said in the activity zone
  removing: new Map(),       // unit -> {armed, timer} | {pending} | {reason}: its Remove, in place in its row
  failures: [],              // this page's refused changes, newest first
  failed: new Map(),         // control key -> the reason its last change was refused
  unconfirmed: new Set(),    // the keys of those whose change may have been made (`R.writeUncertain`, #358)
  notice: null,
  // The one Undo (#209): GET /undo's answer, a press in flight, what the last
  // press said (`R.undoOutcome`, with its time), and the restart it offers
  // asked again before it runs. `stale` once a write of this page's has
  // landed since that answer was read, `writes` the count of them, `timer`
  // the read put off until the writes pause, `reading` that read in flight,
  // and `waiting` the presses held for a fresh answer (`undoWritten`,
  // `readUndo`, `undoPressesGo`).
  undo: { answer: null, pending: false, said: null, ask: null,
    stale: false, writes: 0, timer: null, reading: false, waiting: [] },
  // Mute all (#224): a tap in flight, and what the last tap said (with its
  // time, gone after R.NOTICE_MS when it worked).
  // `held`: what a press was answered with, `{value, settleAfter}`, shown
  // on the key until a poll begun after the answer reads the agent again
  // (`settleHeld`; #482's review).
  muteUi: { pending: false, asked: null, said: null, held: null },
  // Live mode's switch on the set-up screen: as Mute all's, a press in
  // flight, what the last press said and was answered with (`setLiveMode`).
  liveModeUi: { pending: false, asked: null, said: null, held: null },
  // Setlists (#224, part 3): the rig column's side ("rigs" or "setlists"),
  // GET /setlists (when, and for what it was read: `setlistsDue`), and the
  // panel: the setlist open and its GET /setlists/<name>, the song chosen
  // to Play or Go from, the edit or song change in flight, what the last
  // said (with its time), the New setlist form, More…'s row, the drag under
  // way, the rig just added (the Rigs tab's "song 4"), the drawer's Place,
  // and where the focus goes after a rebuild.
  setlists: null, setlistsAt: 0, setlistsKey: null,
  setlistUi: { open: null, answer: null, stale: false, chosen: null, pending: null, said: null, newOpen: false, newName: "",
    more: false, drag: null, added: null, place: "end", focus: null, version: 0, form: null },
  pollSeq: 0, seq: 0, timer: null, polling: false,
  // When /live was last asked for, and whether the next poll must read it
  // (a push or a gesture: `kick`). See `R.pollReadsLive`.
  liveAt: null, liveAsked: true,
  // The poll whose /live answer the page holds (`seq` is the newest poll's,
  // which may have held an older answer): what a control's value is checked
  // against, shown as sent until a read of the rig begun after it landed
  // (`R.Sender`), not merely a poll. /amp is read every poll: `seq`.
  liveSeq: 0,
  pollAgain: false,          // a push or a kick came while a poll was in flight: poll again when it ends
  stream: null, streamed: false,  // the EventSource (#139), and whether it has opened once
  // The poll (`pollSeq`) at which the stream was made, and at which it last
  // handed the page an event (its `hello`, a `changed`, a `heartbeat`):
  // `R.streamHeard`.
  streamSince: 0, streamHeardAt: null,
  // When /health last had an answer of any kind, and when the poll still
  // running began (null for none), by `performance.now()` (B2a,
  // `R.deskHeard`). `heard`: the last answered poll's {health, live}, what
  // Mute all and the Sender keep to while the agent is not heard (review of
  // #345).
  heardAt: null, pollAt: null, heard: { health: null, live: null },
  // This page's own writes in flight and when the last ended; a push waiting,
  // its timer, and when a push last read the rig: see `pushed`.
  // `writesOut`: when each write in flight was sent (`performance.now()`,
  // which never steps back as the clock may), so a hung one stops holding
  // Undo's read back (`undoHeld`).
  writing: 0, writesOut: new Set(), lastWriteEnd: -Infinity, pushWaiting: false, pushTimer: null, pushedAt: -Infinity,
  lightsReading: false, lightsAgain: false,  // a "midi" push's /health read in flight, and one more asked: see `readLights`
  screen: null, regions: null, updaters: [], keys: new WeakMap(),
  // The activity zone (#245): what the regions said at this draw (`items`,
  // gathered afresh each render), when each was first seen (`seen`,
  // `times`, `counter`: R.activitySeen), the past for Messages (`history`).
  activity: { items: [], seen: null, times: new Map(), counter: 0, history: [] },
  // Changes made elsewhere (#242, #245): the signatures of this page's own
  // logged writes (R.answerEntries), how far the log has been judged
  // (R.elsewhereSeen), and what was found, said in the activity zone.
  mine: new Set(), elsewhereSeen: null, elsewhere: [], elsewhereBlindUntil: -Infinity,
};

// ---------------------------------------------------------------- network

// This page, to the agent: the steps of Undo's history it made are said
// to be its own in GET /undo (`next.mine`), so a press made before the
// page read its own change back can tell it from another device's.
// Random, not `crypto.randomUUID`, which a page on the LAN (not a secure
// context) does not have.
const PAGE_ID = [...crypto.getRandomValues(new Uint8Array(12))].map((b) => b.toString(16).padStart(2, "0")).join("");

async function request(method, path, body) {
  const writes = method !== "GET";
  const out = writes ? { at: performance.now() } : null;
  if (writes) {
    state.writing += 1;
    state.writesOut.add(out);
    // Undo's pause starts again once no write of this page's is in flight
    // (`undoReadLater`, from `finally` below).
    clearTimeout(state.undo.timer);
    state.undo.timer = null;
  }
  // Never waits for ever (B2a, `R.requestTimeout`): /health 15 s (said
  // slow from 4 s), /live 45 s, any other GET 30 s; Mute all's press 15 s,
  // live mode's 30 s; any other write as long as the agent takes. An AbortController and a timer, not `AbortSignal.timeout`,
  // which Safari before iOS 16 does not have. The limit covers the body:
  // one cut off by it is the agent not answering, not the status before it.
  const limit = R.requestTimeout(method, path);
  const control = limit ? new AbortController() : null;
  let timedOut = false;
  const timer = control ? setTimeout(() => { timedOut = true; control.abort(); }, limit) : null;
  try {
    const response = await fetch(path, {
      method, cache: "no-store",
      headers: { "x-sushi-rig-page": PAGE_ID, ...(body ? { "content-type": "application/json" } : {}) },
      body: body ? JSON.stringify(body) : undefined,
      signal: control ? control.signal : undefined,
    });
    let data = null;
    try { data = await response.json(); } catch (error) { if (timedOut) throw error; /* not JSON: said below */ }
    if (path === "/health") state.heardAt = performance.now();
    // A write of this page's that the agent logged: kept, so the log's entry
    // for it is not said as made elsewhere (R.elsewhereSeen). Kept before the
    // write counts as ended, so no poll judges the log between the two.
    if (writes) noteMine(data);
    if (response.ok && data && data.ok !== false) {
      if (writes) undoWritten();
      return { ok: true, status: response.status, body: data };
    }
    return {
      ok: false, status: response.status, body: data, code: data && data.code,
      reason: (data && data.reason) || `${response.status} ${response.statusText || "with no reason given"}`,
    };
  } catch (error) {
    if (writes) state.elsewhereBlindUntil = Date.now() + ELSEWHERE_BLIND_MS;
    const said = timedOut ? `no answer in ${limit / 1000} s` : error.message;
    return { ok: false, status: 0, body: null, timedOut, reason: `the agent did not answer (${said})` };
  } finally {
    clearTimeout(timer);
    if (writes) {
      state.writing -= 1;
      state.writesOut.delete(out);
      state.lastWriteEnd = Date.now();
      undoPressesGo();
      undoReadLater();
    }
  }
}

// `run` is the rig the page shows (`rigIdentity`): a change queued for one
// rig is never sent once the page shows another, where a plugin of the same
// name would take it (review of #135). The agent's /live routes take no
// word of which rig a change is meant for, so one already in flight when
// the rig changes cannot be stopped here.
const sender = new R.Sender((call) => request("POST", call.path, call.json), {
  pollSeq: () => state.pollSeq,
  // The rig last heard (`state.heard`): a /health not answered is not
  // another rig, and drops no queued move (review of #345).
  run: () => JSON.stringify(rigIdentity(state.heard.health)),
  onFailure: (key, result) => {
    state.failed.set(key, result.reason);
    // "Not confirmed" for no answer, a 504 or a 502 `not_held`: it may
    // have landed (#358's review); "Not changed" for a refusal.
    if (R.writeUncertain(result)) state.unconfirmed.add(key);
    else state.unconfirmed.delete(key);
    fail(`${R.writeFailedWord(result)}: ${key.split("\u0000").slice(1).join(" · ")}`, result);
    render();
  },
  onSent: (key) => { state.failed.delete(key); state.unconfirmed.delete(key); },
});

// A control's last change that failed, as its title says it
// (`R.failedLine`): "Refused: " or "Not confirmed: " and the reason; null
// for none.
function failedSaid(key) {
  return state.failed.has(key) ? R.failedLine(state.failed.get(key), state.unconfirmed.has(key)) : null;
}

// The signature of a logged write of this page's (R.logSignature), kept for
// R.elsewhereSeen; the oldest go once there are more than the log keeps.
function noteMine(body) {
  for (const entry of R.answerEntries(body)) state.mine.add(R.logSignature(entry));
  while (state.mine.size > 600) state.mine.delete(state.mine.values().next().value);
}

// A write of this page's whose answer never came (the network dropped, the
// page went away mid-write) may still have been made, and its entry is not
// known: for ELSEWHERE_BLIND_MS after, nothing new in the log is said as
// elsewhere (#245's review). Saying another device's change as nobody's for a
// few seconds is the lesser fault than calling this page's own "elsewhere".
const ELSEWHERE_BLIND_MS = 10000;

// The log, judged for changes this page did not make (R.elsewhereSeen):
// only while none of its own writes is in flight, since the entry a write
// logs is known as this page's only once its answer is in. Each found is
// said in the activity zone for R.NOTICE_MS, as an Undo's few words are.
function noteElsewhere(log, agentStart) {
  if (state.writing || !log) return;
  const judged = R.elsewhereSeen(state.elsewhereSeen, log, state.mine, agentStart);
  state.elsewhereSeen = judged.seen;
  if (!judged.found.length || Date.now() < state.elsewhereBlindUntil) return;
  const at = noticeClock();
  for (const { index, entry } of judged.found) {
    state.elsewhere.unshift({ ok: true, ...R.elsewhereSaid(entry), entry, index, agent: agentStart, at });
  }
  state.elsewhere.length = Math.min(state.elsewhere.length, 5);
  armNotices();
}

function fail(title, result) {
  state.failures.unshift({ title, reason: result.reason, code: result.code || null, at: new Date(), lock: !!result.lock,
    // The desk's own few words for it, where it has them (`R.deskLifecycleWords`),
    // and a lifecycle refusal's op, for when it is over (`R.deskRefusalOver`);
    // a restart's words for when it is seen to have left no rig up (`downWords`).
    words: result.words || null, op: result.op || null, downWords: result.downWords || null,
    // A press "Not confirmed" that the next poll's /health answers (`R.unconfirmedOver`).
    settleAfter: Number.isInteger(result.settleAfter) ? result.settleAfter : null });
  state.failures.length = Math.min(state.failures.length, 4);
}

// A refused start or restart of this page's, as each poll sees the rig
// after it (`R.deskRefusalOver`): no rig up, noted, and a restart's words
// then say Start, as the agent's record of it does; a rig up since, over,
// so it goes from the line to Messages' past, as the lamp's own item does.
// A press said "Not confirmed" goes the same way once a poll begun after it
// reads /health (`R.unconfirmedOver`, #345's review).
function noteRefusalsOver(health, seq) {
  for (const f of [...state.failures]) {
    if (R.unconfirmedOver(f, health, seq)) { state.failures.splice(state.failures.indexOf(f), 1); continue; }
    const over = R.deskRefusalOver(f, health);
    if (over === "down") {
      f.down = true;
      if (f.downWords) f.words = f.downWords;
    } else if (over === "over") state.failures.splice(state.failures.indexOf(f), 1);
  }
}

// Which rig this is, beyond its processors' names: a switch can bring up a
// rig with the same tracks and names and a different plugin under one of
// them, by a restart (a new start time) or live (a new name, or a live
// switch the log shows, `R.switchesSeen`, which counts one only on a
// positive sign: never a log trimmed or unread).
function rigIdentity(health, switches = state.switches) {
  const rig = health && health.ok ? health.body.rig || {} : {};
  return [rig.config_name ?? null, rig.rig ?? null, rig.started_at ?? null, switches ? switches.count : 0];
}

// Which plugin each processor is (GET /live/plugins): due again when the
// chains or the rig changed, and after RETRY_MS while it fails. `pluginsDue`
// says whether it is, and for which rig; `readPlugins` asks, and returns what
// goes into `state`. Neither changes `state`: the poll decides when what was
// read is shown (review of #135, and the container's run of its tests).
//
// It used to drop the plugins held as soon as the chains changed and then
// wait for the answer, with the new /live already shown. A render landing in
// that wait (the load tiles' every two seconds, any fetch coming back) drew
// the new chains with no plugin known: every row was rebuilt as a plain
// list, and again when the answer came, under whatever knob was being
// dragged or value typed. A plugin moved from another device took the field
// from under the fingers six times in fifty here. So:
//  - the same rig with its chains changed (a plugin added, removed or moved)
//    is shown at once with the plugins already held, which still say what
//    every plugin that was there is; the answer then says what a new one is,
//    and rebuilds that row alone;
//  - another rig, or the first sight of one, is not shown until its plugins
//    have been read, so the page is never drawn with one rig's chains and
//    another's plugins, nor with a rig's chains and none.
function pluginsDue(live, identity) {
  const key = JSON.stringify([live.tracks, identity]);
  const retry = state.pluginsError && Date.now() - state.pluginsAt > RETRY_MS;
  return key === state.pluginsFor && !retry ? null : { key, rig: JSON.stringify(identity) };
}

async function readPlugins(due) {
  const answer = await request("GET", "/live/plugins");
  return {
    pluginsFor: due.key, pluginsRig: due.rig, pluginsAt: Date.now(),
    plugins: answer.ok ? answer.body.processors : null, pluginsError: answer.ok ? null : answer.reason,
  };
}

// The profiles and the plugins' names are files, not the rig, and the library
// is built on its first request: neither may hold up the first sight of the
// rig, so they are fetched beside the poll, not in it. A fetch that failed is
// asked again after RETRY_MS; one that answered is kept, its loader problems
// (a profile that would not load) shown and not a reason to ask again.
const fetching = new Set();
function inBackground(name, fetch) {
  if (fetching.has(name)) return;
  fetching.add(name);
  // `request` never rejects, but the name is let go whatever happens, so a
  // throw anywhere in a fetch can never stop its retry for good.
  fetch()
    // Drawn once the first poll has (`state.health`): a fetch from the page's
    // first moment answering before it would draw "Agent not answering".
    .then((fetched) => { if (fetched && state.health) render(); })
    .catch((error) => console.error(`fetching ${name}:`, error))
    .finally(() => fetching.delete(name));
}

async function refreshProfiles() {
  if (state.profiles) return false;
  if (state.profilesAt && Date.now() - state.profilesAt < RETRY_MS) return false;
  const answer = await request("GET", "/profiles");
  state.profilesAt = Date.now();
  if (answer.ok) {
    state.profiles = answer.body.profiles;
    state.profileProblems = answer.body.problems;
    state.profilesError = null;
  } else {
    state.profilesError = answer.reason;
  }
  return true;
}

// The library (GET /library): the plugins' names under each unit, and the
// Library drawer's list (#130). Kept once it answers; a failure is asked
// again after RETRY_MS, and said in the drawer (the names are decoration).
async function refreshNames() {
  if (state.names) return false;
  if (state.namesAt && Date.now() - state.namesAt < RETRY_MS) return false;
  const answer = await request("GET", "/library");
  state.namesAt = Date.now();
  if (answer.ok) {
    state.names = Object.fromEntries(answer.body.plugins.map((p) => [p.uri, p.name]));
    state.library = answer.body;
    state.libraryError = null;
  } else {
    state.libraryError = answer.reason;
  }
  return true;
}

// config/rigs/, for the picker. Kept once it answers; asked again after
// RETRY_MS while it fails, and at once (`force`) after a start, stop or switch.
async function refreshRigs(force = false) {
  // Which row is the running rig's is GET /rigs's to say (#129), so it is
  // read again whenever the run changes, by a pedal or another page too.
  const run = R.runKeyOf(state.health);
  if (state.health && run !== state.rigsRunKey) force = true;
  if (!force && state.rigs && state.rigs.ok) return false;
  if (!force && state.rigsAt && Date.now() - state.rigsAt < RETRY_MS) return false;
  state.rigs = await request("GET", "/rigs");
  state.rigsAt = Date.now();
  if (state.health) state.rigsRunKey = run;
  return true;
}

// amp/models, for the amp card's picker: every MODELS_MS (a model copied in
// while the page is open shows without a reload), at once after a model
// change (which one is playing moves), after RETRY_MS while it fails.
async function refreshAmpModels(force = false) {
  const wait = state.ampModels && state.ampModels.ok ? MODELS_MS : RETRY_MS;
  if (!force && state.ampModelsAt && Date.now() - state.ampModelsAt < wait) return false;
  state.ampModels = await request("GET", "/amp/models");
  state.ampModelsAt = Date.now();
  return true;
}

// The machine file's roles (GET /machine/roles), for the New rig screen and
// the rack's channel edits: kept once it answers, and read again when the
// run changes (which tracks use each role is the running rig's), after a
// write, and after RETRY_MS while it fails.
async function refreshRoles(force = false) {
  const run = runKey();
  if (run !== state.rolesFor) force = true;
  if (!force && state.roles && state.roles.ok) return false;
  if (!force && state.rolesAt && Date.now() - state.rolesAt < RETRY_MS) return false;
  state.rolesFor = run;
  state.rolesAt = Date.now();
  const answer = await request("GET", "/machine/roles");
  // An answer for a run since replaced is dropped: the newer run's request
  // is out, and its answer is the one to keep.
  if (state.rolesFor !== run) return false;
  // The run this answer is about, set with it: `rolesFor` is set before the
  // request, so it cannot say whether `roles` is still the run before's. The
  // amp's tab (R.ampTab) is only decided from this run's.
  state.roles = answer;
  state.rolesRun = run;
  return true;
}

// The run, as the roles are kept by it: the rig up and when it started (a
// restart is a new run; a live switch, another rig's name).
function runKey() {
  const rig = state.health && state.health.ok ? state.health.body.rig || {} : {};
  return JSON.stringify([rig.running ? rig.config_name : null, rig.started_at ?? null]);
}

// One rig file's channels (GET /rigs/<rig>/channels), kept by rig; asked
// again after RETRY_MS while it fails, and at once (`force`) after a write.
// `ampToo` (with `force`, unless told otherwise): the channel panel's amp
// file read again with it, which a panel opening does not want, as it
// reads that file itself (`deskChannelOpened`).
async function refreshRigChannels(name, force = false, ampToo = force) {
  const had = state.rigChannels[name];
  if (!force && had && (had.ok || Date.now() - had.at < RETRY_MS)) return false;
  const answer = await request("GET", `/rigs/${encodeURIComponent(name)}/channels`);
  state.rigChannels[name] = { ...answer, at: Date.now() };
  // After a write (an Undo among them), the file the channel panel's Add amp
  // and Remove amp were drawn from is read again too, so they follow it.
  if (force && ampToo && state.deskAmp.file && state.deskAmp.file.rig === name) await refreshAmpFile();
  return true;
}

// GET /midi (#192): the devices, what each control may take, and the
// running rig's assignments. Read again when the run changes (a restart
// brings in what an assignment wrote), at once after an assignment, and after
// RETRY_MS while it fails; an answer for a run since replaced is dropped.
async function refreshMidi(force = false) {
  const run = runKey();
  if (run !== state.midiFor) force = true;
  if (!force && state.midi && state.midi.ok) return false;
  if (!force && state.midiAt && Date.now() - state.midiAt < RETRY_MS) return false;
  state.midiFor = run;
  state.midiAt = Date.now();
  const answer = await request("GET", "/midi");
  if (state.midiFor !== run) return false;
  state.midi = answer;
  // The run it answered for: one read before a restart says what waited then.
  state.midiRun = run;
  return true;
}

// GET /rig/reload (#142): whether the running rig's file differs from what
// plays, and what a reload would do. Every RELOAD_MS, at once (`force`)
// after a write; with no rig of channels up there is nothing to ask.
async function refreshReload(force = false) {
  const ru = state.reloadUi;
  const rig = state.health && state.health.ok ? state.health.body.rig || {} : {};
  if (!rig.running || !rig.rig) {
    if (!ru.look) return false;
    ru.look = null;
    return true;
  }
  if (!force && Date.now() - ru.lookAt < RELOAD_MS) return false;
  ru.lookAt = Date.now();
  const answer = await request("GET", "/rig/reload");
  const was = JSON.stringify(ru.look && ru.look.ok ? ru.look.body : null);
  ru.look = answer;
  // The file is what plays (another page reloaded, an Undo put it back): an
  // edit's Reload is answered, and goes, so it hides nothing (#256's review).
  if (answer.ok && answer.body.changed === false && answer.body.rig === rig.config_name) dropReloadOffer();
  return JSON.stringify(answer.ok ? answer.body : null) !== was;
}

// An edit's answer without its Reload, which is answered or no longer
// stands; its words stay.
function dropReloadOffer() {
  const w = state.wiring;
  if (w.result && w.result.offer && w.result.offer.op === "reload") {
    w.result = keepActId(w.result, { ...w.result, offer: null });
    return true;
  }
  return false;
}

// Every rig's channels, for "start from" and a strip's Load….
async function refreshAllRigChannels(force = false, ampToo = force) {
  const rigs = state.rigs && state.rigs.ok ? state.rigs.body.rigs : [];
  const fetched = await Promise.all(rigs.map((name) => refreshRigChannels(name, force, ampToo)));
  return fetched.some(Boolean);
}

// The running rig's own file, for the rack's inputs: read again when the run
// changes (a restart after an edit, a switch), which also closes the forms,
// since they were opened against the run before.
async function refreshRunningChannels() {
  const rig = state.health && state.health.ok ? state.health.body.rig || {} : {};
  if (!rig.running || !rig.rig) return false;
  const run = JSON.stringify([rig.config_name, rig.started_at ?? null, rig.rig]);
  const changed = run !== state.wiring.for;
  if (changed) {
    // The forms were opened against the run before, so they close; a write
    // in flight, and what the last one said, are kept, since they are about
    // the file and not the run (review, 2026-11-06: a poll landing mid-write
    // replaced the object the write's answer went to, and it was never shown).
    const was = state.wiring;
    const sameRig = was.for !== null && JSON.parse(was.for)[0] === rig.config_name;
    // A result shown is kept without its restart offer, which was for the
    // run before: the run has started again since, from the file.
    const result = sameRig && was.result ? keepActId(was.result, { ...was.result, offer: null }) : null;
    state.wiring = { ...freshWiring(), for: run, pending: was.pending, result };
  }
  return refreshRigChannels(rig.config_name, changed);
}

// Whether what the forms are built from has all arrived: the roles, the
// rigs, and every rig's channels ("start from"). The forms are drawn once it
// has, so they are not rebuilt under a finger as each answer comes in.
function filesReady({ sources = true } = {}) {
  if (!sources) return !!state.roles;
  const rigs = state.rigs && state.rigs.ok ? state.rigs.body.rigs : null;
  return !!state.roles && !!rigs && rigs.every((name) => name in state.rigChannels);
}

// The rack's channel edits, as they start and as a new run resets them:
// which channel's input is being changed (and to what), the Add channel
// draft, the write in flight, and what the last one said.
function freshWiring() {
  return { for: null, editing: null, change: null, adding: null, pending: false, result: null };
}

async function poll() {
  if (state.polling) return;
  state.polling = true;
  // Slow is the poll's, every question of it (`R.deskHeard`): only it sets
  // and clears this, so a push's own /health ending meanwhile hides nothing.
  state.pollAt = performance.now();
  clearTimeout(state.timer);
  const seq = ++state.pollSeq;
  try {
    // /health first, and /live only when it says a rig is up and still
    // (`R.readsLive`): a down rig is a state, and asking /live for it was a
    // console error a second (#111). The log answers whatever the rig.
    const health = await request("GET", "/health");
    const undoWrites = state.undo.writes;
    // Not while a burst of this page's writes goes on (a dial dragged), nor
    // while one is in flight, up to UNDO_WAIT_MS (`undoHeld`): `readUndo`
    // reads once they pause, and a read now would be stale.
    const readsUndo = health.ok && !state.undo.timer && !undoHeld();
    // /live less often while the push stream is open (A3): the answer held
    // stands meanwhile, if it is a good one of this run.
    const had = !!(state.live && state.live.ok && state.liveRun === R.runKeyOf(health));
    const asked = state.liveAsked;
    state.liveAsked = false;
    // The stream counts while it is open and heard on; one open and silent
    // for R.STREAM_QUIET_POLLS is gone without closing, and opened again.
    const stream = R.streamHeard({ open: !!state.stream && state.stream.readyState === 1,
      heardAt: state.streamHeardAt, since: state.streamSince, now: seq });
    const now = Date.now();
    if (stream.reopen) listenAgain();
    const readLive = R.pollReadsLive(health, { streaming: stream.streaming,
      asked, had, lastAt: state.liveAt, now, pollMs: POLL_MS });
    if (readLive) state.liveAt = Date.now();
    const own = R.readsLive(health) ? R.deskChannelAmps(health) : [];
    const [fresh, log, amp, record, undoNext, ownAmps] = await Promise.all([
      readLive ? request("GET", "/live") : null,
      health.ok ? request("GET", "/live/log") : null,
      // The amp is read when /live is, for the same reason: with no rig up
      // it can only be refused (#111).
      R.readsLive(health) ? request("GET", "/amp") : null,
      // And the recorder: with no rig up there is none (R.recordBar says so).
      R.readsLive(health) ? request("GET", "/record") : null,
      // What the one Undo would step back (#209): whatever the rig.
      readsUndo ? request("GET", R.UNDO_CALL.path) : null,
      // Each channel's own amp (ADR-0003), as the shared amp is read.
      Promise.all(own.map((c) => request("GET", `/channels/${encodeURIComponent(c)}/amp`))),
    ]);
    const live = readLive ? fresh : R.readsLive(health) && had ? state.live : null;
    const logBody = log && log.ok ? log.body : null;
    // See `pluginsDue`. Another rig is shown at once, so that nothing of the
    // rig before stays on the page taking input (review of #135: a knob of
    // the rig switched from, still drawn, would have sent its change to the
    // rig switched to); with no plugins held for it, and its chain held
    // back meanwhile (`state.reading`, `chainRegion`). The same rig's new
    // chains are shown with the plugins already held. Either way the
    // plugins are read after, and drawn when they come.
    const switches = R.switchesSeen(state.switches, logBody,
      health.ok ? (health.body.agent || {}).started_at ?? null : null);
    const due = live && live.ok ? pluginsDue(live.body, rigIdentity(health, switches)) : null;
    const another = !!due && due.rig !== state.pluginsRig;
    state.health = health;
    if (health.ok) state.heard = { health, live };
    noteLastRig(health);
    noteRefusalsOver(health, seq);
    settleHeld(health, seq);
    // Each control's light, from /health's counts (#192): a count that moved since the last poll lights it.
    state.pedalUi.lights = R.pedalLights(state.pedalUi.lights, health, pedalBoard().controller, Date.now());
    state.live = live;
    // The run this /live answer is of, for what a dismissal may forget (#261).
    state.liveRun = live ? R.runKeyOf(health) : null;
    state.amp = amp;
    state.channelAmps = Object.fromEntries(own.map((c, i) => [c, ownAmps[i]]));
    noteRecord(record);
    state.log = logBody;
    noteElsewhere(logBody, health.ok ? (health.body.agent || {}).started_at ?? null : null);
    // Read before a write of this page's landed, it may not name the newest
    // step: `readUndo`'s, sent after, does. Not read, it is left as it was.
    if (state.undo.writes === undoWrites && (readsUndo || !health.ok)) undoSettled(undoNext);
    state.switches = switches;
    state.seq = seq;
    if (readLive || !live) state.liveSeq = seq;
    // The visualiser (screensaver.js, #176) runs only while a rig is up, and
    // shows while one is brought up (#230).
    state.command = R.visualiserCommand(state.command, health);
    document.dispatchEvent(new CustomEvent("sushi-rig:health", { detail: {
      running: R.visualiserRigRunning(health), restarting: state.command.restarting } }));
    if (another) {
      Object.assign(state, { plugins: null, pluginsError: null, pluginsFor: null, pluginsRig: due.rig });
      state.reading = { rig: due.rig, since: Date.now() };
      setTimeout(render, HOLD_MS + 20);  // the hold's bound, if the answer is slower
    }
    render();
    if (due) {
      Object.assign(state, await readPlugins(due));
      if (state.reading && state.reading.rig === due.rig) state.reading = null;
      render();
    }
    inBackground("profiles", refreshProfiles);
    inBackground("names", refreshNames);
    inBackground("rigs", refreshRigs);
    // And for Add amp's picker (#246), on a rig whose file has no amp.
    if ((amp && (amp.ok || (amp.body || {}).add_amp === true)) || own.length) inBackground("amp models", refreshAmpModels);
    // The pedals on the desk: what each unit's pedal key shows and offers.
    if (state.screen === "desk" && health.ok && (health.body.rig || {}).running && (health.body.rig || {}).rig) {
      inBackground("midi", refreshMidi);
      // And the running rig's file and the machine's roles, as the rack's
      // strips read them: which channels a blend drives (a strip's fader),
      // and a channel's input, order, load and remove in the panel.
      inBackground("roles", refreshRoles);
      inBackground("running channels", refreshRunningChannels);
    }
    // Whether the running rig's file differs from what plays (#142).
    inBackground("reload", refreshReload);
    // The setlists (#224) while they are on screen.
    if (setlistsShown()) inBackground("setlists", refreshSetlists);
    // The desk's Rigs tab: every rig's channels for its words, and while New
    // rig's form is open the roles too, as the New rig screen reads them.
    if (deskLibTab() === "rigs") {
      inBackground("rig channels", refreshAllRigChannels);
      if (state.deskLib.rigOpen === "new") inBackground("roles", refreshRoles);
      deskSavesRead(false);
    }
  } finally {
    state.polling = false;
    state.pollAt = null;
    state.timer = setTimeout(poll, POLL_MS);
    // A change pushed or kicked while this poll was reading may be newer than
    // what it read: read again now, not in a second. A microtask, not a
    // timer: the push alone brings it.
    if (state.pollAgain) { state.pollAgain = false; queueMicrotask(poll); }
  }
}

// A press's answer shown on its key (`muteUi.held`, `liveModeUi.held`)
// until a poll begun after it has read /health (`R.unconfirmedOver`'s rule):
// the key then reads the agent again. The kick after the press makes that
// poll read /live too, which Mute all's key reads.
function settleHeld(health, seq) {
  for (const ui of [state.muteUi, state.liveModeUi]) {
    if (ui.held && R.unconfirmedOver(ui.held, health, seq)) ui.held = null;
  }
}

function heldValue(ui) {
  return ui.held ? ui.held.value : null;
}

// GET /record's answer, and the base the elapsed time counts on from.
function noteRecord(record) {
  const ended = R.takeEnded(state.takeRunning, record);
  state.record = record;
  const body = record && record.ok ? record.body : null;
  state.recordBase = body && body.state === "recording"
    ? { elapsed: body.elapsed, at: Date.now(), name: body.name, started_at: body.started_at } : null;
  if (state.recordBase) state.takeRunning = state.recordBase;
  else if (ended) state.takeRunning = null;
  if (ended) takeStopped(ended);
}

// A take's cover (#228). When a take stops, however it stopped and from
// whichever page, this page asks the visualiser (screensaver.js, by the
// "sushi-rig:cover" event) for a frame: the one it is drawing, or the last
// it drew before it went if that was during the take (`since`). With none
// (no visualiser here, or not shown during the take) this page sends
// nothing. A frame is sent as a PNG to POST /record/cover, which keeps the
// first a take is sent: another page's, sent first, is the one kept. Asked
// once a take, by its name and which take of that name it was (`run`, when
// it began), so a retake under the same name on a page left open is asked
// too; never in the way of anything: nothing waits for it and nothing is
// said of it, only kept (`state.cover`) for the tests.
const coversAsked = new Set();
function takeStopped({ name, since, run }) {
  const key = JSON.stringify([name, run]);
  if (coversAsked.has(key)) return;
  coversAsked.add(key);
  let frame = null;
  document.dispatchEvent(new CustomEvent("sushi-rig:cover", { detail: { since, reply: (canvas) => { frame = canvas; } } }));
  if (!frame) { state.cover = { name, status: null, code: "no_frame" }; return; }
  frame.toBlob((blob) => {
    if (!blob) { state.cover = { name, status: null, code: "no_png" }; return; }
    sendCover(name, blob);
  }, "image/png");
}

async function sendCover(name, blob) {
  let status = 0, code = null;
  try {
    const response = await fetch(R.coverCall(name), { method: "POST", cache: "no-store", body: blob,
      headers: { "x-sushi-rig-page": PAGE_ID, "content-type": "image/png" } });
    status = response.status;
    try { code = (await response.json()).code || null; } catch { /* not JSON */ }
  } catch { /* the agent did not answer: no cover from here */ }
  state.cover = { name, status, code };
  kick();
  // The Takes tab, if it shows, read the list before the cover was written.
  if (status === 200 && (state.player.open || deskLibTab() === "takes")) readTakes();
}

// After a gesture that changes the rig's structure, or a change the agent
// pushed (#139): read it now, not in a second. A poll already reading may
// have read before the change, so one more follows it (`pollAgain`); kicks
// while it reads are one poll, not one each.
function kick() {
  // A kick reads the rig whatever the cadence (`R.pollReadsLive`'s `asked`).
  state.liveAsked = true;
  if (state.polling) state.pollAgain = true;
  else poll();
}

// The agent's pushed changes (#139, GET /events): each `changed` event says
// what changed, and the page polls at once, so a knob turned on another
// device moves here without waiting for the second. The event carries no
// state: the poll is the one place answers are put together. On a reconnect
// (the agent restarted, the Wi-Fi came back) the page polls too, since
// changes may have been missed meanwhile. Without EventSource, or with the
// stream down, the poll carries on as before.
//
// Only while the page is shown: a stream holds one of the six connections a
// browser keeps to the agent over HTTP/1.1, which every tab of the page
// shares, so a tab in the background gives its stream up and polls alone.
//
// A stream counts only once the agent has said something on it, and while
// it goes on doing so (`R.streamHeard`): its hello, each change, and a
// heartbeat every 15 s when there is none. One left open with nothing on it
// (the far end gone without closing) is the poll's to notice, and to open
// again (`listenAgain`). The first open reads the rig too, when a read of it
// began before the stream was there to say what changed after (the review
// of #356).
function listen() {
  if (typeof EventSource === "undefined" || state.stream || document.visibilityState === "hidden") return;
  const source = new EventSource(EVENTS_PATH);
  state.stream = source;
  state.streamSince = state.pollSeq;
  state.streamHeardAt = null;
  const heard = () => { if (state.stream === source) state.streamHeardAt = state.pollSeq; };
  source.addEventListener("open", () => {
    if (state.streamed || state.liveAt !== null) kick();
    state.streamed = true;
  });
  source.addEventListener("hello", heard);
  source.addEventListener("heartbeat", heard);
  source.addEventListener("changed", (event) => { heard(); pushed(event); });
  source.addEventListener("error", () => {
    if (source.readyState !== EventSource.CLOSED || state.stream !== source) return;
    state.stream = null;
    setTimeout(listen, RETRY_MS);
  });
}

function listenAgain() {
  if (state.stream) { state.stream.close(); state.stream = null; }
  listen();
}

// A push. One that names only "midi" reads /health alone (`readLights`): the
// agent says "midi" for what /health says of MIDI (a control's count, its
// light; the last message and what became of it), and adds "live" when the
// message moved a parameter (a CC Sushi maps: a sweep, a volume, a blend; a
// heel's snap), so a footswitch's light is /health alone and a pedal swept
// is a read of the rig. Any other reads the whole rig, but not at once in
// two cases:
// - while this page's own write is in flight, or within PUSH_HELD_MS of its
//   end: a poll landing between a write and what the page does with its
//   answer (closing a panel, putting the focus back, a second write that
//   follows the first) drew the rig half-way through and took the focus
//   with it. The answer usually comes before the push does, so this is by
//   time, not by the write still being in flight;
// - within PUSH_LIVE_MS of the last push that read it: one more read, at
//   the end of that, covers everything pushed meanwhile.
function pushed(event) {
  let what = null;
  try { what = JSON.parse(event.data).what; } catch { /* no list: read everything */ }
  if (Array.isArray(what) && what.length && what.every((w) => w === "midi")) { readLights(); return; }
  state.pushWaiting = true;
  settlePush();
}
function settlePush() {
  clearTimeout(state.pushTimer);
  state.pushTimer = null;
  if (!state.pushWaiting) return;
  const now = Date.now();
  const wait = Math.max(state.writing ? PUSH_HELD_MS : 0, PUSH_HELD_MS - (now - state.lastWriteEnd),
    PUSH_LIVE_MS - (now - state.pushedAt));
  if (wait > 0) { state.pushTimer = setTimeout(settlePush, wait); return; }
  state.pushWaiting = false;
  state.pushedAt = now;
  kick();
}

// The pedals' lights alone (#192, #139): /health's MIDI, without /live.
// What it read is kept only if no poll began meanwhile (a poll's /health is
// as new or newer, and is the page's to keep), and only if it shows the same
// run and nothing running that the page drew; otherwise it is a whole poll
// after all. A "midi" push while one is reading asks for one more after it.
async function readLights() {
  if (state.lightsReading) { state.lightsAgain = true; return; }
  if (state.polling || !state.health || !state.health.ok) return;
  state.lightsReading = true;
  state.lightsAgain = false;
  const seq = state.pollSeq;
  try {
    const health = await request("GET", "/health");
    if (state.polling || state.pollSeq !== seq || !state.health || !state.health.ok) return;
    const same = (h) => {
      const rig = h.body.rig || {};
      return JSON.stringify([rig.running ? rig.config_name : null, rig.started_at ?? null, (h.body.agent || {}).busy ?? null]);
    };
    if (!health.ok || same(health) !== same(state.health)) { kick(); return; }
    state.health = health;
    state.pedalUi.lights = R.pedalLights(state.pedalUi.lights, health, pedalBoard().controller, Date.now());
    render();
  } finally {
    state.lightsReading = false;
    if (state.lightsAgain) { state.lightsAgain = false; queueMicrotask(readLights); }
  }
}

document.addEventListener("visibilitychange", () => {
  if (document.visibilityState !== "hidden") { listen(); return; }
  if (state.stream) { state.stream.close(); state.stream = null; }
});

// GET /rig/load beside the poll, at its own pace, and only while a rig is up
// and still: with none, there is nothing to read and the tiles say so. The
// tiles are decided here, when an answer arrives, since "rising" compares it
// with the one before (`R.xrunsStep`, per node); the count starts again for
// each rig run (its name and start).
async function pollLoad() {
  clearTimeout(state.loadTimer);
  try {
    if (R.readsLive(state.health)) {
      const answer = await request("GET", "/rig/load");
      const rig = state.health && state.health.ok ? state.health.body.rig || {} : {};
      const run = JSON.stringify([rig.config_name ?? null, rig.started_at ?? null]);
      if (run !== state.xrunsFor) { state.xruns = null; state.xrunsFor = run; }
      state.load = answer;
      const step = answer.ok ? R.xrunsStep(state.xruns, answer.body) : null;
      if (step) state.xruns = step.seen;
      state.loadView = R.loadTiles(answer, true, step);
      // The visualiser (screensaver.js, #176) stops itself if these rise while it listens.
      if (step) document.dispatchEvent(new CustomEvent("sushi-rig:xruns", { detail: { count: step.seen.count, run } }));
    } else {
      state.load = null;
      state.loadView = null;
    }
    render();
  } finally {
    state.loadTimer = setTimeout(pollLoad, LOAD_MS);
  }
}

// ---------------------------------------------------------------- DOM helpers

function h(tag, attrs = {}, ...children) {
  const el = tag === "svg" || tag === "circle" || tag === "path" || tag === "rect"
    ? document.createElementNS("http://www.w3.org/2000/svg", tag) : document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : String(v));
  }
  for (const c of children.flat()) if (c !== null && c !== undefined && c !== false) el.append(c instanceof Node ? c : String(c));
  return el;
}

// Rebuild a region only when what it shows has changed, so a poll does not
// replace a button under a finger between its press and its release.
function patch(el, key, build) {
  if (state.keys.get(el) === key) return false;
  el.replaceChildren(...[build()].flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false));
  state.keys.set(el, key);
  return true;
}

function swatch(unit) {
  let hash = 0;
  for (const ch of unit.uri || unit.name) hash = (hash * 31 + ch.charCodeAt(0)) >>> 0;
  return SWATCHES[hash % SWATCHES.length];
}

const lockIcon = () => h("svg", { width: 14, height: 14, viewBox: "0 0 16 16", "aria-hidden": "true", class: "icon" },
  h("rect", { x: 3, y: 7, width: 10, height: 7, rx: 1.5 }), h("path", { d: "M5.5 7V5a2.5 2.5 0 0 1 5 0V7" }));

// ---------------------------------------------------------------- controls

function liveBody() { return state.live && state.live.ok ? state.live.body : null; }

// A value as text, in the control's units: the field under a knob, beside a
// fader, on the stage's levels and the master (2026-11-06). Clicking it
// selects what is there, so a value is typed over, not into. Enter or
// leaving the field commits; Escape puts the value back. `commit(text)`
// decides: `{ok: true, text}` (what to show now) or `{ok: false, why}`,
// refused in place, nothing sent. `show(text)` is the poll's: it never
// writes into a field that has the focus, so a value being typed is not
// pulled from under the fingers once a second.
function valueField(aria, commit, name = null) {
  const input = h("input", {
    type: "text", class: "value-field", name, "aria-label": aria, autocomplete: "off", spellcheck: "false",
    autocapitalize: "none", inputmode: "decimal", enterkeyhint: "done",
  });
  let shown = "";
  let selecting = false;
  // Whether the player has typed since the field took the focus. Only typed
  // text is ever committed: a field left untouched while the value moved
  // under it (the wheel, a pedal, another page) shows the value again on
  // blur or Enter, and never sends the text it had (review, 2026-11-07: a
  // blur committed the stale text and undid the scroll).
  let dirty = false;
  const clearBad = () => { input.classList.remove("bad"); input.removeAttribute("aria-invalid"); input.title = ""; };
  const refresh = () => { clearBad(); input.value = shown; dirty = false; delete input.dataset.typed; };
  input.addEventListener("focus", () => { selecting = true; dirty = false; delete input.dataset.typed; input.select(); });
  input.addEventListener("input", () => { dirty = true; input.dataset.typed = "1"; });
  // A click's mouseup would put the caret where it landed, undoing the select.
  input.addEventListener("mouseup", (event) => { if (selecting) { event.preventDefault(); selecting = false; } });
  input.addEventListener("pointerdown", (event) => event.stopPropagation());
  const done = (said) => {
    if (said.ok) { clearBad(); shown = said.text; input.value = said.text; dirty = false; delete input.dataset.typed; return true; }
    input.classList.add("bad");
    input.setAttribute("aria-invalid", "true");
    input.title = said.why;
    return false;
  };
  input.addEventListener("keydown", (event) => {
    event.stopPropagation();  // a knob's arrow keys are the dial's, not the field's
    if (event.key === "Enter") {
      event.preventDefault();
      if (dirty) done(commit(input.value));
      else refresh();
      input.select();
    } else if (event.key === "Escape") {
      event.preventDefault();
      refresh();
      input.blur();
    }
  });
  input.addEventListener("blur", () => {
    selecting = false;
    // Leaving commits what was typed; what cannot be read, or nothing typed,
    // is the value as it is now.
    if (!dirty || !done(commit(input.value))) refresh();
  });
  return {
    input,
    // The control's own gestures (its dial, fader or wheel) take the value
    // from the field: leaving it commits what was typed, as a blur does,
    // and the field then follows the value again.
    release() { if (document.activeElement === input) input.blur(); },
    // What was typed, forgotten unsent: for a field about to be taken out
    // of the page, its text given to the field built in its place.
    forget() { dirty = false; delete input.dataset.typed; },
    // What was typed, dropped: the field shows the value again, and a blur
    // after sends nothing (a strip kept across a change of rig).
    drop() { refresh(); },
    show(text) {
      shown = text;
      if (document.activeElement !== input) { input.value = text; clearBad(); }
    },
  };
}

// The gestures that set a value, the same on a knob's dial, a fader and a
// level: a vertical drag with the pointer captured (`R.dragPosition`, fine
// with shift or a second finger), the wheel (`R.scrolled`), and the keys
// (`R.stepped`). `get()` is the value now (normalised), `set(v)` sends it.
// The wheel is taken only over `target` itself (the dial, the fader), only
// when `settable()`, and only when meant (`R.takesWheel`): otherwise it is
// the page's, and scrolls it.
function bindGestures(target, ctrl, get, set, { drag: draggable = true, field = null, settable = () => true, across = null } = {}) {
  const release = (event) => { if (field && event.target !== field.input) field.release(); };
  for (const type of ["pointerdown", "keydown"]) target.addEventListener(type, release);
  let wheelRest = 0;
  wheelControl(target, settable, (event) => {
    release(event);
    const { notches, rest } = R.wheelNotches(wheelRest, event.deltaY, event.deltaMode);
    wheelRest = rest;
    if (!notches) return;
    const v = R.scrolled(ctrl, get(), notches, event.shiftKey);
    if (v !== get()) set(v);
  });
  let drag = null;
  // The drag ends, whatever ended it: its pointer released or cancelled, or
  // its capture lost (the dial taken out of the page, the browser taking the
  // pointer). A drag left set when its pointer was gone made every later
  // press a "second finger", jumping from a stale height, and held its row
  // open for good (review of #135).
  // The page is drawn again after, outside whatever event ended the drag:
  // a row held unchanged under the drag (`unitSlot`) takes its changes then.
  const stop = () => { drag = null; delete target.dataset.dragging; setTimeout(render, 0); };
  // A finger on a dial where `across()` says so (the desk on a phone): the
  // page scrolls under it unless it goes across first (`R.deskTouchAcross`),
  // and then the dial turns, right for up. Until then nothing is taken.
  let pend = null;
  const begin = (event, x = null) => {
    target.setPointerCapture(event.pointerId);
    drag = { id: event.pointerId, y: event.clientY, x, p: R.positionOf(ctrl, get() ?? 0), held: null, pointers: new Set([event.pointerId]) };
    // A row in use is neither minimised nor moved under the hand (`dragging`).
    target.dataset.dragging = String(event.pointerId);
    target.focus({ preventScroll: true });
  };
  if (draggable && across) {
    target.addEventListener("touchmove", (event) => { if (drag && drag.x !== null) event.preventDefault(); }, { passive: false });
    for (const type of ["pointerup", "pointercancel"]) {
      target.addEventListener(type, (event) => { if (pend && event.pointerId === pend.id) pend = null; });
    }
  }
  if (draggable) {
    target.addEventListener("pointerdown", (event) => {
      if (drag && !target.hasPointerCapture(drag.id)) stop();  // a drag whose pointer was lost unseen
      if (!drag && across && event.pointerType === "touch" && across()) {
        pend = { id: event.pointerId, x: event.clientX, y: event.clientY };
        return;
      }
      if (drag) {
        // A second finger on the control while the first drags: fine.
        drag.pointers.add(event.pointerId);
        event.preventDefault();
        return;
      }
      if (event.button !== undefined && event.button > 0) return;
      begin(event);
      event.preventDefault();
    });
    target.addEventListener("lostpointercapture", (event) => {
      // A finger's press the page left alone was captured where it landed
      // (the face, a tick): taking it for the dial loses that capture, and
      // that loss, bubbling up, is not the dial's.
      if (drag && drag.x !== null && event.target !== target) return;
      if (drag && event.pointerId === drag.id) stop();
    });
    target.addEventListener("pointermove", (event) => {
      if (pend && event.pointerId === pend.id) {
        const intent = R.deskTouchAcross(event.clientX - pend.x, event.clientY - pend.y);
        if (intent) pend = null;
        if (intent === "turn") begin(event, event.clientX);
        return;
      }
      if (!drag || event.pointerId !== drag.id) return;
      // Across (a finger on a phone): right is up, as a dial's pointer goes.
      const dy = drag.x !== null ? drag.x - event.clientX : event.clientY - drag.y;
      drag.y = event.clientY;
      if (drag.x !== null) drag.x = event.clientX;
      if (!dy) return;
      const fine = event.shiftKey || drag.pointers.size > 1;
      drag.p = R.dragPosition(drag.p, dy, fine);
      const raw = R.valueAt(ctrl, drag.p);
      const held = fine ? { v: raw, held: null } : R.sticky(ctrl, raw, drag.held);
      drag.held = held.held;
      if (held.v !== get()) set(held.v);
    });
    const end = (event) => {
      if (!drag) return;
      drag.pointers.delete(event.pointerId);
      if (event.pointerId === drag.id) stop();
    };
    target.addEventListener("pointerup", end);
    target.addEventListener("pointercancel", end);
  }
  target.addEventListener("keydown", (event) => {
    const steps = { ArrowUp: 1, ArrowRight: 1, ArrowDown: -1, ArrowLeft: -1, PageUp: 10, PageDown: -10 };
    let v;
    if (event.key in steps) v = R.stepped(ctrl, get() ?? 0, steps[event.key], event.shiftKey);
    else if (event.key === "Home") v = R.valueAt(ctrl, 0);
    else if (event.key === "End") v = R.valueAt(ctrl, 1);
    else return;
    event.preventDefault();
    set(v);
  });
}

// When the page last scrolled, for `R.takesWheel`: a wheel that is scrolling
// the page carries on scrolling it over a control the pointer passes.
let pageScrolledAt = -Infinity;
window.addEventListener("scroll", () => { pageScrolledAt = Date.now(); }, { capture: true, passive: true });

// The wheel over `el`, given to `turn(event)` when `R.takesWheel` says it is
// the control's, and left to the page (no preventDefault) when not.
// `refused`, where given: for a wheel meant for the control (as the rule
// above has it, were it settable) while it is not, what to say instead
// (`{text, title}`), or null. Said, the wheel is the control's ("Pedal
// sets it" on a fader a pedal drives, as a press and a key say it);
// nothing to say, it is the page's, as ever: a fader held in Play, say,
// is scrolled past under a thumb.
function wheelControl(el, settable, turn, refused = null) {
  let enteredAt = null;
  el.addEventListener("pointerenter", () => { enteredAt = Date.now(); });
  el.addEventListener("pointerleave", () => { enteredAt = null; });
  el.addEventListener("wheel", (event) => {
    const now = Date.now();
    if (enteredAt === null) enteredAt = now;  // arrived under a still pointer: the rest starts now
    const meant = { focused: document.activeElement === el, now, enteredAt, scrolledAt: pageScrolledAt };
    if (!R.takesWheel({ settable: settable(), ...meant })) {
      const no = refused && R.takesWheel({ settable: true, ...meant }) ? refused() : null;
      if (no) {
        event.preventDefault();
        deskRefuse(no);
      }
      return;
    }
    event.preventDefault();
    turn(event);
  }, { passive: false });
}

// A typed value for a control, for `valueField`: parsed, clamped, sent.
function typedInto(ctrl, set, format = (v) => R.formatValue(ctrl, v)) {
  return (text) => {
    const said = R.parseTyped(ctrl, text);
    if (!said.ok) return said;
    set(said.v);
    return { ok: true, text: format(said.v) };
  };
}

// How a knob reaches what it shows: one parameter, or for a profile's
// control of several (`R.makeMix`), each parameter it drives. `send(v)` sets
// it, `read(ctx)` is what to show (the value a send in flight will leave, as
// `sender.displayed` says, else the poll's), `failed()` a refusal to show.
// A mix is only ever read on a poll: what it shows is where its parameters
// are (`R.mixPosition`, the nearest point of its curve), and nothing is sent
// until it is turned, so a page that loads never moves the sound.
function parameterIo(unit, ctrl) {
  const key = `p\u0000${unit.name}\u0000${ctrl.name}`;
  return {
    send: (v) => sender.change(key, v, (x) => ({ path: "/live/parameter", json: { processor: unit.name, parameter: ctrl.name, value: x } })),
    read: (ctx) => ({ v: sender.displayed(key, R.valueOf(ctx.live, unit.name, ctrl.name), ctx.seq), notes: [] }),
    failed: () => failedSaid(key),
  };
}

function mixIo(unit, ctrl) {
  // One key for the whole control: each turn is one POST /live/parameters
  // of all its levels, so one log entry and one undo, like a step of any
  // knob, and all or none.
  const key = `m\u0000${unit.name}\u0000${ctrl.name}`;
  // Where turning starts from (`R.mixAnchor`), and where it last sent the
  // knob: while the levels are where that put them, the knob is there;
  // otherwise (a load, an undo, another page, a pedal) it starts again
  // from what the levels are, so nothing jumps on the next turn.
  let anchor = null, at = null;
  return {
    send: (v) => {
      if (!anchor) return;  // nothing read yet: nothing to turn from
      at = v;
      const json = (x) => ({
        path: "/live/parameters",
        json: { processor: unit.name, parameters: Object.fromEntries(R.mixPath(ctrl, anchor, x).map((t) => [t.parameter, t.value])) },
      });
      sender.change(key, v, json);
    },
    read: (ctx) => {
      const values = {};
      for (const d of ctrl.drives) values[d.parameter] = R.valueOf(ctx.live, unit.name, d.parameter);
      const pending = sender.busy(key) ? sender.displayed(key, null, ctx.seq) : null;
      if (pending !== null) return { v: pending, notes: [] };
      if (!(anchor && R.onMixPath(ctrl, anchor, at, values))) {
        anchor = R.mixAnchor(ctrl, values);
        at = anchor ? anchor.m0 : null;
      }
      if (!anchor) return { v: null, notes: [] };
      const off = R.mixPath(ctrl, anchor, at).some((t, i) => Math.abs(t.value - R.mixTargets(ctrl, at)[i].value) > R.MIX_OFF_CURVE);
      return { v: at, notes: off ? ["off Mix's curve: turning moves each level from where it is"] : [] };
    },
    failed: () => failedSaid(key),
  };
}

function knob(unit, ctrl, size) {
  const key = ctrl.kind === "mix" ? `m\u0000${unit.name}\u0000${ctrl.name}` : `p\u0000${unit.name}\u0000${ctrl.name}`;
  const io = ctrl.kind === "mix" ? mixIo(unit, ctrl) : parameterIo(unit, ctrl);
  const inert = ctrl.readOnly || ctrl.missing;
  const r = size === "big" ? 26 : 13, w = size === "big" ? 6 : 4, box = 2 * r + 2 * w;
  const sweep = 1.5 * Math.PI * r, round = 2 * Math.PI * r;
  const arc = h("circle", { cx: box / 2, cy: box / 2, r, class: "arc", "stroke-width": w, transform: `rotate(135 ${box / 2} ${box / 2})` });
  const note = h("span", { class: "note" });
  const dial = h("span", {
    class: "dial", role: "slider", tabindex: inert ? -1 : 0, "data-focus": `dial ${ctrl.name}`,
    "aria-label": `${unit.name} ${ctrl.label}`, "aria-valuemin": 0, "aria-valuemax": 100,
    "aria-readonly": inert ? "true" : null,
  }, h("svg", { width: box, height: box, viewBox: `0 0 ${box} ${box}`, "aria-hidden": "true" },
    h("circle", { cx: box / 2, cy: box / 2, r, class: "track", "stroke-width": w, "stroke-dasharray": `${sweep} ${round}`, transform: `rotate(135 ${box / 2} ${box / 2})` }),
    arc));
  let current = null;
  let readNotes = [];
  const set = (v) => {
    v = Math.min(1, Math.max(0, v));
    io.send(v);
    readNotes = [];
    draw(v);
  };
  // Named, so a row rebuilt round it can give back what was being typed (`giveBack`).
  const field = valueField(`${unit.name} ${ctrl.label} value`, typedInto(ctrl, set), `knob-${unit.name}-${ctrl.name}`);
  field.input.dataset.focus = `field ${ctrl.name}`;
  if (inert) field.input.readOnly = true;
  const el = h("div", { class: `knob k-${size}${inert ? " inert" : ""}`, "data-control": key, title: ctrl.description || null },
    dial, h("span", { class: "text" }, field.input, h("span", { class: "label", title: ctrl.label }, ctrl.label), note));
  // Every note is said in one line that is always there, so a refusal
  // arriving or going does not move anything (2026-11-06); the whole of it
  // is in its title.
  const draw = (v) => {
    current = v;
    const p = v === null ? 0 : R.positionOf(ctrl, v);
    arc.setAttribute("stroke-dasharray", `${p * sweep} ${round}`);
    const text = R.formatValue(ctrl, v);
    field.show(text);
    dial.setAttribute("aria-valuenow", Math.round(p * 100));
    dial.setAttribute("aria-valuetext", text);
    const failed = io.failed();
    const notes = [...ctrl.notes, ...readNotes];
    if (ctrl.missing) notes.unshift("not on the running plugin");
    else if (ctrl.readOnly) notes.unshift("read-only");
    if (failed) notes.unshift(failed.charAt(0).toLowerCase() + failed.slice(1));
    note.textContent = notes.join(" · ");
    note.title = note.textContent;
    el.classList.toggle("failed", !!failed);
  };
  if (!inert) bindGestures(dial, ctrl, () => current, set, { field });
  state.updaters.push((ctx) => {
    const read = io.read(ctx);
    readNotes = read.notes;
    draw(read.v);
  });
  return el;
}

function toggle(unit, ctrl) {
  const key = `p\u0000${unit.name}\u0000${ctrl.name}`;
  const value = h("span", { class: "value" });
  const el = h("button", { class: "switch", "aria-label": `${unit.name} ${ctrl.label}`, disabled: ctrl.readOnly || ctrl.missing,
    "data-focus": `toggle ${ctrl.name}` },
    h("span", { class: "label" }, ctrl.label), value);
  let current = null;
  el.addEventListener("click", () => {
    const v = R.valueAt(ctrl, R.isOn(ctrl, current) ? 0 : 1);
    sender.change(key, v, (x) => ({ path: "/live/parameter", json: { processor: unit.name, parameter: ctrl.name, value: x } }));
    render();
  });
  state.updaters.push((ctx) => {
    current = sender.displayed(key, R.valueOf(ctx.live, unit.name, ctrl.name), ctx.seq);
    value.textContent = R.formatValue(ctrl, current);
    el.setAttribute("aria-pressed", String(R.isOn(ctrl, current)));
    el.classList.toggle("failed", state.failed.has(key));
  });
  return el;
}

function selector(unit, ctrl) {
  const key = `p\u0000${unit.name}\u0000${ctrl.name}`;
  const select = h("select", { "aria-label": `${unit.name} ${ctrl.label}`, disabled: ctrl.readOnly || ctrl.missing,
    "data-focus": `select ${ctrl.name}` }, ctrl.choices.map((c) => h("option", { value: c.value }, c.label)));
  select.addEventListener("change", () => {
    const v = R.normalisedOf(ctrl, Number(select.value));
    sender.change(key, v, (x) => ({ path: "/live/parameter", json: { processor: unit.name, parameter: ctrl.name, value: x } }));
  });
  state.updaters.push((ctx) => {
    if (document.activeElement === select) return; // not while it is being chosen from
    const v = sender.displayed(key, R.valueOf(ctx.live, unit.name, ctrl.name), ctx.seq);
    // Only a choice the value is on: a value between two is shown as none
    // chosen, with the number in the title, rather than as the nearer one.
    const real = v === null ? null : R.realOf(ctrl, v);
    const on = real === null ? null : ctrl.choices.find((c) => Math.abs(c.value - real) < 1e-6 * Math.max(1, Math.abs(real)));
    select.value = on ? String(on.value) : "";
    select.title = on ? "" : `not on a choice: ${R.formatValue(ctrl, v)}`;
  });
  return h("label", { class: "selector" }, h("span", { class: "label" }, ctrl.label), select);
}

function control(unit, ctrl, size) {
  if (ctrl.kind === "mix") return knob(unit, ctrl, size);
  if (ctrl.control === "toggle" || ctrl.scale === "toggle") return toggle(unit, ctrl);
  if (ctrl.control === "selector" && ctrl.choices) return selector(unit, ctrl);
  return knob(unit, ctrl, size);
}

// ---------------------------------------------------------------- shared regions

// The lock, and the desk's Play and Edit, which are the same thing (locked
// is Play): what a press decided (`R.modePress`) done to the one flag and
// its one arming, whichever screen it was pressed on. "lock": on, at once.
// "arm": the first of the two presses that take it off, let go after
// UNLOCK_MS. "unlock": off, and every "Locked:" refusal said goes with it.
// "disarm": the first press let go.
// `armedAt`: when the first press was, for the desk's message line, set
// here whichever screen armed it and cleared whenever the arming ends.
let armedAt = null;
function modeDo(act) {
  if (act === "lock") { state.locked = true; writeLocked(true); }
  else if (act === "arm") {
    state.armed = true;
    armedAt = Date.now();
    state.armTimer = setTimeout(() => { state.armed = false; armedAt = null; render(); }, UNLOCK_MS);
  } else if (act === "unlock") {
    clearTimeout(state.armTimer);
    state.armed = false; state.locked = false; writeLocked(false);
    armedAt = null;
    forgetLockRefusals();
    deskHeldForget();
  } else if (act === "disarm") {
    clearTimeout(state.armTimer);
    state.armed = false;
    armedAt = null;
  }
  render();
}

// Load and xruns from pw-top (GET /rig/load, `R.loadTiles`), and the amp.
// What is not known is said as such rather than left off: a screen that
// looked the same with these unknown would be lying by omission.
function tileViews(health) {
  const rig = health && health.ok ? health.body.rig || {} : {};
  const measured = state.loadView && R.readsLive(health) ? state.loadView : R.loadTiles(null, !!rig.running, null);
  return [...measured, { k: "AMP", v: rig.amp_model ? R.modelName(rig.amp_model) : "none", s: null, title: rig.amp_model || null, tone: "" }];
}

// "File changed" (#142), from GET /rig/reload, for the rig drawn now only,
// and not while the agent is busy (a switch or an edit under way changes
// the file and the run one after the other).
function fileChangedNow() {
  const rig = state.health && state.health.ok ? state.health.body.rig || {} : {};
  const agent = state.health && state.health.ok ? state.health.body.agent || {} : {};
  const look = state.reloadUi.look;
  if (!rig.running || agent.busy || state.reloadUi.pending || !look || !look.ok || look.body.rig !== rig.config_name) return null;
  return R.fileChanged(look);
}

// Every problem, dismissed or not; `from` is the source it was read from,
// for forgetting a dismissal once it has cleared (R.keepDismissed).
function problems() {
  const out = [];
  // A failed read's box is keyed by /live's state (R.liveReadKey), so its source is /live.
  for (const p of R.agentProblems(state.health, state.live)) out.push({ kind: "agent", ...p, from: p.id ? "live" : "agent" });
  // The running rig's file differs from what plays (#142): a state of the
  // rig, said in a word; Reload is offered in the activity zone.
  const changed = fileChangedNow();
  if (changed) out.push({ kind: "file file-changed", title: changed.title, reason: changed.detail, from: "file" });
  if (state.pluginsError) out.push({ kind: "page", title: "Which plugin each processor is", reason: `${state.pluginsError}: every card shows its parameters in a plain list, without profiles`, from: "page" });
  if (state.profilesError) out.push({ kind: "page", title: "Profiles could not be read", reason: `${state.profilesError}; asking again every ${RETRY_MS / 1000} s, and every card shows its parameters in a plain list meanwhile`, from: "page" });
  for (const problem of state.profileProblems) out.push({ kind: "page", title: "Profile", reason: problem, from: "page" });
  return out;
}

function dismissKeys(keys, from) {
  let dismissed = readDismissedNow() || state.dismissed;
  for (const key of keys) dismissed = R.dismiss(dismissed, [key], typeof from === "string" ? from : from[key]);
  writeDismissed(dismissed);
  render();
}
function showAgain(keys) {
  writeDismissed(R.undismiss(readDismissedNow() || state.dismissed, keys));
  render();
}

// The sources whose reads are in, for R.keepDismissed: a problem absent from
// one that is not (the agent busy or not answering, /live not read for this
// run, the reload not read for the running rig yet, the profiles not yet
// answered as the page loads) may only be unread, so its dismissal is kept.
function settledSources() {
  const ok = !!state.health && state.health.ok;
  const agent = ok ? state.health.body.agent || {} : {};
  const rig = ok ? state.health.body.rig || {} : {};
  const out = [];
  if (!ok || agent.busy) return out;
  out.push("agent");
  if (!rig.running || (state.live && state.liveRun === R.runKeyOf(state.health))) out.push("live");
  const look = state.reloadUi.look;
  if (!rig.running || (!state.reloadUi.pending && look && look.ok && look.body.rig === rig.config_name)) out.push("file");
  const pluginsIn = !R.readsLive(state.health) || !!state.plugins || !!state.pluginsError;
  if ((state.profiles || state.profilesError) && pluginsIn) out.push("page");
  return out;
}

// A dismissed problem that has cleared is forgotten (R.keepDismissed), so
// the same words later show again and the list does not grow.
function settleDismissed() {
  if (!Object.keys(state.dismissed).length) return;
  const carried = R.carryLiveRead(state.dismissed, state.health, state.live);
  if (carried !== state.dismissed) writeDismissed(carried);
  const settled = settledSources();
  if (!settled.length) return;
  const broken = R.brokenView(state.health, state.live);
  const current = [...problems().map(R.problemKey), ...(broken ? broken.keys : [])];
  const kept = R.keepDismissed(state.dismissed, current, settled);
  if (Object.keys(kept).length !== Object.keys(state.dismissed).length) writeDismissed(kept);
}

// ---------------------------------------------------------------- Mute all (#224)
// The master out to the monitors, muted from D on the board or from here;
// the takes keep recording. While it holds it is unmissable on both screens:
// the MUTED band over the head with a one-tap Unmute, the status's red dot
// and "Muted", MASTER reading "Muted", a red rule under the head, and the
// activity zone saying it in a word. Not an Undo step, and not behind the
// lock either way: Unmute must never be a second tap away, and a mute is
// undone by one more tap. What a tap said goes to the activity zone.

async function setMuted(muted) {
  const ui = state.muteUi;
  if (ui.pending) return;
  ui.pending = true;
  ui.asked = muted;
  render();
  let answer;
  try {
    const call = R.muteCall(muted);
    answer = await request("POST", call.path, call.json);
  } finally {
    ui.pending = false;
  }
  const said = R.muteOutcome(muted, answer);
  ui.held = answer && answer.ok && typeof (answer.body || {}).muted === "boolean"
    ? { value: answer.body.muted, settleAfter: state.pollSeq } : null;
  if (!said.ok) {
    // Past its limit (`R.MUTE_TIMEOUT_MS`), or not held by Sushi, the press
    // may have landed: said so, until a poll after it reads the agent's
    // state, which the key then shows (`R.unconfirmedOver`).
    const settles = said.title === "Not confirmed" ? { settleAfter: state.pollSeq } : {};
    fail(said.title, { ...answer, reason: said.reason, ...settles });
    ui.said = null;
  } else {
    // A mute is said by the band while it holds; an Unmute, or a mute
    // whose state file could not be written, by a word that goes by itself.
    ui.said = !said.kept || !muted ? { ...said, ok: said.kept, at: noticeClock() } : null;
    armNotices();
  }
  render();
  kick();
}

// ---------------------------------------------------------------- Live mode
// Recording off for the night (`R.liveModeView`): the switch on the set-up
// screen's head. Its state is /health's, read on load and on every poll, so
// a change made elsewhere (curl, another page) shows within one; after a
// press, the answer's, until a poll begun after it (`settleHeld`). What a
// press said goes to the message line, as Mute all's does. Not an Undo
// step, and live in Play (`R.PLAY_RULE`'s "live_mode"), as Mute all is:
// one more press turns it back.

async function setLiveMode(live) {
  const ui = state.liveModeUi;
  if (ui.pending) return;
  ui.pending = true;
  ui.asked = live;
  render();
  let answer;
  try {
    const call = R.liveModeCall(live);
    answer = await request("POST", call.path, call.json);
  } finally {
    ui.pending = false;
  }
  const said = R.liveModeOutcome(live, answer);
  ui.held = answer && answer.ok && typeof (answer.body || {}).live === "boolean"
    ? { value: answer.body.live, settleAfter: state.pollSeq } : null;
  if (!answer || !answer.ok) {
    // "Not confirmed" (past `R.LIVE_MODE_TIMEOUT_MS`, or no answer) may
    // have landed: said until a poll after it reads /health, which the
    // switch then shows (`R.unconfirmedOver`). "Not changed" stands.
    const settles = R.writeUncertain(answer) ? { settleAfter: state.pollSeq } : {};
    fail(said.title, { ...answer, reason: said.reason, ...settles });
    ui.said = null;
  } else {
    ui.said = { ...said, at: noticeClock() };
    armNotices();
  }
  render();
  kick();
}

// The page's own refusals and notices, in the activity zone (#245): what a
// tap here was refused (`fail`), and what a start, stop, switch or model
// change said (`state.notice`).
function sayFailuresAndNotice() {
  const drop = (f) => { const i = state.failures.indexOf(f); if (i >= 0) state.failures.splice(i, 1); };
  for (const f of state.failures) {
    // On the desk, a refusal it has words for says them, what is wrong and
    // what to do, and all the agent said in the title (the plan's pull
    // request 11); the rack's zone says it as it did.
    const words = state.screen === "desk" ? f.words : null;
    actResult({ id: actId(f, "f"), cls: "problem refused", ok: false, title: words ? words.text : f.title,
      said: words ? null : R.shortSaid(f.reason, 40, f.title), detail: words ? words.title : f.reason, channel: f.channel || null,
      dismiss: () => { drop(f); render(); } });
  }
  // Changes this page did not make (#242's pushes), for R.NOTICE_MS each.
  for (const e of state.elsewhere) {
    actResult({ id: actId(e, "e"), cls: "elsewhere", ok: true, elsewhere: true, title: e.title, channel: e.channel,
      detail: `${e.detail}, at ${clock(e.entry.at)}. Not from this page: another page, a pedal or the command line.`,
      dismiss: () => { state.elsewhere = state.elsewhere.filter((x) => x !== e); render(); } });
  }
  const n = state.notice;
  if (n) {
    actResult({ id: actId(n, "n"), cls: "notice", ok: true, title: n.text, detail: n.title || null,
      dismiss: () => { state.notice = null; render(); } });
  }
}

// ---------------------------------------------------------------- gestures

// What Play holds of `action` (`R.playHeld`, the desk's one rule) as a
// refusal's reason, or null. The guard under the desk's keys, which hold the
// same before they call: a call that comes another way (an ask armed in
// Edit and answered in Play, an answer's second press) is still refused in
// Play. It stands where the old screens' lock stood, each for the same
// action, which Play holds as the lock did.
function playRefusal(action) {
  const held = R.playHeld(state.locked, action);
  return held ? held.title : null;
}

// The agent's answer is returned, for the desk's key to mark a refusal.
async function move(unit, direction) {
  const refusal = playRefusal("move");
  if (refusal) { fail(`Not moved: ${unit.name}`, { reason: refusal, lock: true }); render(); return null; }
  const answer = await request("POST", "/live/move", { processor: unit.name, direction });
  if (!answer.ok) fail(R.failedTitle("Not moved", `${unit.name} ${direction}`, answer, "move"), answer);
  render();
  kick();
  return answer;
}

// How long after the last of a burst of this page's writes GET /undo is
// read again: a dial dragged is one read, once it rests, not one a write.
// Timed from the last write landing with none of this page's in flight: a
// write slower than this, sent as the one before landed, is waited for, so
// a drag on a busy rig is not read mid-way (`undoReadLater`).
const UNDO_READ_MS = 150;
// How long a press waits for that read, and for a write of this page's in
// flight (a switch's can take minutes): then it is let go, said as busy.
// And how long a write in flight holds the read itself back (`undoHeld`):
// one that hangs leaves the key stale no longer than this and a poll.
const UNDO_WAIT_MS = 3000;

// Whether a write of this page's in flight holds GET /undo's read back:
// one sent within UNDO_WAIT_MS (`R.writesHoldUndo`, the review of #357).
function undoHeld() {
  return R.writesHoldUndo([...state.writesOut].map((w) => w.at), performance.now(), UNDO_WAIT_MS);
}

// A write of this page's landed (`request`): it may be the newest step now,
// so GET /undo's answer, read before it, is stale. The key is drawn as it
// was, nothing flickers; the answer is read again once the writes pause
// (`UNDO_READ_MS`), or at once for a press (`undo`), which waits for it.
function undoWritten() {
  const u = state.undo;
  u.writes += 1;
  u.stale = true;
  clearTimeout(u.timer);
  u.timer = null;
  if (u.waiting.length) readUndo();
  // Else read once the writes pause: `request` asks as this one ends.
}

// The pause before a stale answer is read again (`UNDO_READ_MS`), begun
// only with no write of this page's in flight (none sent within
// UNDO_WAIT_MS: `undoHeld`); a write sent meanwhile stops it (`request`),
// and it begins again as the last one ends. A press reads at once whatever
// is in flight (`undo`).
function undoReadLater() {
  const u = state.undo;
  if (!u.stale || u.timer || u.reading || undoHeld()) return;
  u.timer = setTimeout(() => { u.timer = null; if (!undoHeld()) readUndo(); }, UNDO_READ_MS);
}

// The presses held for a fresh answer go on, once it is not stale and no
// write of this page's is in flight: called as a write ends (`request`;
// refused, it changed nothing and the answer stands; landed, `undoWritten`
// made it stale and a read settles it) and as a read settles it.
function undoPressesGo() {
  const u = state.undo;
  if (!u.stale && !state.writing) for (const go of u.waiting.splice(0)) go();
}

// GET /undo's answer, known to name the newest step: the presses held for
// it go on, unless a write of this page's is still in flight
// (`undoPressesGo` lets them go then).
function undoSettled(answer) {
  Object.assign(state.undo, { answer, stale: false });
  undoPressesGo();
}

// GET /undo while the answer is stale, one of these at a time (the poll's
// own read may go alongside one: the poll skips it only while the writes
// have not paused, and a read of its that answers first settles the
// answer, should this one hang). A write landing during it leaves it stale:
// read again when that write's pause ends, or at once if a press waits.
async function readUndo() {
  const u = state.undo;
  if (u.reading || !u.stale) return;
  clearTimeout(u.timer);
  u.timer = null;
  u.reading = true;
  const writes = u.writes;
  let answer;
  try {
    answer = await request("GET", R.UNDO_CALL.path);
  } finally {
    u.reading = false;
  }
  if (u.writes === writes) undoSettled(answer);
  if (u.stale && u.waiting.length) readUndo();
  else undoReadLater();
  render();
}

// Whether a press held for a fresh GET /undo (`undo`) stops there, and what
// it says (`{said}`, R.undoOutcome's shape, or the desk's `{held}`), or
// null to send the newest step. It is sent only where its title was on the
// key when pressed (`shown`, its number) or the step is this page's own
// (`mine`): another device's change, landed meanwhile, is drawn on the key
// and asks for a second press, as a `changed` refusal does. Nothing to
// undo, an answer that failed, and what the key would not send (held in
// Play) say so.
function undoPressStops(shown, held) {
  const answer = state.undo.answer;
  if (!answer || !answer.ok) return { said: R.undoOutcome(answer || { ok: false, status: 0, reason: "" }) };
  const next = answer.body.next;
  if (!next) return { said: R.undoOutcome({ ok: false, code: "nothing_to_undo", body: {} }) };
  const refused = held ? held(answer) : null;
  if (refused) return { held: refused };
  const view = R.undoButton(answer, { locked: state.locked });
  if (view.disabled) return { said: { ok: false, text: view.title, title: null, offer: null, ask: null } };
  if (next.seq !== shown && !next.mine) {
    return { said: R.undoOutcome({ ok: false, code: "changed", body: {},
      reason: `the newest step is now ${next.label}, not the one shown when Undo was pressed: press Undo again` }) };
  }
  return null;
}

// /health as the keys that wait for a busy agent read it (#393): while
// this page's Undo is in flight the agent is busy with it until it
// answers, and refuses what they send (409 `busy`), whether or not the
// last poll saw it. So it is said as `busy: "undo"`, as another page's
// command is; the rest of /health is as heard. `health` defaults to the
// last /health.
function undoBusyHealth(health = state.health) {
  if (!state.undo.pending || !health || !health.ok || (health.body.agent || {}).busy) return health;
  return { ...health, body: { ...health.body, agent: { ...(health.body.agent || {}), busy: "undo" } } };
}

// The one Undo (#209): POST /undo, and what it said beside the button for
// R.NOTICE_MS. Whatever it put back may be a rig file, the bin or the
// pedals, so everything they show is read again.
async function undo(opts = {}, step = null, { held = null } = {}) {
  const u = state.undo;
  if (u.pending) return;
  u.pending = true;
  u.ask = null;
  render();
  // A plain press just after a write of this page's, or while one is in
  // flight: the step the key shows was read before it, and sending it would
  // be refused `changed`. Held (the key pending) for GET /undo read at once.
  if ((u.stale || state.writing > 0) && !step && !opts.discard && !opts.restart) {
    const shown = u.answer && u.answer.ok && u.answer.body.next ? u.answer.body.next.seq : null;
    let go = null;
    const fresh = new Promise((done) => { go = () => done(true); u.waiting.push(go); });
    readUndo();
    let timer = null;
    const late = new Promise((done) => { timer = setTimeout(() => done(false), UNDO_WAIT_MS); });
    const freshInTime = await Promise.race([fresh, late]);
    clearTimeout(timer);
    if (!freshInTime) u.waiting = u.waiting.filter((w) => w !== go);
    const stop = freshInTime ? undoPressStops(shown, held)
      : { said: { ok: false, text: "Busy: press again", offer: null, ask: null,
        title: "A change of this page's, or the agent's answer of what Undo would take back, is still on its way." } };
    if (stop) {
      u.pending = false;
      if (stop.said) u.said = { ...stop.said, at: noticeClock() };
      armNotices();
      render();
      if (stop.held) deskRefuse(stop.held);
      return;
    }
  }
  // The step the button shows, by its number: another page's, or a change
  // landing since, is refused as `changed` rather than undone instead. The
  // desk's second press sends the step it held (`step`), not the newest.
  const next = step || (u.answer && u.answer.ok ? u.answer.body.next : null);
  const call = R.undoCall(next, opts);
  let answer;
  try {
    answer = await request("POST", call.path, call.json);
  } finally {
    u.pending = false;
  }
  const said = R.undoOutcome(answer);
  // Held (#235's review): "Drop changes?" or "Restart?", then the same press
  // again with the answer, and what was answered before kept.
  u.ask = said.ask ? { what: said.ask, opts, seq: next && Number.isInteger(next.seq) ? next.seq : null } : null;
  u.said = said.ask ? null : { ...said, at: noticeClock() };
  // Whether the Undo may have put a file back: done, or a failure that may
  // have landed (`R.writeUncertain`: no answer, a 504) or that moved the
  // history on (`next` another step: a step dropped). A refusal before any
  // write (busy, `changed` with the same step) leaves the list as shown.
  const seqOf = (n) => (n && Number.isInteger(n.seq) ? n.seq : null);
  const moved = !!answer.body && "next" in answer.body && seqOf(answer.body.next) !== seqOf(next);
  const putBack = answer.ok || moved || R.writeUncertain(answer);
  if (answer.body && "next" in answer.body) u.answer = { ok: true, status: 200, body: { next: answer.body.next ?? null } };
  // The setlist shown may be what the Undo put back (#393's review): its
  // keys read "Reading…" (SONGGUARD), not live on the list from before, until
  // it is read again, as when the tab opens (`deskLibraryOpened`).
  if (putBack && setlistsShown()) state.setlistUi.stale = true;
  armNotices();
  render();
  kick();
  if (answer.ok) {
    refreshRigs(true).then(render);
    const rig = state.health && state.health.ok ? state.health.body.rig || {} : {};
    if (rig.config_name) refreshRigChannels(rig.config_name, true).then(render);
    refreshMidi(true).then(render);
    // What the edit offered to reload may have been put back: asked again.
    dropReloadOffer();
    refreshReload(true).then(render);
    if (savesShown()) refreshSaves();
    // A setlist's edit undone (#224): its songs read again, and the rig
    // "just added" is no longer that.
    state.setlistUi.added = null;
    state.setlistUi.version += 1;  // a read from before the Undo is dropped
    if (setlistsShown()) refreshSetlists(true).then(render);
  } else if (putBack) {
    // Failed, but perhaps after the file was put back (the re-review of
    // #410): the setlist is read again before its keys are live.
    state.setlistUi.added = null;
    state.setlistUi.version += 1;
    if (setlistsShown()) refreshSetlists(true).then(render);
  }
}

// A result's words for the activity zone: as `resultBox` says them, its
// title, what is wrong in a few words, and the rest (the file written, what
// git says, the agent's whole reason) for a hover.
function resultWords(result) {
  return { ok: !!result.ok, title: result.title,
    said: !result.ok && result.reason ? R.shortSaid(result.reason, 40, result.title) : null,
    detail: [result.ok ? result.text : result.reason, result.ok ? result.commit : null].filter(Boolean).join(" ") || null };
}

// ---------------------------------------------------------------- the activity zone (#245)
// What happened, gathered as each region draws (`actResult`): the desk's
// message line says the results (`R.deskMessage`) and Messages lists them
// (`R.deskMessageRows`). What waits for an answer is asked on the desk's
// own keys, armed (`deskArmSet`), not here. A result about a channel
// carries its chip.

const actIds = new WeakMap();
let actNext = 0;

// A result's id: the same object is the same result, whatever it says, so it
// keeps its place and its time; a new answer is a new object. A string (an
// add's refusal) is its own id.
function actId(obj, prefix = "r") {
  if (obj === null || typeof obj !== "object") return `${prefix}:${obj}`;
  if (!actIds.has(obj)) actIds.set(obj, `${prefix}${++actNext}`);
  return actIds.get(obj);
}

// The same result, copied (its restart offer taken off after a restart).
function keepActId(from, to) {
  if (from && typeof from === "object" && actIds.has(from)) actIds.set(to, actIds.get(from));
  return to;
}

// What a region has to say at this draw: a result (`{id, cls, ok, title,
// said, detail, channel, dismiss, extra}`).
function actResult(item) { state.activity.items.push(item); }

// Save (S4): the running rig into its own file, or as a new one (`name`),
// which then is the running rig. The agent writes the file and does not
// commit it; what it wrote, the commit it sits on, or why it refused, is
// shown under the buttons. Allowed locked: a save changes neither the sound
// nor the rig's structure. Its answer (`R.saveOutcome`), or null when a save
// was already under way and this one did not run, for a caller that goes on
// only once its own save has been written (Save, then assign).
async function save(name = null) {
  if (state.saving) return null;
  state.saving = { name };
  render();
  const call = R.saveCall(name);
  let answer;
  try {
    answer = await request("POST", call.path, call.json);
  } finally {
    state.saving = null;
  }
  const outcome = R.saveOutcome(name, answer);
  state.saveResult = outcome;
  state.saveRestartConfirm = false;
  if (answer.ok && name) { state.saveAsOpen = false; state.saveAsName = ""; }
  render();
  kick();
  // What a save changed of the file's pedal map waiting for a restart (#210).
  if (answer.ok) refreshMidi(true).then(render);
  // A save-as adds a rig to config/rigs/, which the picker lists.
  if (name) refreshRigs(true).then(render);
  if (savesShown()) refreshSaves();
  return outcome;
}

// RECORD and STOP (S7). Each is one tap, locked or not: recording is a
// stage action, and Stop takes no confirm, since stopping a take loses
// nothing. What the recorder says is shown under the buttons, and the bar
// follows GET /record, not this page's idea of whether a take runs.
async function recordStart(name = state.takeName) {
  if (state.recordPending) return;
  const problem = R.checkTakeName(name);
  if (problem) { state.recordResult = { ok: false, title: "Not recording", reason: problem }; render(); return; }
  state.recordPending = "start";
  render();
  const call = R.recordCall(name);
  let answer;
  try {
    answer = await request("POST", call.path, call.json);
  } finally {
    state.recordPending = null;
  }
  const said = R.recordOutcome("start", answer);
  // A take that started is said by the bar itself; only one that replaced
  // an earlier take, or was refused, needs a line under it.
  state.recordResult = said.ok && !said.text ? null : { ...said, at: noticeClock() };
  armNotices();
  // The name typed in the stage's field is spent by the take it named; the
  // desk's Record names none, and leaves what was typed there as it was.
  if (answer.ok) { noteRecord(answer); if (name === state.takeName) state.takeName = ""; }
  render();
  kick();
}

async function recordStop() {
  if (state.recordPending) return;
  state.recordPending = "stop";
  render();
  let answer;
  try {
    answer = await request("POST", R.STOP_CALL.path, R.STOP_CALL.json);
  } finally {
    state.recordPending = null;
  }
  state.recordResult = { ...R.recordOutcome("stop", answer), at: noticeClock() };
  armNotices();
  // Accepted: ready until GET /record says more (R.recordStopped), so
  // Record is never held "Asking" between the stop and the next read.
  if (answer.ok) noteRecord(R.recordStopped(state.record, answer));
  else if (answer.body && answer.body.name) noteRecord(null);
  render();
  kick();
  // The take just stopped is the newest in Takes.
  if (state.player.open || deskLibTab() === "takes") { state.player.chosen = null; readTakes(); }
}

// The running take's elapsed time, redrawn in place between polls.
function tickElapsed() {
  const shown = R.clockText(R.elapsedNow(state.recordBase, Date.now()));
  // The desk's clock: a box of its own, "0:00" while no take runs.
  const desk = state.screen === "desk" && state.regions ? state.regions.recTime : null;
  if (desk && desk.textContent !== (shown || "0:00")) desk.textContent = shown || "0:00";
}

// Start, stop and switch (#111). One at a time: while one runs, from this
// page or another, the picker offers nothing (the agent would answer 409
// busy) and says what is running. The answer's reason is shown on failure,
// and a switch says how it was made and why.
async function lifecycle(op, name, opts = {}) {
  if (state.pending) return false;
  clearTimeout(state.confirmTimer);
  state.confirming = false;
  state.pending = { op, name };
  render();
  const call = R.lifecycleCall(op, name, opts);
  let answer;
  try {
    answer = await request("POST", call.path, call.json);
  } finally {
    state.pending = null;
  }
  const said = R.lifecycleOutcome(op, name, answer);
  if (said.ok) {
    state.notice = { text: said.title, title: said.text };
    // Follow the rig that is up now; after a stop, keep the one stopped, so
    // starting it again is one tap.
    state.chosen = op === "stop" ? name : null;
  } else {
    // A restart that would drop unsaved changes is refused by the agent, and
    // said as refused: dropping them is never the default.
    fail(said.title, { reason: said.reason, code: answer.code, words: R.deskLifecycleWords(op, name, answer), op,
      downWords: op === "restart" ? R.deskLifecycleWords(op, name, answer, { down: true }) : null });
  }
  render();
  kick();
  refreshRigs(true).then(render);
  return said.ok;
}

// Add amp (#246): `model` written into the running rig's file as its amp,
// and the rig restarted with it, after "Restart?"; held in Play. A refusal
// for unsaved work is asked again on the key (Add anyway, which drops it).
async function addAmp(rig, model, opts = {}) {
  const ui = state.ampAdd;
  const refusal = playRefusal("add_amp");
  if (refusal) { fail(`Amp not added: ${R.modelName(model)}`, { reason: refusal }); render(); return; }
  if (ui.pending || state.pending) return;
  Object.assign(ui, { pending: true, model: null });
  render();
  const call = R.addAmpCall(rig, model, opts);
  let answer;
  try {
    answer = await request("POST", call.path, call.json);
  } finally {
    ui.pending = false;
  }
  const said = R.addAmpOutcome(rig, model, answer);
  if (said.ok) {
    ui.open = false;
    state.notice = { text: said.title, title: said.text };
  } else {
    fail(said.title, { reason: said.reason, code: answer.code });
  }
  render();
  kick();
  refreshAmpModels(true).then(render);
  if (answer.ok || (answer.body || {}).written) refreshRigChannels(rig, true).then(render);
}

// A model change restarts the amp, so it takes a confirm that says the
// sound will cut out (R.MODEL_WARNING), and is refused while locked.
// `channel`: a channel's own amp (ADR-0003), its Carla alone restarted
// (POST /channels/<name>/amp/model), the other channels playing on.
async function changeAmpModel(model, channel = null) {
  const refusal = playRefusal("amp_model");
  const who = channel ? `${channel}'s amp` : "Amp";
  if (refusal) { fail(`${who} model not changed: ${R.modelName(model)}`, { reason: refusal }); render(); return; }
  if (state.ampPending || state.channelAmpPending) return;
  if (channel) state.channelAmpPending = { channel, model };
  else state.ampPending = model;
  state.ampChoice = null;
  render();
  const call = channel ? R.channelAmpModelCall(channel, model) : R.ampModelCall(model);
  let answer;
  try {
    answer = await request("POST", call.path, call.json);
  } finally {
    state.ampPending = null;
    state.channelAmpPending = null;
  }
  const said = R.ampModelOutcome(model, answer, channel);
  if (said.ok) state.notice = { text: said.title, title: said.text };
  else fail(said.title, { reason: said.reason, code: answer.code });
  render();
  kick();
  refreshAmpModels(true).then(render);
}

// ---------------------------------------------------------------- deleting a rig (#129)
// The rack's picker: Delete on a row moves the file into config/rigs/.deleted/
// at once, with no confirm: the one Undo (#209) moves it back.

// The notices that go by themselves after R.NOTICE_MS (#189): the takes
// folder's and the record bar's when they worked, and the one Undo's few
// words, whatever they said (#209: the button's title keeps saying what the
// next press would do). A refusal elsewhere stays until it is dismissed.
// Timed on the page's monotonic clock (`noticeClock`), not the wall clock,
// which NTP can step back; one timer, set for the soonest due
// (`armNotices`), as the Stop confirm's is (`armStop`), and set again after
// each pass for what is left, so a timer that fires early only looks again.
const noticeClock = () => performance.now();
let noticeTimer = null;

function undoNotice() {
  const u = state.undo.said;
  return u ? { ok: true, at: u.at } : null;
}

function armNotices() {
  clearTimeout(noticeTimer);
  noticeTimer = null;
  const wait = R.nextNoticeIn([state.takesOpen.result, state.recordResult, undoNotice(), state.muteUi.said, state.setlistUi.said,
    state.bin.note, state.liveModeUi.said, ...state.elsewhere], noticeClock());
  if (wait !== null) noticeTimer = setTimeout(expireNotices, wait);
}

function expireNotices() {
  const now = noticeClock();
  const openDone = R.noticeDone(state.takesOpen.result, now);
  const recordDone = R.noticeDone(state.recordResult, now);
  const undoDone = R.noticeDone(undoNotice(), now);
  const elsewhereDone = state.elsewhere.some((e) => R.noticeDone(e, now));
  const muteDone = R.noticeDone(state.muteUi.said, now);
  const setlistDone = R.noticeDone(state.setlistUi.said, now);
  const binNoteDone = R.noticeDone(state.bin.note, now);
  const liveModeDone = R.noticeDone(state.liveModeUi.said, now);
  if (openDone || recordDone || undoDone || elsewhereDone || muteDone || setlistDone || binNoteDone || liveModeDone) {
    if (undoDone) state.undo.said = null;
    if (openDone) state.takesOpen.result = null;
    if (recordDone) state.recordResult = null;
    if (muteDone) state.muteUi.said = null;
    if (setlistDone) state.setlistUi.said = null;
    if (binNoteDone) state.bin.note = null;
    if (liveModeDone) state.liveModeUi.said = null;
    state.elsewhere = state.elsewhere.filter((e) => !R.noticeDone(e, now));
    render();
  }
  armNotices();
}

async function deleteRig(rig) {
  const b = state.bin;
  if (b.pending) return;
  b.pending = true;
  render();
  const call = R.deleteCall(rig);
  let answer;
  try {
    answer = await request("POST", call.path, call.json);
  } finally {
    b.pending = false;
  }
  const said = { ...R.deletedOutcome(rig, answer), at: noticeClock() };
  // No confirm and no Undo of its own (#209): the one Undo puts it back,
  // and says so; only a refusal is said here, in a few words.
  b.said = said.ok ? null : said;
  // The setlists it leaves a missing song in (#224), said for R.NOTICE_MS.
  b.note = said.ok && said.inSetlists ? { ok: true, title: said.title, said: said.inSetlists.said, detail: said.inSetlists.detail,
    at: noticeClock() } : null;
  if (b.note) armNotices();
  if (said.ok) {
    if (state.chosen === rig) state.chosen = null;
    b.focus = ".rig-list button.rig";
    await refreshRigs(true);
  }
  render();
  kick();
}

// ---------------------------------------------------------------- the amp

// ---------------------------------------------------------------- volume: the master's and each channel's (2026-11-06)

// A volume fader: the desk's Master (`masterFader`), in dB from -∞ to its
// top (#137: `maxDb`, R.MASTER_VOLUME_MAX_DB), (R.volumeSlider), the value
// as a text field, the wheel, the keys and a drag that holds whole dB, all
// on one processor's `gain` through POST /live/parameter, so it is logged,
// undone and saved as any knob is. Live in Play: volume is a performance
// control, and takes no confirm. `updaters` is the list its updater goes
// in, for the region that holds it; with no rig up it is there, off, and
// says so. `blended(ctx)` is the MIDI control that drives this gain, or
// null: then the fader follows the pedal and is not settable (R.blendedBy
// says why).
function volumeFader({ where, processor, label, aria, control, updaters, blended = () => null, maxDb = R.VOLUME_MAX_DB }) {
  const key = `p\u0000${processor}\u0000gain`;
  const input = h("input", {
    type: "range", min: R.VOLUME_OFF_SLIDER, max: maxDb, step: 0.1, "aria-label": aria,
    name: `volume-${processor}`,  // so a region rebuilt around it can give the focus back (`refocus`)
  });
  let ctrl = control(null);
  let current = null;  // normalised, as Sushi has it
  let held = null;
  let live = false;
  let driven = null;
  const settable = () => live && !driven;
  const dbNow = () => R.volumeDb(ctrl, current);
  const set = (db) => {
    if (!settable()) return;
    const kept = R.volumeClamp(db, maxDb);
    if (kept === null) return;
    const v = R.volumeValueOf(ctrl, kept);
    sender.change(key, v, (x) => ({ path: "/live/parameter", json: { processor, parameter: "gain", value: x } }));
    draw(v);
  };
  // A wheel notch or an arrow: nothing sent where it would not move (up from
  // over the top, #137), and the master's hard top on the way down.
  const step = (steps, fine) => {
    const next = R.volumeStepped(dbNow(), steps, fine, null, maxDb, maxDb < R.VOLUME_MAX_DB);
    if (!next.unchanged) set(next.db);
  };
  const field = valueField(`${aria} value`, (text) => {
    if (!live) return { ok: false, why: "No rig is up to set it on." };
    if (driven) return { ok: false, why: `Driven by ${driven}: the pedal sets it.` };
    const said = R.parseVolume(text, maxDb);
    if (!said.ok) return said;
    set(said.db);
    return { ok: true, text: R.volumeText(said.db) };
  }, `volume-${processor}-value`);
  const note = h("span", { class: "driven" });
  // The master's (#224): "Muted" beside its name while Mute all holds, the
  // fader greyed; it still moves the master's level, kept for when Mute all
  // is released.
  const mutedSaid = processor === R.MASTER ? h("span", { class: "vol-muted", hidden: true }, "Muted") : null;
  const el = h("div", { class: `volume volume-${where}`, role: "group", "aria-label": aria, "data-control": key },
    h("span", { class: "k" }, label), mutedSaid, input, field.input, note);
  const draw = (v) => {
    current = v;
    const db = dbNow();
    if (document.activeElement !== input || !sender.busy(key)) input.value = String(R.volumeSlider(db, maxDb));
    const text = live ? R.volumeText(db) : "—";
    field.show(text);
    input.setAttribute("aria-valuetext", text);
    const failed = state.failed.get(key);
    el.classList.toggle("failed", !!failed);
    el.classList.toggle("is-driven", !!driven);
    const muted = !!mutedSaid && R.muteView(state.health, state.live, state.heard, heldValue(state.muteUi)).muted;
    if (mutedSaid) {
      mutedSaid.hidden = !muted;
      el.classList.toggle("is-muted", muted);
    }
    const over = live && !driven ? R.overTopNote(db, maxDb) : null;
    note.textContent = driven ? `driven by ${driven}` : over ? "over the top" : "";
    const said = failed ? failedSaid(key) : null;
    el.title = said ? said.charAt(0).toLowerCase() + said.slice(1)
      : muted ? `Muted: Mute all holds the master silent. Its level comes back when Mute all is released.`
      : over ? `${over[0].toUpperCase()}${over.slice(1)}.`
      : driven ? `Driven by ${driven}, a MIDI blend: it follows the pedal, so it is not set from here (and a save does not write it).`
        : live ? `-∞, then -60 to ${maxDb > 0 ? "+" + maxDb : maxDb} dB: drag, scroll or type. Saved as its level.${maxDb < R.VOLUME_MAX_DB ? " The master stops at 0 dB: its gain comes after the limiter." : ""}` : "No rig is up.";
  };
  input.addEventListener("input", () => {
    const snapped = R.volumeSticky(R.volumeOfSlider(Number(input.value), maxDb), held);
    held = snapped.held;
    set(snapped.db);
  });
  input.addEventListener("change", () => { held = null; });
  if (where === "desk") deskRangeAcross(el, input, settable, () => field.release());
  let wheelRest = 0;
  for (const type of ["pointerdown", "keydown"]) input.addEventListener(type, () => field.release());
  // The fader itself takes the wheel, when settable and meant (`wheelControl`).
  wheelControl(input, settable, (event) => {
    field.release();
    const { notches, rest } = R.wheelNotches(wheelRest, event.deltaY, event.deltaMode);
    wheelRest = rest;
    if (notches) step(notches, event.shiftKey);
  });
  // The keys: R.volumeKey's, the desk's strips' too (the top, never down to it).
  input.addEventListener("keydown", (event) => {
    const next = R.volumeKey(event.key, dbNow(), { shift: event.shiftKey, max: maxDb, hard: maxDb < R.VOLUME_MAX_DB });
    if (!next) return;
    event.preventDefault();
    if (!next.unchanged) set(next.db);
  });
  updaters.push((ctx) => {
    live = !!ctx.live;
    driven = live ? blended(ctx) : null;
    input.disabled = !settable();
    field.input.readOnly = !settable();
    if (ctx.live) ctrl = control(ctx.live);
    draw(ctx.live ? sender.displayed(key, R.valueOf(ctx.live, processor, "gain"), ctx.seq) : null);
  });
  return el;
}

function masterFader(where) {
  return volumeFader({ where, processor: R.MASTER, label: "MASTER", aria: "Master volume",
    control: (live) => R.masterControl(live), updaters: state.masterUpdaters, maxDb: R.MASTER_VOLUME_MAX_DB });
}

// The desk's Master under a finger on a phone. The browser's own range
// jumps to where a finger lands, so a swipe up the page through it set the
// master mid-song; there (style.css: a coarse pointer, the desk stacked) the
// range takes no pointer, its box does, and a finger going across first
// (`R.deskTouchAcross`) moves it from where it was, as far as the finger
// goes; one going up or down scrolls the page and moves nothing. Through
// the range's own `input` and `change`, so it is set as a drag sets it.
// Elsewhere, and for a mouse, the range is the browser's, as it was.
function deskRangeAcross(box, input, settable, release) {
  let pend = null;
  let drag = null;
  const own = () => getComputedStyle(input).pointerEvents === "none";
  box.addEventListener("pointerdown", (event) => {
    if (drag || !own() || (event.button !== undefined && event.button > 0)) return;
    const r = input.getBoundingClientRect();
    if (event.clientX < r.left || event.clientX > r.right || event.clientY < r.top || event.clientY > r.bottom) return;
    release();
    pend = { id: event.pointerId, x: event.clientX, y: event.clientY };
  });
  box.addEventListener("pointermove", (event) => {
    if (pend && event.pointerId === pend.id) {
      const intent = R.deskTouchAcross(event.clientX - pend.x, event.clientY - pend.y);
      if (!intent) return;
      const from = pend;
      pend = null;
      if (intent !== "turn" || !settable()) return;
      try { box.setPointerCapture(event.pointerId); } catch { /* a synthetic pointer */ }
      drag = { id: event.pointerId, x: from.x, from: Number(input.value), span: Math.max(1, input.getBoundingClientRect().width) };
      input.focus({ preventScroll: true });
    }
    if (!drag || event.pointerId !== drag.id) return;
    const min = Number(input.min), max = Number(input.max);
    const to = drag.from + ((event.clientX - drag.x) / drag.span) * (max - min);
    const v = Math.round(Math.min(max, Math.max(min, to)) * 10) / 10;
    if (v === Number(input.value)) return;
    input.value = String(v);
    input.dispatchEvent(new Event("input", { bubbles: true }));
  });
  const end = (event) => {
    if (event.type === "lostpointercapture" && event.target !== box) return;
    if (pend && event.pointerId === pend.id) pend = null;
    if (!drag || event.pointerId !== drag.id) return;
    drag = null;
    input.dispatchEvent(new Event("change", { bubbles: true }));
  };
  for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) box.addEventListener(type, end);
  box.addEventListener("touchmove", (event) => { if (drag) event.preventDefault(); }, { passive: false });
}

// The MIDI control driving a channel's send, from the running rig's file.
function blendOf(channel) {
  const rig = state.health && state.health.ok ? state.health.body.rig || {} : {};
  return rig.running ? R.blendedBy(state.rigChannels[rig.config_name] || null, channel) : null;
}

// A channel's blend and its cuffs (#222, R.blendCuffs), where the running
// rig's file blends it; else null.
function cuffsOf(channel) {
  if (!blendOf(channel)) return null;
  const board = pedalBoard();
  return board.ok ? R.blendCuffs(board, channel, state.pedalUi.lights) : null;
}

// ---------------------------------------------------------------- the rack (S1)

// ---------------------------------------------------------------- the rack's tabs and rows (#135)

// Whether a control in `el` is being dragged: marked by `bindGestures`, and
// still holding its pointer (a mark whose capture is gone is no drag).
function dragging(el) {
  return [...el.querySelectorAll("[data-dragging]")].some((c) => {
    try { return c.hasPointerCapture(Number(c.dataset.dragging)); } catch { return false; }
  });
}

// A unit's Remove as it stands (`state.removing`'s, or {}): a remove that
// went through is forgotten after a few seconds, whether or not its unit
// has gone from the page by then, so the name is not held for good.
function removingNow(name) {
  const now = state.removing.get(name) || {};
  if (now.done && Date.now() - now.at > 5000) { state.removing.delete(name); return {}; }
  return now;
}

function removeFocus(name, which) {
  const slot = state.rackParts && state.rackParts.slots.get(name);
  if (slot && slot.remove) slot.remove[which].focus({ preventScroll: true });
}

// Remove, tapped: removed through the agent. Its answer is about the rig it
// was sent to: if the page has come to show another since (a switch, a
// restart, from anywhere), it is said as that rig's, in the boxes at the
// top, and nothing on this rig's rows is touched (review of #130). The
// agent's answer is returned (null if nothing was sent), for the desk's key.
async function removeUnit(name) {
  const was = state.removing.get(name);
  if (was && was.pending) return null;
  const refusal = playRefusal("remove");
  if (refusal) { state.removing.set(name, { reason: refusal, lock: true }); render(); return null; }
  const run = state.editsRun, rig = shownRigName();
  state.removing.set(name, { pending: true });
  render();
  removeFocus(name, "ask");
  const call = R.removeCall(name);
  const answer = await request("POST", call.path, call.json);
  placeAnswer(run, () => {
    if (answer.ok) {
      // Gone: its row goes when the next /live shows the chain without it,
      // and says "Removing…" until then (forgotten after a few seconds).
      state.removing.set(name, { pending: true, done: true, at: Date.now() });
    } else if (state.rackParts && state.rackParts.slots.has(name)) {
      state.removing.set(name, { reason: answer.reason });
    } else {
      // Its row is not on the page now (another tab, the chain redrawn):
      // said where it is seen, and the row is free to try again.
      state.removing.delete(name);
      fail(R.failedTitle("Not removed", name, answer, "remove"), answer);
    }
  }, () => {
    state.removing.delete(name);
    if (answer.ok) state.notice = { text: `Removed ${name} from ${rig}` };
    else fail(R.failedTitle(`Not removed from ${rig}`, name, answer, "remove"), answer);
  });
  render();
  kick();
  return answer;
}

// An answer to an add or a remove sent while the page showed rig `run`,
// placed by which rig it shows now: `same` for that rig, `other` for
// another (said as the rig it was sent to). While /health does not answer,
// which rig is shown is not known, and that is no sign of another (review
// of #130: a poll that failed read as a switch, and the add's place said
// "Adding…" for good): the answer is held, and placed once it answers again
// (`settleEdits`). Either way every add and remove in flight ends.
function placeAnswer(run, same, other) {
  const now = shownRun();
  if (now === null) state.unplaced.push({ run, same, other });
  else (now === run ? same : other)();
}

// The rig the page shows (`rigIdentity`), as a key, and its name: what a
// confirm armed, a place's "Adding…" or refusal, and an open drawer belong
// to. Null while /health has not answered: no answer is no sign of another.
function shownRun() {
  return state.health && state.health.ok ? JSON.stringify(rigIdentity(state.health)) : null;
}
function shownRigName() {
  const rig = state.health && state.health.ok ? state.health.body.rig || {} : {};
  return rig.config_name || "the rig";
}

// At each render, before anything is drawn. Once the page knows which rig
// it shows (/health answered): if that is another rig, or the same rig
// started again, everything of the chain edits kept by a unit's or a
// place's name was the rig before's, and a confirm left armed would remove
// the new rig's plugin of that name with one tap (review of #130), so all
// of it goes; then the answers held while it was not known are placed. A
// /health that did not answer is not known, never "another rig". And an add
// confirmed whose row was never drawn here (its chain left the page) is let
// go after a few seconds, so its name is not counted as in flight for good.
function settleEdits() {
  const run = shownRun();
  if (run === null) return;
  if (run !== state.editsRun) {
    const first = state.editsRun === null;
    state.editsRun = run;
    if (!first) {
      for (const held of state.removing.values()) if (held.timer) clearTimeout(held.timer);
      state.removing.clear();
      state.adding.clear();
      state.addRefused.clear();
    }
  }
  const held = state.unplaced;
  state.unplaced = [];
  for (const answer of held) (answer.run === run ? answer.same : answer.other)();
  for (const [key, adding] of [...state.adding]) if (adding.done && Date.now() - adding.at > 5000) state.adding.delete(key);
}

// The page unlocked: every "Locked:" line said for a refused structural edit
// goes, since the lock it was about is off (review of #130).
function forgetLockRefusals() {
  for (const [name, held] of [...state.removing]) if (held.lock) state.removing.delete(name);
  if (state.pedalUi.refused && state.pedalUi.refused.lock) state.pedalUi.refused = null;
  state.failures = state.failures.filter((f) => !f.lock);
}

// A tab chosen: by its tab, by the keys on the tablist (`focus`), or by its
// channel's strip (`reveal`: on a phone the chain is below the strips, so
// the page goes to it, as the strip's link did). Remembered in this browser
// for this rig. Allowed locked: it changes what is shown, not the rig.
function chooseTab(id, { focus = false, reveal = false } = {}) {
  state.tab = { rig: state.tab.rig, id };
  writeTab(R.tabToRemember(state.tab.rig, id));
  render();
  const parts = state.rackParts;
  const tab = parts && parts.buttons.get(id);
  if (focus && tab) tab.button.focus();
  if (reveal && parts) {
    const box = parts.el.getBoundingClientRect();
    if (box.top < 0 || box.top > innerHeight - 2 * box.height) parts.el.scrollIntoView({ block: "start" });
  }
}

// How long the centre holds the open chain back while what is drawn there
// is still to come: at a run's first sight with an amp, what says which
// channel the amp is in front of (R.ampTab: the running rig's roles, else
// its file), and for another rig, its plugins. Each usually answers in a
// few milliseconds; a slow agent is not waited for longer than this, after
// which the amp goes with the first channel, and a chain whose plugins have
// not come is drawn without them.
const HOLD_MS = 2000;

// The amp's tab, decided once a run (`parts.ampOn`), so that the card never
// moves while the rig plays: not when an answer arrives late, nor when the
// file is edited (the restart that plays the edit is a new run). Until it is
// decided the open tab's chain is held back with the card (`chainRegion`):
// a chain drawn first and pushed down by the card arriving moved the knob a
// tap was aimed at (review of #135: the first row went from 226 px to 609 px
// on every load). With no amp to place (none on the rig, none read yet) the
// card, which then says only why there is none, goes with the first channel
// and nothing waits. The decision is the page's, kept by run
// (`state.ampPlace`), not the rack frame's: leaving the rack for the stage
// and coming back must not decide it again, from a file edited since. It is
// only made against tabs drawn from this run's own /live (`parts.modelRun`).
function placeAmp(parts, tabs, rig, ampView) {
  const run = runKey();
  const channels = tabs.filter((t) => !t.master);
  const first = tabs.length ? (channels[0] || tabs[0]).id : null;
  if (!state.ampPlace || state.ampPlace.run !== run) {
    if (state.ampPlace) clearTimeout(state.ampPlace.timer);
    state.ampPlace = { run, on: null, since: null, timer: null };
  }
  const amp = state.ampPlace;
  // A channel the amp was placed with that has left the rig: placed again.
  if (amp.on !== null && !tabs.some((t) => t.id === amp.on)) amp.on = null;
  const placing = ampView.state === "up" || ampView.state === "failed";
  if (!placing || !tabs.length || parts.modelRun !== run) {
    parts.ampOn = first;
    parts.ampWaiting = false;
    return;
  }
  if (amp.on === null) {
    const filed = !!(rig.running && rig.rig);
    const roles = state.rolesRun === run ? state.roles : null;
    const decided = R.ampTab(tabs, roles, filed ? state.rigChannels[rig.config_name] || null : null, filed,
                             R.ampPlace(state.amp));
    if (amp.since === null) amp.since = Date.now();
    const left = HOLD_MS - (Date.now() - amp.since);
    if (decided !== null) amp.on = decided;
    else if (left <= 0) amp.on = first;
    else if (!amp.timer) amp.timer = setTimeout(() => { amp.timer = null; render(); }, left + 20);
    // What places it is asked for now, not on the next poll.
    if (decided === null && filed && state.screen === "desk") {
      inBackground("roles", refreshRoles);
      inBackground("running channels", refreshRunningChannels);
    }
  }
  parts.ampOn = amp.on;
  parts.ampWaiting = amp.on === null;
}

// Whether the chain is still to wait for the profiles' first answer. A row
// drawn before it is drawn again when it comes, with its profile's controls
// in place of the plain list: every control replaced, after the page had
// looked settled (CI on #135: a knob focused, or measured, a moment before
// was gone). So the first chain is drawn once the profiles have answered,
// or failed, or HOLD_MS after it was first due, whichever is first; the
// profiles are asked for as the page opens.
function profilesDue() {
  if (state.profilesAt) return false;
  if (state.profilesWaitSince === undefined) {
    state.profilesWaitSince = Date.now();
    setTimeout(render, HOLD_MS + 20);
  }
  return Date.now() - state.profilesWaitSince < HOLD_MS;
}

// Whether another rig's plugins are being read (`poll` sets `state.reading`),
// at most HOLD_MS: its chain is held back meanwhile, so that its rows are
// drawn once, with them, not plain and then again. The rack's chain and the
// desk's rack both ask it.
function chainReading() {
  return !!state.reading && Date.now() - state.reading.since < HOLD_MS;
}

// ---------------------------------------------------------------- adding a plugin

// The names adds from this page have taken that /live may not show yet: in
// flight, or confirmed and not drawn (review of #130: a second add of the
// same plugin went with no name, and the agent refused the name it chose).
function namesInFlight(except = null) {
  return [...state.adding].filter(([key]) => key !== except).map(([, a]) => a.done || a.shown);
}

// An add to `drawer.track` at `drawer.slot`, for the rig `drawer.run`: the
// drawer's (`addFrom`) and the desk's Plugins tab's (`deskAddPlugin`).
// `refuse` says why it was not sent; `sent` is called once it is.
// `changed`, where given, says a rig changed since `drawer.run` in its own
// words (the desk's Plugins tab's); else `refuse` says it in the drawer's.
async function addPlugin(drawer, entry, refuse, sent, { changed = null } = {}) {
  const run = shownRun(), rig = shownRigName();
  if (drawer.run === null && run !== null) drawer.run = run;
  if (run === null) return refuse("The agent is not answering, so nothing can be added.");
  if (drawer.run !== run && changed) return changed();
  if (drawer.run !== run) return refuse(`The rig changed since the library was opened (it is now ${rig}): close this, and open it again from the chain.`);
  const live = liveBody();
  if (!live) return refuse("The rig's chains could not be read just now, so nothing is added: try again in a moment.");
  const model = R.rackModel(live, state.plugins, state.profiles);
  const track = model.tracks.find((t) => t.name === drawer.track) || null;
  const slot = track ? R.addSlots(track).find((x) => x.key === drawer.slot.key) || drawer.slot : drawer.slot;
  const blocked = R.addBlocked({ health: undoBusyHealth(), track, slot, locked: state.locked });
  if (blocked) return refuse(blocked);
  if (!R.libraryEntry(entry).addable) return refuse(`${entry.name} cannot be added: ${R.libraryEntry(entry).why}`);
  const key = `${drawer.track}\u0000${slot.key}`;
  let { name, shown } = R.addName(entry, live, namesInFlight(key));
  const at = Date.now();
  state.adding.set(key, { shown, at });
  state.addRefused.delete(key);
  sent();
  const send = (n) => { const call = R.addCall(drawer.track, slot, entry, n); return request("POST", call.path, call.json); };
  let answer = await send(name);
  if (!answer.ok && answer.code === "name_taken" && shownRun() === run) {
    const fresh = await request("GET", "/live");
    ({ name, shown } = R.addName(entry, fresh.ok ? fresh.body : liveBody(), [...namesInFlight(key), shown]));
    if (state.adding.has(key)) { state.adding.set(key, { shown, at }); render(); }
    answer = await send(name || shown);
  }
  const outcome = R.addOutcome(shown, answer);
  placeAnswer(run, () => {
    if (outcome.ok) {
      state.adding.set(key, { shown, done: outcome.name, at: Date.now() });
      knowAdded(drawer.track, entry, answer.body.args || {});
      return;
    }
    state.adding.delete(key);
    // Said at its place; where that is not on the page now, in the boxes.
    if (placeOnPage(key)) state.addRefused.set(key, { reason: outcome.reason });
    else fail(`Not added: ${shown}`, { reason: outcome.reason.replace(/^Not added: /, "") });
  }, () => {
    state.adding.delete(key);
    if (outcome.ok) state.notice = { text: `Added ${outcome.name} to ${rig}` };
    else fail(`Not added to ${rig}: ${shown}`, { reason: outcome.reason.replace(/^Not added: /, "") });
  });
  render();
  kick();
}

// Whether the place with this key is drawn on the page now.
function placeOnPage(key) {
  const parts = state.rackParts;
  if (!parts) return false;
  if (parts.start && parts.start.key === key) return true;
  return [...parts.slots.values()].some((slot) => slot.add && slot.add.key === key);
}

// What the page already knows of a plugin it has just added, so its row is
// drawn once, as what it is (its profile's controls), when the chain shows
// it, and not plain and then again when /live/plugins answers (the rule of
// #135: a row is not rebuilt a moment after it is drawn). Only beside
// plugins already read: with none, every row is plain until they are.
function knowAdded(track, entry, args) {
  if (!state.plugins || typeof args.name !== "string") return;
  const view = R.libraryEntry(entry);
  state.plugins = { ...state.plugins, [args.name]: { track, uri: entry.uri, uid: null, type: "lv2", role: null, width: view.width } };
  if (typeof args.copy === "string") {
    state.plugins[args.copy] = { track, uri: null, uid: R.COPY_UID, type: "internal", role: "stereo", width: null };
  }
}

// ---------------------------------------------------------------- setlists (#224, part 3)
// The rig column's Setlists side (Rigs | Setlists) and the Library drawer's
// Rigs tab. What a setlist is, and every edit's Undo, is the agent's: each
// edit here sends the whole list (`POST /setlists/<name>/songs`), one Undo
// step through the one Undo (#209); Play and Leave are its song routes,
// which are not. The decisions are rig.js's (`setlistEdit`, `rigShelf`,
// `placeChoices`...).
//
// A rig goes into a setlist by a drag from the Library's Rigs tab into a gap
// between songs (pointer events, a mouse or a pen: the drawer is docked
// beside the column on a laptop), or by its Add, at the drawer's Place, which
// is the touch path on a phone. A song moves by its grip (a drag) or by ↑ and
// ↓, and goes by ×. Every edit is behind the lock, Play and Leave are not
// (the rack's picker switches rigs locked too).

// Whether the setlists are on screen: the desk's Setlists tab.
function setlistsShown() {
  return deskLibTab() === "setlists";
}

// Whether the running rig's saves are on screen: the rack's Revert… open,
// or the desk's Rigs tab.
function savesShown() {
  return state.revert.open || deskLibTab() === "rigs";
}

// What makes the setlists worth reading again at once: the playing song (a
// press of C, a song change from anywhere), the Undo's next step (an edit or
// an Undo from any page), and the rigs (one deleted leaves a song missing).
function setlistsKeyNow() {
  const band = R.setlistPlaying(state.health);
  const next = state.undo.answer && state.undo.answer.ok ? state.undo.answer.body.next : null;
  const rigs = state.rigs && state.rigs.ok ? state.rigs.body.rigs : null;
  return JSON.stringify([band ? [band.name, band.song, band.count] : null, next ? [next.seq ?? null, next.label ?? null] : null, rigs]);
}

// GET /setlists, then the one open (the playing one, or the first, when none
// is open or the one open has gone). An answer read while an edit of this
// page's was in flight or landed is dropped: the edit's own answer is newer.
async function refreshSetlists(force = false) {
  const key = setlistsKeyNow();
  if (!force && key === state.setlistsKey && Date.now() - state.setlistsAt < SETLISTS_MS) return false;
  state.setlistsKey = key;
  state.setlistsAt = Date.now();
  const ui = state.setlistUi;
  const version = ui.version;
  const list = await request("GET", "/setlists");
  if (ui.version !== version) return false;
  state.setlists = list;
  if (list.ok) {
    const names = list.body.setlists.map((s) => s.name);
    if (!ui.open || !names.includes(ui.open)) {
      const playing = list.body.playing;
      openSetlistNamed(playing && names.includes(playing.name) ? playing.name : names[0] || null, { read: false });
    }
  }
  const name = ui.open;
  if (!name) { ui.answer = null; ui.stale = false; return true; }
  const answer = await request("GET", `/setlists/${encodeURIComponent(name)}`);
  if (ui.version === version && ui.open === name) {
    // A list changed under the page (another page, an Undo): the rig "just
    // added" is no longer known to be where it was.
    const rigsOf = (a) => JSON.stringify(a && a.ok ? a.body.songs.map((x) => [x.rig, x.name ?? null]) : null);
    if (rigsOf(answer) !== rigsOf(ui.answer)) ui.added = null;
    ui.answer = answer;
    ui.stale = false;  // read again: what came back is drawn, and offered
  }
  return true;
}

// The setlist open, as last read: `{name, songs, current}`, `current` the
// playing song's index when it is the one playing (null otherwise), from the
// same read as its songs; null while it is not read, or will not read.
function openSetlist() {
  const ui = state.setlistUi;
  const a = ui.answer;
  if (!ui.open || !a || !a.ok || a.body.name !== ui.open) return null;
  return { name: ui.open, songs: a.body.songs, current: a.body.playing && Number.isInteger(a.body.song) ? a.body.song : null };
}

function openSetlistNamed(name, { read = true } = {}) {
  const ui = state.setlistUi;
  if (ui.open !== name) Object.assign(ui, { open: name, answer: null, chosen: null, added: null, place: "end", more: false });
  if (read) refreshSetlists(true).then(render);
}

// What the last edit, Play or Leave said, in the activity zone (#245), the
// rig it was about in its chip's place ("electric-clean · Added · song 4"),
// beside the Undo that would take an edit back; gone after R.NOTICE_MS when
// it worked, kept until dismissed when it did not.
function setlistActivity() {
  const ui = state.setlistUi;
  const said = ui.said;
  if (!said) return;
  actResult({ id: actId(said, "s"), cls: `setlist-said${said.ok ? "" : " refused"}`, ok: said.ok, what: said.rig || null,
    title: said.desk ? said.desk : said.title, said: said.said || null, detail: said.detail || null,
    dismiss: () => { ui.said = null; render(); } });
}

// An edit of the setlist open (R.setlistEdit), sent as the whole list, with
// what it was made on (`base`: the songs and the current song as read, the
// snapshot a row or a drag was drawn from), so the agent refuses it (409
// `changed`) when either has changed since: an Undo, another page, a press
// of C. Refused so, it is said as "Changed elsewhere" and the setlist is
// read again; it is never sent again by itself. For the playing setlist the
// current song after it is sent too (`song`), checked by the same base.
async function setlistApply(edit, base = openSetlist()) {
  const ui = state.setlistUi;
  const open = base;
  // Not while this page's Undo is in flight (#393): its keys wait for it.
  if (!open || open.name !== ui.open || ui.pending || state.undo.pending) return;
  const verb = { add: "added", remove: "removed", move: "moved" }[edit.op];
  const refusal = R.setlistEditBlocked({ locked: state.locked });
  if (refusal) {
    ui.said = { ok: false, title: `Not ${verb}`, said: R.PLAY_HELD_WORDS, detail: refusal, rig: edit.rig || null };
    render();
    return;
  }
  const done = R.setlistEdit(open.songs, edit, open.current);
  if (!done) return;
  ui.pending = "edit";
  ui.version += 1;
  render();
  const call = R.setlistSongsCall(open.name, done.songs, done.current, open);
  let answer;
  try {
    answer = await request("POST", call.path, call.json);
  } finally {
    ui.pending = null;
    ui.version += 1;
  }
  if (answer.ok) {
    if (ui.open === open.name) {
      const b = answer.body;
      ui.answer = { ok: true, status: answer.status, body: { name: open.name, file: b.file, count: b.count, songs: b.songs, playing: !!b.playing, song: b.song ?? null } };
      ui.chosen = null;
      ui.added = edit.op === "add" ? { setlist: open.name, rig: done.rig, at: done.at } : null;
      ui.place = edit.op === "add" ? R.placeAfterAdd(ui.place, done.at) : R.placeKept(ui.place, done.songs.length);
      if (edit.focus) ui.focus = `${edit.focus}:${done.at}`;
      else if (edit.op === "remove") ui.focus = done.songs.length ? `del:${Math.min(done.at, done.songs.length - 1)}` : "add-rigs";
    }
    const how = { add: `into ${open.name} as song ${done.at + 1}`, remove: `out of ${open.name}, from song ${done.at + 1}`,
      move: `in ${open.name}, to song ${done.at + 1}` }[edit.op];
    ui.said = { ok: true, title: done.title, said: done.said, rig: done.rig, at: noticeClock(),
      detail: `${done.rig} ${verb} ${how}. Undo puts it back.` };
    armNotices();
  } else {
    ui.said = { ...R.setlistRefused(`Not ${verb}`, answer), rig: done.rig };
    if (answer.code === "changed") ui.added = null;
  }
  render();
  kick();
  refreshSetlists(true).then(render);
}

// The setlist the agent kept for the rig that stopped, while none is up
// (/health's `rig.kept_setlist`), or null.
function deskKeptSetlist() {
  const rig = state.health && state.health.ok ? state.health.body.rig || {} : {};
  return !rig.running && rig.kept_setlist && typeof rig.kept_setlist === "object" ? rig.kept_setlist : null;
}

// Leave, the Setlists tab's: the agent's leave route, not an Undo step.
// A song's Go is the tab's song keys' (`deskGo`, by `R.deskGoCall`).
async function setlistLeave() {
  if (state.setlistUi.pending || state.pending) return;
  await songRequest("leave", ["/rig/setlist/leave", {}]);
}

// A song change or a Leave, from the Setlists tab or the Song plate's Next
// and Back keys: one at a time (`setlistUi.pending`), and what it said on
// the desk's message line.
async function songRequest(kind, [path, json]) {
  const ui = state.setlistUi;
  ui.pending = "song";
  ui.version += 1;
  render();
  let answer;
  try {
    answer = await request("POST", path, json);
  } finally {
    ui.pending = null;
    ui.version += 1;
  }
  if (answer.ok) {
    ui.chosen = null;
    if (kind === "leave") {
      const was = answer.body.was;
      ui.said = { ok: true, title: "Left", said: was ? was.name : null, rig: null, at: noticeClock(),
        detail: R.setlistLeftSays(was, state.health) };
    } else {
      // The desk's Next and Back: the song it went to, on its line. In its
      // own words, kept apart: the rack's zone says the old page's.
      const desk = kind === "next" || kind === "back" ? `Song ${(answer.body.song ?? 0) + 1} · ${answer.body.title}` : null;
      ui.said = { ...R.songChangeSaid(answer), ...(kind === "back" ? { title: "Back" } : {}), desk, rig: answer.body.rig || null,
        at: noticeClock() };
    }
    armNotices();
  } else {
    ui.said = R.setlistRefused(kind === "leave" ? "Not left" : kind === "back" ? "Not back" : "Not played", answer);
    // Pressed on a list that has changed since (SONGGUARD): what it showed
    // stays where it is, held, until it is read again just below.
    if (answer.code === "changed") ui.stale = true;
  }
  render();
  kick();
  refreshSetlists(true).then(render);
  refreshRigs(true).then(render);
  return answer;
}

function drawNewSetlist() {
  const ui = state.setlistUi;
  const parts = ui.form;
  if (!parts) return;
  const taken = state.setlists && state.setlists.ok ? state.setlists.body.setlists.map((s) => s.name) : [];
  const check = R.checkSetlistName(ui.newName, taken);
  const why = state.locked ? playRefusal("setlist") : ui.pending ? "Creating…" : check;
  const hint = ui.newName && check ? R.shortSaid(check, 60) : `config/setlists/${ui.newName || "<name>"}.yaml · new`;
  if (parts.hint.textContent !== hint) parts.hint.textContent = hint;
  parts.hint.title = check || "";
  parts.hint.classList.toggle("refused", !!(ui.newName && check));
  parts.create.disabled = !!why;
  parts.create.title = why || `Make config/setlists/${ui.newName}.yaml, with no songs`;
}

async function createSetlist() {
  const ui = state.setlistUi;
  const name = ui.newName;
  const taken = state.setlists && state.setlists.ok ? state.setlists.body.setlists.map((s) => s.name) : [];
  if (ui.pending || state.undo.pending || state.locked || R.checkSetlistName(name, taken)) return;
  ui.pending = "edit";
  // A read of the setlists in flight from before is dropped (`refreshSetlists`):
  // it would open what it saw, not the setlist made.
  ui.version += 1;
  drawNewSetlist();
  let answer;
  try {
    answer = await request("POST", "/setlists/new", { name });
  } finally {
    ui.pending = null;
    ui.version += 1;
  }
  if (answer.ok) {
    Object.assign(ui, { newOpen: false, newName: "", form: null, focus: "add-rigs" });
    openSetlistNamed(name, { read: false });
    ui.said = { ok: true, title: "New setlist", said: name, rig: null, at: noticeClock(),
      detail: `config/setlists/${name}.yaml, with no songs: add rigs to it. Undo removes it.` };
    armNotices();
  } else {
    ui.said = R.setlistRefused("Not created", answer);
    drawNewSetlist();
  }
  render();
  kick();
  refreshSetlists(true).then(render);
}

// More…'s Delete: into config/setlists/.deleted/, with no confirm, since
// the one Undo puts it back (#209), as a rig's Delete. The playing setlist
// is not deleted (the agent refuses it too): Leave it first.
async function deleteSetlist(name) {
  const ui = state.setlistUi;
  if (ui.pending || state.undo.pending) return;
  if (state.locked) { ui.said = { ok: false, title: "Not deleted", said: R.PLAY_HELD_WORDS, detail: playRefusal("setlist") }; render(); return; }
  ui.pending = "edit";
  // As a new setlist's: a read from before would open the setlist deleted.
  ui.version += 1;
  render();
  let answer;
  try {
    answer = await request("POST", `/setlists/${encodeURIComponent(name)}/delete`, {});
  } finally {
    ui.pending = null;
    ui.version += 1;
  }
  if (answer.ok) {
    if (ui.open === name) Object.assign(ui, { open: null, answer: null, chosen: null, added: null, more: false, focus: "pick" });
    ui.said = { ok: true, title: "Deleted", said: name, rig: null, at: noticeClock(), detail: answer.body.note || null };
    armNotices();
  } else {
    ui.said = R.setlistRefused("Not deleted", answer);
  }
  render();
  kick();
  refreshSetlists(true).then(render);
}

// All of a unit's controls, as its profile groups and labels them: the
// rack's open row, and the desk's panel (`deskPanelDraw`), which gives its
// own drawing of a control (`draw(ctrl, size)`) and its own set of the
// units whose All is on (`all`), never the rack's.
function detail(unit, size, acts = null, { draw = (c, s) => control(unit, c, s), all = state.all } = {}) {
  const panel = unit.panel;
  return h("div", { class: "detail" },
    panel.groups.map((g) => h("section", { class: "group" }, g.label ? h("h3", {}, g.label) : null,
      h("div", { class: "knobs" }, g.controls.map((c) => draw(c, size))))),
    panel.advanced.length ? h("section", { class: "group advanced" }, h("h3", {}, "More"),
      h("div", { class: "knobs" }, panel.advanced.map((c) => draw(c, "small")))) : null,
    hiddenParts(unit, { draw, all }),
    panel.missing.length ? h("p", { class: "missing", title: "In the profile but not on the running plugin" },
      `Missing: ${panel.missing.map((c) => c.label).join(", ")}`) : null,
    acts);
}

// A card's All (#139): what the profile hides, behind one toggle, each drawn
// plainly in the plugin's own units and names (R.plainEntry), as the retired
// Open Stage Control panel had a fader for every automatable parameter. Off
// unless pressed, so the card stays the profile's; allowed locked, since it
// changes what is shown and not the rig. Only on a card whose profile hides
// something the running plugin has.
function hiddenParts(unit, { draw = (c, s) => control(unit, c, s), all = state.all } = {}) {
  const hidden = unit.panel.hidden || [];
  if (!hidden.length) return null;
  const on = all.has(unit.name);
  const count = `${hidden.length} parameter${hidden.length === 1 ? "" : "s"}`;
  const toggle = h("button", {
    class: "row-act all", "aria-pressed": String(on), "data-focus": "all",
    title: on ? `Hide the ${count} the profile hides` : `Show the ${count} the profile hides, as the plugin names them`,
    onclick: () => { if (on) all.delete(unit.name); else all.add(unit.name); render(); },
  }, "All");
  return h("section", { class: "group hidden-params" },
    h("div", { class: "row-acts" }, toggle),
    on ? [h("h3", {}, "Hidden by the profile"),
      h("div", { class: "knobs" }, hidden.map((c) => draw(c, "small")))] : null);
}

// A time of today as the page shows one (the log's are to the second).
const clock = (iso) => new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

// ---------------------------------------------------------------- revert to a previous save

// A time with its day when it is not today's: a save of yesterday at 14:02
// is not one of today's.
function clockDay(iso) {
  const when = new Date(iso);
  if (Number.isNaN(when.getTime())) return String(iso);
  const time = when.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  return when.toDateString() === new Date().toDateString() ? time
    : `${when.toLocaleDateString([], { day: "numeric", month: "short" })} ${time}`;
}

async function refreshSaves() {
  const rig = state.revert.rig;
  if (!rig) return;
  const answer = await request("GET", R.savesCall(rig).path);
  if (state.revert.rig === rig) state.revert.list = answer;
  render();
}

// POST /rigs/<rig>/revert, then what it said, under the buttons. A refusal
// for unsaved work asks, once, whether to drop it.
async function revertTo(rig, row, discard, restart = false) {
  const r = state.revert;
  if (r.pending) return;
  r.pending = true;
  r.choice = row.id;
  r.drop = null;
  r.restart = null;
  render();
  const call = R.revertCall(rig, row.id, discard, restart);
  let answer;
  try {
    answer = await request("POST", call.path, call.json);
  } finally {
    r.pending = false;
  }
  const said = R.revertOutcome(rig, answer);
  if (!said.ok && said.code === "unsaved") {
    r.drop = row;
    state.saveResult = null;
  } else if (!said.ok && said.code === "restarts") {
    r.restart = { row, discard };
    state.saveResult = null;
  } else {
    state.saveResult = said;
  }
  if (answer.ok) Object.assign(r, { open: false, choice: null });
  render();
  kick();
  if (r.open) refreshSaves();
}

// ---------------------------------------------------------------- recording (S7, S8)

async function openTakesFolder() {
  const open = state.takesOpen;
  if (open.pending) return;
  open.pending = true;
  render();
  let answer;
  try {
    answer = await request("POST", R.OPEN_FOLDER_CALL.path, R.OPEN_FOLDER_CALL.json);
  } finally {
    open.pending = false;
  }
  open.result = { ...R.openFolderOutcome(answer), at: noticeClock() };
  armNotices();
  render();
}

// ---------------------------------------------------------------- Broken (S9, #139)

// ---------------------------------------------------------------- the meters (#139)
// Each stem a take records, its peak and hold as a bar, red at a clip. Read
// from GET /record/levels every METER_MS while the stage shows a take
// running and the page is in view, and drawn in place: nothing else of the
// record bar is rebuilt for them.
function metersWanted() {
  const body = state.record && state.record.ok ? state.record.body : null;
  return state.screen === "desk" && document.visibilityState !== "hidden" && !!body && body.state === "recording";
}

// The meters no longer wanted (the take stopped, the desk left or hidden):
// nothing of theirs is kept, and the reads begin a new generation, so a read
// still in flight is no longer this generation's. It does not hold back the
// next take's first read (`reading` is let go), and its answer, whenever it
// lands, is dropped and schedules nothing: a failed one would fade the next
// take's meters, and one that worked would draw the last take's stems
// (#493's review, L1, and its follow-up).
function metersOff(m) {
  clearTimeout(m.timer);
  m.timer = null;
  m.steps = null;
  m.stale = false;
  m.reading = false;
  m.gen += 1;
}

// The take the page shows running, as GET /record says it: `name`,
// `started_at`, and `take_id`, the start's own (a start may replace a take
// of the same name, and `started_at` is to the second). Two takes are
// different when a field said on both sides differs; one missing on either
// side, as a recorder that says none would leave it, is no difference: the
// reads go on as they did before takes were told apart.
const TAKE_FIELDS = ["name", "started_at", "take_id"];

function takeOf(body) {
  return body && body.state === "recording" ? body : null;
}

function shownTake() {
  const body = takeOf(state.record && state.record.ok ? state.record.body : null);
  return body ? Object.fromEntries(TAKE_FIELDS.map((k) => [k, body[k]])) : null;
}

function otherTake(one, two) {
  const said = (v) => typeof v === "string" && v !== "";
  return !!one && !!two && TAKE_FIELDS.some((k) => said(one[k]) && said(two[k]) && one[k] !== two[k]);
}

function meterTick() {
  const m = state.meter;
  clearTimeout(m.timer);
  m.timer = null;
  if (!metersWanted()) { metersOff(m); return; }
  if (m.reading) return;
  m.reading = true;
  const gen = m.gen;
  const take = shownTake();
  request("GET", "/record/levels").then((answer) => {
    if (gen !== m.gen) return;  // a read of meters that stopped being wanted since
    m.reading = false;
    if (!metersWanted()) { metersOff(m); drawMeters(); return; }
    const body = answer.ok ? answer.body : null;
    // Another take than the one shown: asked while the page showed another
    // (failed or not, the read was that take's), or answered by another (the
    // page's GET /record not caught up yet). Another page can stop one take
    // and start the next between two of this page's reads of the record
    // state, so the meters were never unwanted between them. Nothing of the
    // read is drawn, nothing of the last take's is kept, and the reads go on
    // afresh for the take shown.
    if (otherTake(take, shownTake()) || otherTake(takeOf(body), shownTake())) {
      metersOff(m);
      drawMeters();
      m.timer = setTimeout(meterTick, METER_MS);
      return;
    }
    if (body && body.state === "recording") {
      m.steps = R.meterStep(m.steps, body.stems, performance.now());
      m.stale = false;
    } else {
      m.stale = true;
    }
    drawMeters();
    m.timer = setTimeout(meterTick, METER_MS);
  });
}

// Start the reads when they are wanted and none is due; called on each draw.
function metersFollow() {
  const m = state.meter;
  if (metersWanted() && !m.timer && !m.reading) meterTick();
  if (!metersWanted()) metersOff(m);
}

function drawMeters() {
  drawDeskMeters();
}
document.addEventListener("visibilitychange", () => metersFollow());

// ---------------------------------------------------------------- the tuner (#58)
// GxTuner on the guitar's port, before the amp, always on. Read from GET
// /tuner every R.tunerPollMs while a rig is up and the desk is in view,
// never through /live or the poll (the agent reads it on a lease, so a page
// that stops asking costs nothing). Drawn in place, ten times a second, as
// the meters are: only the words, the needle and the tone change. Where it
// is (R.tunerView says what): the desk's Tuner plate, on the laptop and the
// phone, the same size muted or not (the big tuner under the MUTED band went
// with the stage and the rack).

function tunerWanted() {
  const rig = state.health && state.health.ok ? state.health.body.rig || {} : {};
  return state.screen === "desk" && document.visibilityState !== "hidden" && !!rig.running;
}

function tunerTick() {
  const t = state.tuner;
  clearTimeout(t.timer);
  t.timer = null;
  if (!tunerWanted()) { tunerForget(); return; }
  if (t.reading) return;
  t.reading = true;
  request("GET", "/tuner").then((answer) => {
    t.reading = false;
    const was = t.shown;
    // A read that failed is a tuner that cannot be read, said greyed, not
    // one that is gone: it comes back on the next read.
    t.answer = answer.ok ? answer : { ok: true, body: { state: "unreachable", reason: answer.reason } };
    if (!tunerWanted()) { tunerForget(); return; }
    t.shown = R.tunerView(t.answer, was).shown;
    if (t.shown !== was) render(); else drawTuner();
    t.timer = setTimeout(tunerTick, R.tunerPollMs(t.answer));
  });
}

// `later`: called from inside a draw (`tunerFollow`), which must not draw
// the page again part-way through itself (the activity zone's items would
// be gathered twice): the draw that takes the tuner away is the next task's.
function tunerForget(later = false) {
  const t = state.tuner;
  clearTimeout(t.timer);
  t.timer = null;
  if (t.answer !== null || t.shown) {
    t.answer = null;
    t.shown = false;
    if (later) setTimeout(render, 0); else render();
  }
}

// Start the reads when they are wanted and none is due; called on each draw.
function tunerFollow() {
  const t = state.tuner;
  if (tunerWanted()) { if (!t.timer && !t.reading) tunerTick(); } else if (t.timer || t.answer || t.shown) tunerForget(true);
}
document.addEventListener("visibilitychange", () => tunerFollow());

function drawTuner() {
  if (state.screen === "desk" && state.regions && state.regions.tunerWell) drawDeskTuner(state.regions);
}

// ---------------------------------------------------------------- takes (#139)
// Takes, on the stage's record bar and beside the rack's takes folder: a
// take chosen from GET /takes (newest first, read when it opens and not
// polled), and each of its stems in the browser's own audio element, played
// from the agent (GET /takes/{take}/{file}), with Save beside it. Its own
// element, keyed by what it lists, so a poll never rebuilds a stem that is
// playing.
async function readTakes() {
  const ui = state.player;
  // Asked while a read is out (a take stopped as the list was being read):
  // once more when it is in, never two at once, so the list has the take.
  if (ui.pending) { ui.again = true; return; }
  ui.again = false;
  ui.pending = true;
  render();
  let answer;
  try {
    answer = await request("GET", "/takes");
  } finally {
    ui.pending = false;
  }
  if (answer.ok) {
    ui.answer = answer;
    ui.failed = null;
    const names = R.takeChoices(answer).map((t) => t.name);
    if (!names.includes(ui.chosen)) ui.chosen = names[0] || null;
  } else {
    ui.failed = { ok: false, title: "Takes not read", reason: answer.reason };
  }
  render();
  if (ui.again) readTakes();
}

// ---------------------------------------------------------------- the stage (S5)

// ---------------------------------------------------------------- pedals (#192)
// A device control assigned to a target on the rack: beside an effect's on/off
// a pedal badge, beside a channel's volume another, each opening a small
// panel of selects in its row (as a strip's Load… panel opens in its
// strip); and the Pedals section under the strips, saying what each control
// does on this rig with its "heard" light. The choices are R.pedalOptions',
// from GET /midi's `takes`; what is written is the agent's (POST
// /rig/midi/assign), which compiles first and refuses with the compiler's
// words. Behind the lock, as a structural edit is. Only shown where the
// machine file describes a device: a rig without one sees nothing new.

function pedalBoard() {
  return R.pedalBoard(state.midi, state.pedalUi.device);
}

// Whether the rack offers pedals at all: a device whose controls can take
// something or have a job (#224), or a map the rig file has.
function pedalsShown(board) {
  return board.ok && (board.controls.some((c) => c.takes.length || c.job) || board.assignments.length > 0
    || board.ignored.length > 0);
}

// What a unit's badge assigns: its on/off, and each expression control's
// sweep of one of its parameters (R.pedalParameters: its panel's, settable).
function unitPedalTarget(track, unit) {
  const params = R.pedalParameters(unit.panel);
  return { key: `u\u0000${track.name}\u0000${unit.name}`, what: unit.name, path: `${track.name}/${unit.name}`,
    rows: [{ binding: "bypass", target: `${track.name}/${unit.name}`, label: "On/off" }], params };
}

// A channel's: its on/off, its volume, and a blend of it and another of the
// rig's `playing` channels (#222: R.blendRow, offered where there are two).
function stripPedalTarget(channel, playing = []) {
  return { key: `c\u0000${channel}`, what: channel, path: channel, params: null,
    rows: [{ binding: "mute", target: channel, label: "On/off" }, { binding: "volume", target: channel, label: "Volume" }],
    blend: { playing } };
}

// The controls on a target's rows, for its badge: "C", "C · pedal".
function pedalOnTarget(board, t) {
  const on = t.rows.map((r) => R.pedalOn(board, r.binding, r.target)).filter(Boolean);
  // A blend, from either of its two strips (#222).
  const blend = t.blend ? R.pedalBlend(board, t.path) : null;
  if (blend) on.push(blend.control);
  if (t.params) {
    for (const a of board.assignments) if (a.binding === "parameter" && String(a.target).startsWith(`${t.path}/`)) on.push(a.control);
  }
  return [...new Set(on)];
}

// A target's panel opened or closed, from its badge (or the desk's pedal
// key): whatever was half asked in the one before is let go.
function pedalToggle(key, open) {
  const pu = state.pedalUi;
  pu.open = open ? null : key;
  pu.confirm = null;
  pu.refused = null;
  pu.blendDraft = null;
  render();
}

// A target's panel, drawn in `panelEl` while it is open (its own key, so
// nothing round it is rebuilt), and what its assignment was refused, in the
// activity zone (or the desk's message line). The rack's row and the desk's
// popover hold the same panel.
function pedalPanelIn(panelEl, t, board, open) {
  const pu = state.pedalUi;
  const focus = focusedName(panelEl);
  const rebuilt = patch(panelEl, JSON.stringify(open ? [board, t.rows, t.params, pu.confirm && pu.confirm.key === t.key ? [pu.confirm.what, pu.confirm.row, pu.confirm.value] : null,
    pu.pending, state.locked, t.blend || null, pu.blendDraft && pu.blendDraft.key === t.key ? pu.blendDraft : null] : null),
  () => (open ? pedalPanel(board, t) : null));
  if (rebuilt) refocus(panelEl, focus);
  // An assignment refused, in the activity zone (#245), as the agent said it.
  const refused = open && pu.refused && pu.refused.key === t.key ? pu.refused : null;
  if (refused) {
    actResult({ id: actId(refused, "p"), cls: "pedal-refused", ok: false, what: t.what, title: R.shortSaid(refused.reason),
      said: R.pedalRefusedWords(refused.reason), detail: refused.reason, channel: t.path.split("/")[0],
      dismiss: () => { if (pu.refused === refused) pu.refused = null; render(); } });
  }
}

// The panel: a select a row (none, or each control that can take it), and
// for an effect, each expression control's sweep of one of its parameters.
// Locked, the selects are off and the lock's reason is said.
function pedalPanel(board, t) {
  const pu = state.pedalUi;
  const locked = playRefusal("pedal");
  const busy = !!pu.pending;
  const rows = [];
  const confirm = pu.confirm && pu.confirm.key === t.key ? pu.confirm : null;
  const pick = (name, label, options, value, onChange, shown = null) => {
    const select = h("select", { name, "aria-label": label, disabled: busy || !!locked, title: locked || null },
      options.map((o) => h("option", { value: o.value, title: o.title || null, disabled: !!o.disabled }, o.label)));
    // While a move is asked about, its select shows the control picked.
    select.value = confirm && confirm.row === name ? confirm.value : value;
    select.addEventListener("change", () => { pu.row = { name, value: select.value }; onChange(select.value); });
    return h("label", { class: "selector pedal-pick" }, h("span", { class: "label" }, shown || label.replace(`${t.what} `, "")), select);
  };
  for (const r of t.rows) {
    if (!R.pedalTakes(board, r.binding)) continue;
    const current = R.pedalOn(board, r.binding, r.target) || "";
    rows.push(pick(`pedal-${r.binding}-${t.path}`, `${t.what} ${r.label.toLowerCase()}`, R.pedalOptions(board, r.binding, r.target), current,
      (value) => choosePedal(t, R.pedalChoice(board, r.binding, r.target, value, board.ask ? board.controller : null))));
  }
  if (t.blend && R.blendOffered(board, t.path, t.blend.playing)) rows.push(blendPicks(board, t, pick, { locked, busy }));
  if (t.params && t.params.length) {
    for (const c of board.controls.filter((x) => x.takes.includes("parameter"))) {
      const use = R.pedalUse(board, c.name);
      const here = use && use.binding === "parameter" && String(use.target).startsWith(`${t.path}/`) ? String(use.target).slice(t.path.length + 1) : "";
      const options = [{ value: "", label: "none" }, ...t.params];
      rows.push(pick(`pedal-sweep-${c.name}-${t.path}`, `${t.what} ${R.pedalName(c.name)} sweeps`, options, here, (value) => {
        if (value) choosePedal(t, R.pedalChoice(board, "parameter", `${t.path}/${value}`, c.name, board.ask ? board.controller : null));
        else choosePedal(t, { call: R.pedalCall(c.name, null, null), confirm: null, what: `${R.pedalName(c.name)} off ${t.what}` });
      }));
      if (use && !here) rows.push(h("p", { class: "sub", title: `${R.pedalName(c.name)} is on ${R.pedalSaid(use.binding, use.target)} now.` }, `on ${R.pedalSaid(use.binding, use.target)}`));
    }
  }
  return h("div", { class: "pedal-panel", role: "group", "aria-label": `Pedal for ${t.what}`, title: board.controller || null },
    board.controller ? null : h("p", { class: "sub" }, "No device"),
    rows.length ? rows : h("p", { class: "sub", title: "None of the device's controls can take this." }, "Nothing fits"),
    busy ? h("p", { class: "sub", role: "status" }, "Assigning…") : null,
    locked ? h("p", { class: "sub lock-says", title: locked }, lockIcon(), "Locked") : null);
}

// A strip's Blend row (#222): the control, the other channel, and Swap once
// a blend is on. A new blend is sent once both are picked (this channel at
// the heel, the other at the toe); until then what was picked is kept as a
// draft. Heel and toe are said in the row's title.
function blendPicks(board, t, pick, { locked, busy }) {
  const pu = state.pedalUi;
  const draft = pu.blendDraft && pu.blendDraft.key === t.key ? pu.blendDraft : null;
  const row = R.blendRow(board, t.path, t.blend.playing, draft);
  const controller = board.ask ? board.controller : null;
  const even = row.now ? R.blendEven(board, t.path, controller) : null;
  const chosen = (other, control) => {
    const choice = R.blendChoice(board, t.path, other, control, controller);
    if (choice) { pu.blendDraft = null; choosePedal(t, choice); return; }
    pu.blendDraft = row.now ? null : { key: t.key, other, control };
    render();
  };
  return h("div", { class: "pedal-blend", role: "group", "aria-label": `Blend for ${t.what}`, title: row.title },
    pick(`pedal-blend-${t.path}`, `${t.what} blend`, row.controlOptions, row.control, (value) => chosen(row.other, value), "blend"),
    pick(`pedal-blend-with-${t.path}`, `${t.what} blend with`, row.withOptions, row.other, (value) => chosen(value, row.control), "with"),
    row.swap ? h("button", { type: "button", class: "rig-act small pedal-swap", disabled: busy || !!locked,
      title: locked || row.swap.title, onclick: () => choosePedal(t, R.blendSwap(board, t.path, controller)) }, row.swap.label) : null,
    // Even (#222): both channels' cuffs back to the whole travel; where the
    // two lanes meet now is said in its title.
    even ? h("button", { type: "button", class: "rig-act small pedal-even", disabled: busy || !!locked || even.disabled,
      title: locked || even.title, onclick: () => choosePedal(t, even.choice) }, even.label) : null);
}

// The id of a target's panel, for its badge's aria-controls: the key, with
// every character an id should not hold written as its code.
function pedalPanelId(key) {
  return "pedal-panel-" + [...key].map((ch) => (/[A-Za-z0-9-]/.test(ch) ? ch : `_${ch.codePointAt(0)}_`)).join("");
}

// A choice made in a select: refused locked, asked to confirm when it moves
// a control in use, else sent.
function choosePedal(t, choice) {
  const pu = state.pedalUi;
  if (!choice) return;
  const locked = playRefusal("pedal");
  if (locked) { pu.refused = { key: t.key, reason: locked, lock: true }; render(); return; }
  pu.refused = null;
  // A control moved off what it did is not asked about (#209): the one Undo
  // puts the assignment back.
  sendPedal(t, choice);
}

// `keep`: a blend's cuffs (#222), moved on a fader rather than in a panel:
// a panel open stays open and the focus stays on the cuff; a refusal opens
// the strip's panel, where a refusal is said.
async function sendPedal(t, choice, { keep = false } = {}) {
  const pu = state.pedalUi;
  if (pu.pending) return;
  const fromPanel = !!(document.activeElement && document.activeElement.closest(".pedal-panel-slot"));
  // The desk's panel stays open after an assignment: the focus stays in it.
  const fromDesk = fromPanel && document.activeElement.closest(".desk-panel") ? document.activeElement.name || null : null;
  const locked = playRefusal("pedal");
  if (locked) { pu.refused = { key: t.key, reason: locked, lock: true }; pu.confirm = null; render(); return; }
  pu.pending = choice.what;
  pu.confirm = null;
  render();
  let answer;
  try {
    answer = await request("POST", choice.call.path, choice.call.json);
  } finally {
    pu.pending = null;
  }
  pu.result = R.pedalOutcome(choice.what, answer);
  if (answer.ok) {
    if (!keep) pu.open = null;
    pu.blendDraft = null;
    await refreshMidi(true);
    const rig = state.health && state.health.ok ? state.health.body.rig || {} : {};
    if (rig.config_name) refreshRigChannels(rig.config_name, true).then(render);
  } else {
    // Refused for unsaved work (#210): the assignment plays only after a
    // restart, which would drop it; the player saves, then assigns again.
    // One that may have landed (no answer, a 504, a 502 `not_held`) is
    // said as not confirmed, as a control's change is (#366's review).
    const uncertain = R.writeUncertain(answer);
    pu.refused = { key: t.key, reason: `${uncertain ? "Not confirmed" : "Not assigned"}: ${answer.reason}`, raw: answer.reason,
      uncertain };
    if (keep) pu.open = t.key;
  }
  render();
  if (answer.ok && !keep) {
    if (fromDesk) {
      const again = state.regions && state.regions.panelPedalSlot
        ? state.regions.panelPedalSlot.querySelector(`[name="${CSS.escape(fromDesk)}"]`) : null;
      if (again && !again.disabled) again.focus({ preventScroll: true });
    } else {
      // The panel has closed: the focus it held goes back to the badge that
      // opened it, not to the page's body.
      const active = document.activeElement;
      // Found by its key, not by a selector: CSS.escape writes the key's NULs as U+FFFD.
      // The rack's badge, or the desk's pedal key: whichever opened it.
      const badgeButton = [...document.querySelectorAll("[data-pedal]")].find((b) => b.dataset.pedal === t.key);
      if (badgeButton && (fromPanel || !active || active === document.body)) badgeButton.focus({ preventScroll: true });
    }
  }
  kick();
}

// PEDALS' Drop (#266): a rig file's line on a switch with a job taken out,
// as taking a control off is (POST /rig/midi/assign with `none`), so it is
// one Undo step, and behind the lock as every pedal edit is. What it said
// goes to the activity zone, where an assignment's does.
async function dropPedalLine(drop) {
  const pu = state.pedalUi;
  if (pu.pending) return;
  const locked = playRefusal("pedal");
  if (locked) { pu.result = { ok: false, title: `Not dropped: ${drop.what}`, reason: locked }; render(); return; }
  pu.pending = drop.what;
  render();
  let answer;
  try {
    answer = await request("POST", drop.call.path, drop.call.json);
  } finally {
    pu.pending = null;
  }
  // Refused (for unsaved work too, a Drop that needs a restart): said with
  // the agent's reason.
  pu.result = answer.ok ? { ...R.pedalOutcome(drop.what, answer), title: `Dropped ${drop.what}` }
    : { ok: false, title: `Not dropped: ${drop.what}`, reason: answer.reason };
  if (answer.ok) await refreshMidi(true);
  render();
  kick();
}

// ---------------------------------------------------------------- rig files
// New rig's form (the Rigs tab's, `#new-rig`) and a channel's input
// change, in the channel's panel. Each writes a file of config/rigs through
// the agent, which compiles it first and refuses with the compiler's
// reason, shown in place; what the page checks before sending is a hint
// from the agent's own answers (R.newRigView).

// A text field whose typing updates `state` and redraws the checks in place
// (`draw`), never through a rebuild, so a poll cannot take the field from
// under the fingers; a rebuild for another reason puts the focus back.
// `shown`: the word drawn beside it, where `label` (its accessible name) is
// longer than a word or two (a channel's Name, under its Channel N legend).
function textField(label, name, value, onInput, placeholder = null, shown = null) {
  const input = h("input", { name, type: "text", autocomplete: "off", spellcheck: "false", autocapitalize: "none",
    placeholder, "aria-label": label });
  input.value = value;
  input.addEventListener("input", () => onInput(input.value));
  return h("label", { class: "text-field" }, h("span", {}, shown || label), input);
}

function focusedName(el) {
  const active = document.activeElement;
  return active && el.contains(active) && active.name ? active.name : null;
}

// What is being typed in a named field of `el`, to give back after `el` is
// rebuilt (`giveBack`): its name, its text, and whether it was typed (a
// field the player left untouched gets the value as it is now instead).
function typedIn(el) {
  const active = document.activeElement;
  if (!active || !el.contains(active) || !active.name) return null;
  return { name: active.name, value: active.value, typed: active.dataset.typed === "1" };
}

function giveBack(el, typing) {
  if (!typing) return;
  const input = el.querySelector(`[name="${CSS.escape(typing.name)}"]`);
  if (!input) return;
  input.focus();
  if (typing.typed && input.value !== typing.value) {
    input.value = typing.value;
    input.dispatchEvent(new Event("input"));  // typed: its field commits it when it is left
  }
  if (input.setSelectionRange && input.type === "text") input.setSelectionRange(input.value.length, input.value.length);
}

function refocus(el, name) {
  if (!name) return;
  const input = el.querySelector(`[name="${CSS.escape(name)}"]`);
  if (!input) return;
  input.focus();
  if (input.setSelectionRange && input.type === "text") input.setSelectionRange(input.value.length, input.value.length);
}

function inputPicker(choices, value, onChange, label) {
  const select = h("select", { "aria-label": label },
    h("option", { value: "" }, choices.loading ? "Reading the machine file…" : "Choose an input…"),
    choices.inputs.map((r) => h("option", { value: r.name, title: r.usedBy.length ? `used by ${r.usedBy.join(", ")} now` : null }, r.label)));
  select.value = value || "";
  select.addEventListener("change", () => onChange(select.value));
  return h("label", { class: "selector" }, h("span", { class: "label" }, "Input"), select);
}

// Mono or stereo, stereo offered only where the role allows it: a choice the
// role cannot give is there but disabled, with the patchbay's reason under it.
// `quiet` (the desk): the reasons in the select's title instead.
function widthPicker(widths, value, onChange, label, quiet = false) {
  const select = h("select", { "aria-label": label },
    widths.map((w) => h("option", { value: w.width, disabled: !w.ok, title: w.why }, w.width)));
  select.value = value;
  select.addEventListener("change", () => onChange(select.value));
  const refused = widths.filter((w) => !w.ok && w.why && !w.why.startsWith("Choose"));
  if (quiet) {
    select.title = refused.map((w) => `${w.width} is not offered: ${w.why}`).join("\n");
    return [h("label", { class: "selector" }, h("span", { class: "label" }, "Width"), select), []];
  }
  // The reason on a line of its own, after the pickers it explains.
  return [h("label", { class: "selector" }, h("span", { class: "label" }, "Width"), select),
    refused.map((w) => h("p", { class: "sub width-why" }, `${w.width} is not offered: ${w.why}`))];
}

// The width's picker and its reasons, with the start-from picker between,
// so the pickers sit on one row and the reasons go under them.
function pickersThenReasons([width, reasons], source) {
  return [width, source, reasons];
}

function sourcePicker(sources, from, onChange, label) {
  const select = h("select", { "aria-label": label },
    h("option", { value: "" }, "Nothing: an empty chain"),
    sources.map((g) => h("optgroup", { label: g.label || g.rig },
      g.options.map((o) => h("option", { value: o.value, disabled: !!o.disabled, title: o.title || null }, o.label)))));
  select.value = R.sourceValue(from);
  select.addEventListener("change", () => onChange(R.sourceFrom(select.value)));
  return h("label", { class: "selector" }, h("span", { class: "label" }, "Start from"), select);
}

// A width the role cannot give is replaced by one it can, when the input
// changes: the choice follows the agent's answer, never the other way.
function fitWidth(choices, draft) {
  const widths = R.widthOptions(choices, draft.input);
  if (!widths.find((w) => w.width === draft.width && w.ok)) {
    const ok = widths.find((w) => w.ok);
    if (ok) draft.width = ok.width;
  }
}

// A rig file write's words for the activity zone (#245), as `rigFileResult`
// says them; and its machine lines, to copy, when a role is missing.
function rigFileWords(result) {
  return { ok: !!result.ok, title: result.title,
    said: !result.ok && result.reason ? R.shortSaid(result.reason, 40, result.title) : null,
    detail: [result.ok ? result.text : result.reason, result.programs ? result.programs.note : null,
      ...(result.programs ? result.programs.rows.map((r) => `${r.rig}: program ${r.from} → ${r.to}`) : []),
      result.ok ? result.commit : null].filter(Boolean).join(" ") || null };
}
function rigFileHint(result) {
  return result.hint ? () => h("details", { class: "machine-hint-box" }, h("summary", {}, "Machine lines"),
    h("pre", { class: "machine-hint" }, result.hint)) : null;
}

// What a rig file write said, in place (#209: a few words, the rest on
// hover): its title, the agent's reason, and the machine file's missing
// lines when a role is missing (a control: they are to copy).
function rigFileResult(result, dismiss) {
  const more = [result.ok ? result.text : result.reason, result.programs ? result.programs.note : null,
    ...(result.programs ? result.programs.rows.map((r) => `${r.rig}: program ${r.from} → ${r.to}`) : []),
    result.ok ? result.commit : null].filter(Boolean).join(" ");
  return h("div", { class: `save-result rigfile-result ${result.ok ? "ok" : "refused"}`, role: result.ok ? "status" : "alert",
    title: more || null },
    h("strong", {}, result.title),
    !result.ok && result.reason ? h("span", { class: "said" }, R.shortSaid(result.reason, 40, result.title)) : null,
    result.hint ? h("details", { class: "machine-hint-box" }, h("summary", {}, "Machine lines"), h("pre", { class: "machine-hint" }, result.hint)) : null,
    h("button", { class: "dismiss", "aria-label": "Dismiss", onclick: dismiss }, "×"));
}

function newRigView() {
  const nr = state.newRig;
  return R.newRigView(nr, state.roles, state.rigs, undoBusyHealth(), nr.pending);
}

// On the desk (`desk`, the panel's Rigs tab), the same form: the width's
// reasons in its title, not a paragraph (the review's observation 45), and
// the result with no Start or Switch of its own, which the rigs' list has.
function newRigRegion(el) {
  const nr = state.newRig;
  const view = newRigView();
  const sources = R.sourceChoices(state.rigs, state.rigChannels);
  const focus = focusedName(el);
  // Keyed without what is typed: the names' checks are drawn by `drawNewRigChecks`.
  const key = JSON.stringify([nr.channels.map((c) => [c.input, c.width, c.from]), view.choices, view.channels.map((c) => c.widths),
    sources, view.countText, nr.addRefused, nr.result, nr.pending, view.blocked, !!state.pending]);
  const rebuilt = patch(el, key, () => [
    h("form", { class: "new-rig-form", onsubmit: (event) => { event.preventDefault(); createRig(); } },
      view.choices.problem ? h("p", { class: "rig-problem", title: view.choices.problem }, R.shortSaid(view.choices.problem)) : null,
      textField("Rig name", "new-rig-name", nr.name, (v) => { nr.name = v; drawNewRigChecks(el); }, "e.g. two-guitars"),
      h("p", { class: "save-check", "data-check": "new-rig-name" }),
      h("div", { class: "draft-head" }, h("h2", {}, "CHANNELS"), h("span", { class: "sub" }, view.countText)),
      nr.channels.map((c, i) => channelDraft(el, c, i, view, sources, true)),
      h("div", { class: "save-acts" },
        h("button", { type: "button", class: "save-act add-channel", onclick: addDraftChannel }, "Add channel"),
        h("button", { type: "submit", class: "save-act primary create" }, view.create.label)),
      nr.addRefused ? h("p", { class: "save-check bad add-refused", role: "alert", title: nr.addRefused }, R.shortSaid(nr.addRefused)) : null,
      view.blocked ? h("p", { class: "sub", title: view.blocked }, R.shortSaid(view.blocked)) : null),
    nr.result ? rigFileResult({ ...nr.result, offer: null }, () => { nr.result = null; render(); }) : null,
  ]);
  if (rebuilt) refocus(el, focus);
  drawNewRigChecks(el);
}

function channelDraft(el, c, i, view, sources, quiet = false) {
  const nr = state.newRig;
  const touch = () => { nr.touched = true; nr.addRefused = null; };
  return h("fieldset", { class: "channel-draft" },
    h("legend", {}, `Channel ${i + 1}`),
    textField(`Channel ${i + 1} name`, `ch-name-${i}`, c.name, (v) => { c.name = v; touch(); drawNewRigChecks(el); }, "e.g. guitar", "Name"),
    inputPicker(view.choices, c.input, (v) => { c.input = v; fitWidth(view.choices, c); touch(); render(); }, `Channel ${i + 1} input`),
    ...pickersThenReasons(widthPicker(view.channels[i].widths, c.width, (v) => { c.width = v; touch(); render(); }, `Channel ${i + 1} width`, quiet),
      sourcePicker(sources, c.from, (from) => { c.from = from; touch(); render(); }, `Channel ${i + 1} starts from`)),
    h("p", { class: "save-check", "data-check": `ch-name-${i}` }),
    nr.channels.length > 1 ? h("button", { type: "button", class: "save-act remove",
      onclick: () => { nr.channels.splice(i, 1); touch(); render(); } }, `Remove channel ${i + 1}`) : null);
}

// The checks under the fields and Create's state, from what is typed now.
function drawNewRigChecks(el) {
  const nr = state.newRig;
  const view = newRigView();
  const set = (name, text, bad) => {
    const p = el.querySelector(`[data-check="${name}"]`);
    if (p) { p.textContent = R.shortSaid(text || ""); p.title = text || ""; p.classList.toggle("bad", !!bad); }
  };
  set("new-rig-name", nr.name ? view.nameProblem : "", !!(nr.name && view.nameProblem));
  view.channels.forEach((c, i) => set(`ch-name-${i}`, c.problem, !!c.problem));
  const create = el.querySelector("button.create");
  if (create) { create.disabled = view.create.disabled; create.textContent = view.create.label; }
}

function addDraftChannel() {
  const nr = state.newRig;
  const view = newRigView();
  nr.touched = true;
  // At the ceiling, the button refuses with the compiler's own reason.
  if (view.add.refused) { nr.addRefused = view.add.refused; render(); return; }
  nr.addRefused = null;
  nr.channels.push(R.newChannel(view.choices, nr.channels));
  render();
}

async function createRig() {
  const nr = state.newRig;
  if (nr.pending || newRigView().create.disabled) return;
  const name = nr.name;
  const call = R.newRigCall(name, nr.channels);
  nr.pending = true;
  render();
  let answer;
  try {
    answer = await request("POST", call.path, call.json);
  } finally {
    nr.pending = false;
  }
  nr.result = R.rigFileOutcome("new", name, answer);
  if (answer.ok) Object.assign(nr, { name: "", channels: [], touched: false, addRefused: null });
  render();
  if (answer.ok) {
    await refreshRigs(true);
    refreshRigChannels(name, true).then(render);
    render();
  }
}

// What an edit of the file said (#142), in the activity zone (#245), with
// the chip of the channel it was about: "Live" or "Restart?", as the
// agent's diff says the reload that plays it would be. The desk's message
// line says it; the reload itself is the channel panel's Reload key.
function wiringActivity() {
  const w = state.wiring;
  if (w.result) {
    const result = w.result;
    const reloads = result.ok && result.offer && result.offer.op === "reload";
    const words = rigFileWords(result);
    actResult({ id: actId(result, "w"), cls: "rigfile-result wiring-result", channel: result.channel || null,
      ...words, said: reloads ? R.reloadWord(result.offer.how) : words.said,
      extra: rigFileHint(result), dismiss: () => { w.result = null; render(); } });
  }
}

// What a load said, in the activity zone (#245), for the rig it was asked
// for. The second press a refusal asks for (Load anyway, drop the MIDI
// mappings) is the channel's key, armed again (`deskChannelPress`).
function loadActivity(view) {
  const lu = state.loadUi;
  // A few words (#209): the title, and for a refusal what is wrong; the rest
  // of what it said (its notes too) for a hover.
  const result = lu.result && lu.result.rig === view.rig ? lu.result : null;
  if (result) {
    actResult({ id: actId(result, "l"), cls: "save-result load-result", ok: !!result.ok, title: result.title, channel: result.channel,
      said: !result.ok && result.reason ? R.shortSaid(result.reason, 40, result.title) : null,
      detail: [result.ok ? result.text : result.reason, ...result.notes].filter(Boolean).join(" ") || null,
      dismiss: () => { if (lu.result === result) lu.result = null; render(); } });
  }
}

async function loadChannel(channel, rig, from, asked) {
  const lu = state.loadUi;
  // One rack edit of a channel at a time: a load waits for a removal, and the other way round.
  if (lu.pending || state.removeUi.pending || !from || playRefusal("load_channel")) return;
  lu.pending = { channel, rig };
  render();
  const call = R.channelLoadCall(channel, from, asked, rig);
  let answer;
  try {
    answer = await request("POST", call.path, call.json);
  } finally {
    lu.pending = null;
  }
  lu.result = { ...R.loadOutcome(channel, from, answer, asked), from, channel, rig, uncertain: R.writeUncertain(answer) };
  render();
  if (answer.ok || (answer.body || {}).written) {
    const rig = state.health && state.health.ok ? state.health.body.rig || {} : {};
    if (rig.config_name) refreshRigChannels(rig.config_name, true).then(render);
    kick();
  }
}

// The running rig's MIDI map as GET /midi has it, or null when not known:
// what a channel's "Remove?" names of it.
function midiControls() {
  const body = state.midi && state.midi.ok ? state.midi.body : null;
  return body && body.assignments ? body.assignments.controls || [] : null;
}

// A strip's Remove in the activity zone (#245), for the strip and the rig it
// was asked for: what a removal still on the channel said (a refusal), and
// what a removal said once the channel has gone. The questions a removal
// asks ("Remove?", "Restart?", Remove anyway, drop the MIDI mappings) are
// the channel's Remove key, armed (`deskChannelPress`).
function removeActivity(view, filed) {
  const ru = state.removeUi;
  const close = () => { ru.channel = null; ru.result = null; render(); };
  const c = ru.channel && ru.rig === view.rig ? filed.find((x) => x.name === ru.channel) : null;
  const result = c && filed.length > 1 && ru.result && ru.result.channel === c.name && ru.result.rig === view.rig ? ru.result : null;
  if (result && result.ask !== "restart") {
    actResult({ id: actId(result, "m"), cls: "save-result remove-result", ok: !!result.ok, title: result.title, channel: c.name,
      // What is wrong in a few words; for the MIDI map, the controls it names.
      said: result.midi ? `MIDI: ${result.midi}` : !result.ok && result.reason ? R.shortSaid(result.reason, 40, result.title) : null,
      detail: [result.ok ? result.text : result.reason, ...result.notes].filter(Boolean).join(" ") || null,
      dismiss: close });
  }
  // What a removal said, for the rig it was for only, and gone once another
  // rig is drawn, so it does not come back with its rig (a rig down for a
  // moment, as in the restart the removal made, is not another rig).
  if (ru.done && view.rig && ru.done.rig !== view.rig) ru.done = null;
  const removed = ru.done && ru.done.rig === view.rig ? ru.done : null;
  if (removed) {
    actResult({ id: actId(removed, "g"), cls: "save-result remove-done", channel: removed.channel, ...resultWords(removed),
      dismiss: () => { ru.done = null; render(); } });
  }
}

async function removeChannel(channel, rig, asked) {
  const ru = state.removeUi;
  if (ru.pending || state.loadUi.pending || playRefusal("remove_channel")) return;
  ru.pending = { channel, rig };
  render();
  const call = R.channelRemoveCall(channel, asked, rig);
  let answer;
  try {
    answer = await request("POST", call.path, call.json);
  } finally {
    ru.pending = null;
  }
  const said = { ...R.removeOutcome(channel, answer, asked), channel, rig, uncertain: R.writeUncertain(answer) };
  if (answer.ok || (answer.body || {}).written) {
    // The channel is gone from the file, whether or not the rig was made to
    // play it ("Not switched"): its strip shows "Not in file", so what was
    // said goes to the strips' foot, the notes on hover.
    const reason = [said.reason, ...said.notes].filter(Boolean).join(" ") || null;
    Object.assign(ru, { channel: null, result: null, done: { ...said, reason } });
  } else {
    ru.result = said;
  }
  render();
  if (answer.ok || (answer.body || {}).written) {
    const now = state.health && state.health.ok ? state.health.body.rig || {} : {};
    if (now.config_name) refreshRigChannels(now.config_name, true).then(render);
    refreshMidi(true).then(render);
    kick();
  }
}

async function rigFileWrite(call, op, what, rig, channel = null) {
  if (state.wiring.pending) return null;
  state.wiring.pending = true;
  render();
  let answer;
  try {
    answer = await request("POST", call.path, call.json);
  } finally {
    // `state.wiring`, read now: a refresh may have replaced the object this
    // write began on, and the answer belongs on the one that is drawn.
    state.wiring.pending = false;
  }
  state.wiring.result = { ...R.rigFileOutcome(op, what, answer), channel };
  render();
  if (answer.ok) {
    refreshRigChannels(rig, true).then(render);
    refreshReload(true).then(render);  // "File changed" (#142), now rather than at the next look
  }
  return answer;
}

// A channel's amp added or removed in the rig's file (ADR-0003): the file
// read again now, the channel's amp set as the set-up screen sets it
// (`R.setupWithChannelAmp`), and the file saved through the set-up
// screen's save (POST /rigs/{rig}/layout, `R.setupLayoutBody`), as one
// rig file write (`rigFileWrite`): the line says it, Undo takes it back,
// Reload plays it. Where the file's amp for the channel is no longer what
// the key was drawn from (another page, an edit by hand), nothing is
// written and the line says so, the panel drawn again from the file as it is.
async function changeChannelAmp(channel, offer) {
  const refusal = playRefusal("channel_amp");
  const what = `${channel}'s amp`;
  if (refusal) { fail(`Not changed: ${what}`, { reason: refusal, lock: true }); render(); return; }
  const rig = offer.rig;
  const read = await request("GET", `/rigs/${encodeURIComponent(rig)}/layout`);
  state.deskAmp.file = { rig, answer: read };
  if (!read.ok) { fail(`Not changed: ${what}`, { reason: read.reason }); render(); return; }
  const raw = read.body.raw;
  const again = R.deskChannelAmpKey(channel, { raw, rig, choice: offer.model });
  if (!again || again.value !== offer.value) {
    fail(`Not changed: ${what}`, { reason: `${rig}'s file changed since it was read: look again, and press once more.` });
    render();
    return;
  }
  const draft = R.setupWithChannelAmp(raw, channel, offer.value, offer.model);
  // With the hash of the file as just read: an edit landing between that
  // read and this write is refused (409 `stale`), not written over.
  const call = { path: `/rigs/${encodeURIComponent(rig)}/layout`,
    json: { layout: R.setupLayoutBody(draft, raw), hash: read.body.hash, amps_hash: read.body.amps_hash } };
  const answer = await rigFileWrite(call, "amp", what, rig, channel);
  if (answer && answer.ok) state.deskAmp.own = null;
  await refreshAmpFile();
  render();
}

async function changeInput(rig, channel, change) {
  const answer = await rigFileWrite(R.inputCall(rig, channel, change), "input", `${channel}'s input`, rig, channel);
  if (answer && answer.ok) { state.wiring.editing = null; render(); }
}

async function moveChannel(rig, channel, direction) {
  const refusal = playRefusal("move_channel");
  if (refusal) { fail(`Not moved: ${channel}`, { reason: refusal, lock: true }); render(); return; }
  await rigFileWrite(R.moveChannelCall(rig, channel, direction), "move", `${channel} ${direction}`, rig, channel);
}

// A reload (#142), from a channel's Reload key on the desk (`deskChannelPress`),
// with what was asked on the key (`asked`: `restart`, `discard`). One the
// agent still asks about comes back as `reloadUi.ask`. `channel`: the strip
// whose key it was, whose chip the answer carries.
async function reload(rig, asked, channel = null) {
  const ru = state.reloadUi;
  if (ru.pending) return;
  // Locked since it was asked (a Yes, Reload anyway): said, never a tap
  // that does nothing (#256's review).
  const refusal = playRefusal("reload");
  if (refusal) { ru.ask = null; fail("Not reloaded", { reason: refusal, lock: true }); render(); return; }
  ru.ask = null;
  ru.pending = { rig };
  render();
  const call = R.reloadCall(asked, rig);
  let answer;
  try {
    answer = await request("POST", call.path, call.json);
  } finally {
    ru.pending = null;
  }
  const said = { ...R.reloadOutcome(answer, asked, rig), rig, channel, uncertain: R.writeUncertain(answer) };
  if (said.ask === "restart") {
    ru.ask = { rig, offer: said.offer, why: said.why || [], reason: said.reason, channel };
    ru.result = null;
  } else {
    ru.result = said;
  }
  // An edit's Reload is answered: its result stays, without the offer.
  if (answer.ok) dropReloadOffer();
  render();
  if (answer.ok) {
    refreshRigChannels(rig, true).then(render);
    refreshMidi(true).then(render);
  }
  refreshReload(true).then(render);
  kick();
}

// ---------------------------------------------------------------- the desk (#desk)
// The new screen (the UI plan of 2 Dec 2026, its pull request 3: the frame),
// at its own address beside the rack and the stage, reading the same agent.
// Every part is built once, in its final place at its final size, and only
// its words, lights and titles change after (REAL-RIG.md section 3: nothing
// moves): the top row's six plates (Rig, Status, Load, Master, Mute, Mode),
// the message line with Undo, and under them the three regions the next
// pull requests fill (Tuner, Song and Record, from pull request 8; the
// rack, from pull request 5; the mix, from pull request 9). What each part shows is rig.js's
// (`R.desk*`); the calls are the rack's own (`setMuted`, `undo`, the
// master's fader, a knob's and a bypass's).

// The last rig name /health gave, for the Rig plate while it gives none (a
// switch under way, the agent not answering): never the word "rig".
let deskLastName = null;
// The armed Undo (`R.deskUndo`): left alone this long, it is not done.
let deskAskTimer = null, deskAskAt = null;

function deskPlate(cls, legend, ...children) {
  return h("section", { class: `desk-plate ${cls}`, "aria-label": legend },
    h("span", { class: "desk-legend", "aria-hidden": "true" }, legend), ...children);
}

function deskKey(cls, label, attrs = {}) {
  return h("button", { type: "button", class: `desk-key ${cls}`, ...attrs }, label);
}

// A key laid over a part already drawn, which opens a tab of the panel
// (`from`, one of R.DESK_OPENERS): the part keeps its place, size, words and
// roles, and the key takes its area (and, for a lamp, a thumb's height).
// No words of its own on the screen: `label` is its accessible name, and
// its title the part's own, then what it opens (`renderDesk`).
// How far a press may travel and still be a press, not a drag (px).
const DESK_DRAG_PX = 8;

// The panel put back as it was (`open`, a `state.deskPanel.open`): closed,
// or open on what it showed, the focus on its tab.
function deskPanelBack(open) {
  const now = state.deskPanel.open;
  if (JSON.stringify(now) === JSON.stringify(open)) return;
  if (!open) { deskPanelClose(true); return; }
  deskArmClear();
  state.deskPanel.open = open;
  render();
  if (R.deskPanelKind(open) === "library") deskLibraryFocusTab();
}

// Every mouse press the page is given, the newest and the one before it,
// seen at the window before anything can take it: added at load, so ahead
// of the visualiser's own catching listener (screensaver.js adds that only
// while it is up), which swallows the press that puts the page back. The
// browser still counts that press, so a quick press after it comes as a
// double click's second; `deskHitKey` reads `before` to know whether the
// first was its own.
const deskPresses = { last: null, before: null };
window.addEventListener("mousedown", (event) => {
  deskPresses.before = deskPresses.last;
  deskPresses.last = { target: event.target, detail: event.detail };
}, { capture: true, passive: true });

function deskHitKey(host, from, label) {
  const key = h("button", { type: "button", class: "desk-hit", "data-opener": from, "aria-controls": "desk-panel",
    "aria-expanded": "false", "aria-label": label, onclick: () => deskLibraryPress(from) });
  host.classList.add("desk-hit-host");
  // The pointer presses the part itself, whatever in it is under the
  // finger, so what it shows is never covered; the key is the keyboard's
  // and the reader's (its own press is its own, not the part's again).
  // Not a press: a drag across the part, or a click that ended a selection
  // of its words; the second click of a double click puts the panel back
  // as it was before the first (so a double click changes nothing). Only
  // when the part saw the first: a press whose first the visualiser
  // swallowed is a press, whatever the browser counts (`deskPresses`).
  let down = null;
  // (mousedown, not pointerdown: its `detail` counts the clicks, and a
  // finger's tap sends one too.)
  host.addEventListener("mousedown", (event) => {
    const before = deskPresses.before;
    const seen = event.detail > 1 && down && before && before.detail === event.detail - 1 && host.contains(before.target);
    if (!seen) down = { x: event.clientX, y: event.clientY, open: state.deskPanel.open, first: event.detail };
  });
  host.addEventListener("click", (event) => {
    if (event.target === key) return;
    const moved = down && Math.hypot(event.clientX - down.x, event.clientY - down.y) > DESK_DRAG_PX;
    const sel = window.getSelection();
    const selected = !!sel && !sel.isCollapsed && host.contains(sel.anchorNode);
    if (down && event.detail > down.first) { deskPanelBack(down.open); return; }
    if (moved || selected) return;
    deskLibraryPress(from);
  });
  host.append(key);
  return key;
}

function deskFrame() {
  const regions = { lamps: new Map() };
  regions.rigName = h("span", { class: "desk-rig-name" });
  regions.rigWord = h("span", { class: "desk-rig-word" });
  // Beside Up, "Unmeasured" (`R.deskMeasured`), at the line's right in a
  // place of its own, so it coming and going moves nothing.
  regions.rigMeasured = h("span", { class: "desk-rig-measured" });
  // The Rig plate's well is a key (the plan's pull request 10): pressed, the
  // panel opens on the rigs. Its place and size are the well's, as they were.
  regions.rigWell = h("button", { type: "button", class: "desk-well desk-rig-well", "data-opener": "rig",
    "aria-controls": "desk-panel", onclick: () => deskLibraryPress("rig") }, regions.rigName,
  h("span", { class: "desk-rig-line" }, regions.rigWord, regions.rigMeasured));
  const lamps = R.DESK_LAMPS.map(([key, label]) => {
    const el = h("span", { class: "desk-lamp", role: "listitem", "data-lamp": key },
      h("span", { class: "desk-led", "aria-hidden": "true" }), h("span", { class: "desk-lamp-label" }, label));
    regions.lamps.set(key, el);
    return el;
  });
  // The Pedals lamp opens the pedals list (the plan's pull request 12): a key
  // over the lamp, a thumb high, its foot in the plate's own margin under
  // the lamps' second row, so it covers no other lamp and moves none.
  regions.pedalsHit = deskHitKey(regions.lamps.get("pedals"), "pedals", "Pedals list");
  regions.loadValue = h("span", { class: "desk-load-value" });
  regions.xruns = h("span", { class: "desk-xruns" });
  regions.loadWell = h("div", { class: "desk-well desk-load-well" }, regions.loadValue, regions.xruns);
  // The Load plate opens Help, where the visualiser's settings are (the
  // plan's pull request 12, its third part): its xruns are what stops the
  // visualiser, and its load what the visualiser costs. A key over the
  // well, as over the Record well; nothing in the plate moves.
  regions.loadHit = deskHitKey(regions.loadWell, "load", "Help and visualiser");
  // Beside the well, the Visualiser key: one press shows it now, as Help's
  // Show now does (`R.deskVisualiserKey`). The laptop's alone; at its place
  // and size whatever it can do, faded where it cannot.
  regions.visKey = deskKey("desk-vis-key", "Visualiser", { onclick: deskVisKeyPress });
  // Mute all (#224), the rack's call: not behind the lock, one press either way.
  regions.mute = deskKey("desk-mute", "Mute", { "aria-pressed": "false",
    onclick: () => setMuted(!R.muteView(state.health, state.live, state.heard, heldValue(state.muteUi)).muted) });
  // Play and Edit: the lock, on and off (R.modePress). Two presses of Edit
  // to edit, one of Play to play; each key at its final size whatever the mode.
  regions.play = deskKey("desk-play", "Play", { "aria-pressed": "false",
    onclick: () => modeDo(R.modePress(state.locked, state.armed, "play")) });
  regions.edit = deskKey("desk-edit", "Edit", { "aria-pressed": "false",
    onclick: () => modeDo(R.modePress(state.locked, state.armed, "edit")) });
  regions.msgTime = h("span", { class: "desk-msg-time" });
  // The words in a span of their own, so a phone can clamp them to two
  // lines and keep them in the middle of the text's fixed box.
  regions.msgWords = h("span", { class: "desk-msg-clamp" });
  regions.msgText = h("span", { class: "desk-msg-text" }, regions.msgWords);
  // The live region is the words alone (time and text), so the key laid
  // over the line, its title and aria-expanded changing, is not in it.
  regions.msg = h("div", { class: "desk-well desk-msg" },
    h("span", { class: "desk-msg-said", role: "status" }, regions.msgTime, regions.msgText));
  // Pressed, the line opens Messages in the panel (the plan's pull request
  // 12): a key laid over the line, which keeps its place, size and words.
  regions.msgHit = deskHitKey(regions.msg, "msg", "Messages");
  regions.undo = deskKey("desk-undo", "Undo", { onclick: deskUndoPress });
  // The Rig plate's two keys (the plan's pull request 11), in the places
  // the frame kept for them: Start or Stop, and Save. Stop asks on its own
  // key: armed, Escape or the focus leaving lets it go. Where Start opens
  // the Rigs tab, the panel follows it in the keyboard's order and closes
  // back to it, as an opener's does (`data-opener`).
  regions.power = deskKey("desk-power", "Start", { "data-opener": "power", onclick: deskPowerPress,
    onkeydown: (event) => {
      if (event.key !== "Escape" || !deskPowerView().armed) return;
      event.preventDefault();
      deskArmLetGo();
    },
    onblur: () => { if (deskPowerView().armed) deskArmLetGo(); } });
  regions.save = deskKey("desk-save", "Save", { onclick: deskSavePress });
  const top = h("div", { class: "desk-top" },
    deskPlate("desk-rig", "Rig", h("div", { class: "desk-row" }, regions.power, regions.rigWell, regions.save)),
    deskPlate("desk-status", "Status", h("div", { class: "desk-row desk-lamps", role: "list" }, lamps)),
    deskPlate("desk-load", "Load", h("div", { class: "desk-row" }, regions.loadWell, regions.visKey)),
    deskPlate("desk-master", "Master", h("div", { class: "desk-row" }, masterFader("desk"))),
    deskPlate("desk-mute-plate", "Mute", h("div", { class: "desk-row" }, regions.mute)),
    deskPlate("desk-mode", "Mode", h("div", { class: "desk-row desk-mode-keys" }, regions.play, regions.edit)));
  const line = h("div", { class: "desk-line" }, regions.msg, regions.undo);
  regions.line = line;
  regions.muteRow = regions.mute.parentElement;
  const body = h("div", { class: "desk-body" },
    h("div", { class: "desk-left" }, ...deskLeftPlates(regions)),
    deskRackPlate(regions), deskMixPlate(regions));
  // The set-up screens (#408), over the body while open.
  regions.setup = setupBuild();
  body.append(regions.setup.el);
  // Stacked from the first, so the laptop's width is never laid out on a phone.
  const frame = h("div", { class: `desk-screen${deskIsStacked() ? " desk-stacked" : ""}` }, top, line, body);
  regions.frame = frame;
  // What the panel covers on a phone, where it opens over the whole column
  // (`deskPhoneCover`): every part but the message line and the panel.
  regions.top = top;
  regions.left = body.firstElementChild;
  return { frame, regions };
}

// The phone (the plan's pull request 13): the desk stacked in one column
// where the viewport is a phone's width either way up, drawn by style.css
// under `.desk-stacked`. Turning the phone lays it out again. Read from the
// media query (`R.deskPhoneQuery`, the one place the breakpoint is), not
// from `innerWidth`: a phone's browser zooms out to fit what overflows its
// viewport, so the laptop's 1280 px desk, once drawn, made innerWidth 1280
// and kept the desk the laptop's. The query is of the viewport's width, as
// the page's viewport tag sets it, which what overflows does not change.
const deskPhone = matchMedia(R.deskPhoneQuery());
function deskIsStacked() {
  return deskPhone.matches;
}
deskPhone.addEventListener("change", () => { if (state.screen === "desk") render(); });
// And at 641 px, where the old screens' activity zone changed its layout:
// a phone turned crosses it, and the render it brought is what lays the
// stacked desk's rack tabs out again for the new width
// (test_ui_desk_phone.py's six channels turned). Kept as it was.
matchMedia("(min-width: 641px)").addEventListener("change", () => render());
// A phone turned that does not cross 641 px (320 by 568 turned is 568
// across) brings no render that way: its turn does, so what the stacked
// desk lays out by width (the rack's tabs, the Mix's strips) is laid out
// again for the new width.
matchMedia("(orientation: portrait)").addEventListener("change", () => { if (state.screen === "desk") render(); });

// A grid's columns (and rows, where its last place is Close's), set on `el`
// as `--desk-cols` and `--desk-rows` where they changed: the phone's rack
// tabs, the panel's tabs and the Mix plate's strips. None: the laptop's.
function deskCols(el, cols, rows = 0) {
  deskVar(el, "--desk-cols", cols);
  deskVar(el, "--desk-rows", rows);
}

// The tabs in `row` that begin a row of its grid (`R.deskTabRowStarts`)
// put at its first column, so the rows are shared out evenly; the others,
// and every tab on the laptop (none given), placed in turn.
function deskTabRows(row, starts) {
  const begin = new Set(starts.filter((i) => i > 0));
  [...row.children].forEach((el, i) => {
    const want = begin.has(i) ? "1" : "";
    if (el.style.gridColumnStart !== want) el.style.gridColumnStart = want;
  });
}

// A count set on `el` as the custom property `name` where it changed; none
// (0 or null) removes it.
function deskVar(el, name, n) {
  const v = n ? String(n) : "";
  if (el.style.getPropertyValue(name) === v) return;
  if (v) el.style.setProperty(name, v); else el.style.removeProperty(name);
}

// What each of the loaded rig's tabs would put in the rack's frame: its
// plugins, and the amp or the limiter it pins (`R.deskRackUnits`' totals).
function deskRackTotals(regions, model) {
  return R.rackTabs(model).map((t) => {
    const track = model.tracks.find((x) => x.name === t.id);
    const pins = deskPins(regions, t);
    return (track ? track.units.length : 0) + (pins.amp ? 1 : 0) + (pins.limiter ? 1 : 0);
  });
}

// On a phone the panel opens over the whole column: what it covers is out
// of the keyboard's and a reader's way meanwhile, as the units under it are
// on the laptop. The message line stays, above it, so what a press in the
// panel says is in sight.
function deskPhoneCover(regions, open) {
  const cover = open && deskIsStacked();
  for (const el of [regions.top, regions.left, regions.mixPlate, regions.rackHead, regions.rackFrame]) {
    if (el && el.inert !== cover) el.inert = cover;
  }
  // And the page held still under it: no finger or wheel scrolls what is
  // covered (style.css, `.desk-still`).
  document.documentElement.classList.toggle("desk-still", cover);
}

// On a phone, a key the focus goes back to as the panel closes (its
// opener), brought into sight if it is not, below the band at the top.
function deskInSight(el) {
  if (!el || !deskIsStacked() || !state.regions || !state.regions.line) return;
  const r = el.getBoundingClientRect();
  const band = state.regions.line.getBoundingClientRect().bottom;
  if (r.top < band || r.bottom > window.innerHeight) el.scrollIntoView({ block: "center" });
}

// A finger on the desk on a phone, where scrolling wins by default (the
// phone's touch rule, rig.js): mouse and pen, and the laptop's desk, are
// as they were.
function deskTouch(event) {
  return event.pointerType === "touch" && deskIsStacked();
}

// A finger on a lane away from its grip (`R.deskTouchHold`): `begin` with
// the latest event once it has been held still long enough, nothing if it
// moves first (the page scrolls; the browser takes the pointer), and `tap`
// if it is let go first, unmoved.
function deskTouchHeld(el, event, begin, tap = null) {
  const id = event.pointerId;
  const x0 = event.clientX;
  const y0 = event.clientY;
  let last = event;
  const off = () => {
    clearTimeout(timer);
    el.removeEventListener("pointermove", move);
    el.removeEventListener("pointerup", up);
    el.removeEventListener("pointercancel", off);
  };
  const move = (e) => {
    if (e.pointerId !== id) return;
    last = e;
    if (R.deskTouchHold(e.clientX - x0, e.clientY - y0, 0) === "scroll") off();
  };
  const up = (e) => {
    if (e.pointerId !== id) return;
    off();
    if (tap) tap(e);
  };
  const timer = setTimeout(() => {
    off();
    if (R.deskTouchHold(last.clientX - x0, last.clientY - y0, R.DESK_TOUCH_HOLD_MS) === "grab") begin(last);
  }, R.DESK_TOUCH_HOLD_MS);
  el.addEventListener("pointermove", move);
  el.addEventListener("pointerup", up);
  el.addEventListener("pointercancel", off);
}

// A press Play holds, by a finger on a phone: said on the line only if it
// was a tap, so a swipe through the page that starts on it says nothing.
function deskTouchTap(el, event, said) {
  const id = event.pointerId;
  const off = () => {
    el.removeEventListener("pointerup", up);
    el.removeEventListener("pointercancel", off);
  };
  const up = (e) => {
    if (e.pointerId !== id) return;
    off();
    said();
  };
  el.addEventListener("pointerup", up);
  el.addEventListener("pointercancel", off);
}

// ---------------------------------------------------------------- the desk's left column
// Tuner, Song and Record (the plan's pull request 8). Each plate is built
// once with every part in a box of its own, fixed in place and size, and
// only their words, lights, the tuner's needle and the meters change after:
// what each says is rig.js's (`R.deskTuner`, `R.deskSong`, `R.deskRecord`)
// from what the stage reads, and its keys make the stage's calls (Next is
// pedal C's, `songRequest`; Record and Stop the record bar's, `recordStart`
// and `recordStop`). A key that cannot act now stays where it is,
// `aria-disabled`, never `disabled`, so a focus on it is never lost; a
// press then says why on the message line (`deskRefuse`).
function deskLeftPlates(regions) {
  const box = (cls, attrs = {}) => h("span", { class: cls, ...attrs });
  regions.tunerNote = box("desk-tuner-note");
  regions.tunerOctave = box("desk-tuner-octave");
  regions.tunerCents = box("desk-tuner-cents");
  regions.tunerWord = box("desk-tuner-word");
  regions.tunerNeedle = box("desk-tuner-needle", { "aria-hidden": "true" });
  const labels = [-50, 0, 50].map((c) => box(`desk-tuner-label desk-tuner-label-${c < 0 ? "low" : c > 0 ? "high" : "mid"}`,
    { "aria-hidden": "true" }));
  labels[0].textContent = "−50";
  labels[1].textContent = "0";
  labels[2].textContent = "+50";
  regions.tunerWell = h("div", { class: "desk-well desk-tuner-well", role: "group", "aria-label": "Tuner", "data-tone": "none" },
    regions.tunerNote, regions.tunerOctave, regions.tunerCents, regions.tunerWord,
    h("span", { class: "desk-tuner-scale", "aria-hidden": "true" },
      box("desk-tuner-rail"), box("desk-tuner-zone"), box("desk-tuner-centre"), regions.tunerNeedle),
    ...labels);

  regions.songCount = box("desk-song-count");
  regions.songNow = box("desk-song-now");
  regions.songNext = box("desk-song-next");
  // A key too: pressed, the panel opens on the setlists (the plan's pull
  // request 10), with the well's place, size and words as they were.
  regions.songWell = h("button", { type: "button", class: "desk-well desk-song-well", "data-opener": "song",
    "aria-controls": "desk-panel", onclick: () => deskLibraryPress("song") },
  regions.songCount, regions.songNow, regions.songNext);
  regions.next = deskKey("desk-next", R.DESK_NEXT_WORDS, { "data-focus": "next", onclick: deskNextPress });
  // Back under Next, Next's height shared (the owner's layout (a), 6 Dec
  // 2026): the well and the keys' column as they were.
  regions.back = deskKey("desk-back", R.DESK_BACK_WORDS, { "data-focus": "back", onclick: deskBackPress });

  // No aria-pressed: its word changes (Record, Stop), which says it.
  regions.rec = deskKey("desk-rec", "Record", { "data-focus": "record", onclick: deskRecordPress });
  regions.recState = box("desk-rec-state");
  regions.recTime = box("desk-rec-time", { role: "timer", "aria-label": "Elapsed" });
  // The meters (#139), one a stem, drawn in place (`drawDeskMeters`).
  regions.recMeters = h("span", { class: "desk-rec-meters", role: "group", "aria-label": "Levels" });
  regions.recFoot = box("desk-rec-foot");
  // The last take's cover (#228) is the well's own ground, under a shade
  // (`deskRecCover`): nothing is added to the well, so nothing in it moves.
  regions.recWell = h("div", { class: "desk-well desk-rec-well", role: "group", "aria-label": "Take" },
    regions.recState, h("span", { class: "desk-rec-mid" }, regions.recTime, regions.recMeters), regions.recFoot);
  // Pressed, the well opens Takes in the panel (the plan's pull request 12),
  // a key laid over it, so its meters and clock keep their own roles.
  regions.recHit = deskHitKey(regions.recWell, "takes", "Takes");
  const songPlate = deskPlate("desk-song", "Song", h("div", { class: "desk-left-row" }, regions.songWell,
    h("div", { class: "desk-song-keys" }, regions.next, regions.back)));
  // Its legend says "Setlist" while one plays (`R.deskSong`'s `legend`).
  regions.songLegend = songPlate.querySelector(".desk-legend");
  return [
    deskPlate("desk-tuner", "Tuner", regions.tunerWell),
    songPlate,
    deskPlate("desk-record", "Record", h("div", { class: "desk-left-row" }, regions.rec, regions.recWell)),
  ];
}

function deskSongView() {
  return R.deskSong(undoBusyHealth(), { control: R.nextControl(pedalBoard()), locked: state.locked,
    pending: !!state.setlistUi.pending || !!state.pending, start: R.deskStartRig(state.health, lastRig, state.rigs).name });
}

function deskRecordView() {
  return R.deskRecord(undoBusyHealth(), R.readsLive(state.health) ? state.record : null,
    { pending: state.recordPending, locked: state.locked });
}

// Next: what pedal C does with a setlist playing, by the same route
// (`POST /rig/setlist/next`, the agent's `_song_change` "next", as C's
// press is), through the stage's song request, so its answer is said and
// the setlists read again as the stage's Back is. One press, Play or Edit.
function deskNextPress() {
  const k = deskSongView().key;
  if (k.held) { deskHeldPress(k.held); return; }
  if (k.busy) return;
  songRequest("next", ["/rig/setlist/next", {}]);
}

// Back: a song back, one press, Play or Edit, as Next; by the agent's back
// route with no body, which stops at the first song (`R.deskBack`).
function deskBackPress() {
  const k = deskSongView().back;
  if (k.held) { deskHeldPress(k.held); return; }
  if (k.busy) return;
  songRequest("back", R.DESK_BACK_CALL);
}

// Record and Stop: the record bar's own calls, Record with no name (the
// agent's, as the bar's untouched field sends), in Play or Edit.
function deskRecordPress() {
  const k = deskRecordView().key;
  if (k.held) { deskHeldPress(k.held); return; }
  if (k.busy) return;
  if (k.op === "start") recordStart("");
  else if (k.op === "stop") recordStop();
}

// A left-column key drawn from its view: its word, light and title, held in
// place (aria-disabled, faded) where it cannot act, and aria-disabled
// alone, unfaded, while its own press is under way.
function deskLeftKey(el, k) {
  deskText(el, k.label);
  el.classList.toggle("lit", !!k.lit);
  deskHold(el, k.held);
  if (!k.held && k.busy) el.setAttribute("aria-disabled", "true");
  if (el.title !== k.title) el.title = k.title;
}

function renderDeskLeft(regions) {
  drawDeskTuner(regions);
  tunerFollow();

  const song = deskSongView();
  deskText(regions.songCount, song.count);
  deskText(regions.songNow, song.now);
  deskText(regions.songNext, song.next);
  regions.songWell.title = [song.title, song.leave, R.deskOpener("song", { locked: state.locked, open: state.deskPanel.open }).title]
    .filter(Boolean).join("\n");
  // A setlist playing: the well lit, the legend "Setlist" (the owner, 8 Dec 2026).
  regions.songWell.dataset.playing = String(song.playing);
  deskText(regions.songLegend, song.legend);
  regions.songNow.title = song.now;
  deskLeftKey(regions.next, song.key);
  deskLeftKey(regions.back, song.back);
  // What a song change said, as the stage's activity zone says it; the
  // desk's Next in its own words ("Song 4 · electric-delay").
  setlistActivity();

  const rec = deskRecordView();
  deskText(regions.recState, rec.word);
  regions.recWell.dataset.tone = rec.tone;
  regions.recWell.title = [rec.title, rec.cover ? rec.cover.title : null].filter(Boolean).join("\n");
  deskText(regions.recFoot, rec.foot);
  regions.recFoot.dataset.tone = rec.footTone;
  regions.recFoot.title = rec.footTitle;
  deskLeftKey(regions.rec, rec.key);
  regions.rec.classList.toggle("recording", rec.recording);
  deskRecCover(regions.recWell, rec.cover);
  const result = state.recordResult;
  if (result) {
    actResult({ id: actId(result, "k"), ok: !!result.ok, title: result.title,
      said: !result.ok && (result.text || result.reason) ? R.shortSaid(result.text || result.reason, 40, result.title) : null,
      detail: [result.text, !result.ok ? result.reason : null, result.folder].filter(Boolean).join(" ") || null });
  }
  metersFollow();
  drawDeskMeters();
  tickElapsed();
}

// The last take's cover (#228) as the Record well's ground (the skin lays a
// shade over it and lightens the well's words, so they read over it), or none. Set only
// when it changes, so a poll never asks for the picture again.
function deskRecCover(well, cover) {
  const src = cover ? cover.src : "";
  if (well.dataset.coverSrc !== src) {
    well.dataset.coverSrc = src;
    if (src) well.style.setProperty("--cover", `url("${src}")`);
    else well.style.removeProperty("--cover");
  }
  well.dataset.cover = String(!!src);
}

// The chosen take's cover in Takes (#228), set only when it changes.
function deskTakeCover(box, img, cover) {
  const src = cover ? cover.src : "";
  if (img.dataset.src !== src) {
    img.dataset.src = src;
    if (src) img.src = src; else img.removeAttribute("src");
  }
  box.hidden = !src;
  const title = cover ? cover.title : "";
  if (box.title !== title) box.title = title;
}

// The Tuner plate, in place, ten times a second as the stage's is.
function drawDeskTuner(regions) {
  const t = R.deskTuner(state.tuner.answer);
  deskText(regions.tunerNote, t.note);
  deskText(regions.tunerOctave, t.octave);
  deskText(regions.tunerCents, t.cents);
  deskText(regions.tunerWord, t.word);
  if (regions.tunerWell.dataset.tone !== t.tone) regions.tunerWell.dataset.tone = t.tone;
  if (regions.tunerWell.title !== t.title) regions.tunerWell.title = t.title;
  const left = `${t.needle}%`;
  if (regions.tunerNeedle.style.left !== left) regions.tunerNeedle.style.left = left;
}

// The Record plate's meters: one bar a stem, standing, its peak and hold,
// red at a clip (`R.meterView`, the stage's), in a box of its own that
// never changes size. While no take runs, or none of its levels has been
// read yet, an empty track for each stem a take would record. Faded while
// a take runs and its last read failed, whether or not one was read
// before: a take whose levels cannot be read from its start is said so,
// as the stage said it, not drawn as no take at all.
function drawDeskMeters() {
  const box = state.screen === "desk" && state.regions ? state.regions.recMeters : null;
  if (!box) return;
  const now = performance.now();
  const body = state.record && state.record.ok ? state.record.body : null;
  const recording = !!body && body.state === "recording";
  const running = !!state.meter.steps && recording;
  const views = running ? state.meter.steps.map((step) => R.meterView(step, now))
    : (body && Array.isArray(body.stems) ? body.stems : []).filter((s) => s && typeof s.file === "string")
      .map((s) => ({ label: s.file.replace(/\.wav$/i, ""), fill: 0, hold: 0, clip: false, title: s.file }));
  box.classList.toggle("stale", recording && state.meter.stale);
  box.classList.toggle("idle", !running);
  const key = views.map((v) => v.label).join("\u0000");
  if (box.dataset.key !== key) {
    box.dataset.key = key;
    box.replaceChildren(...views.map((v) => h("span", { class: "desk-meter", role: "meter", "aria-label": v.label,
      "aria-valuemin": String(R.METER.floorDb), "aria-valuemax": "0" },
    h("span", { class: "desk-meter-fill" }), h("span", { class: "desk-meter-hold" }))));
  }
  const set = (el, name, value) => { if (el.getAttribute(name) !== value) el.setAttribute(name, value); };
  views.forEach((v, i) => {
    const el = box.children[i];
    el.classList.toggle("clip", v.clip);
    set(el, "title", v.title);
    const step = running ? state.meter.steps[i] : null;
    set(el, "aria-valuenow", String(step && Number.isFinite(step.db) ? Math.round(step.db * 10) / 10 : R.METER.floorDb));
    set(el.querySelector(".desk-meter-fill"), "style", `transform: scaleY(${v.fill / 100})`);
    set(el.querySelector(".desk-meter-hold"), "style", `transform: translateY(${-v.hold}%)`);
  });
}

// ---------------------------------------------------------------- the desk's rack
// The rack (the plan's pull request 5; #280's points 1, 5 and 6): a tab per
// channel and Master (`R.rackTabs`, the rack's own, the open one kept as
// the rack keeps it), and under them a frame of fixed size holding the open
// chain as rack units, eight showing (`R.deskRackSlots`). A unit is a fixed
// height: its name at the left, cut, the whole of it in its title; up to
// three dials (`R.deskDials`), each with its value and name beside it; its
// light at the far right, at the same place on every unit; between the
// dials and the light, the unit's own keys (the plan's pull request 6):
// Move, Remove and the pedal. Past eight units the frame scrolls inside
// itself; it never grows. The calls are the rack's own: a dial sends what a
// knob sends (`parameterIo`, `mixIo`), the light what the bypass button
// does, a unit dragged by its ears what the old row's steps send (`move`,
// a step at a time), Remove what the old row's Remove sends (`removeUnit`),
// and the pedal key opens the old row's pedal panel (`pedalPanelIn`), in a
// popover laid over the rack, so nothing moves.

function deskRackPlate(regions) {
  regions.rackTabs = h("div", { class: "desk-rack-tabs", role: "tablist", "aria-label": "Chains" });
  regions.rackFrame = h("div", { class: "desk-rack-frame", role: "tabpanel", "aria-label": "Chain" });
  regions.rackSlots = [];
  regions.rackKept = { model: null, run: null, tabsKey: null };
  // The amp at the head of its chain, the limiter at Master's foot (the
  // plan's pull request 12): built once, the chain's places between them.
  regions.amp = deskAmpParts();
  regions.limiter = deskLimiterParts();
  regions.ampKept = new Map();
  regions.rackFrame.append(regions.amp.el, regions.limiter.el);
  // The pedal's popover: one for the rack, over it, at the pedal key that
  // opened it. Closed by its key, Escape, a press outside, or the frame
  // scrolled (it would leave its key behind).
  regions.rackPopPanel = h("div", { class: "pedal-panel-slot" });
  regions.rackPop = h("div", { class: "desk-pedal-pop", hidden: true,
    onkeydown: (event) => {
      if (event.key === "Escape") {
        event.preventDefault();
        deskPopClose(true);
        return;
      }
      // The popover is drawn after the frame, so the page's own order would
      // take Shift+Tab out of it to the last unit's keys, and Tab to the
      // plate after the rack: it goes from its first control back to its
      // key, and from its last on to what can take the focus after the key
      // (the unit's light; past it where the light is disabled, its state
      // unknown, as the review of #300 found).
      if (event.key !== "Tab") return;
      const controls = [...regions.rackPop.querySelectorAll("select, button, input")].filter((c) => !c.disabled);
      const key = deskPopKey();
      if (!key || !controls.length) return;
      if (event.shiftKey && event.target === controls[0]) {
        event.preventDefault();
        key.focus({ preventScroll: true });
      } else if (!event.shiftKey && event.target === controls[controls.length - 1]) {
        const after = tabbableAfter(key, regions.rackPop);
        if (after) { event.preventDefault(); after.focus({ preventScroll: true }); }
      }
    },
    // The focus gone from the popover to anything but its key: it closes,
    // so the keyboard never leaves it open behind.
    onfocusout: (event) => {
      const to = event.relatedTarget;
      if (!to || regions.rackPop.contains(to) || to === deskPopKey()) return;
      deskPopClose(false);
    } }, regions.rackPopPanel);
  regions.rackFrame.addEventListener("scroll", () => { if (!regions.rackPop.hidden) deskPopClose(false); });
  // Past eight plugins, how many more (`R.deskRackCount`), at the tab
  // row's right, in a place kept whether it says anything or not.
  regions.rackCount = h("span", { class: "desk-rack-count", role: "status" });
  // Add (the plan's pull request 10): the panel opens on the plugins, to add
  // one to the open chain. Past the tabs, before the count, in its own place.
  regions.rackAdd = deskKey("desk-rack-add", "Add", { "data-opener": "add", "aria-controls": "desk-panel",
    onclick: () => deskLibraryPress("add") });
  // What each marked tab's dot is about, in words, for its accessible
  // description (TABMARKS; the review of #316): never drawn, and outside
  // the tabs, so a tab's name and text are its own.
  regions.rackTabNotes = h("div", { class: "desk-tab-notes", hidden: true });
  regions.rackHead = h("div", { class: "desk-rack-head" }, h("span", { class: "desk-legend", "aria-hidden": "true" }, "Rack"),
    regions.rackTabs, regions.rackAdd, regions.rackCount, regions.rackTabNotes);
  regions.rackPlate = h("section", { class: "desk-plate desk-rack", "aria-label": "Rack" },
    regions.rackHead,
    // The panel before the frame in the page, though drawn over it: what
    // follows the rack is reached from the rack's last key, and Shift+Tab
    // into the rack from after it lands on that key, not in the panel.
    // Where the panel goes in the keyboard's order is `deskTabOrder`'s.
    deskPanelPlate(regions), regions.rackFrame, regions.rackPop);
  return regions.rackPlate;
}

// The first control after `el` in the page's order that can take the focus
// by Tab, outside `skip`; null if none (the browser's own Tab then goes on).
function tabbableAfter(el, skip) {
  const all = [...document.querySelectorAll(TABBABLE)];
  return all.find((c) => (el.compareDocumentPosition(c) & Node.DOCUMENT_POSITION_FOLLOWING)
    && !skip.contains(c) && canTab(c)) || null;
}
const TABBABLE = "button, select, input, textarea, a[href], [tabindex]";
// Whether Tab can land on `c`: not disabled, not taken out of the order,
// not hidden or inert, and drawn.
function canTab(c) {
  return !c.disabled && c.tabIndex >= 0 && !c.closest("[hidden], [inert]") && c.getClientRects().length > 0;
}

// The pedal key of the open popover, or null.
function deskPopKey() {
  const key = state.pedalUi.open;
  return key === null ? null : [...document.querySelectorAll(".desk-unit [data-pedal]")].find((b) => b.dataset.pedal === key) || null;
}

// The desk's pedal popover closed, the focus back on its key where asked.
function deskPopClose(refocusKey) {
  const button = deskPopKey();
  const key = state.pedalUi.open;
  if (key === null) return;
  pedalToggle(key, true);
  if (refocusKey && button) button.focus({ preventScroll: true });
}

// A press outside the open popover, and outside the key that opened it, closes it.
document.addEventListener("pointerdown", (event) => {
  const regions = state.regions;
  if (state.screen !== "desk" || !regions || !regions.rackPop || regions.rackPop.hidden) return;
  if (regions.rackPop.contains(event.target)) return;
  const key = event.target.closest && event.target.closest(".desk-unit [data-pedal]");
  if (key && key.dataset.pedal === state.pedalUi.open) return;
  deskPopClose(false);
});

// ---------------------------------------------------------------- the desk's panel
// The panel (the plan's pull request 7; #280.3): one panel that opens over
// the rack's frame, which stays where it is, its units under it not moved
// or resized. It covers the units' names, dials and left ears, and leaves
// their keys and lights in sight, so More, Remove, the pedal and the light
// of every unit can still be pressed. Its head: its tabs' place (the plan's
// pull requests 10 and 12 put rigs, setlists, plugins, pedals, takes and
// help there; none yet), the plugin's name, cut, all of it in its title,
// the plugin's light, and Close. Its body scrolls inside itself.
//
// Its first use: all of one plugin's controls, on or off, as the rack's
// open row shows them (`detail`, `R.unitPanel`: the profile's groups and
// labels, "More" for the rest, the All of what the profile hides, what is
// missing), a dial drawn as the desk's (`deskDial`, its value typed as the
// knob's is), a switch and a selector the rack's own (`toggle`, `selector`),
// and under them the plugin's pedal settings, the old row's own panel
// (`pedalPanelIn`). Opened by a unit's More, closed by More again, Close or
// Escape, the focus going in and coming back to More. Kept by the plugin's
// name (`R.deskPanelKept`): a plugin moved keeps it; one removed, here or
// elsewhere, closes it, as do another tab, another rig, Play and leaving
// the screen. Held in Play by the one rule ("panel": `R.deskMoreKey`).

function deskPanelPlate(regions) {
  // The panel's tabs, while it shows the library (the plan's pull request
  // 10): Rigs, Setlists, Plugins, built once, a tab each.
  // And Takes, Pedals, Messages and Help (the plan's pull request 12), in
  // the same row: seven tabs, each 80 px, beside Close.
  regions.panelTabs = h("div", { class: "desk-panel-tabs", role: "tablist", "aria-label": "Panel", hidden: true },
    R.DESK_LIBRARY_TABS.map((t) => h("button", { type: "button", role: "tab", class: "desk-panel-tab", "data-tab": t.id,
      title: t.title, "aria-controls": "desk-panel", onclick: () => deskLibraryTab(t.id),
      onkeydown: (event) => {
        const open = state.deskPanel.open;
        const to = open ? R.tabKey(R.DESK_LIBRARY_TABS, open.name, event.key) : null;
        if (to === null) return;
        event.preventDefault();
        deskLibraryTab(to, { passing: true });
      } }, t.label)));
  regions.panelTape = h("span", { class: "desk-unit-tape desk-panel-tape", "aria-hidden": "true" });
  regions.panelName = h("h2", { class: "desk-panel-name" });
  regions.panelLight = h("span", { class: "desk-panel-light" });
  regions.panelClose = deskKey("desk-panel-close", "Close", { "data-focus": "close", onclick: () => deskPanelClose(true) });
  regions.panelBody = h("div", { class: "desk-panel-body" });
  // A channel's input, order, load and remove (the plan's pull request 9),
  // built once and drawn in place, hidden while the panel shows a plugin.
  regions.chan = deskChannelBody();
  // The library's three tabs (the plan's pull request 10), likewise.
  regions.lib = deskLibraryBody();
  // The amp's model and levels (the plan's pull request 12), likewise.
  regions.ampPanel = deskAmpBody();
  regions.panelPedalSlot = h("div", { class: "pedal-panel-slot" });
  regions.panelPedal = h("section", { class: "desk-panel-pedal", hidden: true },
    h("h3", {}, "Pedal"), regions.panelPedalSlot);
  regions.panel = h("section", { class: "desk-panel", id: "desk-panel", role: "region", hidden: true },
  h("div", { class: "desk-panel-head" }, regions.panelTabs, regions.panelTape, regions.panelName, regions.panelLight,
    regions.panelClose),
  h("div", { class: "desk-panel-scroll" }, regions.panelBody, regions.chan.el, regions.lib.el, regions.ampPanel.el, regions.panelPedal));
  return regions.panel;
}

// The More key that opens what `open` shows (`{kind, name}`, the panel's
// key): a plugin's, on the unit holding it; a channel's, on its strip in
// the Mix plate. Null where it is not drawn.
function deskMoreOf(open) {
  if (!open) return null;
  const regions = state.regions;
  if (R.deskPanelKind(open) === "library") {
    return regions ? regions.frame.querySelector(`[data-opener="${CSS.escape(open.from || "")}"]`) : null;
  }
  if (R.deskPanelKind(open) === "channel") {
    const strip = regions && regions.mixStrips ? regions.mixStrips.get(open.name) : null;
    return strip ? strip.more : null;
  }
  if (R.deskPanelKind(open) === "amp") return regions && regions.amp && !regions.amp.el.hidden ? regions.amp.more : null;
  const slots = regions && regions.rackSlots ? regions.rackSlots : [];
  const slot = slots.find((s) => s.keys && s.el.dataset.unit === open.name);
  return slot ? slot.keys.more : null;
}

// The keyboard's order while the panel is open: the page's own, with the
// panel's controls taken from where they are in the page (before the
// frame) and put straight after the More that opened it, a plugin's or a
// channel's (on the Mix plate, after the rack). So Tab from More goes into
// the panel, from its last control on to the key after More, and from the
// rack's last key on past the panel out of the rack; Shift+Tab the same
// way back. Tab is moved only where that order and the page's differ, and
// never inside the pedal's popover, which keeps its own. Caught on the way
// down, since a value field keeps its keys from the rest of the page.
function deskTabOrder() {
  const regions = state.regions;
  const more = deskMoreOf(state.deskPanel.open);
  const page = [...document.querySelectorAll(TABBABLE)].filter(canTab);
  const inside = page.filter((c) => regions.panel.contains(c));
  if (!more || !inside.length) return null;
  const order = page.filter((c) => !regions.panel.contains(c));
  order.splice(order.indexOf(more) + 1, 0, ...inside);
  return { page, order };
}
document.addEventListener("keydown", (event) => {
  if (event.key !== "Tab" || state.screen !== "desk" || !state.deskPanel.open) return;
  const regions = state.regions;
  if (!regions || !regions.panel || regions.panel.hidden || regions.rackPop.contains(event.target)) return;
  const orders = deskTabOrder();
  if (!orders) return;
  const step = event.shiftKey ? -1 : 1;
  const i = orders.order.indexOf(event.target);
  if (i < 0) return;
  const want = orders.order[i + step];
  const natural = orders.page[orders.page.indexOf(event.target) + step];
  if (!want || want === natural) return;
  event.preventDefault();
  want.focus({ preventScroll: true });
}, true);

// More, pressed: held in Play ("Edit first"), the amp's off while it is on
// its own ("Not yet", `R.deskAmpMore`); on what the panel shows, it
// closes; else the panel shows this plugin (`kind` "plugin", a unit's More)
// or this channel ("channel", a strip's), and the focus goes into it, on
// Close. A plugin and a channel may share a name: the kind tells them apart.
function deskMorePress(name, kind = "plugin") {
  const amp = kind === "amp" ? R.deskAmpMore({ locked: state.locked, alone: !!state.regions.ampAlone }) : null;
  const held = amp ? amp.held || amp.off : R.playHeld(state.locked, kind === "channel" ? "channel_panel" : "panel");
  if (held) { deskRefuse(held); return; }
  const p = state.deskPanel;
  if (R.deskPanelShows(p.open, kind, name)) { deskPanelClose(true); return; }
  const kept = state.regions.rackKept;
  if (kind === "channel") {
    p.open = { kind, name, run: kept.run };
    deskChannelOpened(name);
  } else if (kind === "amp") {
    deskArmClear();
    state.deskAmp.choice = null;
    p.open = { kind, name, tab: state.regions.rackOpen ?? null, run: kept.run };
  } else {
    p.open = { kind, name, tab: state.regions.rackOpen ?? null, run: kept.run };
  }
  render();
  if (R.deskPanelShows(p.open, kind, name)) state.regions.panelClose.focus({ preventScroll: true });
}

// The panel closed, the focus back on the More key that opened it where asked.
function deskPanelClose(refocus) {
  const p = state.deskPanel;
  if (!p.open) return;
  const was = p.open;
  p.open = null;
  render();
  const more = refocus ? deskMoreOf(was) : null;
  if (more) more.focus({ preventScroll: true });
  deskInSight(deskMoreOf(was));
}

// Escape closes the panel, wherever the focus is, unless something nearer
// took it (the pedal's popover, a drag, a value being typed, which puts its
// value back). The focus goes back to More from the panel, More, or nowhere.
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape" || event.defaultPrevented || state.screen !== "desk" || !state.deskPanel.open) return;
  // A unit being dragged, or a rig carried into a setlist: Escape is the
  // drag's, which lets it go.
  if (deskDrag && deskDrag.phase === "drag") return;
  if (deskSongDrag && deskSongDrag.moved) return;
  event.preventDefault();
  const active = document.activeElement;
  const regions = state.regions;
  const back = !active || active === document.body || (regions.panel && regions.panel.contains(active))
    || active === deskMoreOf(state.deskPanel.open);
  deskPanelClose(back);
});

// A control in the panel: what `control` would draw on the rack's open row,
// with the desk's dial for a knob. A switch or a selector refused is marked
// as a dial is: its edge, and "Refused: " and the reason in its title.
function deskControl(unit, ctrl) {
  if (ctrl.kind === "mix") return deskDial(unit, ctrl, { typed: true });
  let el;
  if (ctrl.control === "toggle" || ctrl.scale === "toggle") el = toggle(unit, ctrl);
  else if (ctrl.control === "selector" && ctrl.choices) el = selector(unit, ctrl);
  else return deskDial(unit, ctrl, { typed: true });
  const key = `p\u0000${unit.name}\u0000${ctrl.name}`;
  el.dataset.control = key;
  state.updaters.push(() => {
    const failed = state.failed.get(key);
    el.classList.toggle("failed", !!failed);
    const said = [ctrl.missing ? "not on the running plugin" : ctrl.readOnly ? "read-only" : null, ...ctrl.notes];
    el.title = [ctrl.label, ctrl.description, ...said.filter(Boolean), failed ? failedSaid(key) : null].filter(Boolean).join("\n");
  });
  return el;
}

// Built with its own list of updaters, kept under `key` in the units' map.
function deskUpdaters(key, build) {
  const outer = state.updaters;
  state.updaters = [];
  try {
    return build();
  } finally {
    state.unitUpdaters.set(key, state.updaters);
    state.updaters = outer;
  }
}

// The panel drawn for what it shows now (`state.deskPanel.open`, settled by
// `renderDeskRack`), on `track`, the open chain, whose places are `all`.
// Rebuilt only when what it shows changes (another plugin, its profile
// arriving, All pressed), never under a dial being dragged; a value half
// typed and the focus are given back after. Laid over the frame, from its
// left to just short of the More keys, its full height.
const DESK_PANEL_GAP = 8;
function deskPanelDraw(regions, all, track) {
  const p = state.deskPanel;
  const panel = regions.panel;
  const library = p.open && R.deskPanelKind(p.open) === "library" ? p.open.name : null;
  const channel = p.open && R.deskPanelKind(p.open) === "channel" ? p.open.name : null;
  const amp = !!p.open && R.deskPanelKind(p.open) === "amp";
  const unit = !channel && !library && !amp && p.open && track ? track.units.find((u) => u.name === p.open.name) || null : null;
  const shown = !!unit || !!channel || !!library || amp;
  deskPhoneCover(regions, shown);
  // What it shows, for style.css: on a phone the library's tabs and Close
  // share a grid of rows in its head.
  const kind = library ? "library" : shown ? "item" : "";
  if ((panel.dataset.kind || "") !== kind) panel.dataset.kind = kind;
  // What it covers is out of the keyboard's way while it is open: a plugin's
  // or a channel's panel covers the units' dials and left ears; the library,
  // the frame's whole width, every unit, its keys too, so Tab from the
  // panel's end leaves the rack.
  for (const slot of all) {
    const whole = !!library;
    if (slot.el.inert !== whole) slot.el.inert = whole;
    for (const el of slot.el.querySelectorAll(".desk-dials, .desk-handle-left")) if (el.inert !== shown) el.inert = shown;
  }
  // The amp's unit likewise: its dials under any panel, all of it under the library's.
  if (regions.amp.el.inert !== !!library) regions.amp.el.inert = !!library;
  if (regions.amp.dials.inert !== shown) regions.amp.dials.inert = shown;
  if (!unit) {
    patch(regions.panelLight, "null", () => null);
    patch(regions.panelBody, "null", () => null);
    state.unitUpdaters.delete("desk panel light");
    state.unitUpdaters.delete("desk panel body");
  }
  regions.panelBody.hidden = !unit;
  regions.chan.el.hidden = !channel;
  regions.lib.el.hidden = !library;
  regions.ampPanel.el.hidden = !amp;
  if (!amp) deskAmpDraw(regions, false);
  regions.panelTabs.hidden = !library;
  regions.panelTape.hidden = !!library;
  // The tabs take the head's room: the name and the light are not drawn.
  regions.panelName.hidden = !!library;
  regions.panelLight.hidden = !!library;
  if (!library) deskLibraryDraw(regions, null, null);
  if (!shown) {
    panel.hidden = true;
    patch(regions.panelPedalSlot, "null", () => null);
    regions.panelPedal.hidden = true;
    deskChannelDraw(regions, null);
    return;
  }
  panel.hidden = false;
  if (library) {
    const tab = R.DESK_LIBRARY_TABS.find((t) => t.id === library);
    panel.setAttribute("aria-label", tab.label);
    deskText(regions.panelName, "");
    regions.panelName.title = "";
    deskChannelDraw(regions, null);
    patch(regions.panelPedalSlot, "null", () => null);
    regions.panelPedal.hidden = true;
    for (const el of regions.panelTabs.children) {
      const on = el.dataset.tab === library;
      el.setAttribute("aria-selected", String(on));
      el.tabIndex = on ? 0 : -1;
    }
    deskLibraryDraw(regions, library, track);
    deskPanelPlace(regions, all, null, true);
    // On a phone its seven tabs and Close wrap into rows (`R.deskTabGrid`),
    // decided by the panel's width alone.
    const grid = deskIsStacked() ? R.deskTabGrid(R.DESK_LIBRARY_TABS.length + 1, regions.panelTabs.parentElement.clientWidth) : null;
    deskCols(panel, grid ? grid.cols : 0, grid ? grid.rows : 0);
    return;
  }
  if (amp) {
    const view = regions.amp.last;
    const name = view ? view.name : "Amp";
    const who = regions.ampWhose ? `${regions.ampWhose}'s amp` : "Amp";
    panel.setAttribute("aria-label", `${who}: model and levels`);
    deskText(regions.panelName, `${who} · ${name}`);
    regions.panelName.title = view ? view.title : "Amp";
    regions.panelTape.style.background = AMP_SWATCH;
    deskChannelDraw(regions, null);
    patch(regions.panelLight, "amp", () => regions.ampPanel.light);
    patch(regions.panelPedalSlot, "null", () => null);
    regions.panelPedal.hidden = true;
    deskAmpDraw(regions, true);
    deskPanelPlace(regions, all, null, false, regions.amp.more);
    return;
  }
  if (channel) {
    panel.setAttribute("aria-label", `${channel}: input, order, load, remove`);
    deskText(regions.panelName, channel);
    regions.panelName.title = channel;
    regions.panelTape.style.background = "";
    deskChannelDraw(regions, channel);
    const board = pedalBoard();
    const pedals = pedalsShown(board);
    const playing = R.deskMixChannels(regions.rackKept.model).map((c) => c.name);
    pedalPanelIn(regions.panelPedalSlot, stripPedalTarget(channel, playing), board, pedals);
    regions.panelPedal.hidden = !pedals;
    deskPanelPlace(regions, all, null);
    return;
  }
  deskChannelDraw(regions, null);
  panel.setAttribute("aria-label", `${unit.name}: all controls`);
  deskText(regions.panelName, unit.name);
  regions.panelName.title = unit.name;
  regions.panelTape.style.background = swatch(unit);
  patch(regions.panelLight, JSON.stringify(["light", unit.name]), () => deskUpdaters("desk panel light", () => deskLight(unit)));
  const body = regions.panelBody;
  const key = JSON.stringify([unit.name, unit.uri, unit.profile, unit.panel, p.all.has(unit.name)]);
  if (!(state.keys.has(body) && state.keys.get(body) !== key && dragging(body))) {
    const typing = typedIn(body);
    const active = document.activeElement;
    const focused = active && body.contains(active) ? active.dataset.focus || null : null;
    const rebuilt = patch(body, key, () => deskUpdaters("desk panel body",
      () => detail(unit, "big", null, { draw: (c) => deskControl(unit, c), all: p.all })));
    if (rebuilt) {
      giveBack(body, typing);
      const again = !typing && focused ? body.querySelector(`[data-focus="${CSS.escape(focused)}"]`) : null;
      if (again) again.focus({ preventScroll: true });
    }
  }
  const board = pedalBoard();
  const pedals = pedalsShown(board);
  pedalPanelIn(regions.panelPedalSlot, unitPedalTarget(track, unit), board, pedals);
  regions.panelPedal.hidden = !pedals;
  deskPanelPlace(regions, all, unit.name);
}

// The panel laid over the rack's frame, from its left to just short of the
// units' More keys (those of the unit `name`, else the first unit's), its
// full height: the same place whatever plugin or channel it shows. The
// library (`wide`) takes the frame's whole width, the same whatever the
// chain or none: its rows want the room, and nothing in it is a unit's.
function deskPanelPlace(regions, all, name, wide = false, more = null) {
  const panel = regions.panel;
  // On a phone, style.css lays it over the whole column, under the line.
  if (deskIsStacked()) {
    for (const k of ["left", "top", "width", "height"]) if (panel.style[k]) panel.style[k] = "";
    return;
  }
  const plate = regions.rackPlate.getBoundingClientRect();
  const frame = regions.rackFrame.getBoundingClientRect();
  const slot = (name !== null && all.find((s) => s.keys && s.el.dataset.unit === name)) || all.find((s) => s.keys);
  // The amp's More is where every unit's is (`more`, its own).
  const key = more || (slot ? slot.keys.more : null);
  const edge = wide ? frame.left + regions.rackFrame.clientWidth
    : key ? key.getBoundingClientRect().left - DESK_PANEL_GAP : frame.right;
  const at = {
    left: `${frame.left - plate.left - regions.rackPlate.clientLeft}px`,
    top: `${frame.top - plate.top - regions.rackPlate.clientTop}px`,
    width: `${edge - frame.left}px`,
    height: `${regions.rackFrame.clientHeight}px`,
  };
  for (const [k, v] of Object.entries(at)) if (panel.style[k] !== v) panel.style[k] = v;
}

const deskEar = () => h("span", { class: "desk-ear", "aria-hidden": "true" },
  h("span", { class: "desk-screw" }), h("span", { class: "desk-screw" }));

// The open chain, drawn. While the rig is up and /live is not read (a
// command running, Sushi not answering), the chain last read for this run
// stays, as the rack's tabs do (`tabsRegion`), so nothing comes or goes
// under a hand; and while the agent does not answer, which says nothing of
// the rig. A chain is held back where the rack's is (`chainRegion`): until
// the profiles first answer (`profilesDue`), and while another rig's
// plugins are read (`chainReading`), so a unit's dials are drawn once, by
// its profile, never plain and then shuffled under a hand; meanwhile the
// chain last drawn for this run stays, or the places are blank plates.
// Another run's is never shown for this one. The Mix plate's strips are
// drawn from the same model, kept by the same rule (`deskKeep`).
function deskKeep(regions, model) {
  const kept = regions.rackKept;
  const known = !!(state.health && state.health.ok);
  const rig = known ? state.health.body.rig || {} : {};
  const run = runKey();
  // And, with an amp, until its tab is decided (`placeAmp`, a bounded
  // while), so the amp is pinned once, never drawn on one tab and moved.
  const ampWaits = !!model && R.deskHasAmp(state.health) && deskAmpPlace(regions, R.rackTabs(model), run).waiting;
  // And while a hand is on the dial of an amp on its own (AMPALONE): the
  // chains come once it is let go (the dial's end draws the page again).
  const ampHand = !!regions.ampAlone && dragging(regions.amp.el);
  const held = !!model && (chainReading() || profilesDue() || ampWaits || ampHand);
  kept.fresh = !!model && !held;
  if (kept.fresh) {
    kept.model = model; kept.run = run;
    // A Remove that went through, forgotten once its plugin is gone from the
    // chains, as the rack's row does when it goes: one put back by Undo is
    // then a plugin like any other, its Remove live at once.
    const names = new Set(model.tracks.flatMap((t) => t.units.map((u) => u.name)));
    for (const [name, now] of [...state.removing]) if (now.done && !names.has(name)) state.removing.delete(name);
  } else if (known && (!rig.running || kept.run !== run)) { kept.model = null; kept.run = null; }
  // The amp on its own while no chain of this run is read and Sushi does
  // not answer (`R.deskAmpAlone`), kept through a poll unanswered and a
  // busy spell of the run it went alone on.
  const agent = known ? state.health.body.agent || {} : {};
  regions.ampAlone = R.deskAmpAlone({ known, has: R.deskHasAmp(state.health), kept: !!kept.model,
    failed: R.readsLive(state.health) && !!state.live && !state.live.ok, busy: !!agent.busy,
    sameRun: regions.ampAloneRun === run, held, pressed: ampHand, was: !!regions.ampAlone });
  if (known) regions.ampAloneRun = regions.ampAlone ? run : null;
}

function renderDeskRack(regions) {
  const kept = regions.rackKept;
  const known = !!(state.health && state.health.ok);
  const rig = known ? state.health.body.rig || {} : {};
  const run = runKey();
  const tabs = R.rackTabs(kept.model);
  if (kept.fresh) {
    const name = rig.config_name ?? null;
    if (state.tab.rig !== name) state.tab = { rig: name, id: R.rememberedTab(readTab(), name) };
  }
  const open = R.openTab(tabs, state.tab.id);
  const tabsKey = JSON.stringify(tabs);
  if (kept.tabsKey !== tabsKey) {
    kept.tabsKey = tabsKey;
    regions.rackTabs.replaceChildren(...tabs.map((t) => h("button", {
      type: "button", role: "tab", class: "desk-tab", "data-tab": t.id, title: t.label,
      onclick: () => chooseTab(t.id),
      onkeydown: (event) => {
        const to = R.tabKey(tabs, R.openTab(tabs, state.tab.id), event.key);
        if (to === null) return;
        event.preventDefault();
        chooseTab(to);
        const el = regions.rackTabs.querySelector(`[data-tab="${CSS.escape(to)}"]`);
        if (!el) return;
        el.focus();
        // Past what fits at a thumb (`R.deskTabWidth`) the row scrolls in
        // itself: the tab taken is brought wholly into sight.
        el.scrollIntoView({ block: "nearest", inline: "nearest" });
      },
    }, t.label, h("span", { class: "desk-tab-mark", "aria-hidden": "true" }))));
    regions.rackTabNotes.replaceChildren(...tabs.map((t) => h("span", { id: `desk-tab-note-${encodeURIComponent(t.id)}` })));
  }
  // What each tab says of what is behind it, open or not (TABMARKS, the old
  // rack's `tabMarks`): an amp fault on the amp's tab, a refused change on
  // its plugin's. A dot of its own place, always there, so one coming or
  // going moves nothing; what it is about is in the tab's title.
  const place = kept.model ? deskAmpPlace(regions, tabs, kept.run) : null;
  const marks = R.deskTabMarks(tabs, kept.model, { failed: state.failed.keys(), unconfirmed: state.unconfirmed, amp: deskAmpCard(),
    ampOn: place && !place.waiting ? place.on : null });
  for (const el of regions.rackTabs.children) {
    const on = el.dataset.tab === open;
    el.setAttribute("aria-selected", String(on));
    el.tabIndex = on ? 0 : -1;
    const mark = marks[el.dataset.tab];
    el.classList.toggle("marked", !!mark && mark.marked);
    if (mark && el.title !== mark.title) el.title = mark.title;
    // What the dot is about, the tab's accessible description (the dot is
    // hidden; its words are read through `aria-describedby`, hidden or not).
    const words = document.getElementById(`desk-tab-note-${encodeURIComponent(el.dataset.tab)}`);
    const note = mark && mark.marked ? mark.title.split("\n").slice(1).join(" ") : "";
    if (words) deskText(words, note);
    if (note && words) el.setAttribute("aria-describedby", words.id);
    else el.removeAttribute("aria-describedby");
  }
  // On a phone the tabs wrap into rows (`R.deskTabGrid`), decided by how
  // many there are and the row's width: a rig loading with other channels,
  // or the phone turned, and never anything played. The laptop's row is as
  // it was.
  // Kept while no rig is loaded (`R.deskKeptGrid`), so a rig going down and
  // coming back moves nothing.
  // On the laptop they stay on one line, narrower where they would not fit
  // (`R.deskTabWidth`), kept the same way while no rig is loaded; at their
  // full width, as they always were, nothing is set. It is worked out again
  // on every render with tabs, and holds still only because its inputs do:
  // the count changes only when a rig loads or switches, and the row is a
  // fixed 509 px on the laptop.
  if (deskIsStacked()) {
    regions.rackGrid = R.deskKeptGrid(tabs.length, regions.rackGrid,
      () => R.deskTabGrid(tabs.length, regions.rackTabs.clientWidth));
    deskCols(regions.rackTabs, regions.rackGrid.cols, regions.rackGrid.rows);
    deskTabRows(regions.rackTabs, R.deskTabRowStarts(tabs.length, regions.rackGrid));
    regions.rackTabWidth = null;
    deskVar(regions.rackTabs, "--desk-tab-w", 0);
  } else {
    regions.rackGrid = null;
    deskCols(regions.rackTabs, 0);
    deskTabRows(regions.rackTabs, []);
    regions.rackTabWidth = R.deskKeptGrid(tabs.length, regions.rackTabWidth,
      () => R.deskTabWidth(tabs.length, regions.rackTabs.clientWidth));
    deskVar(regions.rackTabs, "--desk-tab-w", regions.rackTabWidth === R.DESK_TAB_WIDE ? 0 : regions.rackTabWidth);
  }
  const tab = tabs.find((t) => t.id === open);
  regions.rackFrame.setAttribute("aria-label", tab ? tab.label : "Chain");
  const track = kept.model && open ? kept.model.tracks.find((t) => t.name === open) || null : null;
  // The panel kept on its plugin or its channel, by name and kind
  // (`R.deskPanelKept`), or closed: Play, another rig, its plugin or channel
  // gone, and for a plugin another tab. Closed with the focus in it, the
  // focus goes back to the More that opened it, where it still is.
  regions.rackOpen = open;
  const panelWas = state.deskPanel.open;
  const panelFocus = !!panelWas && regions.panel.contains(document.activeElement);
  state.deskPanel.open = R.deskPanelKept(panelWas, { locked: state.locked, run: known ? run : null, tab: open,
    names: track ? track.units.map((u) => u.name) : [], channels: R.deskMixChannels(kept.model).map((c) => c.name),
    amp: deskPins(regions, tab).amp });
  const panelBack = () => {
    if (!panelFocus || state.deskPanel.open) return;
    // Its More where it still is; else (the plugin or channel removed, or
    // another tab) the rack's open tab for a plugin, the first strip's More
    // for a channel: never the page's body.
    const first = regions.mixFrame.querySelector(".desk-strip:not(.desk-strip-blank)");
    const firstMore = first ? first.querySelector(".desk-strip-more") : null;
    const back = deskMoreOf(panelWas) || (R.deskPanelKind(panelWas) === "channel" && firstMore ? firstMore
      : regions.rackTabs.querySelector('[aria-selected="true"]'));
    if (!back) return;
    back.focus({ preventScroll: true });
    if (back === firstMore) deskStripInSight(regions, first);
    deskInSight(back);
  };
  // What the tab pins (the amp, the limiter), each taking one of the eight.
  const pins = deskPins(regions, tab);
  // The amp going from the frame with the focus in it (alone until now,
  // its tab not the one open): the focus to its tab, not the page's foot.
  const ampFocus = !pins.amp && !regions.amp.el.hidden && regions.amp.el.contains(document.activeElement);
  drawDeskAmp(regions, pins.amp, pins.whose);
  if (ampFocus) {
    const to = place && place.on ? regions.rackTabs.querySelector(`.desk-tab[data-tab="${CSS.escape(place.on)}"]`) : null;
    if (to) to.focus({ preventScroll: true });
  }
  drawDeskLimiter(regions, pins.limiter ? track : null);
  // On a phone the frame is as tall as the rig loaded needs, decided as it
  // loads and kept until another loads (`R.deskRackUnits`); its places are
  // what that leaves beside the pinned units, and past them it scrolls. The
  // laptop's, eight, as they were.
  const stacked = deskIsStacked();
  let places = pins.places;
  if (stacked) {
    const loaded = !!kept.model && kept.fresh && regions.rackUnitsRun !== kept.run;
    if (loaded) regions.rackUnitsRun = kept.run;
    const first = regions.rackUnits === undefined || regions.rackUnits === null;
    regions.rackUnits = R.deskRackUnits(loaded ? deskRackTotals(regions, kept.model) : [], first ? null : regions.rackUnits,
      loaded || first);
    places = Math.max(0, regions.rackUnits - (pins.amp ? 1 : 0) - (pins.limiter ? 1 : 0));
  } else {
    regions.rackUnits = null;
    regions.rackUnitsRun = null;
  }
  deskVar(regions.rackFrame, "--desk-units", stacked ? regions.rackUnits : 0);
  const all = regions.rackSlots;
  // A dial held (HELDSLOT, `R.deskRackHold`): every place stays as drawn
  // until it is let go (the dial's `stop` draws the page again then), and
  // then the chain as it is; a held plugin removed meanwhile is said.
  const heldSlot = all.find((slot) => slot.el.dataset.unit && dragging(slot.el)) || null;
  const held = R.deskRackHold(heldSlot ? heldSlot.el.dataset.unit : null, regions.rackHeld || null, liveBody());
  regions.rackHeld = held.was;
  if (held.gone) { state.notice = held.gone; setTimeout(render, 0); }  // the line is drawn before the rack
  if (held.hold) {
    for (const slot of all) if (slot.keys && slot.el.dataset.unit) drawDeskMore(slot, slot.el.dataset.unit);
    deskPanelDraw(regions, all, track);
    panelBack();
    deskPedalPop(regions, all);
    return;
  }
  const slots = R.deskRackSlots(track ? track.units : [], places);
  const count = R.deskRackCount(track ? track.units : [], places);
  deskText(regions.rackCount, count.label);
  regions.rackCount.title = count.title;
  while (all.length < slots.length) {
    const slot = { el: h("div", { class: "desk-unit", "data-slot": String(all.length) }) };
    all.push(slot);
    regions.rackFrame.insertBefore(slot.el, regions.limiter.el);
  }
  // The focus follows its plugin, by name, as the rack's rows are its
  // plugins' (`unitSlot`): a place is a position, and the plugin in it can
  // change (one removed or moved, here or elsewhere). A control rebuilt
  // under the focus is focused again on the same plugin's unit, wherever
  // that is now; on another plugin's, never: a key meant for one must not
  // switch or turn another. A plugin gone takes the focus with it.
  const active = document.activeElement;
  const from = active && regions.rackFrame.contains(active) ? active.closest(".desk-unit") : null;
  const keep = from && from.dataset.unit ? { unit: from.dataset.unit, focus: active.dataset.focus || null } : null;
  // A unit dragged, or dropped and its moves on their way: the places stay
  // as they are drawn (lifted, and the rest making room) until the chain is
  // what the drop asked for, so nothing is drawn halfway and shuffled.
  if (deskDragHolds(track)) {
    // The places stay, but each More says what it does now (Play pressed,
    // the panel opened or closed meanwhile): it hangs on no place.
    for (const slot of all) if (slot.keys && slot.el.dataset.unit) drawDeskMore(slot, slot.el.dataset.unit);
    deskPanelDraw(regions, all, track);
    panelBack();
    deskPedalPop(regions, all);
    return;
  }
  while (all.length > slots.length) {
    const slot = all.pop();
    slot.el.remove();
    state.unitUpdaters.delete(`desk ${all.length}`);
  }
  slots.forEach((unit, i) => deskUnitSlot(all[i], unit, i, track));
  if (keep && keep.focus && !active.isConnected) {
    const slot = all.find((s) => s.el.dataset.unit === keep.unit);
    const again = slot ? slot.el.querySelector(`[data-focus="${CSS.escape(keep.focus)}"]`) : null;
    if (again) again.focus({ preventScroll: true });
  }
  deskPanelDraw(regions, all, track);
  panelBack();
  deskPedalPop(regions, all);
}

// The pedal's popover: the old row's panel (`pedalPanelIn`, the same selects
// and calls), laid over the rack and anchored to the key that opened it, so
// nothing on the page moves for it. Under the unit, its right edge at the
// key's, so the lights stay in sight; above the unit where there is not
// room below. Held in Play, it closes, as the key is held.
function deskPedalPop(regions, all) {
  const pu = state.pedalUi;
  const pop = regions.rackPop;
  const slot = pu.open === null ? null : all.find((s) => s.keys && s.keys.target && s.keys.target.key === pu.open) || null;
  // A unit's popover whose unit is not in the rack now (another tab, the
  // unit removed) is closed, not left to come back.
  if (!slot && typeof pu.open === "string" && pu.open.startsWith("u\u0000")) pu.open = null;
  const held = R.playHeld(state.locked, "pedal");
  if (slot && held) pu.open = null;
  const t = slot && !held ? slot.keys.target : null;
  const board = pedalBoard();
  const open = !!t && pedalsShown(board);
  if (open) pedalPanelIn(regions.rackPopPanel, t, board, true);
  else patch(regions.rackPopPanel, "null", () => null);
  pop.hidden = !open;
  if (!open) return;
  const panelId = pedalPanelId(t.key);
  if (regions.rackPopPanel.id !== panelId) regions.rackPopPanel.id = panelId;
  const plate = regions.rackPlate.getBoundingClientRect();
  const key = slot.keys.pedal.getBoundingClientRect();
  const unit = slot.el.getBoundingClientRect();
  const left = plate.left + regions.rackPlate.clientLeft, top = plate.top + regions.rackPlate.clientTop;
  pop.style.right = `${left + regions.rackPlate.clientWidth - key.right}px`;
  const tall = pop.offsetHeight;
  const below = unit.bottom + DESK_POP_GAP + tall <= top + regions.rackPlate.clientHeight - DESK_POP_GAP;
  pop.style.top = `${(below ? unit.bottom + DESK_POP_GAP : unit.top - DESK_POP_GAP - tall) - top}px`;
  pop.dataset.side = below ? "below" : "above";
}
const DESK_POP_GAP = 4;

// One place of the rack: a unit, or a blank plate. Rebuilt only when what
// it holds changes (another plugin there, its dials chosen again as its
// profile arrives), never under a drag; its values and light are drawn in
// place by its updaters, its own list (`state.unitUpdaters`).
function deskUnitSlot(slot, unit, i, track) {
  const dials = unit ? R.deskDials(unit) : [];
  const key = unit ? JSON.stringify([unit.name, unit.uri, dials]) : "blank";
  if (state.keys.has(slot.el) && state.keys.get(slot.el) !== key && dragging(slot.el)) return;
  const rebuilt = patch(slot.el, key, () => {
    const outer = state.updaters;
    state.updaters = [];
    try {
      return unit ? deskUnitParts(slot, unit, dials) : [deskEar(), h("span", { class: "desk-blank-face", "aria-hidden": "true" },
        [0, 1, 2, 3, 4].map(() => h("span", { class: "desk-blank-slot" }))), deskEar()];
    } finally {
      state.unitUpdaters.set(`desk ${i}`, state.updaters);
      state.updaters = outer;
    }
  });
  if (rebuilt) {
    slot.el.classList.toggle("desk-blank", !unit);
    slot.el.dataset.unit = unit ? unit.name : "";
    if (unit) slot.el.setAttribute("aria-label", unit.name); else slot.el.removeAttribute("aria-label");
    slot.el.setAttribute("role", unit ? "group" : "presentation");
    if (!unit) delete slot.el.dataset.on;
  }
  if (!unit) slot.keys = null;
  // Its keys and ears, drawn in place every time: a neighbour moved or
  // added from elsewhere changes where it can go, and must not rebuild it.
  else if (slot.keys) drawDeskKeys(slot, unit, track, i);
  // And what it is (mono after a stereo plugin moved before it).
  if (unit && slot.mono) drawDeskLabel(slot, unit);
}

function deskUnitParts(slot, unit, dials) {
  const left = deskHandle(slot, "left"), right = deskHandle(slot, "right");
  const parts = [
    left,
    h("span", { class: "desk-unit-tape", style: `background:${swatch(unit)}`, "aria-hidden": "true" }),
    deskUnitLabel(slot, unit),
    h("div", { class: "desk-dials" }, dials.map((c) => deskDial(unit, c))),
    deskUnitKeys(slot, unit),
    deskLight(unit, slot),
    right,
  ];
  slot.keys.ears = [left, right];
  return parts;
}

// A unit's name, and under it a line of what it is: the plugin's own name
// (PLUGNAME, `R.deskPluginName`: the library's, which may come after the
// rack is drawn) and its mono mark (MONOMARK, `R.deskMono`), each in a
// place always there, drawn in place by `drawDeskLabel` as the library
// answers and the chain round it changes: never a rebuild.
function deskUnitLabel(slot, unit) {
  slot.plugin = h("span", { class: "desk-unit-plugin" });
  slot.mono = h("span", { class: "desk-unit-mono" });
  const el = h("span", { class: "desk-unit-label" },
    h("span", { class: "desk-unit-name", title: unit.name }, unit.name),
    h("span", { class: "desk-unit-sub" }, slot.plugin, slot.mono));
  drawDeskLabel(slot, unit);
  return el;
}

function drawDeskLabel(slot, unit) {
  const plugin = R.deskPluginName(unit, state.names);
  deskText(slot.plugin, plugin.text);
  if (slot.plugin.title !== plugin.title) slot.plugin.title = plugin.title;
  const mono = R.deskMono(unit.monoNote);
  deskText(slot.mono, mono.label);
  slot.mono.classList.toggle("mono-on", mono.shown);
  slot.mono.classList.toggle("mono-warn", mono.warn);
  // Shown, an image named by its title (a span's aria-label alone is not
  // read: the review of #316); hidden, nothing to a screen reader.
  if (mono.shown) {
    slot.mono.title = mono.title;
    slot.mono.setAttribute("role", "img");
    slot.mono.setAttribute("aria-label", mono.title);
    slot.mono.removeAttribute("aria-hidden");
  } else {
    slot.mono.removeAttribute("title");
    slot.mono.removeAttribute("role");
    slot.mono.removeAttribute("aria-label");
    slot.mono.setAttribute("aria-hidden", "true");
  }
}

// A unit's ear: its handle (the owner, 2 Dec 2026: "Drag should be on the
// ends of the pedals as they fit in the rack"). Pressed and dragged, the
// unit lifts and follows the pointer, and the others make room; dropped, it
// is moved there (`deskDrop`). The left one also takes the keyboard:
// ArrowUp and ArrowDown move it a place. A grip between its screws; its
// hit area reaches past it into the gap beside it (style.css), the same in
// Play and in Edit.
function deskHandle(slot, side) {
  const el = h("span", { class: `desk-ear desk-handle desk-handle-${side}`,
    ...(side === "left" ? { tabindex: 0, role: "button", "data-focus": "ear", "aria-keyshortcuts": "ArrowUp ArrowDown" }
      : { "aria-hidden": "true" }) },
  h("span", { class: "desk-screw" }), h("span", { class: "desk-grip", "aria-hidden": "true" }, h("span"), h("span"), h("span")),
  h("span", { class: "desk-screw" }));
  // On a phone a finger picks the unit up only once held on its handle
  // (`deskTouchHeld`): a swipe that starts there scrolls the rack. Held in
  // Play, only a tap or a hold says so.
  el.addEventListener("pointerdown", (event) => {
    if (!deskTouch(event)) { deskDragStart(slot, el, event); return; }
    deskTouchHeld(el, event, (e) => deskDragStart(slot, el, e), () => {
      const view = slot.keys && slot.keys.view ? slot.keys.view.ear : null;
      el.focus({ preventScroll: true });
      if (view && view.held) deskRefuse(view.held);
    });
  });
  el.addEventListener("touchmove", (event) => { if (deskDrag && deskDrag.ear === el) event.preventDefault(); }, { passive: false });
  el.addEventListener("pointermove", (event) => deskDragMove(event));
  el.addEventListener("pointerup", (event) => deskDragEnd(event));
  el.addEventListener("pointercancel", () => deskDragCancel());
  el.addEventListener("lostpointercapture", () => { if (deskDrag && deskDrag.phase === "drag") deskDragCancel(); });
  if (side === "left") el.addEventListener("keydown", (event) => deskEarKey(slot, event));
  return el;
}

// ArrowUp or ArrowDown on a unit's ear: a place that way, as a drop one
// place away; the focus follows the plugin (`renderDeskRack`). Held in Play;
// at a chain's end, nothing (the ear's title says why).
function deskEarKey(slot, event) {
  if (event.key === "Escape" && deskDrag) { event.preventDefault(); deskDragCancel(); return; }
  const direction = event.key === "ArrowUp" ? "up" : event.key === "ArrowDown" ? "down" : null;
  if (!direction) return;
  event.preventDefault();
  const ear = slot.keys && slot.keys.view ? slot.keys.view.ear : null;
  if (!ear || deskDrag) return;
  if (ear.held) { deskRefuse(ear.held); return; }
  if (!ear[direction]) return;
  deskMove(slot, slot.el.dataset.unit, direction);
}

// The drag (one at a time): `phase` "drag" while the pointer holds it,
// "sending" while its moves go, "settling" until the chain shows them.
let deskDrag = null;
const DESK_DRAG_START = 4;   // px the pointer goes before a press is a drag
const DESK_DRAG_SETTLE_MS = 3000;
// While a drop sends, the rack holds its places for as long as the run
// lasts, however many steps (the review of #300); this long without an
// answer to one step, the agent is taken as not answering, and the rack is
// let go and drawn as it is.
const DESK_DRAG_STEP_MS = 9000;
// The plugin a drop is moving, while its steps go (`deskDrop`), or null:
// the desk's Undo is held meanwhile (`R.deskUndoMoving`), so a press cannot
// fall between two steps of one run and take part of it back.
let deskDropping = null;

function deskDragStart(slot, ear, event) {
  if (event.pointerType === "mouse" && event.button !== 0) return;
  const view = slot.keys && slot.keys.view ? slot.keys.view.ear : null;
  if (!view) return;
  event.preventDefault();  // no text selected, no page scrolled by a finger
  const handle = slot.el.querySelector('[data-focus="ear"]');
  if (handle) handle.focus({ preventScroll: true });
  if (view.held) { deskRefuse(view.held); return; }
  if (deskDrag) return;
  const regions = state.regions;
  const all = regions.rackSlots;
  const from = all.indexOf(slot);
  const order = all.map((s) => s.el.dataset.unit || null).filter(Boolean);
  const pitch = all.length > 1 ? all[1].el.offsetTop - all[0].el.offsetTop : slot.el.offsetHeight;
  ear.setPointerCapture(event.pointerId);
  ear.dataset.dragging = String(event.pointerId);
  deskDrag = { phase: "drag", slot, ear, pointer: event.pointerId, name: slot.el.dataset.unit, from, to: from,
    order, count: order.length, pitch, startY: event.clientY, startScroll: regions.rackFrame.scrollTop,
    x: event.clientX, y: event.clientY, moved: false, frame: null, until: 0 };
}

function deskDragMove(event) {
  const d = deskDrag;
  if (!d || d.phase !== "drag" || event.pointerId !== d.pointer) return;
  d.x = event.clientX;
  d.y = event.clientY;
  if (!d.moved && Math.abs(d.y - d.startY) < DESK_DRAG_START) return;
  if (!d.moved) {
    d.moved = true;
    d.slot.el.classList.add("lifted");
    state.regions.rackFrame.classList.add("dragging");
    deskDragScrolling();
  }
  deskDragDraw();
}

// The lifted unit where the pointer has it (kept between the first place
// and the last plugin's), and the others making room for where it would land.
function deskDragDraw() {
  const d = deskDrag;
  const frame = state.regions.rackFrame;
  const dy = d.y - d.startY + (frame.scrollTop - d.startScroll);
  d.to = R.deskDropIndex(d.from, dy, d.pitch, d.count);
  const lift = Math.min((d.count - 1 - d.from) * d.pitch, Math.max(-d.from * d.pitch, dy));
  state.regions.rackSlots.forEach((s, i) => {
    const y = i === d.from ? lift : i < d.count ? R.deskMakeRoom(i, d.from, d.to, d.pitch) : 0;
    s.el.style.transform = y ? `translateY(${y}px)` : "";
  });
}

// Past eight, the pointer near the frame's top or bottom scrolls it, a
// little each frame, for as long as the drag lasts.
function deskDragScrolling() {
  const d = deskDrag;
  if (!d || d.phase !== "drag") return;
  const frame = state.regions.rackFrame;
  const box = frame.getBoundingClientRect();
  const by = R.deskDragScroll(d.y, box.top, box.bottom);
  if (by) {
    const was = frame.scrollTop;
    frame.scrollTop = was + by;
    if (frame.scrollTop !== was) deskDragDraw();
  }
  d.frame = requestAnimationFrame(deskDragScrolling);
}

// Let go: inside the frame, the plugin goes where it was dropped; outside
// it, nothing is sent.
function deskDragEnd(event) {
  const d = deskDrag;
  if (!d || d.phase !== "drag" || event.pointerId !== d.pointer) return;
  if (!d.moved) { deskDragCancel(); return; }
  const box = state.regions.rackFrame.getBoundingClientRect();
  const inside = event.clientX >= box.left && event.clientX <= box.right && event.clientY >= box.top && event.clientY <= box.bottom;
  if (!inside) { deskDragCancel(); return; }
  deskDrop(d);
}

// The drop: the old rack's move, a step at a time (POST /live/move has no
// "to"), stopping at the first refused, which marks the ear as a refused
// dial is. The agent keeps the run as one Undo step (history.py). The rack
// holds its places until the run ends, each step given DESK_DRAG_STEP_MS
// to answer; let go before it ends (a step not answered in time), the run
// stops after the step it is on, and that step's answer is still marked on
// the ear.
async function deskDrop(d) {
  d.phase = "sending";
  deskDragRelease(d);
  const steps = R.deskMoveSteps(d.from, d.to);
  if (!steps.count) { deskDragClear(); render(); return; }
  deskDropping = d.name;
  let answer = null;
  try {
    for (let n = 0; n < steps.count; n += 1) {
      d.until = Date.now() + DESK_DRAG_STEP_MS;
      clearTimeout(d.net);
      d.net = setTimeout(render, DESK_DRAG_STEP_MS + 50);
      if (n === 0) render();
      answer = await move({ name: d.name }, steps.direction);
      if (!answer || !answer.ok || deskDrag !== d) break;
    }
  } finally {
    clearTimeout(d.net);
    deskDropping = null;
  }
  deskKeyAnswer("ear", d.name, answer);
  if (deskDrag !== d) { render(); return; }
  if (!answer || !answer.ok) { deskDragClear(); render(); return; }
  d.phase = "settling";
  d.until = Date.now() + DESK_DRAG_SETTLE_MS;
  d.want = R.chainAfterDrop(d.order, d.from, d.to);
  setTimeout(render, DESK_DRAG_SETTLE_MS + 50);
  render();
}

function deskDragRelease(d) {
  cancelAnimationFrame(d.frame);
  delete d.ear.dataset.dragging;
  try { if (d.ear.hasPointerCapture(d.pointer)) d.ear.releasePointerCapture(d.pointer); } catch { /* gone with its unit */ }
}

// Escape, a drop outside the frame, or the pointer lost: everything back
// where it was, and nothing sent.
function deskDragCancel() {
  const d = deskDrag;
  if (!d || d.phase !== "drag") return;
  deskDragRelease(d);
  deskDragClear();
  render();
}

function deskDragClear() {
  if (!deskDrag) return;
  deskDrag = null;
  const regions = state.regions;
  if (!regions || !regions.rackSlots) return;
  for (const s of regions.rackSlots) { s.el.style.transform = ""; s.el.classList.remove("lifted"); }
  if (regions.rackFrame) regions.rackFrame.classList.remove("dragging");
}

// Whether the places stay as the drag drew them this render. While the
// pointer holds a unit, yes, unless the chain changed under it from
// elsewhere (the drag is let go: its places would be wrong). Once dropped,
// until the chain is the one the drop asked for, or a while has passed.
function deskDragHolds(track) {
  const d = deskDrag;
  if (!d) return false;
  const now = track ? track.units.map((u) => u.name) : [];
  const same = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);
  if (d.phase === "drag") {
    if (same(now, d.order)) return true;
    deskDragRelease(d);
    deskDragClear();
    return false;
  }
  if (d.phase === "sending" && Date.now() < d.until) return true;
  if (d.phase === "settling" && !same(now, d.want) && Date.now() < d.until) return true;
  deskDragClear();
  return false;
}

// Escape lets a drag go, wherever the focus is.
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape" || !deskDrag || deskDrag.phase !== "drag" || event.defaultPrevented) return;
  event.preventDefault();
  deskDragCancel();
});

// A rig dragged into a setlist (SETLISTDRAG, the old drawer's drag into the
// song list): the Setlists tab's Add, the rig chosen, taken by the desk's
// drag rules: a press is a drag once it has gone DESK_DRAG_START px (on a
// phone, once held still a moment, `deskTouchHeld`, so a swipe scrolls);
// held in Play, as Add is (a press says why, and no drag starts); while it
// is held, the gap it would land in is drawn over the songs
// (`R.deskSongGap`), the panel scrolling near its edges
// (`R.deskDragScroll`); let go over the songs, it is added there, one Undo
// step (`setlistApply`, as Add); let go elsewhere, or Escape, nothing is
// sent. A press let go unmoved is Add, at the place chosen.
let deskSongDrag = null;
// The click that ends a drag, or follows one Escape let go, is not an Add.
// Set as the drag ends; cleared by the next press, so a click that never
// came (a finger's drag sends none) does not eat the next tap's, and by
// the next Enter or Space; a key's click is never eaten
// (`R.deskSongDragEats`, the re-review of #316).
let deskSongDragAte = false;

function deskSongDragBind(s, key) {
  key.addEventListener("pointerdown", (event) => {
    deskSongDragAte = false;
    if (event.pointerType === "mouse" && event.button !== 0) return;
    if (deskSongDrag || deskDrag) return;
    if (deskTouch(event)) { deskTouchHeld(key, event, (e) => deskSongDragStart(s, key, e, true)); return; }
    deskSongDragStart(s, key, event, false);
  });
  key.addEventListener("pointermove", (event) => {
    const d = deskSongDrag;
    if (!d || event.pointerId !== d.pointer) return;
    d.x = event.clientX;
    d.y = event.clientY;
    if (!d.moved && Math.hypot(d.x - d.x0, d.y - d.y0) < DESK_DRAG_START) return;
    if (!d.moved) deskSongDragLift(d);
    deskSongDragDraw(d);
  });
  key.addEventListener("pointerup", (event) => {
    const d = deskSongDrag;
    if (!d || event.pointerId !== d.pointer) return;
    if (!d.moved) { deskSongDragClear(); return; }   // a press: Add, by its click
    deskSongDragAte = true;
    const at = d.over ? d.gap : null;
    deskSongDragClear();
    if (at !== null) setlistApply({ op: "add", rig: d.rig, at }, d.open);
    else render();
  });
  key.addEventListener("pointercancel", () => deskSongDragClear());
  key.addEventListener("lostpointercapture", () => { if (deskSongDrag && deskSongDrag.key === key) deskSongDragClear(); });
  key.addEventListener("touchmove", (event) => { if (deskSongDrag && deskSongDrag.moved) event.preventDefault(); }, { passive: false });
  key.addEventListener("click", (event) => {
    if (!R.deskSongDragEats(deskSongDragAte, event.detail)) return;
    deskSongDragAte = false;
    event.stopImmediatePropagation();
    event.preventDefault();
  }, true);
}

// Taken only where Add would act now: a rig chosen, a setlist open, in
// Edit, nothing else being written (its view, `R.deskSetlistKeys`).
function deskSongDragStart(s, key, event, held) {
  const got = state.regions && state.regions.libViews ? state.regions.libViews.get("s:add") : null;
  const open = openSetlist();
  const rig = state.deskLib.addRig;
  const gate = R.deskSongDragGate(got ? got.view : null, { open, rig });
  if (!gate.ok) {
    if (held && gate.say) deskRefuse(gate.say);   // held on a phone: said as a press is
    return;
  }
  try { key.setPointerCapture(event.pointerId); } catch { /* a synthetic pointer */ }
  deskSongDrag = { s, key, pointer: event.pointerId, rig, open, x0: event.clientX, y0: event.clientY,
    x: event.clientX, y: event.clientY, moved: false, over: false, gap: 0, frame: null };
  if (held) { deskSongDragLift(deskSongDrag); deskSongDragDraw(deskSongDrag); }
}

function deskSongDragLift(d) {
  d.moved = true;
  d.key.classList.add("lifted");
  d.s.songs.classList.add("dragging");
  deskSongDragScrolling();
}

// The gap under the pointer, over the songs; none elsewhere.
function deskSongDragDraw(d) {
  const songs = d.s.songs;
  const section = songs.closest(".desk-lib-section");
  const rows = [...songs.children].filter((el) => el.matches(".desk-lib-song"));
  const box = section.getBoundingClientRect();
  const first = rows.length ? rows[0].getBoundingClientRect() : songs.getBoundingClientRect();
  const row = rows.length ? first.height : 0;
  const pitch = rows.length > 1 ? rows[1].getBoundingClientRect().top - first.top : row + 8;
  // Over the Songs section, and the space under its last song.
  d.over = R.deskSongOver(d.x, d.y, box, pitch, row);
  if (!d.over) { d.s.gap.hidden = true; return; }
  d.gap = R.deskSongGap(d.y, first.top, pitch, row, rows.length);
  const says = R.deskSongGapSays(d.gap, d.rig, d.open.name);
  const line = d.s.gap.firstChild;
  deskText(line, says.label);
  d.s.gap.title = says.title;
  // Centred on the space between two songs (before the first, after the last).
  const y = first.top - box.top + d.gap * pitch - (pitch - row) / 2;
  d.s.gap.style.top = `${Math.round(rows.length ? y : first.top - box.top)}px`;
  d.s.gap.hidden = false;
}

// Near the panel's top or bottom, it scrolls, a little each frame.
function deskSongDragScrolling() {
  const d = deskSongDrag;
  if (!d || !d.moved) return;
  const frame = d.s.songs.closest(".desk-panel-scroll");
  if (frame) {
    const box = frame.getBoundingClientRect();
    const by = R.deskDragScroll(d.y, box.top, box.bottom);
    if (by) {
      const was = frame.scrollTop;
      frame.scrollTop = was + by;
      if (frame.scrollTop !== was) deskSongDragDraw(d);
    }
  }
  d.frame = requestAnimationFrame(deskSongDragScrolling);
}

function deskSongDragClear() {
  const d = deskSongDrag;
  if (!d) return;
  deskSongDrag = null;
  cancelAnimationFrame(d.frame);
  try { if (d.key.hasPointerCapture(d.pointer)) d.key.releasePointerCapture(d.pointer); } catch { /* gone */ }
  d.key.classList.remove("lifted");
  d.s.songs.classList.remove("dragging");
  d.s.gap.hidden = true;
}

// A key that clicks clears it, as a press does: the click it would have
// eaten was never coming, and a key's own click is Add.
document.addEventListener("keydown", (event) => {
  if (R.DESK_SONG_DRAG_KEYS.includes(event.key)) deskSongDragAte = false;
}, true);
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape" || !deskSongDrag || !deskSongDrag.moved || event.defaultPrevented) return;
  event.preventDefault();
  deskSongDragClear();
  // Let go after, over Add, it is still no Add (the review of #316).
  deskSongDragAte = true;
  render();
});

// A dial: a knob's gestures and calls (`bindGestures`; `parameterIo` or
// `mixIo`), drawn as the mock-up's dial with a pointer, its value over its
// name beside it, as tall as the dial and centred on it (#280.6). What Play
// does with a dial is the rule's (`R.playHeld`): live, today. In the panel
// (`typed`), its value is the knob's text field, a value typed into it sent
// as the knob's is (`valueField`, `typedInto`); and a control that cannot
// be set (read-only, or not on the running plugin) is drawn, faded, and
// takes nothing, as the knob does. What the knob says under it (read-only,
// not in the profile, off Mix's curve, refused) is in the pair's title.
function deskDial(unit, ctrl, { typed = false, io: given = null, format = null, shown = null } = {}) {
  // The amp's levels (`deskAmpDial`) bring their own call and words.
  const key = given ? given.key : ctrl.kind === "mix" ? `m\u0000${unit.name}\u0000${ctrl.name}` : `p\u0000${unit.name}\u0000${ctrl.name}`;
  const io = given || (ctrl.kind === "mix" ? mixIo(unit, ctrl) : parameterIo(unit, ctrl));
  const inert = ctrl.readOnly || ctrl.missing;
  const pointer = h("span", { class: "desk-dial-pointer", "aria-hidden": "true" });
  const dial = h("span", { class: "desk-dial", role: "slider", tabindex: inert ? -1 : 0, "data-focus": `dial ${ctrl.name}`,
    "aria-label": `${unit.name} ${ctrl.label}`, "aria-valuemin": 0, "aria-valuemax": 100, "aria-readonly": inert ? "true" : null },
  deskDialTicks(), h("span", { class: "desk-dial-face", "aria-hidden": "true" }), pointer);
  let current = null;
  let readNotes = [];
  const set = (v) => {
    const held = R.playHeld(state.locked, "dial");
    if (held) { deskRefuse(held); return; }
    // Its plugin removed elsewhere (a dial held through it, HELDSLOT):
    // nothing is sent, and the dial stays as it was.
    if (!given && !R.processorOnRig(liveBody(), unit.name)) return;
    v = Math.min(1, Math.max(0, v));
    io.send(v);
    readNotes = [];
    draw(v);
  };
  const field = typed ? valueField(`${unit.name} ${ctrl.label} value`, typedInto(ctrl, set, format || undefined), `desk-${unit.name}-${ctrl.name}`) : null;
  if (field) {
    field.input.dataset.focus = `field ${ctrl.name}`;
    field.input.classList.add("desk-dial-value");
    if (inert) field.input.readOnly = true;
  }
  const value = field ? field.input : h("span", { class: "desk-dial-value" });
  // The name as the unit has room for it (`shown`: the amp's "Output"),
  // all of it in the pair's title.
  const name = h("span", { class: "desk-dial-name" }, shown || ctrl.label);
  const el = h("div", { class: `desk-dial-pair${inert ? " inert" : ""}`, "data-control": key }, dial,
    h("span", { class: "desk-dial-text" }, value, name));
  const draw = (v) => {
    current = v;
    const p = v === null ? 0 : R.positionOf(ctrl, v);
    pointer.style.transform = `rotate(${R.deskDialAngle(p)}deg)`;
    const text = format ? format(v) : R.formatValue(ctrl, v);
    // On a unit, the number without its unit, so it fits; in full in the
    // pair's title, to a screen reader, and in the panel's typed field.
    const words = R.deskDialText(text);
    if (field) field.show(words.full);
    else if (value.textContent !== words.short) value.textContent = words.short;
    dial.setAttribute("aria-valuenow", Math.round(p * 100));
    dial.setAttribute("aria-valuetext", words.full);
    const failed = io.failed();
    el.classList.toggle("failed", !!failed);
    const said = [ctrl.missing ? "not on the running plugin" : ctrl.readOnly ? "read-only" : null, ...ctrl.notes, ...readNotes];
    el.title = [`${ctrl.label}: ${text}`, ctrl.description, ...said.filter(Boolean), failed || null]
      .filter(Boolean).join("\n");
  };
  if (!inert) bindGestures(dial, ctrl, () => current, set, { field, across: deskIsStacked });
  state.updaters.push((ctx) => {
    if (!given && !R.processorOnRig(ctx.live, unit.name)) return;  // gone: left as it was drawn
    const read = io.read(ctx);
    readNotes = read.notes;
    draw(read.v);
  });
  return el;
}

// The marks round a dial (`R.deskDialTicks`), in the ring between its face
// and the edge of its box: eleven, the long ones at 0, 50 and 100 %. Each
// a stroke out from the face along the pointer's angle for that place.
const DESK_TICK_FROM = 14.5, DESK_TICK_SHORT = 16.3, DESK_TICK_LONG = 17.6;
function deskDialTicks() {
  const at = (r, deg) => {
    const a = (deg * Math.PI) / 180;
    return `${(r * Math.sin(a)).toFixed(2)} ${(-r * Math.cos(a)).toFixed(2)}`;
  };
  return h("svg", { class: "desk-dial-ticks", width: 36, height: 36, viewBox: "-18 -18 36 36", "aria-hidden": "true" },
    R.deskDialTicks().map((t) => h("path", { class: `desk-tick${t.long ? " desk-tick-long" : ""}`, "data-angle": t.angle,
      d: `M${at(DESK_TICK_FROM, t.angle)}L${at(t.long ? DESK_TICK_LONG : DESK_TICK_SHORT, t.angle)}` })));
}

// The unit's light (#280.1): the bypass button's call, on the mock-up's
// round key at the unit's far right. Lit, the plugin is on; dark, off, and
// the unit's name and dials fade. The panel's head has one too (no `slot`).
function deskLight(unit, slot = null) {
  const key = `b\u0000${unit.name}`;
  const el = h("button", { type: "button", class: "desk-light", "data-focus": "light" },
    h("span", { class: "desk-light-led", "aria-hidden": "true" }));
  let current = null;
  el.addEventListener("click", () => {
    const held = R.playHeld(state.locked, "bypass");
    if (held) { deskRefuse(held); return; }
    if (current === null) return; // unknown: which way would be a guess
    sender.change(key, !current, (x) => ({ path: "/live/bypass", json: { processor: unit.name, bypassed: x } }));
    render();
  });
  state.updaters.push((ctx) => {
    const live = ctx.live.processors[unit.name];
    current = sender.displayed(key, live ? live.bypassed ?? null : null, ctx.seq);
    const view = R.deskLight(unit.name, current);
    el.disabled = !view.known;
    el.classList.toggle("on", view.on);
    el.classList.toggle("failed", state.failed.has(key));
    el.setAttribute("aria-pressed", String(view.on));
    el.setAttribute("aria-label", view.label);
    el.title = state.failed.has(key) ? `${view.title}\n${failedSaid(key)}` : view.title;
    if (slot) slot.el.dataset.on = String(view.on || !view.known);
  });
  return el;
}

// The unit's keys (#280.2, #280.3, #280.4): More, which opens the panel
// with all of the plugin's controls (`deskMorePress`), in the room the Move
// keys had, so nothing else moved for it; Remove, on every unit, on or
// off; the pedal, a round key in the light's family, beside it. Moving is
// the ears' (`deskHandle`). Built with the unit; how each reads is drawn in
// place (`drawDeskKeys`, from `R.deskUnitKeys` and `R.deskMoreKey`). Each
// press is the old row's own (`removeUnit`, `pedalToggle`), asked of the
// Play rule first: a held press stays where it is and the line says "Edit
// first".
function deskUnitKeys(slot, unit) {
  const name = unit.name;
  const press = (which, run) => () => {
    const k = slot.keys && slot.keys.view ? slot.keys.view[which] : null;
    if (!k) return;
    if (k.held) { deskRefuse(k.held); return; }
    if (k.off || k.busy) return;
    run();
  };
  const more = deskKey("desk-more", R.DESK_MORE_WORDS, { "data-focus": "more", "aria-controls": "desk-panel",
    onclick: () => deskMorePress(name) });
  const remove = h("button", { type: "button", class: "desk-unit-key desk-round desk-remove", "data-focus": "remove",
    onclick: press("remove", () => deskRemove(slot, name)) },
  h("svg", { width: 14, height: 14, viewBox: "0 0 16 16", "aria-hidden": "true", class: "desk-key-icon" },
    h("path", { d: "M3 3l10 10M13 3L3 13" })));
  const pedal = h("button", { type: "button", class: "desk-unit-key desk-round desk-pedal", "data-focus": "pedal",
    // Its popover open and the focus gone from the key to anything but the
    // popover: it closes, as it does when the focus leaves the popover.
    onfocusout: (event) => {
      const t = slot.keys && slot.keys.target;
      const to = event.relatedTarget;
      if (!t || state.pedalUi.open !== t.key || !to || state.regions.rackPop.contains(to)) return;
      deskPopClose(false);
    },
    onclick: press("pedal", () => {
      const t = slot.keys.target;
      const opening = state.pedalUi.open !== t.key;
      pedalToggle(t.key, !opening);
      if (opening) {
        const first = state.regions.rackPop.querySelector("select:not(:disabled), button:not(:disabled)");
        if (first) first.focus({ preventScroll: true });
      }
    }) },
  // A gear (the owner's, 2 Dec 2026), in the light's way: grey while no
  // control is on the plugin, lit in the light's colour, with its glow,
  // while one is.
  gearIcon());
  slot.keys = { more, remove, pedal, ears: [], view: null, target: null };
  return h("span", { class: "desk-unit-keys" }, more, remove, pedal);
}

// A gear: eight teeth round a ring, and its hub, in the keys' 2 px stroke.
function gearIcon() {
  const at = (r, deg) => {
    const a = (deg * Math.PI) / 180;
    return `${(9 + r * Math.cos(a)).toFixed(2)} ${(9 + r * Math.sin(a)).toFixed(2)}`;
  };
  const points = [];
  for (let i = 0; i < 8; i += 1) {
    const a = i * 45;
    points.push(at(5.6, a - 15), at(7.8, a - 8), at(7.8, a + 8), at(5.6, a + 15));
  }
  return h("svg", { width: 18, height: 18, viewBox: "0 0 18 18", "aria-hidden": "true", class: "desk-key-icon desk-gear" },
    h("path", { d: `M${points.join("L")}Z` }), h("circle", { cx: 9, cy: 9, r: 2.2 }));
}

// How the unit's keys read now (`R.deskUnitKeys`): held in Play, at a
// chain's end, removing, the pedal lit or not, and a refusal, marked
// `failed` with "Refused: " and the agent's reason in the title, as a dial
// is, or "Not confirmed: " where it may have landed (`R.failedLine`), until
// the next press of that key goes through.
function drawDeskKeys(slot, unit, track, index) {
  const keys = slot.keys;
  const t = unitPedalTarget(track, unit);
  const board = pedalBoard();
  const shown = pedalsShown(board);
  const pu = state.pedalUi;
  const view = R.deskUnitKeys(track, index, { locked: state.locked, removing: !!removingNow(unit.name).pending,
    removable: R.removable(unit), pedal: { shown, on: shown ? pedalOnTarget(board, t) : [] } });
  keys.view = view;
  keys.target = t;
  // The key's title line for its last press that failed, or null.
  const refused = (which) => {
    if (which === "pedal") {
      const r = pu.refused && pu.refused.key === t.key ? pu.refused : null;
      return r ? R.failedLine(r.uncertain ? r.raw : r.reason, !!r.uncertain) : null;
    }
    const failed = deskKeyFailed.get(`${which}\u0000${unit.name}`);
    return failed && failed.run === runKey() ? R.failedLine(failed.reason, failed.uncertain) : null;
  };
  for (const which of ["remove", "pedal"]) {
    const el = keys[which], k = view[which];
    const why = refused(which);
    deskHold(el, k.held);
    if (!k.held && (k.off || k.busy)) el.setAttribute("aria-disabled", "true");
    el.classList.toggle("end", !k.held && !!k.off);
    el.classList.toggle("failed", !!why);
    el.setAttribute("aria-label", k.label);
    el.title = why ? `${k.title}\n${why}` : k.title;
  }
  const why = refused("ear");
  for (const ear of keys.ears) {
    deskHold(ear, view.ear.held);
    if (ear.dataset.focus) ear.setAttribute("aria-label", view.ear.label);
    ear.classList.toggle("failed", !!why);
    ear.title = why ? `${view.ear.title}\n${why}` : view.ear.title;
  }
  drawDeskMore(slot, unit.name);
  const open = pu.open === t.key && !view.pedal.held && !view.pedal.off;
  keys.pedal.classList.toggle("lit", view.pedal.lit);
  keys.pedal.dataset.pedal = t.key;
  keys.pedal.setAttribute("aria-expanded", String(open));
  keys.pedal.setAttribute("aria-controls", pedalPanelId(t.key));
}

// A unit's More: its words, and whether it is held or its panel open.
function drawDeskMore(slot, name) {
  const el = slot.keys.more;
  const more = R.deskMoreKey(name, { locked: state.locked, open: R.deskPanelShows(state.deskPanel.open, "plugin", name) });
  deskHold(el, more.held);
  el.classList.toggle("open", more.open);
  el.setAttribute("aria-expanded", String(more.open));
  el.setAttribute("aria-label", more.aria);
  el.title = more.title;
}

// A key's refusal by the agent, by the key and its plugin, for this run.
const deskKeyFailed = new Map();
function deskKeyAnswer(which, name, answer) {
  if (!answer) return;
  const key = `${which}\u0000${name}`;
  if (answer.ok) deskKeyFailed.delete(key);
  else deskKeyFailed.set(key, { reason: answer.reason, uncertain: R.writeUncertain(answer), run: runKey() });
  render();
}

async function deskMove(slot, name, direction) {
  deskKeyAnswer("ear", name, await move({ name }, direction));
}

async function deskRemove(slot, name) {
  deskKeyAnswer("remove", name, await removeUnit(name));
}

function deskText(el, text) {
  if (el.textContent !== text) el.textContent = text;
}

// Undo on the desk: the rack's, and where the agent held a press for an
// answer the key asks itself (`R.deskUndo`), so a second press answers yes.
// In Play, a step Play holds is not sent: the line says so (`deskRefuse`).
function deskUndoPress() {
  if (deskDropping) return;
  const ask = state.undo.ask;
  const held = state.undo.pending || ask ? null : R.deskUndoHeld(state.undo.answer, state.locked);
  if (held) { deskRefuse(held); return; }
  if (!ask) { undo({}, null, { held: (answer) => R.deskUndoHeld(answer, state.locked) }); return; }
  // The step held, by its number: if the agent has moved on since, it
  // refuses `changed`, never undoing another step in its place.
  undo({ ...ask.opts, ...(ask.what === "drop" ? { discard: true } : { restart: true }) },
    Number.isInteger(ask.seq) ? { seq: ask.seq } : null);
}

// The held Undo's timer, stopped: on leaving the desk, so the rack's own
// question for the same step ("Drop changes?") is not answered from here.
function deskAskStop() {
  clearTimeout(deskAskTimer);
  deskAskTimer = null;
}

// A press Play holds (R.playHeld's `{text, title}`), said on the message
// line for R.NOTICE_MS: two words there, the why in its title. Each press a
// new saying, timed afresh. Gone once Edit is on, as the lock's refusals go,
// and when the screen changes: it was about a press on this one.
let deskHeldSaid = null, deskHeldTimer = null;
// A press on a left-column key held: said on the line, unless it is held
// because the agent is busy ("Waiting"), which the line says already
// ("Busy…", over anything said) and a refusal would only repeat after.
function deskHeldPress(held) {
  if (held.text !== "Waiting") deskRefuse(held);
}

function deskRefuse(held) {
  deskHeldSaid = { ...held };
  clearTimeout(deskHeldTimer);
  deskHeldTimer = setTimeout(() => { deskHeldTimer = null; deskHeldSaid = null; render(); }, R.NOTICE_MS);
  render();
}
function deskHeldForget() {
  clearTimeout(deskHeldTimer);
  deskHeldTimer = null;
  deskHeldSaid = null;
}

// A control Play holds, drawn where it is, unlit (`held`, R.playHeld's or
// null): pressable, so a press can be told why on the line, but marked
// aria-disabled, faded, and its title the why.
function deskHold(el, held) {
  el.classList.toggle("held", !!held);
  if (held) el.setAttribute("aria-disabled", "true");
  else el.removeAttribute("aria-disabled");
}

// ---------------------------------------------------------------- the desk's amp and limiter
// The plan's pull request 12, its first part (the rack side). The amp,
// where the running rig has one (`R.deskHasAmp`), is a unit pinned at the
// head of the chain it plays in front of: the old rack's own tab for its
// card (`placeAmp`, decided once a run and kept by the page), so both
// screens put it in the same place. The master's limiter (#137) is a unit
// pinned at the foot of Master. Each is built once with the rack, in its
// place in the frame (the amp before the chain's places, the limiter after
// them), shown on its tab and hidden on the others, and each takes one of
// the eight places (`R.deskRackPins`): the chain beside it has seven in
// sight and scrolls past them, and the frame never grows. Only their
// words, lights and the amp's dials change.
//
// The amp's dials are its levels, the old card's faders, through the old
// fader's call and key (`R.ampParameterCall`, "a" and the parameter: so a
// refusal is marked as the old card marks it); live in Play, as the lock
// left them. Its More opens the panel on the amp (`deskAmpDraw`): the
// model and what the old card says of it, every level with its value to
// type, Quality shown, and the model picker with Load, which makes the old
// picker's call (`changeAmpModel`) and asks on its own key. Its light, and
// the limiter's, only show: there is no switch for either, and none is
// invented. Neither has ears that move it, nor a Remove: what puts them
// there is the rig. For a rig with no amp, what the old card offered (Amp
// on, Add amp) is in the panel of the channel the amp would play in front
// of (`deskAmpOfferDraw`).

// The old card's swatch, the amp's tape on the desk too.
const AMP_SWATCH = SWATCHES[SWATCHES.length - 1];
// The amp's unit before GET /amp has said anything this page can show.
const DESK_AMP_READING = { state: "reading", kind: "Amp", name: "Reading", title: "Reading the amp…", dials: [],
  light: { on: false, label: "Amp: reading", title: "Reading the amp…" } };

// A light that only shows: the unit light's look, not a key.
function deskShownLight() {
  return h("span", { class: "desk-light desk-light-shown", role: "img" }, h("span", { class: "desk-light-led", "aria-hidden": "true" }));
}
function drawShownLight(el, view) {
  el.classList.toggle("on", !!view.on);
  el.setAttribute("aria-label", view.label);
  el.title = view.title;
}

// A pinned unit's parts: its tape, its name over a word of what it is, and
// its light. The name is cut, its title all of it.
function deskPinnedParts(cls, kind) {
  const p = {};
  p.tape = h("span", { class: "desk-unit-tape", "aria-hidden": "true" });
  p.kind = h("span", { class: "desk-pinned-kind" }, kind);
  p.name = h("span", { class: "desk-pinned-name" });
  p.label = h("span", { class: "desk-pinned-label" }, p.kind, p.name);
  p.light = deskShownLight();
  p.el = h("div", { class: `desk-pinned ${cls}`, role: "group", hidden: true });
  return p;
}

// The amp's unit: the ears (screws, no grip: it does not move), its tape,
// "Amp" over the model's name, its dials in the three places, More where
// every unit's is (the places of Remove and the pedal kept empty, so More
// and the light line up with every unit's), and its light.
function deskAmpParts() {
  const a = deskPinnedParts("desk-amp-unit", "Amp");
  a.el.dataset.pinned = "amp";
  a.tape.style.background = AMP_SWATCH;
  a.dials = h("div", { class: "desk-dials" });
  a.more = deskKey("desk-amp-more", R.DESK_MORE_WORDS, { "data-focus": "more", "aria-controls": "desk-panel",
    onclick: () => deskMorePress(R.DESK_AMP, "amp") });
  const gap = () => h("span", { class: "desk-key-gap", "aria-hidden": "true" });
  a.el.append(deskEar(), a.tape, a.label, a.dials, h("span", { class: "desk-unit-keys" }, a.more, gap(), gap()), a.light, deskEar());
  a.last = null;
  return a;
}

// The limiter's unit: the old Master tab's read-only line, cut, all of it
// in its title, where a unit's dials are; nothing to press.
function deskLimiterParts() {
  const l = deskPinnedParts("desk-limiter-unit", "Master");
  l.el.dataset.pinned = "limiter";
  l.tape.classList.add("desk-limiter-tape");
  l.line = h("span", { class: "desk-pinned-line" });
  l.name.textContent = "Limiter";
  l.label.title = "Limiter";
  l.el.append(deskEar(), l.tape, l.label, h("div", { class: "desk-pinned-face" }, l.line),
    h("span", { class: "desk-unit-keys", "aria-hidden": "true" }), l.light, deskEar());
  l.last = null;
  return l;
}

// Where the amp is pinned, for the chain of run `run` whose tabs are
// `tabs`: `{run, on, waiting, has}`, `has` whether the rig has an amp (from
// /health), `on` its tab and `waiting` while that is still to be decided.
// Decided as the old rack decides it (`placeAmp`: the run's roles, else its
// file, a bounded while, once a run in `state.ampPlace`), but from /health's
// word that the rig has an amp, not from GET /amp: a busy agent (the card
// hidden) leaves the tab to be decided, never the first channel for want of
// the card. Kept by run (`regions.ampKept`, the last few), so what is
// decided for a new run never stands for the chain still drawn of the last:
// while the agent does not answer, or /health names another run than the
// chain drawn, what was decided for that chain's run stays, as the chain
// does.
const DESK_AMP_RUNS = 4;
function deskAmpPlace(regions, tabs, run) {
  const kept = regions.ampKept;
  const was = kept.get(run) || null;
  const known = !!(state.health && state.health.ok);
  if (!known || run !== runKey()) return was || { run, on: null, waiting: false, has: false, own: [] };
  const has = R.deskHasAmp(state.health);
  const own = R.deskChannelAmps(state.health);
  const decided = state.ampPlace && state.ampPlace.run === run ? state.ampPlace.on : null;
  let on = decided !== null && tabs.some((t) => t.id === decided) ? decided : null;
  let waiting = false;
  if (on === null && has) {
    const parts = { modelRun: run, ampOn: null, ampWaiting: false };
    placeAmp(parts, tabs, state.health.body.rig || {}, { state: "up" });
    on = parts.ampOn;
    waiting = parts.ampWaiting;
  }
  const place = { run, on, waiting, has, own };
  kept.delete(run);
  kept.set(run, place);
  while (kept.size > DESK_AMP_RUNS) kept.delete(kept.keys().next().value);
  return place;
}

// What the rack's open `tab` pins (`R.deskRackPins`), for the chain drawn,
// and `whose` amp the pinned unit is: a channel's own (ADR-0003,
// `R.deskAmpWhose`), else null, the shared amp.
function deskPins(regions, tab) {
  if (regions.ampAlone) return { ...R.deskRackPins(null, { alone: true }), whose: null };
  const kept = regions.rackKept;
  if (!kept.model || !tab) return { ...R.deskRackPins(null), whose: null };
  const place = deskAmpPlace(regions, R.rackTabs(kept.model), kept.run);
  return { ...R.deskRackPins(tab, { ampOn: place.on, amp: place.has, own: place.own }), whose: R.deskAmpWhose(tab, place.own) };
}

// The amp's card as the desk reads it: the old card's view, with no lock
// in it (Play is the rule's: `R.playHeld`). `whose`: a channel's own amp
// (GET /channels/<whose>/amp), else the shared amp's (GET /amp).
function deskAmpCard(whose = null) {
  if (!whose) return R.ampCard(state.amp, state.ampModels, { pending: state.ampPending });
  const p = state.channelAmpPending;
  return R.ampCard(state.channelAmps[whose] || null, state.ampModels,
    { pending: p && p.channel === whose ? p.model : null, channel: whose });
}

// The keys the amp's dials' updaters are kept under: its unit's and its panel's.
const DESK_AMP_UPDATERS = ["desk amp", "desk amp panel"];

// The amp's unit drawn, or hidden off its tab. While GET /amp says nothing
// it can show (the agent busy), what it last showed stays. Its dials are
// rebuilt only when the levels on them change (another model's, Carla
// down), never under a drag.
// `whose`: a channel's own amp (ADR-0003), else null, the shared amp; what
// the unit last showed is another amp's once that changes, so it is not
// kept over.
function drawDeskAmp(regions, show, whose = null) {
  const a = regions.amp;
  if (a.el.hidden !== !show) a.el.hidden = !show;
  if (!show) return;
  if (a.whose !== whose) { a.whose = whose; a.last = null; }
  regions.ampWhose = whose;
  const view = R.deskAmpUnit(deskAmpCard(whose)) || a.last || DESK_AMP_READING;
  a.last = view;
  deskText(a.name, view.name);
  if (a.label.title !== view.title) a.label.title = view.title;
  a.el.setAttribute("aria-label", view.aria || `Amp: ${view.name}`);
  a.el.dataset.state = view.state;
  a.el.dataset.on = String(view.light.on);
  if (whose) a.el.dataset.channel = whose;
  else delete a.el.dataset.channel;
  const key = JSON.stringify([whose, view.dials]);
  if (!(state.keys.has(a.dials) && state.keys.get(a.dials) !== key && dragging(a.dials))) {
    patch(a.dials, key, () => deskUpdaters("desk amp", () => view.dials.map((f) => deskAmpDial(f, false, whose))));
  }
  drawShownLight(a.light, view.light);
  const more = R.deskAmpMore({ locked: state.locked, open: R.deskPanelShows(state.deskPanel.open, "amp", R.DESK_AMP),
    alone: !!regions.ampAlone, channel: whose });
  deskHold(a.more, more.held);
  if (more.off) a.more.setAttribute("aria-disabled", "true");
  a.more.classList.toggle("open", more.open);
  a.more.setAttribute("aria-expanded", String(more.open));
  a.more.setAttribute("aria-label", more.aria);
  a.more.title = more.title;
}

// The limiter's unit on Master (`track`, the master's chain), or hidden.
// Read from the chain as last read for this run, as the units are.
function drawDeskLimiter(regions, track) {
  const l = regions.limiter;
  const view = track ? (regions.rackKept.fresh || !l.last ? R.deskLimiter(track, liveBody()) : l.last) : null;
  if (l.el.hidden !== !view) l.el.hidden = !view;
  if (!view) return;
  l.last = view;
  deskText(l.line, view.line);
  if (l.line.title !== view.title) l.line.title = view.title;
  l.line.classList.toggle("warn", view.warn);
  l.el.setAttribute("aria-label", view.label);
  l.el.dataset.on = String(view.on);
  drawShownLight(l.light, { on: view.on, label: view.label, title: view.title });
}

// One of the amp's levels as a desk dial: the old fader's control over the
// level's range (`R.makeControl`, its real values sent as they are), its
// words the old fader's (`R.ampText`: "−3.0 dB", "not sent"). `typed` in
// the panel, its value a field to type into.
function deskAmpDial(f, typed = false, whose = null) {
  const ctrl = R.makeControl(f.name, { automatable: !f.disabled, value: null, min_domain_value: f.min, max_domain_value: f.max },
    { label: f.label, unit: f.unit, scale: "linear" });
  return deskDial({ name: whose ? `${whose}'s amp` : R.DESK_AMP }, ctrl, { typed, io: ampIo(f, ctrl, whose), shown: typed ? null : f.short || null,
    format: (v) => R.ampText(f, v === null ? null : R.realOf(ctrl, v)) });
}

// An amp level's calls, as a dial's (`parameterIo`): sent as the old fader
// sends it (POST /amp/parameter, its real value to a nanounit), shown as
// GET /amp says it was last sent, or what a send in flight will leave.
// `whose`: a channel's own amp's, through its routes (POST and GET
// /channels/<whose>/amp...), under a key of its own.
function ampIo(f, ctrl, whose = null) {
  const key = whose ? `a\u0000${whose}\u0000${f.name}` : `a\u0000${f.name}`;
  return {
    key,
    send: (v) => {
      const x = Number(Math.min(f.max, Math.max(f.min, R.realOf(ctrl, v))).toFixed(9));
      sender.change(key, x, (y) => (whose ? R.channelAmpParameterCall(whose, f.name, y) : R.ampParameterCall(f.name, y)));
    },
    read: (ctx) => {
      const answer = whose ? state.channelAmps[whose] : state.amp;
      const body = answer && answer.ok ? answer.body : null;
      const x = sender.displayed(key, R.ampValueOf(body, f.name), ctx.ampSeq);
      const notes = [];
      if (x === null) notes.push("never sent: at the plugin's own default, which is not known here");
      if (f.disabled) notes.push("the amp cannot be changed from here now");
      return { v: x === null ? null : R.normalisedOf(ctrl, x), notes };
    },
    failed: () => failedSaid(key),
  };
}

// The amp's panel: Model (the model's bar, which is its picker, showing the
// model playing until another is chosen, with Load at its end (the owner's,
// 3 Dec 2026); what the old card says of it and its notes) and Levels
// (every level, its value typed, and Quality shown). Built once and drawn
// in place.
function deskAmpBody() {
  const a = {};
  a.light = deskShownLight();
  a.notes = h("div", { class: "desk-amp-notes" });
  a.aboutText = h("pre", {});
  a.about = h("details", { class: "desk-amp-about" }, h("summary", {}, "Model notes"), a.aboutText);
  a.pickSlot = h("div", { class: "desk-amp-pick" });
  a.load = deskKey("desk-amp-key desk-amp-load", "Load", { "data-focus": "load", onclick: deskAmpLoadPress,
    // Armed: Escape lets it go (and not the panel), and so does the focus leaving it.
    onkeydown: (event) => {
      if (event.key !== "Escape" || !deskAmpArmed()) return;
      event.preventDefault();
      deskArmLetGo();
    },
    onblur: () => { if (deskAmpArmed()) deskArmLetGo(); } });
  a.levels = h("div", { class: "knobs desk-amp-levels" });
  a.shown = h("div", { class: "desk-amp-shown" });
  const section = (title, ...parts) => h("section", { class: "desk-amp-section", "aria-label": title }, h("h3", {}, title), ...parts);
  a.el = h("div", { class: "desk-amp", hidden: true },
    section("Model", h("div", { class: "desk-amp-row desk-amp-bar-row" }, a.pickSlot, a.load), a.notes, a.about),
    section("Levels", a.levels, a.shown));
  return a;
}

function deskAmpArmed() {
  const v = state.regions && state.regions.ampView;
  return !!v && !!state.deskArm && state.deskArm.key === v.load.armKey;
}

// The amp's panel drawn (`show`), or emptied. What it says is
// `R.deskAmpPanel`'s; the dials are rebuilt only when the levels change,
// never under a drag, and the picker only when what it offers or holds
// does, the focus given back by its name.
function deskAmpDraw(regions, show) {
  const a = regions.ampPanel;
  const whose = regions.ampWhose || null;
  const card = deskAmpCard(whose);
  const view = show ? R.deskAmpPanel(card, { locked: state.locked, choice: state.deskAmp.choice,
    pending: whose ? (state.channelAmpPending && state.channelAmpPending.channel === whose ? state.channelAmpPending.model : null)
      : state.ampPending, arm: state.deskArm }) : null;
  regions.ampView = view;
  if (!view) {
    patch(a.levels, "null", () => null);
    patch(a.pickSlot, "null", () => null);
    patch(a.notes, "null", () => null);
    state.unitUpdaters.delete("desk amp panel");
    if (show) {
      // No amp up to show (it went, or the agent is busy): the unit's words,
      // in the bar, which cannot be chosen from meanwhile.
      const unit = regions.amp.last || DESK_AMP_READING;
      patch(a.pickSlot, JSON.stringify(["unit", unit.name, unit.title]), () => h("select", { name: "desk-amp-model",
        class: "desk-amp-bar", "aria-label": "Amp model", disabled: true, title: unit.title },
      h("option", { value: "" }, unit.name)));
      a.about.hidden = true;
      a.load.hidden = true;
      drawShownLight(a.light, unit.light);
    } else {
      patch(a.pickSlot, "null", () => null);
    }
    return;
  }
  a.load.hidden = false;
  const unit = regions.amp.last;
  if (unit) drawShownLight(a.light, unit.light);
  patch(a.notes, JSON.stringify(view.notes), () => view.notes.map((n) =>
    h("p", { class: `desk-amp-note${n.bad ? " bad" : ""}`, title: n.title }, n.text)));
  const about = card.model && card.model.description ? card.model.description : "";
  a.about.hidden = !about;
  if (a.aboutText.textContent !== about) a.aboutText.textContent = about;
  const key = JSON.stringify(view.faders);
  if (!(state.keys.has(a.levels) && state.keys.get(a.levels) !== key && dragging(a.levels))) {
    const typing = typedIn(a.levels);
    if (patch(a.levels, JSON.stringify([whose, key]), () => deskUpdaters("desk amp panel", () => view.faders.map((f) => deskAmpDial(f, true, whose))))) {
      giveBack(a.levels, typing);
    }
  }
  patch(a.shown, JSON.stringify(view.shown), () => view.shown.map((s) =>
    h("div", { class: "desk-amp-fixed", title: [s.name, s.note].filter(Boolean).join(": ") },
      h("span", { class: "desk-dial-value" }, s.text), h("span", { class: "desk-dial-name" }, s.name))));
  // The bar: the picker, showing the model playing until another is
  // chosen (`R.deskAmpBar`); choosing the one playing chooses none.
  const bar = R.deskAmpBar(view, card);
  const focus = focusedName(a.pickSlot);
  if (patch(a.pickSlot, JSON.stringify(["bar", whose, bar.options, bar.value, bar.playing, bar.disabled]), () => {
    const select = h("select", { name: "desk-amp-model", class: "desk-amp-bar", "aria-label": whose ? `${whose}'s amp model` : "Amp model",
      disabled: bar.disabled },
    bar.options.map((o) => h("option", { value: o.model, disabled: !o.usable,
      title: o.why || (o.declared ? `It calls itself ${o.declared}` : null) }, o.label)));
    select.value = bar.value;
    select.addEventListener("change", () => {
      state.deskAmp.choice = select.value && select.value !== bar.playing ? select.value : null;
      if (deskAmpArmed()) deskArmClear();
      render();
    });
    return select;
  })) {
    refocus(a.pickSlot, focus);
  }
  const barEl = a.pickSlot.querySelector("select");
  if (barEl) {
    if (barEl.title !== bar.title) barEl.title = bar.title;
    barEl.classList.toggle("chosen", bar.chosen);
  }
  const k = view.load;
  deskText(a.load, k.label);
  deskHold(a.load, k.held);
  if (!k.held && (k.off || k.busy)) a.load.setAttribute("aria-disabled", "true");
  a.load.classList.toggle("armed", k.armed);
  a.load.setAttribute("aria-label", k.armed ? `${k.label} ${k.aria}` : k.aria);
  a.load.title = k.title;
  if (k.armed && state.deskArm) state.deskArm.tell = k.tell;
  // An armed Load that can no longer act lets go, and the line stops asking.
  else if (deskAmpArmed()) deskArmClear();
}

// Load pressed: held or off, said on the line; a first press asks on the
// key ("Restart?"); a second loads the model chosen (`changeAmpModel`, the
// old picker's call), which the line says as the old card's notice does.
async function deskAmpLoadPress() {
  const v = state.regions && state.regions.ampView;
  if (!v) return;
  const k = v.load;
  if (k.held) { deskRefuse(k.held); return; }
  if (k.off) { deskRefuse(k.off); return; }
  if (k.busy) return;
  if (!k.armed || R.deskArmPress(state.deskArm, k.armKey) === "arm") { deskArmSet({ key: k.armKey, what: "restart", panel: "amp", over: k.playing }); return; }
  deskArmClear();
  const model = state.deskAmp.choice;
  state.deskAmp.choice = null;
  await changeAmpModel(model, state.regions.ampWhose || null);
}

// A rig with no amp, in the panel of the channel the amp would play in
// front of (`R.deskAmpChannel`): what the old card offered (`R.deskAmpOffer`:
// Amp on, or Add amp with a model), its section shown only where one is.
function deskAmpOfferParts() {
  const o = {};
  o.says = h("span", { class: "desk-well desk-amp-model desk-amp-offer-says" });
  o.pickSlot = h("div", { class: "desk-amp-pick" });
  o.key = deskKey("desk-amp-key desk-amp-offer", "Add amp", { "data-focus": "ampoffer", onclick: deskAmpOfferPress,
    onkeydown: (event) => {
      if (event.key !== "Escape" || !deskAmpOfferArmed()) return;
      event.preventDefault();
      deskArmLetGo();
    },
    onblur: () => { if (deskAmpOfferArmed()) deskArmLetGo(); } });
  o.el = h("section", { class: "desk-amp-section desk-amp-offer-section", "aria-label": "Amp", hidden: true },
    h("h3", {}, "Amp"), h("div", { class: "desk-amp-row" }, o.says, o.pickSlot, o.key));
  return o;
}

function deskAmpOfferArmed() {
  const v = state.regions && state.regions.chanView;
  return !!v && !!v.amp && !!state.deskArm && state.deskArm.key === v.amp.key.armKey;
}

// The running rig's file as data (GET /rigs/{rig}/layout, the set-up
// screen's read), for the channel panel's Add amp and Remove amp: read as a
// channel's panel opens and after each of their writes.
async function refreshAmpFile() {
  const rig = state.health && state.health.ok ? state.health.body.rig || {} : {};
  const name = rig.running ? rig.config_name : null;
  if (!name) { state.deskAmp.file = null; return true; }
  const answer = await request("GET", `/rigs/${encodeURIComponent(name)}/layout`);
  state.deskAmp.file = { rig: name, answer };
  return true;
}

// The channel's amp in its panel (ADR-0003): what it has in the rig's
// file, and Add amp or Remove amp (`R.deskChannelAmpKey`), where the rig
// has an amp form; else null, and the offer stands in its place.
function deskChannelAmpView(name, rig) {
  const f = state.deskAmp.file;
  const raw = f && f.rig === rig && f.answer && f.answer.ok ? f.answer.body.raw : null;
  const plays = R.deskStripAmp(name, deskStripAmps());
  return R.deskChannelAmpKey(name, { raw, rig, locked: state.locked, writing: !!state.wiring.pending,
    choice: state.deskAmp.own, models: state.ampModels, plays: plays ? plays.kind : "none" });
}

// The offer for channel `name` (`filed`, the running rig's file's
// channels), drawn; null where there is none. Where the rig has an amp
// form, its place is the channel's own Add amp or Remove amp's.
function deskAmpOfferDraw(regions, name, filed, rig = null) {
  const o = regions.chan.ampOffer;
  const own = name && rig ? deskChannelAmpView(name, rig) : null;
  const offer = own || (filed && name === R.deskAmpChannel(filed, R.ampPlace(state.amp)) ? R.deskAmpOffer(R.ampCard(state.amp, state.ampModels), {
    locked: state.locked, choice: state.deskAmp.add, arm: state.deskArm, channel: name,
    busy: !!state.ampAdd.pending || !!state.pending }) : null);
  o.el.hidden = !offer;
  if (!offer) { patch(o.pickSlot, "null", () => null); return null; }
  if (own) {
    deskText(o.says, own.words.text);
    o.says.title = own.words.title;
    o.pickSlot.hidden = !own.picker;
    const focus = focusedName(o.pickSlot);
    if (patch(o.pickSlot, JSON.stringify(["chanamp", name, own.picker, own.options, own.choice]), () => (!own.picker ? null : (() => {
      const select = h("select", { name: "desk-amp-own", "aria-label": `${name}'s amp to add`,
        title: own.choice ? own.options.find((x) => x.model === own.choice).label : null },
      h("option", { value: "" }, "Choose…"),
      own.options.map((x) => h("option", { value: x.model, disabled: !x.usable,
        title: x.why || (x.declared ? `It calls itself ${x.declared}` : null) }, x.label)));
      select.value = own.choice;
      select.addEventListener("change", () => { state.deskAmp.own = select.value || null; render(); });
      return h("label", { class: "selector" }, h("span", { class: "label" }, "Model"), select);
    })()))) {
      refocus(o.pickSlot, focus);
    }
  }
  if (own) {
    const k = own.key;
    deskText(o.key, k.label);
    deskHold(o.key, k.held);
    if (!k.held && (k.off || k.busy)) o.key.setAttribute("aria-disabled", "true");
    o.key.classList.toggle("armed", false);
    o.key.setAttribute("aria-label", k.aria);
    o.key.title = k.title;
    return own;
  }
  deskText(o.says, offer.words.text);
  o.says.title = offer.words.title;
  // A picker only for Add amp: for Amp on, the well takes its room.
  o.pickSlot.hidden = offer.which !== "ampadd";
  const focus = focusedName(o.pickSlot);
  if (patch(o.pickSlot, JSON.stringify([offer.which, offer.options, offer.value]), () => (offer.which !== "ampadd" ? null : (() => {
    const select = h("select", { name: "desk-amp-add", "aria-label": "Amp to add",
      title: offer.value ? offer.options.find((x) => x.model === offer.value).label : null },
    h("option", { value: "" }, "Choose…"),
    offer.options.map((x) => h("option", { value: x.model, disabled: !x.usable,
      title: x.why || (x.declared ? `It calls itself ${x.declared}` : null) }, x.label)));
    select.value = offer.value;
    select.addEventListener("change", () => {
      state.deskAmp.add = select.value || null;
      if (deskAmpOfferArmed()) deskArmClear();
      render();
    });
    return h("label", { class: "selector" }, h("span", { class: "label" }, "Model"), select);
  })()))) {
    refocus(o.pickSlot, focus);
  }
  const k = offer.key;
  deskText(o.key, k.label);
  deskHold(o.key, k.held);
  if (!k.held && (k.off || k.busy)) o.key.setAttribute("aria-disabled", "true");
  o.key.classList.toggle("armed", k.armed);
  o.key.setAttribute("aria-label", k.armed ? `${k.label} ${k.aria}` : k.aria);
  o.key.title = k.title;
  if (k.armed && state.deskArm) state.deskArm.tell = k.tell;
  return offer;
}

// Amp on or Add amp pressed: a first press asks ("Restart?"); a second
// makes the old card's call (the restart with the amp, `lifecycle`'s; Add
// amp's, `addAmp`). A refusal over unsaved changes asks again on the key
// ("Drop?"), and a press then drops them, as the old card's "Restart
// anyway" and "Add anyway" did.
async function deskAmpOfferPress() {
  const v = state.regions && state.regions.chanView;
  const offer = v && v.amp;
  if (!offer) return;
  const k = offer.key;
  if (k.held) { deskRefuse(k.held); return; }
  if (k.off) { deskRefuse(k.off); return; }
  if (k.busy) return;
  if (offer.which === "chanamp") { await changeChannelAmp(v.name, offer); return; }
  const armed = state.deskArm && state.deskArm.key === k.armKey ? state.deskArm : null;
  if (!armed) { deskArmSet({ key: k.armKey, what: "restart" }); return; }
  deskArmClear();
  const discard = armed.what === "discard" ? { discard: true } : {};
  const channel = v.name;
  const before = state.failures[0];
  if (offer.which === "ampon") {
    // Play holds it (`amp_on`), as Add amp's own guard does in `addAmp`:
    // the key is held in Play and Play closes the panel, so this is the
    // backstop for a press that got past both.
    const refusal = playRefusal("amp_on");
    if (refusal) { fail(`Amp not on: ${offer.rig}`, { reason: refusal }); render(); return; }
    await lifecycle("restart", offer.rig, { amp: true, ...discard });
  } else await addAmp(offer.rig, offer.value, discard);
  const said = state.failures[0];
  if (said && said !== before && said.code === "unsaved" && !discard.discard
    && R.deskPanelShows(state.deskPanel.open, "channel", channel)) deskArmSet({ key: k.armKey, what: "discard" });
}

// ---------------------------------------------------------------- the desk's mix
// The Mix plate (the plan's pull request 9; the review's observations 15,
// 16, 18 and 50): a strip per channel of the running rig, two in sight,
// each its name, cut, a fader, its level in a well, and More. Every strip
// is one fixed size whatever the count: fewer than two leave a blank
// strip, more scroll sideways inside the plate's own frame, a strip at a
// time (`R.deskMixSlots`, `R.deskMixCount`), so a channel coming or going
// narrows, widens or moves nothing. Strips are kept by their channel's
// name, never their place, as the rack's units are.
//
// The fader is the old strip's volume (`channelVolume`): the same scale
// (`R.deskFaderAt`, `R.deskFaderDb`), keys (`R.volumeKey`), wheel and call,
// sent as it is dragged through the one sender, the newest value winning
// (`R.Sender`), so a drag is one Undo step as the old fader's is (the
// agent's history merges a parameter's changes, `DRAGGED`). It is held in
// Play by the one rule (`R.deskFader`), and off where a blend drives it.
// More opens the panel over the rack with the channel's input, order, load
// and remove, the old strip's calls; held in Play as well.

// The cap's height in px (style.css, `.desk-fader-cap`): the fader's travel
// is its box less the cap, the cap's middle on the value.
const DESK_CAP = 24;
// How long a level half typed into a strip taken out waits for its
// channel's strip to come back, to be given to it (TYPEDVOL): rig.js's.
const DESK_GIVE_BACK_MS = R.DESK_GIVE_BACK_MS;

function deskMixPlate(regions) {
  regions.mixCount = h("span", { class: "desk-mix-count", role: "status" });
  regions.mixFrame = h("div", { class: "desk-mix-frame", role: "group", "aria-label": "Channels" });
  regions.mixStrips = new Map();
  regions.mixBlanks = [];
  // The wheel over the strips scrolls them a strip a notch where there are
  // more than fit, unless a fader took it (`wheelControl`).
  let rest = 0;
  regions.mixFrame.addEventListener("wheel", (event) => {
    const frame = regions.mixFrame;
    if (event.defaultPrevented || !event.deltaY || frame.scrollWidth <= frame.clientWidth) return;
    const { notches, rest: left } = R.wheelNotches(rest, event.deltaY, event.deltaMode);
    rest = left;
    event.preventDefault();
    const first = frame.firstElementChild;
    const pitch = first ? first.getBoundingClientRect().width + (parseFloat(getComputedStyle(frame).columnGap) || 0) : 0;
    if (notches && pitch) frame.scrollBy({ left: -notches * pitch });
  }, { passive: false });
  regions.mixPlate = h("section", { class: "desk-plate desk-mix", "aria-label": "Mix" },
    h("div", { class: "desk-mix-head" }, h("span", { class: "desk-legend", "aria-hidden": "true" }, "Mix"), regions.mixCount),
    regions.mixFrame);
  return regions.mixPlate;
}

// A blank strip, in a place no channel fills: the strip's parts as empty
// sockets, the size of a strip.
function deskBlankStrip() {
  return h("div", { class: "desk-strip desk-strip-blank", "aria-hidden": "true" },
    h("span", { class: "desk-strip-name" }),
    h("div", { class: "desk-strip-fader" }, h("span", { class: "desk-fader-cuffs" }),
      h("span", { class: "desk-fader" }, h("span", { class: "desk-fader-track" }))),
    h("span", { class: "desk-socket desk-strip-db" }), h("span", { class: "desk-socket desk-strip-more" }));
}

// A strip's own parts (`R.DESK_STRIP_OWN`): a press on them is theirs, not its tab's.
const DESK_STRIP_OWN = R.DESK_STRIP_OWN.join(", ");

// A channel's strip, built once for the channel `{name, send}`.
function deskStrip(ch) {
  const s = { name: ch.name, send: ch.send };
  s.label = h("span", { class: "desk-strip-name", title: ch.name }, ch.name);
  s.cap = h("span", { class: "desk-fader-cap", "aria-hidden": "true" });
  s.fader = h("div", { class: "desk-fader", role: "slider", tabindex: "0", "data-focus": "fader",
    "aria-orientation": "vertical", "aria-valuemin": String(R.VOLUME_OFF_SLIDER), "aria-valuemax": String(R.VOLUME_MAX_DB) },
  h("span", { class: "desk-fader-track", "aria-hidden": "true" }, h("span", { class: "desk-fader-fill" })), s.cap);
  // The blend's cuffs (the plan's pull request 12, its third part), in the
  // lane PR 9 kept beside the track, its height the fader's travel: empty,
  // its room kept, where the channel is in no blend (`deskCuffLane`).
  s.cuffs = h("span", { class: "desk-fader-cuffs", "aria-hidden": "true" });
  // Its level, a field to type one into (TYPEDVOL, the old strip's): what
  // is typed is the player's until it is left or entered, whatever is drawn
  // meanwhile (`valueField` never writes into a field that has the focus),
  // and the strip is kept by its channel's name, so a redraw keeps it.
  s.dbField = valueField(`${ch.name} volume value`, (text) => s.typed(text), `desk-volume-${ch.name}`);
  s.db = s.dbField.input;
  s.db.classList.add("desk-well", "desk-strip-db");
  s.db.dataset.focus = "db";
  s.more = deskKey("desk-strip-more", R.DESK_MORE_WORDS, { "data-focus": "more", "aria-controls": "desk-panel",
    onclick: () => deskMorePress(ch.name, "channel") });
  // Whether it plays through an amp (ADR-0003): a tag in the room beside
  // the fader, so nothing moves when it comes or goes (`drawDeskMixKeys`).
  s.amp = h("span", { class: "desk-strip-amp", hidden: true });
  s.el = h("section", { class: "desk-strip", "data-channel": ch.name, "aria-label": `${ch.name} channel` },
    s.label, h("div", { class: "desk-strip-fader" }, s.cuffs, s.fader, s.amp), s.db, s.more);
  // A press on the strip off its own controls opens its chain's tab
  // (STRIPTAB, `R.deskStripTab`): pressed and let go there, so a fader drag
  // let go over the strip, or a press on the level, its cuffs or More, does
  // what it does and nothing else. A swipe on a phone scrolls (no click).
  // Which parts are its own, and the rule, are rig.js's (`R.DESK_STRIP_OWN`,
  // `R.deskStripPressOpens`); the press is seen as it starts, before any
  // part (the level's field) keeps it to itself.
  let down = null;
  s.el.addEventListener("pointerdown", (event) => { down = !!event.target.closest(DESK_STRIP_OWN); }, true);
  s.el.addEventListener("click", (event) => {
    const from = down;
    down = null;
    if (!R.deskStripPressOpens(from, !!event.target.closest(DESK_STRIP_OWN))) return;
    const regions = state.regions;
    const at = R.deskStripTab(s.name, R.rackTabs(regions && regions.rackKept ? regions.rackKept.model : null),
      regions ? regions.rackOpen : null);
    if (at.tab && !at.current) chooseTab(at.tab);
  });
  deskFaderBind(s);
  deskCuffLane(s);
  return s;
}

// A blended channel's cuffs on its strip (#222, the old strip's
// `cuffTrack`, upright): the lane beside the fader is the pedal's travel,
// heel at its foot, toe at its top, the cap's travel. Its span from cuff to
// cuff, shaded as the old one is (the heel channel full below its span, the
// toe channel above it); a line where /health last heard the pedal; and two
// cuffs, each a slider a thumb wide across the lane (its 44 px reach over
// the fader's edge, which the pedal drives and is off meanwhile) and 28 px
// along it, the old cuff's two sizes. Dragged (pointer, so a touch too) or
// moved by the arrow keys, and sent once let go: one change, one Undo step,
// the old call (`R.cuffCall` through `sendPedal`), the same limits
// (`R.cuffMoved`, `R.cuffKey`, `R.deskCuffPick`, the old pick upright).
// While an assignment is on its way a cuff let go waits for it, and only
// the latest is sent; a move starts from the file as read now (#275). Held
// in Play (`R.deskCuffs`, the "blend" row: in place, aria-disabled, a press
// says "Edit first"). Where the channel is in no blend the lane is empty,
// its room kept, so nothing moves when cuffs come or go.
// A cuff's length along the lane, as style.css draws it: the old cuff's
// 28 px, or a thumb on a phone.
function deskCuffGrab() {
  return deskIsStacked() ? R.DESK_THUMB : R.CUFF_GRAB_PX;
}

function deskCuffLane(s) {
  const lane = s.cuffs;
  const span = h("span", { class: "desk-cuff-span", hidden: true });
  const pedal = h("span", { class: "desk-cuff-pedal", hidden: true });
  let draft = null;   // {which, fade, from, id, el, y}: a cuff being moved
  let sent = null;    // the fade sent, shown until the answer is in
  let queued = null;  // a fade let go while busy, sent once free
  let flushing = false;
  let shown = null;   // R.blendCuffs as last drawn
  let view = null;    // R.deskCuffs as last drawn
  const held = () => (view ? view.held : null);
  const handles = [0, 1].map((which) => {
    const text = h("span", { class: "desk-cuff-pct" });
    const cuff = h("span", { class: `desk-cuff desk-cuff-${which ? "end" : "start"}`, role: "slider", tabindex: "0", hidden: true,
      "aria-valuemin": "0", "aria-valuemax": "100", "aria-orientation": "vertical", "data-focus": `cuff ${which}` }, text);
    const finish = (send) => {
      const d = draft;
      if (!d || d.el !== cuff) return;
      draft = null;
      for (const x of handles) x.cuff.classList.remove("dragging");
      if (send && (d.fade[0] !== d.from[0] || d.fade[1] !== d.from[1])) commit(d.fade);
      draw();
    };
    cuff.addEventListener("pointerdown", (event) => {
      if (event.button !== undefined && event.button > 0) return;
      event.preventDefault();
      cuff.focus({ preventScroll: true });
      if (!draw()) return;
      // Held in Play: by a finger on a phone, said only for a tap, so a
      // swipe through the mix that starts on a cuff scrolls and says nothing.
      if (held()) {
        if (deskTouch(event)) deskTouchTap(cuff, event, () => { if (held()) deskRefuse(held()); });
        else deskRefuse(held());
        return;
      }
      // A finger on a phone takes it only once held still a moment
      // (`deskTouchHold`), as the fader's lane and a unit's handle: a swipe
      // through the mix that starts on a cuff scrolls and moves no fade.
      if (deskTouch(event)) deskTouchHeld(cuff, event, (e) => { if (!held() && draw()) take(e); });
      else take(event);
    });
    function take(event) {
      try { cuff.setPointerCapture(event.pointerId); } catch { /* a synthetic pointer */ }
      const fade = queued || sent || shown.fade;
      const rect = lane.getBoundingClientRect();
      // On a phone two close cuffs overlap: the one on the press's side of
      // their midpoint (`R.deskCuffPickAt`), so they can be brought closer.
      const picked = deskIsStacked()
        ? R.deskCuffPickAt(fade, which, R.deskCuffPercent(event.clientY, rect), rect.height, deskCuffGrab())
        : R.deskCuffPick(fade, which, 0, rect.height, deskCuffGrab());
      draft = { which: picked, fade: [...fade], from: [...fade], id: event.pointerId, el: cuff, y: event.clientY };
      if (picked !== null) handles[picked].cuff.classList.add("dragging");
      if (picked !== null && picked !== which) handles[picked].cuff.focus({ preventScroll: true });
    }
    // A finger dragging a cuff on a phone holds the page still meanwhile.
    cuff.addEventListener("touchmove", (event) => { if (draft && draft.el === cuff) event.preventDefault(); }, { passive: false });
    cuff.addEventListener("pointermove", (event) => {
      if (!draft || draft.el !== cuff || draft.id !== event.pointerId) return;
      const rect = lane.getBoundingClientRect();
      if (draft.which === null) {
        draft.which = R.deskCuffPick(draft.fade, which, event.clientY - draft.y, rect.height, deskCuffGrab());
        if (draft.which === null) return;
        handles[draft.which].cuff.classList.add("dragging");
        if (draft.which !== which) handles[draft.which].cuff.focus({ preventScroll: true });
      }
      draft.fade = R.cuffMoved(draft.fade, draft.which, R.deskCuffPercent(event.clientY, rect));
      draw();
    });
    cuff.addEventListener("pointerup", () => finish(true));
    for (const type of ["pointercancel", "lostpointercapture"]) {
      cuff.addEventListener(type, () => { if (draft && draft.el === cuff && draft.id !== null) { draft.fade = draft.from; finish(false); } });
    }
    // The keys move it at once and send once let go, so a key held is one
    // change: let go is the key-up of the key that began it (`draft.key`),
    // not of any key, so Shift tapped while an arrow is held sends nothing.
    cuff.addEventListener("keydown", (event) => {
      if ((draft && draft.id !== null) || !draw()) return;  // not while a drag holds it
      const going = draft && draft.which === which ? draft : null;
      const base = going ? going.fade : queued || sent || shown.fade;
      const next = R.cuffKey(base, which, event.key);
      if (!next) return;
      event.preventDefault();
      if (held()) { deskRefuse(held()); return; }
      draft = { which, fade: next, from: going ? going.from : [...base], id: null, el: cuff, key: going ? going.key : event.key };
      cuff.classList.add("keyed");  // its percent shown, as while dragged, until the focus goes
      draw();
    });
    cuff.addEventListener("keyup", (event) => { if (draft && draft.id === null && event.key === draft.key) finish(true); });
    cuff.addEventListener("blur", () => {
      cuff.classList.remove("keyed");
      if (draft && draft.id === null) finish(true);
    });
    return { cuff, text };
  });
  function commit(fade) {
    queued = fade;
    if (!flushing) flush(shown.channel);
  }
  async function flush(channel) {
    flushing = true;
    try {
      while (queued) {
        if (state.pedalUi.pending) { await new Promise((done) => setTimeout(done, 50)); continue; }
        const fade = queued;
        queued = null;
        const board = pedalBoard();
        const choice = R.cuffCall(board, channel, fade, board.ask ? board.controller : null);
        if (!choice) continue;
        sent = fade;
        await sendPedal(stripPedalTarget(channel), choice, { keep: true });
        sent = null;
      }
    } finally {
      flushing = false;
      sent = queued = null;
      render();
      draw();  // render draws no strip while a command runs (no /live)
    }
  }
  function draw() {
    shown = s.live ? cuffsOf(s.name) : null;
    const fade = shown ? (draft && draft.fade) || queued || sent || shown.fade : null;
    view = R.deskCuffs(shown, { locked: state.locked, live: s.live, fade });
    lane.classList.toggle("cuffed", !!view);
    if (view) lane.removeAttribute("aria-hidden");
    else lane.setAttribute("aria-hidden", "true");
    for (const part of [span, pedal, ...handles.map((x) => x.cuff)]) if (part.hidden !== !view) part.hidden = !view;
    if (!view) {
      draft = null;
      lane.removeAttribute("role");
      lane.removeAttribute("aria-label");
      lane.title = "";
      return null;
    }
    lane.setAttribute("role", "group");
    lane.setAttribute("aria-label", `${s.name} blend`);
    if (lane.title !== view.title) lane.title = view.title;
    lane.classList.toggle("busy", !!state.pedalUi.pending);
    lane.classList.toggle("held", !!view.held);
    span.className = `desk-cuff-span ${view.heel ? "heel" : "toe"}`;
    span.style.bottom = `${view.span[0]}%`;
    span.style.height = `${view.span[1] - view.span[0]}%`;
    pedal.hidden = view.pedal === null;
    if (view.pedal !== null) pedal.style.bottom = `${view.pedal}%`;
    view.handles.forEach((v, which) => {
      const { cuff, text } = handles[which];
      cuff.classList.toggle("heel", view.heel);
      cuff.style.bottom = `${v.at}%`;
      cuff.setAttribute("aria-valuenow", String(v.at));
      cuff.setAttribute("aria-valuetext", v.text);
      cuff.setAttribute("aria-label", v.label);
      deskHold(cuff, view.held);
      if (cuff.title !== v.title) cuff.title = v.title;
      if (text.textContent !== v.text) text.textContent = v.text;
    });
    return shown;
  }
  lane.append(span, pedal, ...handles.map((x) => x.cuff));
  s.drawCuffs = draw;
}

// The strip's fader: drawn by `s.redraw` (as it reads now) and by its
// updater (from /live), sent as the old strip's is.
function deskFaderBind(s) {
  const key = `p\u0000${s.send}\u0000gain`;
  const max = R.VOLUME_MAX_DB;
  let ctrl = R.gainControl(null, s.send);
  let current = null;  // normalised, as Sushi has it
  let live = false;
  let driven = null;
  let held = null;     // the whole dB a drag sticks at (`volumeSticky`)
  let drag = null;     // {id, grab}: the pointer dragging, and where on the cap it took it
  let wheelRest = 0;
  const dbNow = () => R.volumeDb(ctrl, current);
  const view = () => R.deskFader(s.name, { locked: state.locked, live, driven, db: dbNow(), max });
  // Why it cannot be set now (`{text, title}`), or null.
  const refusal = () => {
    const v = view();
    return v.held || v.off;
  };
  const draw = (v) => {
    current = v;
    const d = view();
    s.fader.style.setProperty("--at", d.at.toFixed(4));
    s.fader.setAttribute("aria-valuenow", String(R.volumeSlider(live ? dbNow() : null, max)));
    s.fader.setAttribute("aria-valuetext", d.valuetext);
    s.fader.setAttribute("aria-label", d.aria);
    s.dbField.show(d.text);
    const failed = state.failed.get(key);
    deskHold(s.fader, d.held);
    if (!d.held && d.off) s.fader.setAttribute("aria-disabled", "true");
    s.fader.classList.toggle("off", !d.held && !!d.off);
    s.fader.classList.toggle("failed", !!failed);
    s.fader.title = failed ? `${d.title}\n${failedSaid(key)}` : d.title;
    // The field's own title while what was typed in it is not a level
    // (`valueField`'s why), the fader's otherwise.
    if (!s.db.hasAttribute("aria-invalid")) s.db.title = s.fader.title;
  };
  // A level sent as the old fader sends it: one sender per control, the
  // newest value winning, never two in flight. A drag sends where the
  // level changes, as the old slider's `input` event fires; a key, a
  // wheel's notch, each press, as the old fader's do.
  const set = (db, { moved = false } = {}) => {
    if (refusal()) return;
    const kept = R.volumeClamp(db, max);
    if (kept === null || (moved && !R.deskFaderMoved(kept, dbNow()))) return;
    const v = R.volumeValueOf(ctrl, kept);
    sender.change(key, v, (x) => ({ path: "/live/parameter", json: { processor: s.send, parameter: "gain", value: x } }));
    draw(v);
  };
  // The cap follows the pointer: taken by the cap, by where it was taken;
  // pressed elsewhere on the fader, the cap jumps there.
  const follow = (event) => {
    const box = s.fader.getBoundingClientRect();
    const p = 1 - (event.clientY - drag.grab - box.top - DESK_CAP / 2) / Math.max(1, box.height - DESK_CAP);
    const next = R.deskFaderDb(p, max, held);
    held = next.held;
    set(next.db, { moved: true });
  };
  const end = (event) => {
    if (!drag || event.pointerId !== drag.id) return;
    drag = null;
    held = null;
    delete s.fader.dataset.dragging;
    try { if (s.fader.hasPointerCapture(event.pointerId)) s.fader.releasePointerCapture(event.pointerId); } catch { /* gone */ }
    s.fader.classList.remove("dragging");
  };
  // On a phone a finger takes the fader from its cap at once, and from
  // anywhere else on it only once held there (`deskTouchHeld`), the cap
  // then staying where it is until the finger moves; a swipe that starts on
  // the fader scrolls the page. Held in Play, only a tap says so.
  s.fader.addEventListener("touchmove", (event) => { if (drag) event.preventDefault(); }, { passive: false });
  s.fader.addEventListener("pointerdown", (event) => {
    if (event.button !== undefined && event.button > 0) return;
    if (deskTouch(event)) {
      const no = refusal();
      const cap = s.cap.getBoundingClientRect();
      if (no) deskTouchTap(s.fader, event, () => { s.fader.focus({ preventScroll: true }); deskRefuse(no); });
      else if (event.clientY >= cap.top && event.clientY <= cap.bottom) take(event, true);
      else deskTouchHeld(s.fader, event, (e) => take(e, true), () => s.fader.focus({ preventScroll: true }));
      return;
    }
    event.preventDefault();
    s.fader.focus({ preventScroll: true });
    const no = refusal();
    if (no) { deskRefuse(no); return; }
    const cap = s.cap.getBoundingClientRect();
    take(event, event.clientY >= cap.top && event.clientY <= cap.bottom);
  });
  function take(event, onCap) {
    if (refusal()) return;
    s.fader.focus({ preventScroll: true });
    const cap = s.cap.getBoundingClientRect();
    drag = { id: event.pointerId, grab: onCap ? event.clientY - (cap.top + cap.height / 2) : 0 };
    held = null;
    try { s.fader.setPointerCapture(event.pointerId); } catch { /* a synthetic pointer */ }
    s.fader.dataset.dragging = String(event.pointerId);
    s.fader.classList.add("dragging");
    if (!onCap) follow(event);
  }
  s.fader.addEventListener("pointermove", (event) => {
    if (drag && event.pointerId === drag.id) follow(event);
  });
  for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) s.fader.addEventListener(type, end);
  // The keys: the old fader's (`R.volumeKey`). Held or off, said on the line.
  s.fader.addEventListener("keydown", (event) => {
    if (!R.volumeKey(event.key, 0)) return;
    event.preventDefault();
    const no = refusal();
    if (no) { deskRefuse(no); return; }
    const next = R.volumeKey(event.key, dbNow(), { shift: event.shiftKey, max });
    if (!next.unchanged) set(next.db);
  });
  // The wheel, when settable and meant (`wheelControl`), as the old fader's.
  // Not settable, only a fader a pedal drives says so to it ("Pedal sets
  // it"); held in Play, or with no rig, the wheel is the page's.
  wheelControl(s.fader, () => !refusal(), (event) => {
    // A level half typed is committed first (`R.DESK_TYPED_ON_GESTURE`), so
    // the wheel moves on from it and no blur after sends it over the wheel.
    if (R.DESK_TYPED_ON_GESTURE.wheel === "commit") s.dbField.release();
    const { notches, rest } = R.wheelNotches(wheelRest, event.deltaY, event.deltaMode);
    wheelRest = rest;
    if (!notches) return;
    const next = R.volumeStepped(dbNow(), notches, event.shiftKey, null, max, false);
    if (!next.unchanged) set(next.db);
  }, () => { const v = view(); return driven && !v.held ? v.off : null; });
  // A level typed into its field (`R.deskVolumeTyped`): sent as a key's is;
  // held in Play, said on the line, nothing sent.
  s.typed = (text) => {
    const said = R.deskVolumeTyped(text, view(), max);
    if (!said.ok) {
      if (said.refused) deskRefuse(said.refused);
      return { ok: false, why: said.why };
    }
    set(said.db);
    return { ok: true, text: view().text };
  };
  // The fader's own gestures take the value from the field: what was typed
  // is committed first, as the old fader's do.
  s.fader.addEventListener("pointerdown", () => { if (R.DESK_TYPED_ON_GESTURE.press === "commit") s.dbField.release(); }, true);
  s.fader.addEventListener("keydown", () => { if (R.DESK_TYPED_ON_GESTURE.key === "commit") s.dbField.release(); }, true);
  s.redraw = () => { draw(current); if (s.drawCuffs) s.drawCuffs(); };
  s.update = (ctx) => {
    live = !!ctx.live;
    s.live = live;
    if (s.drawCuffs) s.drawCuffs();
    // Which pedal, and how, for its title: GET /midi's map beside the file's.
    driven = live ? R.deskDriver(s.name, blendOf(s.name), pedalBoard()) : null;
    if (ctx.live) ctrl = R.gainControl(ctx.live, s.send);
    // Mid-drag, with a value on its way, the cap stays under the hand.
    if (drag && sender.busy(key)) { draw(current); return; }
    draw(ctx.live ? sender.displayed(key, R.valueOf(ctx.live, s.send, "gain"), ctx.seq) : null);
  };
}

// The strips drawn for the kept model (`deskKeep`): a strip per channel,
// kept by its name; strips of channels gone removed, new ones made, and
// put in the channels' order, with blank strips after. The focus on a
// strip that moved stays on it.
function renderDeskMix(regions) {
  const channels = R.deskMixChannels(regions.rackKept.model);
  const strips = regions.mixStrips;
  const frame = regions.mixFrame;
  // Another run (a switch, a restart, the rig down): what was typed into a
  // strip is dropped, the strips being kept by channel and send, so it is
  // never sent to the rig after (`R.deskTypedKept`, the review of #316).
  // Only between two answers heard: a /health that failed is no new run
  // (`R.deskRunHeard`, the re-review).
  const run = R.deskRunHeard(state.health, regions.mixRun);
  if (!R.deskTypedKept(regions.mixRun ?? run, run)) for (const s of strips.values()) s.dbField.drop();
  regions.mixRun = run;
  const active = document.activeElement;
  const from = active && frame.contains(active) ? active.closest(".desk-strip") : null;
  const keep = from && from.dataset.channel ? { channel: from.dataset.channel, focus: active.dataset.focus || null } : null;
  // A level half typed into a strip that must be built again (its send is
  // another now): given to the new strip's field, still to commit.
  const typing = keep && keep.focus === "db" && active.dataset.typed === "1" ? active.value : null;
  for (const [name, s] of [...strips]) {
    const ch = channels.find((c) => c.name === name);
    if (ch && ch.send === s.send) continue;
    // Its typed level is not sent to the send that has gone as the strip
    // leaves (Chrome blurs a field it takes out): it is given back below.
    if (typing !== null && keep.channel === name) {
      s.dbField.forget();
      regions.mixGiveBack = { channel: name, value: typing, run, until: performance.now() + DESK_GIVE_BACK_MS };
    }
    s.el.remove();
    strips.delete(name);
    state.unitUpdaters.delete(`mix ${name}`);
  }
  for (const ch of channels) {
    if (strips.has(ch.name)) continue;
    const s = deskStrip(ch);
    strips.set(ch.name, s);
    state.unitUpdaters.set(`mix ${ch.name}`, [s.update]);
  }
  const blanks = regions.mixBlanks;
  // On a phone, every channel in sight up to what fits (`R.deskMixGrid`):
  // one row, or on a phone too narrow for a row of six, rows; decided by
  // the count and the frame's width. On the laptop, two.
  // Kept while no rig is loaded (`R.deskKeptGrid`), as the rack's tabs are.
  regions.mixGrid = deskIsStacked()
    ? R.deskKeptGrid(channels.length, regions.mixGrid, () => R.deskMixGrid(channels.length, frame.clientWidth))
    : null;
  const grid = regions.mixGrid;
  const shown = grid ? grid.cols * grid.rows : R.DESK_STRIPS;
  deskCols(frame, grid ? grid.cols : 0);
  // Rows: the strips flow across them in order, and the plate is a row
  // taller for each past the first (style.css `.desk-mix-rows`).
  const rows = grid && grid.rows > 1 ? grid.rows : 0;
  frame.classList.toggle("desk-mix-rows", rows > 0);
  deskVar(regions.mixPlate, "--desk-rows", rows);
  const places = R.deskMixSlots(channels, shown);
  const want = places.filter((c) => c === null).length;
  while (blanks.length < want) blanks.push(deskBlankStrip());
  while (blanks.length > want) blanks.pop().remove();
  // Put in order moving only what is out of place, so a strip that stays
  // where it was is not taken out and put back (its focus, its drag).
  const order = [...channels.map((c) => strips.get(c.name).el), ...blanks];
  order.forEach((el, i) => { if (frame.children[i] !== el) frame.insertBefore(el, frame.children[i] || null); });
  while (frame.children.length > order.length) frame.lastElementChild.remove();
  if (keep && keep.focus && document.activeElement !== active) {
    const s = strips.get(keep.channel);
    const again = s ? s.el.querySelector(`[data-focus="${CSS.escape(keep.focus)}"]`) : null;
    if (again) again.focus({ preventScroll: true });
  }
  // The level half typed into a strip taken out, given to its channel's new
  // strip, where nothing else has taken the focus since: in this render, or
  // the next ones a moment after (the channel can be missing from a read in
  // between, its strip gone and back).
  // Whether to give it, wait or drop it is rig.js's (`R.deskGiveBack`): the
  // moment, the run it was typed on, and where the focus is.
  const give = regions.mixGiveBack;
  const idle = document.activeElement === document.body || document.activeElement === null;
  const giving = R.deskGiveBack(give, { now: performance.now(), run, idle, has: strips.has(give ? give.channel : null),
    onField: !!give && strips.has(give.channel) && document.activeElement === strips.get(give.channel).db });
  if (giving === "drop") {
    regions.mixGiveBack = null;
  } else if (giving === "give") {
    regions.mixGiveBack = null;
    const field = strips.get(give.channel).db;
    field.focus({ preventScroll: true });
    field.value = give.value;
    field.dispatchEvent(new Event("input"));  // typed: committed when it is left
    field.setSelectionRange(give.value.length, give.value.length);
  }
  const count = R.deskMixCount(channels, shown);
  deskText(regions.mixCount, count.label);
  regions.mixCount.title = count.title;
  for (const s of strips.values()) s.redraw();
}

// A strip scrolled into the Mix plate's sight, the plate only (never the
// page): the focus is given with `preventScroll`, so nothing else moves.
function deskStripInSight(regions, el) {
  const frame = regions.mixFrame;
  const left = el.getBoundingClientRect().left - frame.getBoundingClientRect().left - frame.clientLeft + frame.scrollLeft;
  if (left < frame.scrollLeft) frame.scrollLeft = left;
  else if (left + el.offsetWidth > frame.scrollLeft + frame.clientWidth) frame.scrollLeft = left + el.offsetWidth - frame.clientWidth;
}

// Each strip's More, once the panel is settled: held in Play, open while
// the panel shows its channel (`R.deskChannelMore`).
function drawDeskMixKeys(regions) {
  const tabs = R.rackTabs(regions.rackKept.model);
  const amps = deskStripAmps();
  for (const s of regions.mixStrips.values()) {
    const tag = R.deskStripAmp(s.name, amps);
    if (s.amp.hidden !== !tag) s.amp.hidden = !tag;
    deskText(s.amp, tag ? tag.text : "");
    s.amp.title = tag ? tag.title : "";
    if (tag) s.amp.dataset.amp = tag.kind;
    else delete s.amp.dataset.amp;
    const aria = tag ? `${s.name} channel, ${tag.kind === "none" ? "no amp" : tag.kind === "own" ? "its own amp" : "the shared amp"}` : `${s.name} channel`;
    if (s.el.getAttribute("aria-label") !== aria) s.el.setAttribute("aria-label", aria);
    // The open tab's strip marked (STRIPTAB), its title saying a press opens it.
    const at = R.deskStripTab(s.name, tabs, regions.rackOpen);
    s.el.classList.toggle("chain-open", at.current);
    if (at.current) s.el.setAttribute("aria-current", "true");
    else s.el.removeAttribute("aria-current");
    if (s.label.title !== at.title) s.label.title = at.title;
    const more = R.deskChannelMore(s.name, { locked: state.locked, open: R.deskPanelShows(state.deskPanel.open, "channel", s.name) });
    deskHold(s.more, more.held);
    s.more.classList.toggle("open", more.open);
    s.el.classList.toggle("open", more.open);
    s.more.setAttribute("aria-expanded", String(more.open));
    s.more.setAttribute("aria-label", more.aria);
    s.more.title = more.title;
  }
}

// What the strips' amp tags are read from (`R.deskStripAmp`): the run's
// own amps and shared amp (/health), the shared amp's place (GET /amp),
// and the running rig's file's channels (their inputs).
function deskStripAmps() {
  const rig = state.health && state.health.ok ? state.health.body.rig || {} : {};
  const view = R.wiringView(state.health, rig.running ? state.rigChannels[rig.config_name] || null : null, null);
  return { own: R.deskChannelAmps(state.health), shared: R.deskHasAmp(state.health), place: R.ampPlace(state.amp),
    filed: !view.blocked && state.rigChannels[view.rig] ? view.channels : null };
}

// ---------------------------------------------------------------- a channel's panel
// The panel's body for a channel: its input (Change input's pickers and
// Apply), its order (Left and Right, the old strip's move up and down),
// Load (#208: a channel of any rig, and With amp), and Remove (#190), each
// the old strip's own call (`changeInput`, `moveChannel`, `loadChannel`,
// `removeChannel`), so the message line, Undo and the pedals see the same.
// Under them, the channel's pedal (`pedalPanelIn`), as the old strip's.
// What each key reads is `R.deskChannelKeys`'s. Remove asks on its own
// key (`R.deskArmPress`): Undo cannot take a channel back without a
// restart; so does With amp, which restarts the rig. A refusal that a
// second press answers (unsaved changes, MIDI that names the channel, a
// restart the agent asks for) arms the key again with that question.
// Reload (the plan's pull request 12, its third part): the old activity
// zone's Reload (#142, `reload`, POST /rig/reload), here where the edits it
// plays are made, its well saying what a reload would do now ("Live",
// "Restarts", or why there is none); it reads `R.deskReloadKey`.
function deskChannelBody() {
  const c = {};
  const key = (which, label) => deskKey(`desk-chan-key desk-chan-${which}`, label, { "data-focus": which,
    onclick: () => deskChannelPress(which),
    // Armed: Escape lets it go (and not the panel), and so does the focus leaving it.
    onkeydown: (event) => {
      if (event.key !== "Escape" || !deskArmOn(which)) return;
      event.preventDefault();
      deskArmLetGo();
    },
    onblur: () => { if (deskArmOn(which)) deskArmLetGo(); } });
  // A section: its title, and a row a thumb high for each list of parts.
  const section = (title, ...rows) => h("section", { class: "desk-chan-section", "aria-label": title },
    h("h3", {}, title), rows.map((parts) => h("div", { class: "desk-chan-row" }, ...parts)));
  c.now = h("span", { class: "desk-well desk-chan-now" });
  c.inputSlot = h("div", { class: "desk-chan-pickers" });
  c.apply = key("apply", "Apply");
  c.left = key("left", "Left");
  c.right = key("right", "Right");
  c.fromSlot = h("div", { class: "desk-chan-pickers" });
  c.load = key("load", "Load");
  c.amp = key("amp", "With amp");
  c.goes = h("span", { class: "desk-well desk-chan-goes" });
  c.remove = key("remove", "Remove");
  c.reloadWell = h("span", { class: "desk-well desk-chan-reload-well" });
  c.reload = key("reload", "Reload");
  c.ampOffer = deskAmpOfferParts();
  c.el = h("div", { class: "desk-chan", hidden: true },
    section("Input", [c.now, c.apply], [c.inputSlot]),
    // Order and Reload side by side, in the row Order had alone: the
    // sections under them stay where they were.
    h("div", { class: "desk-chan-pair" }, section("Order", [c.left, c.right]), section("Reload", [c.reloadWell, c.reload])),
    section("Load", [c.fromSlot, c.load, c.amp]),
    c.ampOffer.el,
    section("Remove", [c.goes, c.remove]));
  return c;
}

// A channel's panel opened: its draft and choice afresh, and what it is
// drawn from read now (the rigs, every rig's channels, the roles).
function deskChannelOpened(name) {
  deskArmClear();
  state.deskChannel = { name, draft: null, base: null, choice: null };
  state.deskAmp.own = null;
  inBackground("amp file", refreshAmpFile);
  // And amp/models, for an own Add amp's picker (ADR-0003).
  inBackground("amp models", refreshAmpModels);
  inBackground("roles", refreshRoles);
  // Not the amp file again with them (`ampToo` false): it is read once, just
  // above. A second read, sent when the channels answer, could land after
  // an edit made since the panel was drawn and redraw Add amp or Remove
  // amp from it unasked, or land before the first and draw the older file.
  inBackground("rig channels", async () => [await refreshRigs(), await refreshAllRigChannels(true, false)].some(Boolean));
}

// Whether the armed key is `which` of the channel the panel shows.
function deskArmOn(which) {
  const v = state.regions && state.regions.chanView;
  return !!v && !!state.deskArm && state.deskArm.key === R.deskArmKey(which, v.name);
}

// The channel's panel drawn for `name`, or emptied (null).
function deskChannelDraw(regions, name) {
  const c = regions.chan;
  if (!name) {
    regions.chanView = null;
    patch(c.inputSlot, "null", () => null);
    patch(c.fromSlot, "null", () => null);
    deskAmpOfferDraw(regions, null, null);
    return;
  }
  const d = state.deskChannel;
  if (d.name !== name) state.deskChannel = { name, draft: null, base: null, choice: null };
  const rig = state.health && state.health.ok ? state.health.body.rig || {} : {};
  const view = R.wiringView(state.health, rig.running ? state.rigChannels[rig.config_name] || null : null, null);
  const ready = !view.blocked && filesReady({ sources: false }) && !!state.rigChannels[view.rig];
  const filed = ready ? view.channels : null;
  const ch = filed ? filed.find((x) => x.name === name) || null : null;
  const choices = R.roleChoices(state.roles);
  const dc = state.deskChannel;
  Object.assign(dc, R.deskInputDraft(dc, ch));
  const lu = state.loadUi, ru = state.removeUi;
  const keys = R.deskChannelKeys(name, { locked: state.locked, rig: view.rig || null, blocked: view.blocked || null,
    filed, draft: dc.draft, widths: dc.draft ? R.widthOptions(choices, dc.draft.input) : [],
    writing: !!state.wiring.pending, loading: lu.pending ? lu.pending.channel : null, removing: ru.pending ? ru.pending.channel : null,
    choice: dc.choice, withAmp: R.loadWithAmp(state.rigChannels, dc.choice, view.rig), arm: state.deskArm,
    loadResult: lu.result && lu.result.rig === view.rig ? lu.result : null,
    removeResult: ru.result && ru.result.rig === view.rig ? ru.result : null, midi: midiControls(),
    lifecycle: state.pending });
  const agentBusy = R.agentBusy(undoBusyHealth());
  keys.reload = R.deskReloadKey(name, { locked: state.locked, rig: view.rig || null, look: state.reloadUi.look,
    pending: !!state.reloadUi.pending, arm: state.deskArm,
    busy: agentBusy ? R.busyWord(agentBusy) : state.pending || state.wiring.pending ? "Another change" : null });
  const amp = deskAmpOfferDraw(regions, name, filed, view.rig || null);
  regions.chanView = { name, rig: view.rig || null, keys, amp };
  // An armed key that can no longer act (held, off, busy) lets go, and the
  // line stops asking for its second press: the amp's offer among them, and
  // Reload's, where the file changed under it (`over`).
  if (state.deskArm && !R.deskArmKept(state.deskArm, amp ? { ...keys, [amp.which]: amp.key } : keys, name)) deskArmClear();

  deskText(c.now, ch ? `${ch.input} · ${ch.width}` : "—");
  c.now.title = ch ? `${name}'s input, as ${view.rig}'s file has it` : (keys.apply.off || {}).title || "";
  // The pickers, rebuilt only when what they offer or hold changes, the
  // focus given back by their names.
  const pick = (el, focusName) => {
    const select = el.querySelector("select");
    if (select) select.name = focusName;
    return el;
  };
  let focus = focusedName(c.inputSlot);
  if (patch(c.inputSlot, JSON.stringify([name, !!ch, dc.draft, choices]), () => (!ch || !dc.draft
    ? h("span", { class: "desk-chan-says" }, (keys.apply.off || {}).text || "—")
    : [pick(inputPicker(choices, dc.draft.input, (v) => { dc.draft.input = v; fitWidth(choices, dc.draft); render(); }, `${name} input`), "desk-chan-input"),
      pick(widthPicker(R.widthOptions(choices, dc.draft.input), dc.draft.width, (v) => { dc.draft.width = v; render(); }, `${name} width`)[0], "desk-chan-width")]))) {
    refocus(c.inputSlot, focus);
  }
  const groups = view.rig ? R.sourceChoices(state.rigs, state.rigChannels, { rig: view.rig, channel: name }) : [];
  const any = groups.some((g) => g.options.length);
  const reading = !any && (!state.rigs || groups.some((g) => !state.rigChannels[g.rig]));
  focus = focusedName(c.fromSlot);
  if (patch(c.fromSlot, JSON.stringify([name, groups, reading, dc.choice]), () => {
    const select = h("select", { name: "desk-chan-from", "aria-label": `Channel to load onto ${name}`, disabled: !any,
      title: dc.choice ? `${dc.choice.rig} / ${dc.choice.channel}` : null },
    h("option", { value: "" }, reading ? "Reading…" : any ? "Choose…" : "None"),
    groups.map((g) => h("optgroup", { label: g.label }, g.options.map((o) => h("option", { value: o.value, title: o.title }, o.label)))));
    select.value = R.sourceValue(dc.choice);
    select.addEventListener("change", () => {
      dc.choice = R.sourceFrom(select.value);
      if (state.deskArm && state.deskArm.key.endsWith(`\u0000${name}`) && /^(load|amp)\u0000/.test(state.deskArm.key)) deskArmClear();
      render();
    });
    return h("label", { class: "selector" }, h("span", { class: "label" }, "From"), select);
  })) {
    refocus(c.fromSlot, focus);
  }
  deskText(c.goes, keys.goes ? keys.goes.words : "—");
  c.goes.title = keys.goes ? keys.goes.title : "";

  // The keys, in place: their words, held, off or busy, and armed.
  // A refusal's title line, or "Not confirmed: " where it may have been
  // done (`R.failedLine`, #366's re-review).
  const line = (r) => R.failedLine(r.reason, !!r.uncertain);
  const refused = { remove: ru.result && ru.result.channel === name && !ru.result.ok && !keys.ask.remove ? line(ru.result) : null,
    load: lu.result && lu.result.channel === name && !lu.result.ok && !keys.ask.load ? line(lu.result) : null };
  for (const which of R.DESK_KEY_IDS) {
    const el = c[which], k = keys[which];
    deskText(el, k.label);
    deskHold(el, k.held);
    if (!k.held && (k.off || k.busy)) el.setAttribute("aria-disabled", "true");
    el.classList.toggle("armed", k.armed);
    el.classList.toggle("failed", !k.armed && !!refused[which]);
    el.setAttribute("aria-label", k.armed ? `${k.label} ${k.aria}` : k.aria);
    el.title = refused[which] && !k.armed ? `${k.title}\n${refused[which]}` : k.title;
    if (k.armed && state.deskArm) state.deskArm.tell = k.tell;
  }
  // Reload, and its well: what a reload of the file would do now.
  const rk = keys.reload;
  deskText(c.reloadWell, rk.well.text);
  c.reloadWell.title = rk.well.title;
  const rr = state.reloadUi.result;
  const reloadRefused = rr && rr.rig === view.rig && rr.channel === name && !rr.ok && !rk.armed ? line(rr) : null;
  deskText(c.reload, rk.label);
  deskHold(c.reload, rk.held);
  if (!rk.held && (rk.off || rk.busy)) c.reload.setAttribute("aria-disabled", "true");
  c.reload.classList.toggle("armed", rk.armed);
  c.reload.classList.toggle("failed", !!reloadRefused);
  c.reload.setAttribute("aria-label", rk.armed ? `${rk.label} ${rk.aria}` : rk.aria);
  c.reload.title = reloadRefused ? `${rk.title}\n${reloadRefused}` : rk.title;
  if (rk.armed && state.deskArm) state.deskArm.tell = rk.tell;
}

// A key of the channel's panel pressed. Held or off: said on the message
// line. Apply, Left, Right and Load act at once (Undo takes each back);
// With amp and Remove arm first, and act on the second press.
async function deskChannelPress(which) {
  const v = state.regions && state.regions.chanView;
  if (!v) return;
  const k = v.keys[which];
  if (k.held) { deskRefuse(k.held); return; }
  if (k.off) { deskRefuse(k.off); return; }
  if (k.busy) return;
  const { name, rig } = v;
  const dc = state.deskChannel;
  const armKey = R.deskArmKey(which, name);
  const armed = state.deskArm && state.deskArm.key === armKey ? state.deskArm : null;
  // What a refusal asks a second press for, armed on the key that was pressed.
  const askAgain = (result) => {
    const what = result && result.channel === name && !result.ok ? R.deskAskOf(result) : null;
    if (what && R.deskPanelShows(state.deskPanel.open, "channel", name)) deskArmSet({ key: armKey, what, offer: result.offer });
  };
  if (which === "apply") {
    deskArmClear();
    await changeInput(rig, name, v.keys.change);
  } else if (which === "left" || which === "right") {
    deskArmClear();
    await moveChannel(rig, name, which === "left" ? "up" : "down");
  } else if (which === "load") {
    deskArmClear();
    await loadChannel(name, rig, dc.choice, armed ? armed.offer : {});
    askAgain(state.loadUi.result);
  } else if (which === "amp") {
    if (R.deskArmPress(state.deskArm, armKey) === "arm") { deskArmSet({ key: armKey, what: "restart" }); return; }
    deskArmClear();
    await loadChannel(name, rig, dc.choice, { ...(armed.offer || {}), withAmp: true });
    askAgain(state.loadUi.result);
  } else if (which === "remove") {
    if (R.deskArmPress(state.deskArm, armKey) === "arm") { deskArmSet({ key: armKey, what: "sure" }); return; }
    deskArmClear();
    Object.assign(state.removeUi, { channel: name, rig, result: null, done: null });
    await removeChannel(name, rig, armed.offer || {});
    askAgain(state.removeUi.result);
  } else if (which === "reload") {
    // A reload that restarts the rig or drops unsaved work asks first, on
    // the key; one that is live with nothing to drop goes at once.
    if (!armed && k.needs) { deskArmSet({ key: armKey, what: k.needs, over: k.over, offer: {} }); return; }
    deskArmClear();
    const asked = { ...((armed && armed.offer) || {}) };
    if (armed && armed.what === "restart") asked.restart = true;
    if (armed && armed.what === "discard") asked.discard = true;
    await reload(rig, asked, name);
    // The agent asked after all (the file changed between, another page's
    // edit): its question is the key's, armed again, and not the rack's.
    // Where its panel has gone meanwhile (closed, another channel's), the
    // question goes with it: it is said, as not reloaded, and asked again
    // by the next press. Left set, it would wait unseen on the desk, turn
    // up later in the rack's activity zone, and hide the rack's Reload.
    const ru = state.reloadUi;
    const here = R.deskPanelShows(state.deskPanel.open, "channel", name);
    if (ru.ask && ru.ask.rig === rig && !here) {
      ru.result = R.deskReloadUnasked(ru.ask, name);
      ru.ask = null;
      render();
    } else if (here && ru.ask && ru.ask.rig === rig) {
      const { offer } = ru.ask;
      ru.ask = null;
      deskArmSet({ key: armKey, what: "restart", offer });
    } else if (here && ru.result && !ru.result.ok && ru.result.offer) {
      deskArmSet({ key: armKey, what: ru.result.offer.discard ? "discard" : "sure", offer: ru.result.offer });
    }
  }
}

// The armed key: left alone for CONFIRM_MS (the old Stop's and the desk
// Undo's), it is let go; for the browser tests, longer where they ask
// (`window.SUSHI_TEST_ARM_MS`, set before the page's scripts run).
const DESK_ARM_MS = Math.max(CONFIRM_MS, Number(globalThis.SUSHI_TEST_ARM_MS) || 0);
let deskArmTimer = null;
function deskArmSet(arm) {
  clearTimeout(deskArmTimer);
  state.deskArm = { ...arm, at: Date.now(), tell: null };
  deskArmTimer = setTimeout(() => { deskArmTimer = null; deskArmLetGo(); }, DESK_ARM_MS);
  // Armed during a draw (an old address's Rigs tab opened in `openAddress`,
  // with a revert question still kept for it): drawn once that draw ends,
  // never by a draw inside it.
  if (renderDepth > 0) queueMicrotask(render);
  else render();
}
function deskArmClear() {
  clearTimeout(deskArmTimer);
  deskArmTimer = null;
  state.deskArm = null;
}
function deskArmLetGo() {
  if (!state.deskArm) return;
  deskArmClear();
  render();
}

// ---------------------------------------------------------------- the desk's library
// Rigs, setlists and plugins in the panel (the plan's pull request 10; the
// review's observations 14, 38 to 42, 43 and 45): three tabs of the one
// panel over the rack, opened by the Rig plate's name (Rigs), the Song
// plate's well (Setlists) and the rack's Add (Plugins). Each does what the
// old page's rig column, setlist side and Library drawer do, by the same
// functions and calls: `lifecycle`, `deleteRig`, `save`, `revertTo` and the
// New rig form's own; `openSetlistNamed`, `setlistLeave`, `setlistApply`,
// `createSetlist`, `deleteSetlist`; `addPlugin`, the drawer's add. How each
// key reads is rig.js's (`R.deskRigRows`, `R.deskRigFile`,
// `R.deskRevertKey`, `R.deskSongKeys`, `R.deskSetlistKeys`,
// `R.deskPluginKey`); every key is built once a row, drawn in place, and
// held in place (aria-disabled, never `disabled`) while it cannot act. What
// Undo cannot take back asks on its own key (`R.deskArmPress`): Switch. Go
// on a song is no Undo step either, but never asks (the owner's): it plays.

// The library's tab shown, or null (the panel closed, or showing a plugin
// or a channel, or another screen).
function deskLibTab() {
  const o = state.deskPanel.open;
  return state.screen === "desk" && o && R.deskPanelKind(o) === "library" ? o.name : null;
}

// An opener pressed: the Rig plate (Rigs), the Song plate (Setlists) or Add
// (Plugins, held in Play). On its own tab, it closes; else the panel shows
// its tab, the focus on that tab.
function deskLibraryPress(from) {
  const v = R.deskOpener(from, { locked: state.locked, open: state.deskPanel.open });
  if (v.held) { deskRefuse(v.held); return; }
  // Closed by an opener: the focus back on the one pressed.
  if (v.open) { state.deskPanel.open = { ...state.deskPanel.open, from }; deskPanelClose(true); return; }
  deskArmClear();
  // The Song plate shows the setlist playing, whichever was last looked at.
  const band = from === "song" ? R.setlistPlaying(state.health) : null;
  if (band) openSetlistNamed(band.name, { read: false });
  state.deskPanel.open = { kind: "library", name: v.tab, from };
  deskLibraryOpened(v.tab);
  render();
  deskLibraryFocusTab();
}

// Another of the library's tabs, from its tab or the arrow keys
// (`passing`: on the way through, not an open of it).
function deskLibraryTab(tab, { passing = false } = {}) {
  const p = state.deskPanel;
  if (!p.open || R.deskPanelKind(p.open) !== "library") return;
  if (p.open.name !== tab) {
    deskArmClear();
    p.open = { ...p.open, name: tab };
    deskLibraryOpened(tab, { passing });
    render();
  }
  deskLibraryFocusTab();
}

function deskLibraryFocusTab() {
  const o = state.deskPanel.open;
  const regions = state.regions;
  const el = o && regions && !regions.panel.hidden ? regions.panelTabs.querySelector(`[data-tab="${CSS.escape(o.name)}"]`) : null;
  if (el) el.focus({ preventScroll: true });
}

// What a tab is drawn from, read afresh as it opens. The arrow keys
// passing through Setlists (`passing`) are no open of it: its list is
// left as the poll keeps it.
function deskLibraryOpened(tab, { passing = false } = {}) {
  const ask = state.deskLib.revertAsk;
  state.deskLib.revertAsk = null;
  if (tab === "rigs" && ask && Date.now() - ask.at < DESK_ARM_MS) deskArmSet(ask.arm);
  if (tab === "rigs") {
    inBackground("rigs", () => refreshRigs(true));
    inBackground("rig channels", refreshAllRigChannels);
    deskSavesRead(true);
  } else if (tab === "setlists" && !passing) {
    // What it showed when it was last open stays where it is, held, while
    // it is read again (SONGGUARD; the review of #314): a hand edit
    // meanwhile changes nothing the page watches. A read from before is
    // dropped.
    state.setlistUi.stale = true;
    state.setlistUi.version += 1;
    inBackground("setlists", () => refreshSetlists(true));
  } else if (tab === "plugins") {
    // It adds to this run, and to no other (RUNGUARD).
    state.deskLib.pluginsRun = deskAddRun();
    inBackground("names", refreshNames);
  } else if (tab === "takes") {
    // The old player's read as it opens (GET /takes, never polled).
    readTakes();
  } else if (tab === "pedals") {
    inBackground("midi", () => refreshMidi(true));
  }
}

// The running rig's saves, for Revert (GET /rigs/<rig>/saves, `refreshSaves`,
// the old Revert…'s), read for the rig up, again when it changes, and at
// once where `force` (the tab opened, a save or a revert made).
function deskSavesRead(force = false) {
  const rig = state.health && state.health.ok ? state.health.body.rig || {} : {};
  const name = rig.running ? rig.config_name || null : null;
  const r = state.revert;
  // (The rack's Revert… flag, `r.open`, is not asked: the desk lists the
  // running rig's saves whatever the rack was left showing.)
  if (!name) return;
  if (!force && r.rig === name && r.list) return;
  if (r.rig !== name) Object.assign(r, { rig: name, list: null, choice: null, drop: null, restart: null });
  inBackground("saves", async () => { await refreshSaves(); return false; });
}

// The three tabs, built once, each part in place; the lists in them are
// rebuilt only when what they list changes, and their keys drawn in place.
function deskLibraryBody() {
  const lib = {};
  const key = (id, cls) => deskKey(`desk-lib-key ${cls}`, "", { "data-key": id, onclick: () => deskLibPress(id),
    // Armed: Escape lets it go (and not the panel), and so does the focus leaving it.
    onkeydown: (event) => {
      if (event.key !== "Escape" || !deskLibArmed(id)) return;
      event.preventDefault();
      deskArmLetGo();
    },
    onblur: () => { if (deskLibArmed(id)) deskArmLetGo(); } });
  lib.key = key;
  const section = (title, cls, ...parts) => h("section", { class: `desk-lib-section desk-lib-${cls}`, "aria-label": title },
    h("h3", {}, title), ...parts);
  const row = (...parts) => h("div", { class: "desk-lib-row" }, ...parts);
  const field = (name, label, placeholder, onInput) => {
    const input = h("input", { type: "text", name, class: "desk-lib-field", autocomplete: "off", spellcheck: "false",
      autocapitalize: "none", maxlength: "64", "aria-label": label, placeholder });
    input.addEventListener("input", () => { onInput(input.value); render(); });
    return input;
  };
  const says = () => h("p", { class: "desk-lib-says", role: "status" });

  // Rigs (RIGBOX, #257): New rig, Save as… and Revert… in one row at the
  // top, each opening its part under the row, then the rigs; the panel
  // scrolls as a whole, so the row is in sight however many rigs there are.
  const r = lib.rigs = {};
  r.list = h("div", { class: "desk-lib-list", role: "list", "aria-label": "Rigs in config/rigs" });
  r.newRig = key("r:newrig", "desk-rig-opener");
  r.newRig.setAttribute("aria-controls", "desk-rig-new");
  r.openSaveAs = key("r:open:saveas", "desk-rig-opener");
  r.openSaveAs.setAttribute("aria-controls", "desk-rig-saveas");
  r.openRevert = key("r:open:revert", "desk-rig-opener");
  r.openRevert.setAttribute("aria-controls", "desk-rig-revert");
  r.form = h("div", { class: "desk-newrig", id: "desk-rig-new", hidden: true });
  r.name = field("desk-save-as", "New rig's name", "e.g. electric-board-2", (v) => { state.deskLib.saveAs = v; });
  r.saveAs = key("r:saveas", "desk-lib-wide");
  r.saveBox = h("div", { class: "desk-lib-part desk-lib-saveas", id: "desk-rig-saveas", role: "group", "aria-label": "Save as",
    hidden: true }, row(r.name, r.saveAs));
  r.points = h("div", { class: "desk-lib-list", role: "list", "aria-label": "Saves" });
  r.revertBox = h("div", { class: "desk-lib-part desk-lib-revert", id: "desk-rig-revert", role: "group", "aria-label": "Revert",
    hidden: true }, r.points);
  // Set up… (#408): the set-up screens, over the desk's body.
  r.setup = key("r:setup", "desk-lib-wide desk-rig-setup");
  r.setup.setAttribute("aria-controls", "desk-setup");
  r.el = h("div", { class: "desk-lib-tab", "data-tab": "rigs" },
    section("Rigs", "rigs", h("div", { class: "desk-rig-keys", role: "group", "aria-label": "Rig actions" },
      r.newRig, r.openSaveAs, r.openRevert), r.setup, r.form, r.saveBox, r.revertBox, r.list));

  const s = lib.setlists = {};
  s.pick = h("div", { class: "desk-lib-pick" });
  s.leave = key("s:leave", "desk-lib-mid");
  s.del = key("s:delete", "desk-lib-mid");
  s.says = says();
  s.songs = h("ol", { class: "desk-lib-list desk-songs", "aria-label": "Songs" });
  s.rig = h("div", { class: "desk-lib-pick" });
  s.place = h("div", { class: "desk-lib-pick desk-lib-place" });
  s.add = key("s:add", "desk-lib-mid");
  deskSongDragBind(s, s.add);
  // Where a rig dragged by Add would land (SETLISTDRAG): over the songs,
  // drawn over them, so nothing moves for it.
  s.gap = h("div", { class: "desk-song-gap", "aria-hidden": "true", hidden: true }, h("span", { class: "desk-song-gap-says" }));
  s.name = field("desk-setlist-name", "New setlist's name", "e.g. friday-crown", (v) => { state.setlistUi.newName = v; });
  s.create = key("s:create", "desk-lib-wide");
  s.el = h("div", { class: "desk-lib-tab", "data-tab": "setlists" },
    section("Setlist", "setlist", row(s.pick, s.leave, s.del), s.says),
    section("Songs", "songs", s.songs, s.gap),
    section("Add a song", "add", row(s.rig, s.place, s.add)),
    section("New setlist", "new", row(s.name, s.create)));

  const g = lib.plugins = {};
  g.head = h("h3", {});
  g.place = h("div", { class: "desk-lib-pick desk-lib-place" });
  g.search = h("input", { type: "search", name: "desk-library-search", class: "desk-lib-field", placeholder: "Search",
    "aria-label": "Search the library", autocomplete: "off", spellcheck: "false" });
  g.search.addEventListener("input", () => { state.deskLib.query = g.search.value; deskPluginsFilter(g); });
  g.says = says();
  g.list = h("div", { class: "desk-lib-groups" });
  g.el = h("div", { class: "desk-lib-tab", "data-tab": "plugins" },
    h("section", { class: "desk-lib-section desk-lib-target", "aria-label": "Place" }, g.head, row(g.place, g.search), g.says),
    g.list);

  // Takes (the plan's pull request 12): the old rack's takes folder and
  // Open folder, and the old player's takes, each stem to play or save.
  const t = lib.takes = {};
  t.dir = h("code", { class: "desk-takes-dir" });
  t.well = h("span", { class: "desk-well desk-takes-well" }, t.dir);
  t.open = key("t:open", "desk-lib-wide");
  t.pick = h("div", { class: "desk-lib-pick" });
  t.read = key("t:read", "desk-lib-wide");
  t.says = says();
  // The chosen take's cover (#228), where it has one.
  t.coverImg = h("img", { class: "desk-take-cover-img", alt: "" });
  t.cover = h("span", { class: "desk-take-cover", hidden: true }, t.coverImg);
  t.stems = h("ul", { class: "desk-lib-list desk-stems", "aria-label": "Stems" });
  t.el = h("div", { class: "desk-lib-tab", "data-tab": "takes" },
    section("Folder", "folder", row(t.well, t.open)),
    section("Takes", "takes", row(t.pick, t.read), t.says, t.cover, t.stems));

  // Pedals (the plan's pull request 12): the old rack's PEDALS, the device
  // and its state, each control and what it does, its light and value.
  const d = lib.pedals = {};
  d.device = h("div", { class: "desk-lib-pick desk-pedal-device" });
  d.state = says();
  d.list = h("ul", { class: "desk-lib-list desk-pedal-list", "aria-label": "Pedal controls" });
  d.el = h("div", { class: "desk-lib-tab", "data-tab": "pedals" },
    section("Device", "device", d.device, d.state), section("Controls", "controls", d.list));

  // Messages (the plan's pull request 12; the review's observation 26):
  // the rig's problems, each with Dismiss and Show hidden in the head's
  // row, then every message the page keeps, each whole.
  const m = lib.messages = {};
  m.hidden = h("span", { class: "desk-lib-word" });
  m.show = key("m:show", "desk-lib-wide");
  m.problems = h("ul", { class: "desk-lib-list desk-msg-list", "aria-label": "Problems" });
  m.list = h("ol", { class: "desk-lib-list desk-msg-list", "aria-label": "Messages" });
  m.el = h("div", { class: "desk-lib-tab", "data-tab": "messages" },
    h("section", { class: "desk-lib-section desk-lib-problems", "aria-label": "Problems" },
      h("div", { class: "desk-lib-row desk-msg-head" }, h("h3", {}, "Problems"), m.hidden, m.show), m.problems),
    section("Messages", "messages", m.list));

  // Help (the plan's pull request 12): the old page's links into the guide,
  // each a key, opened here so the guide comes back to the desk.
  const hp = lib.help = {};
  hp.list = h("ul", { class: "desk-lib-list desk-help-list", "aria-label": "Guide pages" },
    R.deskHelpLinks().map((l) => h("li", { class: "desk-help-item" },
      h("a", { class: "desk-key desk-help-link", href: l.href, title: l.title, "data-help": l.which }, l.label))));
  hp.vis = deskVisualiserParts();
  // The address to open on a phone (PHONEURL, the old rack's "Agent on …"
  // line), last, so nothing above it moves for it: a row a key high, each
  // address a link, or a word where there is none (`R.deskPhone`).
  hp.phone = h("div", { class: "desk-lib-row desk-phone-row", role: "group", "aria-label": "Phone" });
  hp.skin = deskSkinParts();
  hp.el = h("div", { class: "desk-lib-tab", "data-tab": "help" }, section("User guide", "guide", hp.list), hp.vis.el,
    hp.skin.el, section("Phone", "phone", hp.phone));

  lib.el = h("div", { class: "desk-lib", hidden: true }, r.el, s.el, g.el, t.el, d.el, m.el, hp.el);
  return lib;
}

// Whether the key `id` of the library is the one armed now.
function deskLibArmed(id) {
  const got = state.regions && state.regions.libViews ? state.regions.libViews.get(id) : null;
  return !!got && got.view.armed;
}

// `el` rebuilt by `build` where `key` changed, the focus given back: to the
// same key or field where it is still there, else to what is now in its
// place (a row deleted: the next row's), else to the open tab.
function deskLibPatch(el, key, build) {
  const active = document.activeElement;
  const parts = () => [...el.querySelectorAll("[data-key], select, input")];
  const had = active && el.contains(active)
    ? { key: active.dataset.key || null, name: active.name || null, at: parts().indexOf(active) } : null;
  const rebuilt = patch(el, key, build);
  if (rebuilt && had) {
    const all = parts();
    const to = (had.key && all.find((c) => c.dataset.key === had.key)) || (had.name && all.find((c) => c.name === had.name))
      || all[Math.min(had.at, all.length - 1)] || null;
    if (to) to.focus({ preventScroll: true });
    else deskLibraryFocusTab();
  }
  return rebuilt;
}

// A library key drawn from its view: its word, held or off in place, armed
// red, its title and name; the line's question where it is armed.
function deskLibKeyDraw(el, k) {
  deskText(el, k.label);
  deskHold(el, k.held);
  if (!k.held && (k.off || k.busy)) el.setAttribute("aria-disabled", "true");
  el.classList.toggle("armed", k.armed);
  // A key that opens a part under it (the Rigs tab's row): open, outlined.
  if (typeof k.expanded === "boolean") {
    el.setAttribute("aria-expanded", String(k.expanded));
    el.classList.toggle("open", k.expanded);
  }
  if (el.title !== k.title) el.title = k.title;
  el.setAttribute("aria-label", k.armed ? `${k.label} ${k.aria}` : k.aria);
  if (k.armed && state.deskArm) state.deskArm.tell = k.tell;
}

// The library drawn for `tab` (null: none shown), on `track`, the rack's
// open chain. Each key's view is kept, with what a press does, by its id.
function deskLibraryDraw(regions, tab, track) {
  const lib = regions.lib;
  for (const t of R.DESK_LIBRARY_TABS) lib[t.id].el.hidden = t.id !== tab;
  if (tab !== "takes") deskStemsPause(regions);
  const views = new Map();
  regions.libViews = views;
  regions.libArmed = false;
  if (!tab) return;
  if (tab === "rigs") deskRigsDraw(lib, views);
  else if (tab === "setlists") deskSetlistsDraw(lib, views);
  else if (tab === "plugins") deskPluginsDraw(lib, views, track);
  else if (tab === "takes") deskTakesDraw(lib, views);
  else if (tab === "pedals") deskPedalsDraw(lib, views);
  else if (tab === "help") { deskVisualiserDraw(lib.help.vis); deskSkinDraw(lib.help.skin); deskPhoneDraw(lib.help.phone); }
  // Messages is drawn once the line's own are gathered (`deskMessagesDraw`,
  // at `renderDesk`'s end); Help's guide is built once and does not change.
  const shown = lib[tab].el;
  for (const el of shown.querySelectorAll("[data-key]")) {
    const got = views.get(el.dataset.key);
    if (got) deskLibKeyDraw(el, got.view);
  }
  regions.libArmed = [...views.values()].some((v) => v.view.armed);
}

// Help's Phone row (PHONEURL): what the agent last said of where it
// listens, kept while it does not answer.
function deskPhoneDraw(el) {
  if (!state.health || !state.health.ok) return;
  const view = R.deskPhone((state.health.body.agent || {}).listen ?? null, location.host);
  el.title = view.title;
  patch(el, JSON.stringify(view), () => (view.word
    ? h("span", { class: "desk-well desk-phone-word" }, view.word)
    : view.urls.map((u) => h("a", { class: "desk-key desk-phone-link", href: u.url, title: `${u.label ? `${u.label}: ` : ""}${view.title}` },
      u.url))));
}

document.addEventListener("sushi-rig:visualiser", (event) => {
  state.visualiser = event.detail || null;
  // Said in answer to Help's own ask (`deskVisualiserDraw`, before the first
  // word from screensaver.js), it arrives inside a render: drawn once that
  // render is over, never one render inside another. Drawn for Help, or
  // where the Load plate's key would change.
  const key = JSON.stringify(R.deskVisualiserKey(state.visualiser, deskIsStacked()));
  if (state.screen === "desk" && (deskLibTab() === "help" || key !== deskVisKeyDrawn)) {
    if (renderDepth > 0) queueMicrotask(render); else render();
  }
});

// Show now refused (by the desk's key or Help's): the reason on the line,
// as a faded key's press says it, so the first press is never silent.
document.addEventListener("sushi-rig:visualiser-refused", (event) => {
  const why = event.detail && event.detail.why;
  const view = why ? R.deskVisualiserKey({ why }, false) : null;
  if (state.screen === "desk" && view && view.off) deskRefuse(view.off);
});

// The Load plate's Visualiser key, drawn (`view`, R.deskVisualiserKey's;
// null on a phone, where there is none) and pressed: it shows the
// visualiser now, through Help's Show now, or says on the line why not.
let deskVisKeyDrawn = null;
function deskVisKeyDraw(el, view) {
  deskVisKeyDrawn = JSON.stringify(view);
  el.hidden = !view;
  if (!view) return;
  deskText(el, view.label);
  if (el.title !== view.title) el.title = view.title;
  el.setAttribute("aria-label", view.aria);
  el.setAttribute("aria-disabled", String(!!view.off));
}
function deskVisKeyPress() {
  const view = R.deskVisualiserKey(state.visualiser, deskIsStacked());
  if (!view) return;
  if (view.off) deskRefuse(view.off);
  else deskVisualiserSet({ show: true });
}

// The visualiser's settings in Help (the plan's pull request 12, its third
// part; the review's observation 27): the old foot line's controls, one a
// word or two each, the detail in its title (`R.deskVisualiser`). They are
// screensaver.js's: what it last said ("sushi-rig:visualiser",
// `state.visualiser`), and a change sent back to it
// ("sushi-rig:visualiser-set"), where the line's own handlers make it, so
// it is kept the one way (`sushi-rig.visualiser`) and the foot line on the
// old page shows it too. Built once, every part at a fixed size; live in
// Play (nothing on the rig changes).
function deskVisualiserSet(detail) {
  document.dispatchEvent(new CustomEvent("sushi-rig:visualiser-set", { detail }));
}
function deskVisualiserParts() {
  const v = {};
  const picker = (name, label, send) => {
    const select = h("select", { name, class: "desk-vis-pick", "aria-label": label });
    select.addEventListener("change", () => send(select.value));
    return { select, el: h("label", { class: "selector desk-vis-field" }, h("span", { class: "label" }, label), select) };
  };
  v.lamp = h("span", { class: "desk-led", "aria-hidden": "true" });
  v.on = deskKey("desk-vis-on", [v.lamp, h("span", {}, "Visualiser")], { role: "switch", "aria-checked": "false",
    name: "desk-vis-on", onclick: () => deskVisualiserSet({ update: { on: v.on.getAttribute("aria-checked") !== "true" } }) });
  v.idle = h("input", { type: "number", name: "desk-vis-idle", class: "desk-vis-idle", step: "1", inputmode: "numeric",
    "aria-label": "Idle time" });
  // Kept as typed until it is let go (Enter, or the focus leaving it), as the line's.
  v.idle.addEventListener("change", () => {
    deskVisualiserSet({ update: { idle: v.idle.value } });
    // What is kept, as the line shows it: a number it refused is put back.
    if (state.visualiser) v.idle.value = String(state.visualiser.settings.idle);
  });
  v.idleField = h("label", { class: "selector desk-vis-field desk-vis-idle-field" }, h("span", { class: "label" }, "Idle time"),
    v.idle, h("span", { class: "desk-vis-unit", "aria-hidden": "true" }, "s"));
  v.show = deskKey("desk-vis-show", "Show now", { name: "desk-vis-show", onclick: () => deskVisualiserSet({ show: true }) });
  v.input = picker("desk-vis-input", "Input", (value) => deskVisualiserSet({ update: { input: value } }));
  // The browser names its inputs only once asked: asked as the picker is opened.
  v.input.select.addEventListener("focus", () => deskVisualiserSet({ inputs: true }));
  v.channel = picker("desk-vis-channel", "Channel", (value) => deskVisualiserSet({ update: { channel: value === "" ? null : value } }));
  v.look = picker("desk-vis-look", "Look", (value) => deskVisualiserSet({ update: { look: value } }));
  v.note = h("span", { class: "desk-well desk-vis-note", "aria-live": "polite" });
  v.el = h("section", { class: "desk-lib-section desk-lib-visualiser", "aria-label": "Visualiser" }, h("h3", {}, "Visualiser"),
    h("div", { class: "desk-lib-row desk-vis-row" }, v.on, v.idleField, v.show),
    h("div", { class: "desk-lib-row desk-vis-row" }, v.input.el, v.channel.el, v.look.el),
    h("div", { class: "desk-lib-row desk-vis-row" }, v.note));
  return v;
}
function deskVisualiserDraw(v) {
  // Asked again where screensaver.js has said nothing yet (it loads after this).
  if (!state.visualiser) deskVisualiserSet({});
  const d = R.deskVisualiser(state.visualiser);
  v.on.setAttribute("aria-checked", String(d.on.checked));
  v.on.title = d.on.title;
  if (document.activeElement !== v.idle) v.idle.value = d.idle.value;
  v.idle.min = String(d.idle.min);
  v.idle.max = String(d.idle.max);
  v.idleField.title = d.idle.title;
  v.show.title = d.show.title;
  for (const [part, view] of [[v.input, d.input], [v.channel, d.channel], [v.look, d.look]]) {
    const sel = part.select;
    const key = JSON.stringify(view.options);
    if (sel.dataset.options !== key) {
      sel.replaceChildren(...view.options.map(([value, text]) => h("option", { value }, text)));
      sel.dataset.options = key;
    }
    sel.value = view.value;
    sel.disabled = !!view.disabled;
    part.el.title = view.title;
  }
  deskText(v.note, d.note.text || "—");
  v.note.title = d.note.title || "What the visualiser last said: why it will not start, or what it heard.";
}

// The skin in Help (the plan's pull request 17; `R.deskSkinChoice`): Rack
// and Glass, a key each, the one in use checked, under the Visualiser.
// skin.js keeps the choice and links Glass (`window.sushiSkin`); a press
// changes the paint and nothing's place or size. None while the desk is
// stacked, which is always Rack, and none where skin.js did not run.
function deskSkinParts() {
  const s = {};
  const choose = (skin) => {
    if (window.sushiSkin) window.sushiSkin.choose(skin);
    render();
  };
  s.keys = R.DESK_SKINS.map(([skin, label]) => deskKey("desk-skin-key", label,
    { role: "radio", "aria-checked": "false", name: "desk-skin", "data-skin": skin, onclick: () => choose(skin) }));
  s.el = h("section", { class: "desk-lib-section desk-lib-skin", "aria-label": "Skin" }, h("h3", {}, "Skin"),
    h("div", { class: "desk-lib-row desk-skin-row", role: "radiogroup", "aria-label": "Skin" }, ...s.keys));
  return s;
}
function deskSkinDraw(s) {
  const choice = window.sushiSkin ? R.deskSkinChoice(window.sushiSkin.chosen(), deskIsStacked()) : null;
  s.el.hidden = !choice;
  if (!choice) return;
  choice.forEach((c, i) => {
    s.keys[i].setAttribute("aria-checked", String(c.checked));
    s.keys[i].classList.toggle("lit", c.checked);
    s.keys[i].title = c.title;
  });
}

const deskLibSays = (el, text, title = "") => {
  deskText(el, text);
  el.title = title;
  el.hidden = !text;
};

// Rigs: every rig with Start or Switch and Delete; New rig and its form;
// Save as; and the running rig's saves, each with Revert.
function deskRigsDraw(lib, views) {
  const r = lib.rigs;
  const key = lib.key;
  const dl = state.deskLib;
  const list = R.deskRigRows(undoBusyHealth(), state.rigs, { byRig: state.rigChannels, locked: state.locked, pending: state.pending,
    arm: state.deskArm, deleting: state.bin.pending });
  // Rebuilt only when the rigs listed change; their words drawn in place, so
  // no key is rebuilt under a finger as each rig's channels are read.
  deskLibPatch(r.list, JSON.stringify([list.rows.map((x) => [x.name, x.up]), list.problem, list.none, !!state.rigs]), () => {
    if (!state.rigs) return h("p", { class: "desk-lib-says" }, "Reading…");
    if (!list.rows.length) {
      const why = list.none || list.problem || "";
      return h("p", { class: "desk-lib-says", title: why }, list.none ? "No rigs yet" : R.shortSaid(why));
    }
    return list.rows.map((x) => h("div", { class: `desk-lib-item${x.up ? " up" : ""}`, role: "listitem", "data-rig": x.name },
      h("span", { class: "desk-lib-name", title: x.name }, x.name),
      h("span", { class: "desk-lib-word" }),
      key(`r:go:${x.name}`, "desk-lib-mid"), key(`r:del:${x.name}`, "desk-lib-mid")));
  });
  for (const x of list.rows) {
    const word = r.list.querySelector(`[data-rig="${CSS.escape(x.name)}"] .desk-lib-word`);
    if (word) {
      deskText(word, x.word);
      word.title = x.title;
    }
    views.set(`r:go:${x.name}`, { view: x.go, run: () => lifecycle(x.op, x.name) });
    views.set(`r:del:${x.name}`, { view: x.del, run: () => deskDeleteRig(x.name) });
  }

  // The part open under the row (`R.deskRigOpen`), one at a time. New
  // rig: the New rig screen's own form, in the panel, while it is open in
  // Edit (Play holds making a rig, and the form with it).
  const formOpen = dl.rigOpen === "new" && !state.locked;
  const save = R.saveView(undoBusyHealth(), null, state.saving, state.log, clock);
  const file = R.deskRigFile(save, { locked: state.locked, name: dl.saveAs, newOpen: formOpen });
  views.set("r:newrig", { view: file.newRig, run: () => {
    dl.rigOpen = formOpen ? null : "new";
    if (dl.rigOpen === "new") { inBackground("roles", refreshRoles); inBackground("rig channels", () => refreshAllRigChannels(true)); }
    render();
  } });
  const openers = R.deskRigOpeners(dl.rigOpen, { running: save.running });
  for (const [id, part, view] of [["r:open:saveas", "saveas", openers.saveAs], ["r:open:revert", "revert", openers.revert]]) {
    views.set(id, { view, run: () => { dl.rigOpen = R.deskRigOpen(dl.rigOpen, part); render(); } });
  }
  r.saveBox.hidden = dl.rigOpen !== "saveas";
  r.revertBox.hidden = dl.rigOpen !== "revert";
  r.form.hidden = !formOpen;
  if (formOpen) {
    const nr = state.newRig;
    const choices = R.roleChoices(state.roles);
    if (!nr.touched && nr.channels.length === 0 && choices.inputs.length) nr.channels.push(R.newChannel(choices, []));
    if (!filesReady()) patch(r.form, "reading", () => h("p", { class: "desk-lib-says" }, "Reading…"));
    else newRigRegion(r.form);
  }

  views.set("r:saveas", { view: file.saveAs, run: () => deskSaveAs() });
  views.set("r:setup", { view: R.deskSetupOpener(state.setup.open), run: () => (state.setup.open ? setupClose() : setupOpen()) });
  if (document.activeElement !== r.name && r.name.value !== dl.saveAs) r.name.value = dl.saveAs;

  deskSavesRead(false);
  const rig = save.running;
  const rows = rig && state.revert.rig === rig ? R.revertRows(state.revert.list, Date.now(), clockDay) : null;
  // Rebuilt only when the points change; how long ago each was, in place.
  // (Loading, unreadable and empty all list no rows: each is in the key.)
  deskLibPatch(r.points, JSON.stringify([rig, rows ? [rows.loading, rows.problem, rows.empty, rows.notes,
    rows.rows.map((x) => [x.id, x.title, x.sub, x.current])] : null]), () => {
    if (!rig) return h("p", { class: "desk-lib-says" }, "—");
    if (!rows || rows.loading) return h("p", { class: "desk-lib-says" }, "Reading…");
    if (rows.problem) return h("p", { class: "desk-lib-says", title: rows.problem }, "Unreadable");
    if (rows.empty) return h("p", { class: "desk-lib-says", title: rows.notes.join(" ") }, "No saves yet");
    return rows.rows.map((row) => h("div", { class: `desk-lib-item${row.current ? " up" : ""}`, role: "listitem", "data-point": row.id },
      h("span", { class: "desk-lib-name desk-lib-point", title: [row.title, row.sub].filter(Boolean).join(" · ") }, row.title),
      h("span", { class: "desk-lib-word", title: row.current ? "The file is this save now." : row.sub }),
      key(`r:rev:${row.id}`, "desk-lib-mid")));
  });
  for (const row of rows ? rows.rows : []) {
    const word = r.points.querySelector(`[data-point="${CSS.escape(row.id)}"] .desk-lib-word`);
    if (word) deskText(word, row.current ? "Now" : row.ago || "");
    views.set(`r:rev:${row.id}`, { view: R.deskRevertKey(row, { rig, locked: state.locked, arm: state.deskArm,
      pending: state.revert.pending, off: file.revertOff }), run: (armed) => deskRevert(rig, row, armed) });
  }
}

// Setlists: the one shown (a select of them all), Leave and Delete; its
// songs, each with Go, Up, Down and Remove; a song added; a new setlist.
function deskSetlistsDraw(lib, views) {
  const s = lib.setlists;
  const key = lib.key;
  const ui = state.setlistUi;
  const list = state.setlists;
  const band = R.setlistPlaying(state.health);
  const choices = R.deskSetlistChoices(list, band || (list && list.ok ? list.body.playing : null));
  const open = openSetlist();
  const rows = open ? R.setlistRows(open.songs, open.current) : [];
  const rig = state.health && state.health.ok ? state.health.body.rig || {} : {};
  const running = rig.running ? rig.config_name || null : null;
  const playing = band || (open && open.current !== null ? { name: open.name, song: open.current } : null);
  deskLibPatch(s.pick, JSON.stringify([choices, ui.open]), () => (choices.length
    ? h("select", { name: "desk-setlist", class: "desk-lib-select", "aria-label": "Setlist",
      title: (choices.find((c) => c.value === ui.open) || {}).title || null,
      onchange: (event) => { openSetlistNamed(event.target.value); render(); } },
    choices.map((c) => h("option", { value: c.value, selected: c.value === ui.open, title: c.title }, c.label)))
    : h("span", { class: "desk-lib-says desk-lib-none", title: list && !list.ok ? `config/setlists/ could not be read: ${list.reason}` : "" },
      !list ? "Reading…" : !list.ok ? "Unreadable" : "No setlists yet")));
  const unread = ui.open && !open ? (ui.answer && !ui.answer.ok ? ["Unreadable", ui.answer.reason] : ["Reading…", ""]) : null;
  // Shown, but being read again (SONGGUARD): the rows stay where they
  // are, each key held, saying so in its title and on a press. Not on the
  // line above them: a word there would move every row down.
  const reading = !!open && !!ui.stale;
  deskLibSays(s.says, unread ? unread[0] : open && !rows.length ? "No songs yet" : "", unread ? unread[1] : "");

  const pending = ui.pending === "song" || !!state.pending;
  const editing = ui.pending === "edit";
  // An Undo in flight (#393): the agent is busy with it until it answers, so
  // every setlist key waits for that, as for an edit. This page's, or
  // another's, as /health says (`busy: "undo"`, the review of #410).
  const undoing = !!state.undo.pending || R.agentBusy(state.health) === "undo";
  // Rebuilt only when the songs change, not as one becomes the current one.
  deskLibPatch(s.songs, JSON.stringify([open ? open.name : null, rows.map((x) => [x.rig, x.title, x.missing])]), () => rows.map((row) => h("li", {
    class: `desk-lib-song${row.missing ? " missing" : ""}`, "data-index": row.index, "data-rig": row.rig },
  h("span", { class: "desk-lib-n" }, String(row.n)),
  h("span", { class: "desk-lib-name", title: row.missing ? row.why : `Song ${row.n}: ${row.rig}` }, row.title),
  h("span", { class: "desk-lib-tag" }),
  key(`s:go:${row.index}`, "desk-lib-go"), key(`s:up:${row.index}`, "desk-lib-step"),
  key(`s:down:${row.index}`, "desk-lib-step"), key(`s:rm:${row.index}`, "desk-lib-mid"))));
  rows.forEach((row, i) => {
    const k = R.deskSongKeys(row, { setlist: open.name, count: rows.length, locked: state.locked, running, playing,
      pending, editing, reading, undoing });
    const li = s.songs.children[i];
    if (li) {
      li.classList.toggle("current", k.tag === "Now");
      const tag = li.querySelector(".desk-lib-tag");
      deskText(tag, k.tag);
      tag.title = k.tagTitle;
    }
    const edit = (op) => () => deskSetlistEdit(op, row, open);
    views.set(`s:go:${row.index}`, { view: k.go, run: () => deskGo(open, playing, row.index) });
    views.set(`s:up:${row.index}`, { view: k.up, run: edit("up") });
    views.set(`s:down:${row.index}`, { view: k.down, run: edit("down") });
    views.set(`s:rm:${row.index}`, { view: k.remove, run: edit("remove") });
  });

  // A song added: the rig chosen, at the place chosen (the old drawer's
  // Place, `state.setlistUi.place`), each rig said with where it is already.
  const dl = state.deskLib;
  const rigChoices = open ? R.deskSongChoices(state.rigs, open.songs) : [];
  if (dl.addRig && !rigChoices.some((c) => c.value === dl.addRig)) dl.addRig = "";
  deskLibPatch(s.rig, JSON.stringify([rigChoices, dl.addRig]), () => h("select", { name: "desk-song-rig", class: "desk-lib-select",
    "aria-label": "Rig to add", disabled: !rigChoices.length, onchange: (event) => { dl.addRig = event.target.value; render(); } },
  h("option", { value: "" }, open ? "Choose a rig…" : "No setlist"),
  rigChoices.map((c) => h("option", { value: c.value, selected: c.value === dl.addRig, title: c.title }, c.label))));
  const places = R.placeChoices(open ? open.songs : []);
  if (!places.some((c) => c.value === ui.place)) ui.place = "end";
  deskLibPatch(s.place, JSON.stringify([places, ui.place]), () => h("select", { name: "desk-song-place", class: "desk-lib-select",
    "aria-label": "Place", title: "Where Add puts the song", disabled: !open,
    onchange: (event) => { ui.place = event.target.value; render(); } },
  places.map((c) => h("option", { value: c.value, selected: c.value === ui.place }, c.label))));

  const taken = list && list.ok ? list.body.setlists.map((x) => x.name) : [];
  const keys = R.deskSetlistKeys({ open: open ? open.name : null, locked: state.locked, playing, pending, editing,
    rig: dl.addRig || null, name: ui.newName, taken, kept: deskKeptSetlist(), undoing });
  if (document.activeElement !== s.name && s.name.value !== ui.newName) s.name.value = ui.newName;
  views.set("s:leave", { view: keys.leave, run: () => setlistLeave() });
  views.set("s:delete", { view: keys.del, run: async () => { await deleteSetlist(open.name); ui.focus = null; } });
  views.set("s:add", { view: keys.add, run: async () => {
    const at = R.placeIndex(ui.place, open.songs.length);
    await setlistApply({ op: "add", rig: dl.addRig, at }, open);
    ui.focus = null;
  } });
  views.set("s:create", { view: keys.create, run: async () => { await createSetlist(); ui.focus = null; } });
}

// A song's Go (SONGGUARD): what its list showed, `open` as read and
// `playing` as its key was drawn (`R.deskGoCall`), by the song request
// every song change takes. Refused `changed`, the list is dropped and read
// again (`songRequest`): nothing is offered to press until it is.
async function deskGo(open, playing, index) {
  const call = R.deskGoCall({ setlist: open.name, songs: open.songs, playing }, index);
  await songRequest("play", [call.path, call.json]);
}

// An edit of a song (Up, Down, Remove), the setlist's own call
// (`setlistApply`), the focus following the song moved, or staying in the
// place of the song removed.
async function deskSetlistEdit(op, row, open) {
  const edit = op === "remove" ? { op: "remove", index: row.index }
    : { op: "move", from: row.index, to: row.index + (op === "up" ? -1 : 1) };
  await setlistApply(edit, open);
  state.setlistUi.focus = null;
  if (op === "remove") return;
  const regions = state.regions;
  const to = regions ? regions.lib.setlists.songs.querySelector(`[data-key="s:${op}:${edit.to}"]`) : null;
  if (to && regions.lib.setlists.songs.contains(document.activeElement)) to.focus({ preventScroll: true });
}

// The run the Plugins tab adds to (`R.deskPluginsRun`): the one up, as
// `shownRun` names it; none while no rig is up, so a tab opened then takes
// the first run that comes up.
function deskAddRun() {
  const rig = state.health && state.health.ok ? state.health.body.rig || {} : {};
  return rig.running ? shownRun() : null;
}

// Plugins: the library by kind, searchable, each with Add, at the place
// chosen on the rack's open chain.
function deskPluginsDraw(lib, views, track) {
  const g = lib.plugins;
  const key = lib.key;
  const dl = state.deskLib;
  const chain = track ? (track.isMaster ? "Master" : track.name) : null;
  deskText(g.head, chain ? `Add to ${chain}` : "Add");
  // Opened on another run than the one up now (a switch, a restart), it
  // adds nothing until it is opened again (RUNGUARD).
  const run = R.deskPluginsRun(dl.pluginsRun, deskAddRun(), shownRigName());
  dl.pluginsRun = run.run;
  // The place chosen, kept for its chain and run (`R.deskAddChosen`); one
  // that has gone kept and refused (PLACEGONE, `R.deskAddPlaces`).
  const on = track ? track.name : null;
  const places = R.deskAddPlaces(track, R.deskAddChosen(dl.place, on, run.run));
  deskLibPatch(g.place, JSON.stringify([places.choices, places.value]), () => h("select", { name: "desk-add-place",
    class: "desk-lib-select", "aria-label": "Place", title: "Where Add puts the plugin on the chain", disabled: !places.choices.length,
    onchange: (event) => { dl.place = { key: event.target.value, chain: on, run: dl.pluginsRun }; render(); } },
  places.choices.length ? places.choices.map((c) => h("option", { value: c.value, selected: c.value === places.value,
    disabled: !!c.gone, title: c.gone ? places.gone.title : null }, c.label))
    : h("option", { value: "" }, "No chain")));
  const blocked = run.changed || R.addBlocked({ health: undoBusyHealth(), track, slot: places.slot, locked: false });
  const gone = blocked ? null : places.gone;
  // Said in the tab's own line while it stands, as "Rig changed" is, and by
  // Add's title and a press of it (on the message line and in Messages).
  // That line keeps its place whether it says anything or not, so nothing
  // under it moves as it comes and goes.
  deskLibSays(g.says, run.changed ? "Rig changed" : blocked ? R.shortSaid(blocked, 60) : gone ? gone.text : "",
    blocked || (gone ? gone.title : ""));
  g.says.hidden = false;
  deskLibPatch(g.list, JSON.stringify([state.library ? state.library.plugins.map((x) => x.uri) : null, state.libraryError]), () => {
    if (!state.library) {
      return h("p", { class: "desk-lib-says", title: state.libraryError || "" }, state.libraryError ? "Library unreadable" : "Reading…");
    }
    return R.libraryGroups(state.library).map((grp) => h("section", { class: "desk-lib-group", "data-kind": grp.id || "other",
      "aria-label": grp.label }, h("h3", {}, grp.label),
    grp.entries.map((entry) => {
      const v = R.libraryEntry(entry);
      return h("div", { class: "desk-lib-item desk-lib-plugin", "data-uri": entry.uri, "data-group": grp.label },
        h("span", { class: "desk-lib-who" }, h("span", { class: "desk-lib-name", title: entry.name }, entry.name),
          h("span", { class: "desk-lib-bundle", title: v.bundle }, v.bundle)),
        h("span", { class: "desk-lib-word" }), key(`p:add:${entry.uri}`, "desk-lib-mid"));
    })));
  });
  const slotKey = track && places.slot ? `${track.name}\u0000${places.slot.key}` : null;
  const adding = slotKey ? state.adding.get(slotKey) : null;
  const flying = namesInFlight();
  const place = places.choices.find((c) => c.value === places.value);
  for (const entry of state.library ? state.library.plugins : []) {
    views.set(`p:add:${entry.uri}`, { view: R.deskPluginKey(entry, { locked: state.locked, blocked, changed: run.changed, gone,
      adding: adding && !adding.done ? adding.shown : null, chain, place: place ? place.label : null }),
    run: () => deskAddPlugin(entry, track, places.slot) });
  }
  // What an entry would do to the chain's width, or that it is mono, in a word.
  for (const item of g.list.querySelectorAll(".desk-lib-plugin")) {
    const entry = state.library.plugins.find((x) => x.uri === item.dataset.uri);
    const v = R.libraryEntry(entry);
    const warning = !blocked && v.addable && track && places.slot
      ? R.addWarning(track, places.slot, entry, R.addName(entry, liveBody(), flying).shown) : null;
    const word = item.querySelector(".desk-lib-word");
    deskText(word, warning ? "Narrows" : v.mono ? "Mono" : "");
    word.title = warning ? warning.text : v.mono ? R.MONO_TITLE : "";
    word.classList.toggle("warn", !!warning);
  }
  deskPluginsFilter(g);
}

// The search, applied in place: what does not match hidden, a kind with
// nothing left too.
function deskPluginsFilter(g) {
  const query = state.deskLib.query;
  for (const group of g.list.querySelectorAll(".desk-lib-group")) {
    let shown = 0;
    for (const item of group.querySelectorAll(".desk-lib-plugin")) {
      const entry = state.library.plugins.find((x) => x.uri === item.dataset.uri);
      const match = !!entry && R.libraryMatch(entry, item.dataset.group, query);
      item.hidden = !match;
      if (match) shown++;
    }
    group.hidden = !shown;
  }
}

// ---------------------------------------------------------------- the panel's Takes, Pedals, Messages and Help
// The plan's pull request 12, its second part: what the old page does and
// the desk could not, each a tab of the panel. Takes: the old rack's takes
// folder (`takesRegion`'s, Open folder's call `openTakesFolder`) and the
// old player's takes (`readTakes`, the browser's own audio element on GET
// /takes/{take}/{file}). Pedals: the old rack's PEDALS (`pedalsRegion`'s
// rows, `dropPedalLine`). Messages: what the old activity zone keeps
// (`state.activity`'s items and its "+n" history, gathered as the line is)
// and the old status zone's problems (`problems`, dismissed by
// `dismissKeys`, shown again by `showAgain`). Help: the old page's links
// into the guide. How each key reads is rig.js's (`R.deskTakes`,
// `R.deskDropKey`, `R.deskPedalsNone`, `R.deskMessageRows`,
// `R.deskProblemRows`, `R.deskHelpLinks`); each is drawn as the library's
// are, held in place in Play, and none asks.

// What the desk's Messages took off the line that is not the desk's own to
// clear (the old player's failure): each by the object said.
const deskGone = new WeakSet();

// Every stem's audio paused: the Takes tab no longer shows (another tab,
// the panel closed, the screen changed), as the old player stops on close.
function deskStemsPause(regions) {
  const stems = regions && regions.lib ? regions.lib.takes.stems : null;
  if (!stems) return;
  for (const audio of stems.querySelectorAll("audio")) if (!audio.paused) audio.pause();
}

function deskTakesDraw(lib, views) {
  const t = lib.takes;
  const ui = state.player;
  const body = state.record && state.record.ok ? state.record.body : null;
  const recording = body && body.state === "recording" ? body.name : null;
  const v = R.deskTakes(state.health, state.takesOpen, ui, { recording, locked: state.locked });
  deskText(t.dir, v.dir);
  t.well.title = v.dirTitle;
  views.set("t:open", { view: v.open, run: () => openTakesFolder() });
  views.set("t:read", { view: v.read, run: () => readTakes() });
  deskLibPatch(t.pick, JSON.stringify([v.takes.map((x) => [x.name, x.text, x.title]), v.chosen ? v.chosen.name : null]), () => {
    if (!v.takes.length) return h("span", { class: "desk-lib-says desk-lib-none" }, "—");
    const select = h("select", { name: "desk-take", class: "desk-lib-select", "aria-label": "Take",
      title: v.chosen ? v.chosen.title || v.chosen.text : "" },
    v.takes.map((x) => h("option", { value: x.name, title: x.title || null }, x.text)));
    select.value = v.chosen ? v.chosen.name : "";
    select.addEventListener("change", () => { ui.chosen = select.value; render(); });
    return select;
  });
  deskLibSays(t.says, v.said || "", v.saidTitle);
  // Rebuilt only when the take chosen or its stems change, so a stem that
  // is playing is never rebuilt by a poll.
  const take = v.chosen;
  deskTakeCover(t.cover, t.coverImg, take && take.cover
    ? { src: take.cover, title: `${take.name}: a frame of the visualiser as the take stopped` } : null);
  deskLibPatch(t.stems, JSON.stringify(take ? [take.name, take.stems] : null), () => (!take ? null
    : take.stems.map((st) => h("li", { class: "desk-lib-item desk-stem", "data-file": st.file },
      h("span", { class: "desk-lib-name desk-stem-name", title: st.file }, st.label),
      h("audio", { class: "desk-stem-audio", controls: "", preload: "none", src: st.src, "aria-label": `${take.name}: ${st.label}` }),
      h("a", { class: "desk-key desk-lib-key desk-lib-mid desk-stem-save", href: st.save, download: st.file,
        title: `Save ${st.file}`, "aria-label": `Save ${st.label}` }, "Save")))));
}

function deskPedalsDraw(lib, views) {
  const d = lib.pedals;
  const board = pedalBoard();
  const pu = state.pedalUi;
  const shown = pedalsShown(board) || board.choose.length > 0;
  const device = shown && board.controller ? R.pedalDeviceState(state.health, board.controller) : null;
  const rows = shown ? R.pedalSummary(board, pu.lights, Date.now()) : [];
  // The device, where the machine has several and the rig's map names none.
  deskLibPatch(d.device, JSON.stringify([board.choose, board.controller]), () => {
    if (!board.choose.length) return null;
    const select = h("select", { name: "desk-pedal-device", class: "desk-lib-select", "aria-label": "Pedal device",
      title: "The device this rig's pedal map is for" }, board.choose.map((n) => h("option", { value: n }, n)));
    select.value = board.controller || board.choose[0];
    select.addEventListener("change", () => { pu.device = select.value; render(); });
    return select;
  });
  const none = shown ? null : R.deskPedalsNone(board, state.midi);
  if (none) deskLibSays(d.state, none.text, none.title);
  else if (device) deskLibSays(d.state, `${board.controller} · ${device.text}`, device.title || device.link || "");
  else deskLibSays(d.state, board.problem ? R.shortSaid(board.problem) : "", board.problem || "");
  d.state.dataset.state = device ? device.state : "";
  deskLibPatch(d.list, JSON.stringify(rows.map((r) => [r.control, r.name, r.does, r.fixed, r.assigned, r.title,
    r.stale ? [r.stale.text, r.stale.title] : null])), () => rows.map((r) => h("li", {
    class: `desk-pedal-row${r.assigned ? " assigned" : ""}${r.job ? " job" : ""}`, "data-control": r.control },
  h("span", { class: "desk-pedal-heard", "aria-hidden": "true" }),
  h("strong", { class: "desk-pedal-name" }, r.name),
  h("span", { class: "desk-pedal-does", title: r.title || r.does }, r.does),
  h("span", { class: "desk-pedal-tag", title: r.fixed ? "Its job is the machine file's: the same on every rig." : "" }, r.fixed ? "Every rig" : ""),
  h("span", { class: "desk-pedal-value" }),
  h("span", { class: "sr-only desk-pedal-said" }),
  r.stale ? h("div", { class: "desk-pedal-stale" },
    h("span", { class: "desk-pedal-old", title: r.stale.title }, r.stale.text), lib.key(`p:drop:${r.control}`, "desk-lib-mid")) : null)));
  for (const r of rows) {
    if (r.stale) views.set(`p:drop:${r.control}`, { view: R.deskDropKey(r.stale, { locked: state.locked, pending: !!pu.pending }),
      run: () => dropPedalLine(r.stale.drop) });
    const li = [...d.list.children].find((el) => el.dataset.control === r.control);
    if (!li) continue;
    li.classList.toggle("lit", r.lit);
    li.classList.toggle("heard-once", r.heard);
    const heard = r.lit ? "heard just now" : r.heard ? "heard before" : "not heard yet";
    li.title = `${r.name}: ${heard}`;
    deskText(li.querySelector(".desk-pedal-said"), heard);
    deskText(li.querySelector(".desk-pedal-value"), r.value === null || r.value === undefined ? "" : String(r.value));
  }
}

// Messages, drawn at the end of `renderDesk`, from what the line was given
// (`items`, numbered and timed) and the old zone's past (`history`).
function deskMessagesDraw(regions, items) {
  const lib = regions.lib;
  const m = lib.messages;
  const views = regions.libViews;
  const pv = R.deskProblemRows(problems(), state.dismissed);
  deskText(m.hidden, pv.word);
  m.hidden.title = pv.show.title;
  views.set("m:show", { view: pv.show, run: () => showAgain(pv.hidden) });
  const when = (at) => (at ? clock(at) : "");
  // None shown: nothing wrong, or (the lamps still say it) all of it hidden.
  deskLibPatch(m.problems, JSON.stringify([pv.count > 0, pv.rows.map((r) => [r.key, r.title, r.text, when(r.at)])]), () => (!pv.rows.length
    ? h("li", { class: "desk-lib-says desk-msg-none" }, pv.count ? "All hidden" : "Nothing wrong")
    : pv.rows.map((r) => h("li", { class: "desk-msg-row bad", "data-problem": r.key },
      h("span", { class: "desk-msg-at" }, when(r.at)),
      h("span", { class: "desk-msg-words" }, h("strong", {}, r.title), r.text ? h("span", { class: "desk-msg-whole" }, r.text) : null),
      lib.key(`m:dis:${r.key}`, "desk-lib-mid")))));
  for (const r of pv.rows) views.set(`m:dis:${r.key}`, { view: r.dismiss, run: () => dismissKeys([r.key], r.from) });
  const agentBusy = R.agentBusy(undoBusyHealth());
  const busy = state.pending ? R.busyWord({ start: "up", stop: "down" }[state.pending.op] || state.pending.op)
    : agentBusy ? R.busyWord(agentBusy) : null;
  const rows = R.deskMessageRows(items, state.activity.history, { locked: state.locked, arm: state.deskArm, busy });
  const byId = new Map(items.map((i) => [i.id, i]));
  deskLibPatch(m.list, JSON.stringify(rows.map((r) => [r.id, r.title, r.text, r.tone, when(r.at), !!r.clear, !!r.restart,
    r.standing])), () => (!rows.length
    ? h("li", { class: "desk-lib-says desk-msg-none", title: "Nothing has been said on the message line since this page opened." }, "Nothing yet")
    : rows.map((r) => h("li", { class: `desk-msg-row ${r.tone}${r.standing ? " standing" : ""}`, "data-msg": r.id },
      h("span", { class: "desk-msg-at" }, when(r.at)),
      h("span", { class: "desk-msg-words" }, h("strong", {}, r.title), r.text ? h("span", { class: "desk-msg-whole" }, r.text) : null,
        r.elsewhere ? h("span", { class: "desk-msg-from", title: "Not from this page: another page, the CLI or a pedal did it." }, "Elsewhere") : null),
      r.clear ? lib.key(`m:clr:${r.id}`, "desk-lib-mid") : r.restart ? lib.key(`m:rst:${r.id}`, "desk-lib-mid")
        : h("span", { class: "desk-msg-gap", "aria-hidden": "true" })))));
  for (const r of rows) {
    const item = byId.get(r.id);
    if (r.clear && item && item.dismiss) views.set(`m:clr:${r.id}`, { view: r.clear, run: () => item.dismiss() });
    if (r.restart && item) views.set(`m:rst:${r.id}`, { view: r.restart, run: (armed) => deskRestartNow(item.restart, armed) });
  }
  // An arm for a key here that is no longer drawn armed (its row gone: the
  // rig restarted elsewhere) is let go.
  const arm = state.deskArm;
  if (arm && arm.panel === "library" && arm.tab === "messages" && !rows.some((r) => r.restart && r.restart.armed)) deskArmClear();
  for (const el of m.el.querySelectorAll("[data-key]")) {
    const got = views.get(el.dataset.key);
    if (got) deskLibKeyDraw(el, got.view);
  }
}

// The keys laid over the line, the Record well, the Pedals lamp and the
// Load well: lit
// while their tab shows, and each one's title the part's own, then what
// it opens, so a hover reads both.
function deskHitsDraw(regions) {
  for (const [from, el, host] of [["msg", regions.msgHit, regions.msg], ["takes", regions.recHit, regions.recWell],
    ["pedals", regions.pedalsHit, regions.lamps.get("pedals")], ["load", regions.loadHit, regions.loadWell]]) {
    const v = R.deskOpener(from, { locked: state.locked, open: state.deskPanel.open });
    el.setAttribute("aria-expanded", String(v.open));
    host.classList.toggle("open", v.open);
    const title = [host.title, v.title].filter(Boolean).join("\n");
    if (el.title !== title) el.title = title;
  }
}

// A library key pressed. Held or off: said on the message line. A key that
// asks arms on its first press and acts on its second; the rest act at once.
async function deskLibPress(id) {
  const got = state.regions && state.regions.libViews ? state.regions.libViews.get(id) : null;
  if (!got) return;
  const k = got.view;
  if (k.held) { deskRefuse(k.held); return; }
  if (k.off) { deskRefuse(k.off); return; }
  if (k.busy) return;
  const armed = k.armKey && R.deskArmPress(state.deskArm, k.armKey) === "act" ? state.deskArm : null;
  if (k.asks && !armed) {
    deskArmSet({ key: k.armKey, what: k.asks, panel: "library", tab: deskLibTab() });
    return;
  }
  deskArmClear();
  await got.run(armed);
}

// Restart (`R.deskMessageRows`), its second press: the agent's
// restart of `rig`, said on the line as every restart is (`lifecycle`).
// Refused over unsaved work, the key asks again ("Drop?"), and a press then
// drops it, as the amp card's Amp on does.
async function deskRestartNow(rig, armed) {
  const discard = !!armed && armed.what === "discard";
  const before = state.failures[0];
  await lifecycle("restart", rig, discard ? { discard: true } : {});
  const said = state.failures[0];
  if (said && said !== before && said.code === "unsaved" && !discard && deskLibTab() === "messages") {
    deskArmSet({ key: R.deskArmKey("restart", rig), what: "discard", panel: "library", tab: "messages" });
  }
}

// Delete: the rack's (`deleteRig`), said on the line, Undo putting it back.
async function deskDeleteRig(name) {
  await deleteRig(name);
  state.bin.focus = null;
  if (!state.bin.said) state.notice = { text: `Deleted ${name}`, title: `config/rigs/${name}.yaml is in the bin: Undo puts it back.` };
  render();
}

// Save as: the rack's (`save` with a name), the field emptied once it is done.
async function deskSaveAs() {
  const out = await save(state.deskLib.saveAs);
  if (out && out.ok) {
    state.deskLib.saveAs = "";
    render();
  }
  deskSavesRead(true);
}

// Revert: the rack's (`revertTo`), at once; where the agent asks over
// unsaved changes or a restart, the key arms with that question, and its
// second press sends the answer, as the rack's "Drop changes?" and
// "Restart?" did.
async function deskRevert(rig, row, armed) {
  const discard = !!armed && (armed.what === "discard" || !!armed.discard);
  const restart = !!armed && armed.what === "restart";
  await revertTo(rig, row, discard, restart);
  const r = state.revert;
  const what = R.deskRevertAsk(r.drop ? { ok: false, code: "unsaved" } : r.restart ? { ok: false, code: "restarts" } : null);
  const kept = r.restart ? !!r.restart.discard : discard;
  Object.assign(r, { drop: null, restart: null });
  const arm = what ? { key: R.deskArmKey("revert", `${rig}\u0000${row.id}`), what, discard: kept, panel: "library", tab: "rigs" } : null;
  if (arm && deskLibTab() === "rigs") {
    deskArmSet(arm);
  } else {
    // Another tab, or the panel closed, before the agent answered: the
    // question is said on the line, and kept for the Rigs tab's return.
    if (arm) {
      const tell = R.deskRevertKey(row, { rig, arm }).tell;
      state.notice = { text: "Not reverted", title: `${tell}.` };
      state.deskLib.revertAsk = { arm, at: Date.now() };
    }
    render();
  }
  deskSavesRead(true);
}

// Add: the drawer's add (`addPlugin`), for the rack's open chain at the place
// chosen; said on the line, the panel staying open.
async function deskAddPlugin(entry, track, slot) {
  if (!track || !slot) return;
  const key = `${track.name}\u0000${slot.key}`;
  // For the run the tab was opened on: `addPlugin` refuses it on another.
  await addPlugin({ track: track.name, slot, run: state.deskLib.pluginsRun }, entry,
    (why) => { fail(`Not added: ${entry.name}`, { reason: why }); render(); }, () => render(),
    { changed: () => deskRefuse(R.DESK_ADD_RIG_CHANGED) });
  const now = state.adding.get(key);
  if (now && now.done) {
    state.notice = { text: `Added ${now.done}`, title: `${now.done} added to ${track.name}. Undo takes it out.` };
    // Forgotten as the rack's place forgets it, once its unit can be drawn.
    setTimeout(() => { if (state.adding.get(key) === now) state.adding.delete(key); }, 5000);
  }
  render();
}

// ---------------------------------------------------------------- the desk's Rig plate
// Start or Stop, and Save (the plan's pull request 11; #280's point 7, the
// review's observations 25, 32 and 44), either side of the rig's name. How
// each reads is rig.js's (`R.deskPowerKey`, `R.deskSaveKey`); a press makes
// the old page's own call, `lifecycle` and `save`, so the line, Undo and the
// rigs see the same. Stop asks on its own key (`R.deskArmPress`), in Play
// and in Edit: a first press arms it, "Sure?", and the line says what a
// second does; left alone (DESK_ARM_MS), Escape, or the focus leaving lets
// it go. Start starts the last rig up in this browser (`lastRig`), at once;
// with none kept, it opens the Rigs tab to choose one.

function deskPowerView() {
  return R.deskPowerKey(undoBusyHealth(), { last: lastRig, rigs: state.rigs, pending: state.pending, arm: state.deskArm,
    locked: state.locked });
}

function deskSaveView(unsaved = null) {
  return R.deskSaveKey(undoBusyHealth(), { unsaved, saving: state.saving, log: state.log, locked: state.locked,
    pending: state.pending, fmt: clock });
}

// While Stop's second press asks which rig is up, another press waits.
let deskStopAsking = false;
async function deskPowerPress() {
  if (deskStopAsking) return;
  const k = deskPowerView();
  if (k.held) { deskRefuse(k.held); return; }
  if (k.off) { deskRefuse(k.off); return; }
  if (k.busy) return;
  if (k.op === "pick") { deskPickRig(); return; }
  if (k.op === "start") {
    deskArmClear();
    await lifecycle("start", k.name);
    return;
  }
  if (k.op !== "stop") return;
  if (R.deskArmPress(state.deskArm, k.armKey) === "arm") {
    deskArmSet({ key: k.armKey, what: "sure", panel: "plate" });
    return;
  }
  deskArmClear();
  // The second press stops the rig it was armed for, not whatever is up by
  // then: the page's /health is up to a poll old, and a pedal or another
  // page may have switched rig since (POST /rig/down names no rig, so it
  // would stop the other). Asked afresh first (GET /rig, what /health's
  // `rig` says); a switch between this answer and the POST is not caught.
  deskStopAsking = true;
  render();
  let now;
  try {
    now = await request("GET", "/rig");
  } finally {
    deskStopAsking = false;
  }
  const changed = R.deskStopRecheck(k.name, now);
  if (changed) {
    fail("Not stopped", { reason: changed.title, words: changed });
    render();
    kick();
    return;
  }
  await lifecycle("stop", k.name);
}

// No rig kept to start: the Rigs tab, the focus on it, closing back to Start.
function deskPickRig() {
  if (deskLibTab() === "rigs") {
    // Open from the rig's name: Escape now comes back here, the key pressed.
    state.deskPanel.open.from = "power";
    deskLibraryFocusTab();
    return;
  }
  deskArmClear();
  state.deskPanel.open = { kind: "library", name: "rigs", from: "power" };
  deskLibraryOpened("rigs");
  render();
  deskLibraryFocusTab();
}

async function deskSavePress() {
  const k = deskSaveView();
  if (k.held) { deskRefuse(k.held); return; }
  if (k.off) { deskRefuse(k.off); return; }
  if (k.busy) return;
  deskArmClear();
  await save(null);
}

function renderDeskRigKeys(regions, unsaved) {
  const power = deskPowerView();
  deskLibKeyDraw(regions.power, power);
  regions.power.classList.toggle("go", power.tone === "go");
  if (power.op === "pick") {
    regions.power.setAttribute("aria-controls", "desk-panel");
    regions.power.setAttribute("aria-expanded", String(deskLibTab() === "rigs"));
  } else {
    regions.power.removeAttribute("aria-controls");
    regions.power.removeAttribute("aria-expanded");
  }
  const save = deskSaveView(unsaved);
  deskLibKeyDraw(regions.save, save);
  regions.save.classList.toggle("lit", save.lit);
}

// What is said once on the message line (`R.deskPast`): each by its id,
// when this page first saw it, shown for R.NOTICE_MS from then.
const deskPastSeen = new Map();
let deskPastTimer = null;
function deskPastItems(past) {
  const now = noticeClock();
  const shown = [];
  for (const item of past) {
    if (!deskPastSeen.has(item.id)) deskPastSeen.set(item.id, now);
    const left = R.NOTICE_MS - (now - deskPastSeen.get(item.id));
    if (left > 0) {
      shown.push(item);
      if (!deskPastTimer) deskPastTimer = setTimeout(() => { deskPastTimer = null; render(); }, left + 50);
    }
  }
  while (deskPastSeen.size > 100) deskPastSeen.delete(deskPastSeen.keys().next().value);
  return shown;
}

// When the agent was last heard (B2a), drawn again as each second passes
// while it is not answering (looked at twice a second, so none is skipped):
// the polls that fail come only every five.
// And while a /health answer is slow (from 4 s), which no poll ends to draw.
let deskHeardDrawn = null;
setInterval(() => {
  if (state.screen !== "desk" || !state.health) return;
  const heard = R.deskHeard(state.health, state.heardAt, performance.now(), state.pollAt);
  if ((heard ? heard.label : null) !== deskHeardDrawn) render();
}, 500);

function renderDesk(regions, model = null, unsaved = null) {
  const health = state.health;
  const live = state.live;
  const rigBody = health && health.ok ? health.body.rig || {} : {};
  const agent = health && health.ok ? health.body.agent || {} : {};

  const stacked = deskIsStacked();
  regions.frame.classList.toggle("desk-stacked", stacked);
  // On a phone Mute is in the band at the top of the screen, beside Undo:
  // always in sight, and never under the panel. One Mute, moved; its plate
  // is not drawn there (style.css). On the laptop, in its plate as it was.
  const muteHome = stacked ? regions.line : regions.muteRow;
  if (regions.mute.parentElement !== muteHome) {
    const focused = document.activeElement === regions.mute;
    muteHome.append(regions.mute);
    if (focused) regions.mute.focus({ preventScroll: true });
  }
  deskKeep(regions, model);
  // The strips first, so the panel and the keyboard's order can find a
  // channel's More; their More keys after, once the panel is settled.
  renderDeskMix(regions);
  renderDeskRack(regions);
  drawDeskMixKeys(regions);
  // An armed key stands only while the panel shows its channel, or for the
  // library's, its tab, and while the key is still drawn armed.
  const chan = regions.chanView;
  const arm = state.deskArm;
  if (arm && !(arm.panel === "plate" ? deskPowerView().armed
    : arm.panel === "amp" ? R.deskPanelShows(state.deskPanel.open, "amp", R.DESK_AMP) && !!regions.ampView && regions.ampView.load.armed
    // Messages' keys are drawn at the end of the draw (`deskMessagesDraw`),
    // which lets go of an arm none of them is drawn armed for.
    : arm.panel === "library" ? R.deskPanelShows(state.deskPanel.open, "library", arm.tab)
      && (regions.libArmed || arm.tab === "messages")
      : chan && arm.key.endsWith(`\u0000${chan.name}`))) deskArmClear();
  renderDeskLeft(regions);
  // The keys that open the library: lit while their tab shows; Add held in Play.
  for (const [from, el] of [["rig", regions.rigWell], ["song", regions.songWell], ["add", regions.rackAdd]]) {
    const v = R.deskOpener(from, { locked: state.locked, open: state.deskPanel.open });
    el.setAttribute("aria-expanded", String(v.open));
    el.classList.toggle("open", v.open);
    if (from === "add") {
      deskHold(el, v.held);
      el.title = v.title;
      el.setAttribute("aria-label", v.aria);
    } else if (from === "rig") {
      el.dataset.opens = v.title;
    }
  }

  const record = R.readsLive(health) ? state.record : null;
  // With no rig up, the name the plate shows is the one Start starts.
  const start = R.deskStartRig(health, null, state.rigs);
  const rig = R.deskRig(health, live, { last: (start.kept ? start.name : null) || deskLastName || lastRig,
    pending: state.pending, record, held: heldValue(state.muteUi) });
  if (rigBody.config_name) deskLastName = rigBody.config_name;
  deskText(regions.rigName, rig.name);
  deskText(regions.rigWord, rig.word);
  // While the agent is not answering, when it was last heard, in
  // "Unmeasured"'s place (B2a): a stale page says how stale it is.
  const heard = R.deskHeard(health, state.heardAt, performance.now(), state.pollAt);
  deskHeardDrawn = heard ? heard.label : null;
  const measured = heard || R.deskMeasured(health, live);
  deskText(regions.rigMeasured, measured.label);
  regions.rigMeasured.title = measured.title;
  regions.rigWell.title = [rig.title, measured.title, regions.rigWell.dataset.opens].filter(Boolean).join("\n");
  regions.rigWell.dataset.tone = rig.tone;
  renderDeskRigKeys(regions, unsaved);

  const lamps = R.deskLamps(health, live, record, heard);
  for (const l of lamps) {
    const el = regions.lamps.get(l.key);
    el.dataset.state = l.state;
    el.title = l.title;
    el.setAttribute("aria-label", `${l.label}: ${l.word}`);
  }

  const load = R.deskLoad(tileViews(health).slice(0, 2));
  deskText(regions.loadValue, load.load);
  deskText(regions.xruns, load.xruns);
  regions.loadValue.dataset.tone = load.loadTone;
  regions.xruns.dataset.tone = load.xrunsTone;
  regions.loadWell.title = load.title;
  deskVisKeyDraw(regions.visKey, R.deskVisualiserKey(state.visualiser, stacked));

  const mute = R.muteView(undoBusyHealth(health), live, state.heard, heldValue(state.muteUi));
  const ui = state.muteUi;
  regions.mute.disabled = ui.pending || !mute.can;
  regions.mute.setAttribute("aria-pressed", String(mute.muted));
  regions.mute.setAttribute("aria-label", mute.label);
  regions.mute.classList.toggle("lit", mute.muted);
  regions.mute.title = mute.title;
  // Said on the message line, as the rack's activity zone says it.
  if (mute.muted) {
    actResult({ id: actId(`muted ${mute.since || ""}`, "m"), ok: true, tone: "bad",
      title: mute.by ? `Muted by ${mute.by}` : "Muted", detail: mute.title });
  }
  if (ui.said) actResult({ id: actId(ui.said, "m"), ok: ui.said.ok, title: ui.said.title, detail: ui.said.detail });
  // A press still waiting for the agent (up to `R.MUTE_TIMEOUT_MS`), said.
  if (ui.pending) {
    actResult({ id: actId(`mute sending ${ui.asked}`, "m"), ok: true, title: "Sending…",
      detail: `${ui.asked ? "Mute all" : "Unmute"}: waiting for the agent's answer.` });
  }
  // Live mode's press (`setLiveMode`), said the same way.
  const lmUi = state.liveModeUi;
  if (lmUi.said) actResult({ id: actId(lmUi.said, "lm"), ok: lmUi.said.ok, title: lmUi.said.title, detail: lmUi.said.detail });
  if (lmUi.pending) {
    actResult({ id: actId(`live mode sending ${lmUi.asked}`, "lm"), ok: true, title: "Sending…",
      detail: `Live mode ${lmUi.asked ? "on" : "off"}: waiting for the agent's answer.` });
  }

  const mode = R.deskMode(state.locked, state.armed);
  for (const [el, m] of [[regions.play, mode.play], [regions.edit, mode.edit]]) {
    deskText(el, m.label);
    el.classList.toggle("lit", m.lit);
    el.classList.toggle("armed", m.armed);
    el.setAttribute("aria-pressed", String(m.lit));
    el.title = m.title;
  }

  const u = state.undo;
  // In Play, a step Play holds: the key stays, unlit, and says why.
  const undoHeld = u.pending ? null : R.deskUndoHeld(u.answer, state.locked);
  // A held Undo stands only for the step it held, and while Undo can be
  // pressed at all (R.deskAskStands); else it is let go, not answered.
  const pressable = R.undoButton(u.answer, { locked: state.locked });
  if (u.ask && !u.pending && (deskDropping
    || !R.deskAskStands(u.ask, u.answer, undoHeld ? { ...pressable, disabled: true } : pressable))) {
    u.ask = null;
  }
  // While a drop's steps go, held (`R.deskUndoMoving`): a press between
  // two steps would take part of the run back, and the rest land after it.
  const key = deskDropping ? R.deskUndoMoving(deskDropping)
    : R.deskUndo(R.undoButton(u.answer, { locked: state.locked, pending: u.pending }),
      u.ask ? u.ask.what : null);
  const heldNow = key.armed || deskDropping ? null : undoHeld;
  deskText(regions.undo, key.label);
  regions.undo.disabled = heldNow ? false : key.disabled;
  deskHold(regions.undo, heldNow);
  regions.undo.title = heldNow ? heldNow.title : key.title;
  regions.undo.setAttribute("aria-label", heldNow ? heldNow.title : key.title);
  regions.undo.classList.toggle("armed", key.armed);
  if (u.ask && !deskAskTimer) {
    deskAskAt = Date.now();
    deskAskTimer = setTimeout(() => {
      deskAskTimer = null;
      if (state.screen === "desk" && state.undo.ask && !state.undo.pending) { state.undo.ask = null; render(); }
    }, CONFIRM_MS);
  } else if (!u.ask && deskAskTimer) {
    deskAskStop();
  }
  if (u.said) actResult({ id: actId(u.said, "u"), ...R.deskUndoWords(u.said) });

  // What a channel's panel's calls said, as the old strip's activity zone
  // says it (`wiringActivity`, `loadActivity`, `removeActivity`): an input
  // changed, a channel moved, loaded or removed, or refused.
  const fileView = R.wiringView(health, rigBody.running ? state.rigChannels[rigBody.config_name] || null : null, null);
  if (!fileView.blocked) {
    wiringActivity();
    // A reload's answer (the panel's Reload), as `reloadActivity` says it,
    // without its offer: a second press of the key is the desk's.
    const rr = state.reloadUi.result;
    if (rr && rr.rig === fileView.rig) {
      actResult({ id: actId(rr, "z"), ok: !!rr.ok, title: rr.title, said: rr.said, channel: rr.channel || null,
        detail: [rr.ok ? rr.text : rr.reason, ...rr.notes].filter(Boolean).join(" ") || null,
        dismiss: () => { if (state.reloadUi.result === rr) state.reloadUi.result = null; render(); } });
    }
    if (filesReady({ sources: false }) && state.rigChannels[fileView.rig]) {
      loadActivity(fileView);
      removeActivity(fileView, fileView.channels);
    }
  }
  // What the library's calls said (the plan's pull request 10), as the
  // rack's rig box, picker and New rig screen say it: a save or a revert, a
  // delete refused or the setlists it left a song missing in, a new rig.
  if (state.saveResult) actResult({ id: actId(state.saveResult, "s"), ...resultWords(state.saveResult) });
  if (state.bin.said && !state.bin.said.ok) {
    actResult({ id: actId(state.bin.said, "d"), ok: false, title: state.bin.said.title, detail: state.bin.said.reason || null });
  }
  if (state.bin.note) {
    const n = state.bin.note;
    actResult({ id: actId(n, "d"), ok: true, title: n.title, said: n.said, detail: n.detail });
  }
  if (state.newRig.result) actResult({ id: actId(state.newRig.result, "r"), ...rigFileWords(state.newRig.result) });
  if (deskHeldSaid) actResult({ id: actId(deskHeldSaid, "h"), ok: false, title: deskHeldSaid.text, detail: deskHeldSaid.title });
  // The rig file's pedal settings waiting for a restart, while they wait:
  // the old Pedals section's words, without its Restart.
  const behind = R.deskPedalBehind(pedalBoard(), { current: state.midiRun === runKey() });
  // What a pedal's assignment said, as the Pedals section says it on the
  // rack: while what it wrote waits, it is what waits, as "Not playing yet"
  // is (`R.deskMessage`: never over a failure that holds).
  if (state.pedalUi.result) {
    const words = rigFileWords(state.pedalUi.result);
    actResult({ id: actId(state.pedalUi.result, "q"), ...words, ...(behind && words.ok ? { tone: behind.tone } : {}) });
  }
  if (behind) actResult(behind);
  // What the Takes tab's calls said, as the old takes folder and player say
  // it: Open folder's answer, and the takes not read.
  if (state.takesOpen.result) {
    actResult({ id: actId(state.takesOpen.result, "o"), ...resultWords(state.takesOpen.result),
      dismiss: () => { state.takesOpen.result = null; render(); } });
  }
  // Its Dismiss takes it off the line only: the failure is the old
  // player's too, and the Takes tab still says "Not read" with its reason.
  // The desk keeps what it dismissed (`deskGone`), by the failure itself, so
  // the next one is said.
  if (state.player.failed && !deskGone.has(state.player.failed)) {
    const f = state.player.failed;
    actResult({ id: actId(f, "t"), ok: false, title: f.title, said: R.shortSaid(f.reason, 40), detail: f.reason,
      dismiss: () => { deskGone.add(f); render(); } });
  }
  for (const item of R.deskLampItems(lamps)) actResult(item);
  for (const item of deskPastItems(R.deskPast(health, live, record))) actResult(item);
  sayFailuresAndNotice();
  const act = state.activity;
  const tracked = R.activitySeen(act.seen, act.items, [], Date.now(), act.counter, act.times);
  Object.assign(act, { seen: tracked.seen, times: tracked.times, counter: tracked.counter });
  // What has gone from the line is kept, as the old zone keeps it for "+n":
  // the Messages tab lists it.
  if (tracked.gone.length) act.history = R.activityRemember(act.history, tracked.gone);
  const items = act.items.map((i) => ({ ...i, ...tracked.seen.items.get(i.id) }));
  const busy = R.activityBusy({ pending: state.pending, undoing: u.pending })
    || (agent.busy ? `${R.busyWord(agent.busy)}…` : null);
  // What waits for a second press: Undo's (the agent holds it), else Edit's,
  // else a channel's key armed in the panel (`state.deskArm`).
  const armTell = state.deskArm && state.deskArm.tell ? state.deskArm : null;
  const ask = key.armed ? { tell: key.tell, at: deskAskAt }
    : mode.tell ? { tell: mode.tell, at: armedAt, tone: "ask" }
      : armTell ? { tell: armTell.tell, at: armTell.at } : null;
  const said = R.deskMessage(items, { ask, busy });
  deskText(regions.msgTime, said.at ? clock(said.at) : "");
  // The words' span back in the line where anything took it out, emptied,
  // so the line is drawn from what is said now, as a line set bare would be.
  if (regions.msgWords.parentNode !== regions.msgText) {
    regions.msgWords.textContent = "";
    regions.msgText.replaceChildren(regions.msgWords);
  }
  deskText(regions.msgWords, said.text);
  regions.msg.title = said.title;
  regions.msg.dataset.tone = said.tone;
  if (deskLibTab() === "messages") deskMessagesDraw(regions, items);
  deskHitsDraw(regions);
}

// ---------------------------------------------------------------- the set-up screens (#408)
// Over the desk's body, opened from the Rigs tab's Set up… key: a rig's
// inputs, tracks and outputs, and this machine's devices
// (docs/design/io-setup.md; the mock-up is tool/spikes/io-setup/). Each
// edits a draft, the rig file as data and an edit of the machine file;
// every change is sent to POST /layout/check, and what it answers is what
// the screen shows: what was refused (in the compiler's words), which of
// Sushi's inputs, tracks and outputs each part takes, and the dropdowns'
// options. Save writes the machine file (POST /machine, with the hash it
// was read at) and the rig (POST /rigs/{name}/layout, the rig files' own
// write, with the hash it was read at: `rigHash`), only on its press. Nothing else here writes. Decisions are
// rig.js's (`R.setup*`).

const setupBlank = () => ({
  open: false, view: "io", rig: null, raw: null, rigHash: null, ampsHash: null, draft: null, running: false, machine: null,
  edit: { roles: {}, controllers: {} }, devices: null, models: [], check: null, layout: null, checkSeq: 0, formSeq: 0,
  checking: false, said: null, ampSaid: null, saving: false, channel: null, device: null, form: null, group: "", reading: false,
  showAll: false, devicesAt: 0,
});
state.setup = setupBlank();

function setupBuild() {
  const s = {};
  s.el = h("section", { class: "desk-setup", id: "desk-setup", role: "region", "aria-label": "Set up", hidden: true });
  return s;
}

// Open on `rig` (else the rig up, else the first rig listed), reading it,
// the machine file, the devices and the models afresh.
async function setupOpen(rig = null) {
  const run = state.health && state.health.ok ? state.health.body.rig || {} : {};
  const up = run.running ? run.config_name || null : null;
  const listed = state.rigs && state.rigs.ok ? state.rigs.body.rigs || [] : [];
  const name = rig || (up && listed.includes(up) ? up : null) || listed[0] || up;
  // The devices read once, when the screens open; again only on Refresh.
  const devices = state.setup.open ? state.setup.devices : null;
  state.setup = { ...setupBlank(), open: true, rig: name, reading: true, view: state.setup.view, devices };
  render();
  await setupRead({ devices: !devices });
}

async function setupRefreshDevices() {
  const S = state.setup;
  const answer = await request("GET", "/devices");
  if (state.setup !== S) return;
  S.devices = answer.ok ? answer.body : { devices: null, graph_error: answer.reason };
  S.devicesAt = Date.now();
  render();
}

function setupClose() {
  state.setup = { ...setupBlank(), view: state.setup.view };
  render();
}

// The rig, the machine file and the models, read afresh; the devices too
// with `devices` (on open, and on Refresh: GET /devices runs pw-dump, so it
// is never polled, and a save does not read it again).
async function setupRead({ devices: readDevices = false } = {}) {
  const S = state.setup;
  S.reading = true;
  const [layout, machine, devices, models] = await Promise.all([
    S.rig ? request("GET", `/rigs/${encodeURIComponent(S.rig)}/layout`) : Promise.resolve(null),
    request("GET", "/machine"), readDevices ? request("GET", "/devices") : Promise.resolve(null),
    request("GET", "/amp/models")]);
  if (state.setup !== S) return;
  S.reading = false;
  S.said = null;
  if (layout && layout.ok) {
    S.raw = layout.body.raw;
    S.rigHash = layout.body.hash;
    // And every amp's plugin and knobs: checked for a save that writes
    // knobs over them, an Amps conversion's (#473's re-review, M1).
    S.ampsHash = layout.body.amps_hash;
    S.draft = JSON.parse(JSON.stringify(S.raw));
    S.running = !!layout.body.running;
  } else if (layout) S.said = { refused: true, lines: [`${S.rig} could not be read: ${layout.reason}`] };
  if (machine.ok) S.machine = machine.body;
  else S.said = { refused: true, lines: [`The machine file could not be read: ${machine.reason}`] };
  if (devices) {
    S.devices = devices.ok ? devices.body : { devices: null, graph_error: devices.reason };
    S.devicesAt = Date.now();
  }
  S.models = models.ok ? models.body.models || [] : [];
  S.edit = { roles: {}, controllers: {} };
  S.form = null;
  S.ampSaid = null;
  render();
  await setupCheck();
}

// The draft and the edit, checked: the answer kept if it is the newest.
async function setupCheck() {
  const S = state.setup;
  if (!S.open || !S.machine) return;
  const seq = (S.checkSeq += 1);
  S.checking = true;
  render();
  const body = {};
  const machine = R.setupMachineBody(S.edit, S.machine && S.machine.roles);
  if (machine) body.machine = machine;
  if (S.draft) { body.rig = S.draft; body.name = S.rig; }
  const answer = await request("POST", "/layout/check", body);
  if (state.setup !== S || seq !== S.checkSeq) return;
  S.checking = false;
  if (answer.ok || (answer.body && Array.isArray(answer.body.refused))) {
    S.check = answer.body;
    if (answer.body.layout) S.layout = answer.body.layout;
  } else {
    S.check = { ok: false, refused: [`The check was not answered: ${answer.reason}`], layout: null, options: S.check ? S.check.options : null };
  }
  render();
}

// A change to the draft (`draft`, a new one) or the machine edit (`edit`), then a check.
function setupChange({ draft = undefined, edit = undefined } = {}) {
  const S = state.setup;
  if (draft !== undefined) S.draft = draft;
  if (edit !== undefined) S.edit = edit;
  S.said = null;
  S.ampSaid = null;
  render();
  setupCheck();
}

function setupRevert() {
  const S = state.setup;
  setupChange({ draft: S.raw ? JSON.parse(JSON.stringify(S.raw)) : null, edit: { roles: {}, controllers: {} } });
  S.form = null;
  S.channel = null;
}

// Save: the machine file first (a rig may name a role the edit adds), then
// the rig. A refusal stops there and is said, nothing after it written.
async function setupSave() {
  const S = state.setup;
  const key = R.setupSaveKey(setupKeyArgs(S));
  if (key.held) { deskRefuse(key.held); return; }
  if (key.disabled) return;
  S.saving = true;
  render();
  const lines = [];
  const machine = R.setupMachineBody(S.edit, S.machine && S.machine.roles);
  if (machine) {
    const answer = await request("POST", "/machine", { ...machine, hash: S.machine.hash });
    if (!answer.ok) {
      S.saving = false;
      S.said = { refused: true, stale: answer.code === "stale", lines: [`Not saved: ${answer.reason}`] };
      render();
      return;
    }
    lines.push(answer.body.changed ? `Saved ${answer.body.machine}.` : "The machine file was already so.");
    if (Array.isArray(answer.body.warnings)) lines.push(...answer.body.warnings.map((w) => `${w}.`));
    if (answer.body.note) lines.push(`${answer.body.note}.`);
  }
  if (S.draft && R.setupDirty(S.raw, S.draft)) {
    const answer = await request("POST", `/rigs/${encodeURIComponent(S.rig)}/layout`,
      { layout: R.setupLayoutBody(S.draft, S.raw), hash: S.rigHash, amps_hash: S.ampsHash });
    if (!answer.ok) {
      S.saving = false;
      const stale = answer.code === "stale";
      const refused = `${S.rig} not saved: ${answer.reason}`;
      S.said = { refused: true, stale, lines: [...lines, refused] };
      render();
      // The machine file was written: read again for its new hash, the
      // refusal (and a stale one's Read again) kept through it, since the
      // read clears what was said (#473's re-review, M2). The read lets go
      // of the rig changes, so the line says they need making again; a
      // read that failed is said beside the refusal, not hidden by it.
      if (machine) {
        await setupRead();
        if (state.setup !== S) return;
        const failed = S.said ? S.said.lines : null;
        const again = failed ? refused
          : stale ? `${S.rig} not saved: its file changed elsewhere since this screen read it, so nothing was `
            + `written to it. The machine file was saved, and both files have been read again as they are now: `
            + `make your changes to ${S.rig} again.`
            : `${refused}. The machine file was saved, and both files have been read again as they are now: `
              + `make your changes to ${S.rig} again.`;
        S.said = { refused: true, stale, lines: [...lines, again, ...(failed || [])] };
        render();
      }
      return;
    }
    lines.push(answer.body.how_reload === "restart"
      ? `Saved ${S.rig}. It plays as it was until it is reloaded, and the reload restarts it.`
      : answer.body.how_reload === "live" ? `Saved ${S.rig}. It plays as it was until it is reloaded, live.`
        : `Saved ${S.rig}. It plays as saved the next time it starts.`);
  }
  S.saving = false;
  await setupRead();
  if (state.setup === S) { S.said = { refused: false, lines }; render(); }
  inBackground("rigs", () => refreshRigs(true));
}

function setupKeyArgs(S) {
  const dirty = (S.draft && R.setupDirty(S.raw, S.draft)) || !!R.setupMachineBody(S.edit, S.machine && S.machine.roles);
  return { locked: state.locked, dirty, checking: S.checking, check: S.check, saving: S.saving };
}

// The roles and controllers as the draft has them.
function setupNames(S) {
  const m = S.machine || {};
  return { roles: R.setupRoles(m.roles, S.edit), controllers: R.setupControllers(m.controllers, S.edit) };
}

// A native select: `options` `[{value, label, disabled?, title?}]`, or
// `groups` `[{label, options}]`; `id`, kept through a redraw so the focus stays.
function setupSelect(id, label, { options = null, groups = null, value = null, onchange, disabled = false, title = null } = {}) {
  const opt = (o) => h("option", { value: o.value === null ? "" : o.value, selected: o.value === value && !o.disabled,
    disabled: !!o.disabled, title: o.title || null }, o.label);
  const children = groups ? groups.map((g) => h("optgroup", { label: g.label }, g.options.map(opt))) : (options || []).map(opt);
  return h("select", { class: "desk-lib-select", "data-setup": id, "aria-label": label, disabled, title,
    onchange: (event) => onchange(event.target.value) }, children);
}

// The live mode switch as the last poll read it (`R.liveModeView`).
function setupLiveView() {
  return R.liveModeView(state.health, state.heard, heldValue(state.liveModeUi));
}

function setupDraw(s) {
  const S = state.setup;
  s.el.hidden = !S.open;
  if (!S.open) { s.drawn = null; return; }
  const key = JSON.stringify([S.view, S.rig, S.draft, S.edit, S.check, S.layout, S.checking, S.said, S.ampSaid, S.saving, S.channel,
    S.device, S.form, S.reading, S.showAll, S.devicesAt, state.locked, S.machine && S.machine.hash, !!S.devices, S.models.length,
    state.rigs && state.rigs.ok ? state.rigs.body.rigs : null, setupLiveView(), state.liveModeUi.pending]);
  if (s.drawn === key) return;
  s.drawn = key;
  const focused = document.activeElement && s.el.contains(document.activeElement)
    ? document.activeElement.getAttribute("data-setup") : null;
  s.el.replaceChildren(setupHead(S), setupSaid(S), setupIo(S), setupDevicesScreen(S));
  if (focused) {
    const again = s.el.querySelector(`[data-setup="${CSS.escape(focused)}"]`);
    if (again) again.focus({ preventScroll: true });
  }
}

function setupHead(S) {
  const views = R.SETUP_VIEWS.map((v) => deskKey(`setup-view${S.view === v.id ? " lit" : ""}`, v.label, {
    "data-setup": `view:${v.id}`, "aria-pressed": String(S.view === v.id), onclick: () => { S.view = v.id; render(); } }));
  const rigs = state.rigs && state.rigs.ok ? state.rigs.body.rigs || [] : [S.rig];
  const rigPick = setupSelect("rig", "Rig", { options: rigs.map((r) => ({ value: r, label: r })), value: S.rig,
    onchange: (v) => setupOpen(v) });
  const fits = R.setupFits(S.check && S.check.layout ? S.check.layout : null);
  const fitWells = ["inputs", "tracks", "outputs"].map((id) => {
    const f = fits ? fits.find((x) => x.id === id) : null;
    return h("span", { class: `desk-well setup-fit${f && f.over ? " over" : ""}`, "data-fit": id },
      h("b", {}, `${f ? f.n : "—"} / ${f ? f.of : { inputs: 8, tracks: 32, outputs: 8 }[id]}`), id);
  });
  const k = R.setupSaveKey(setupKeyArgs(S));
  const save = deskKey("setup-save", k.label, { "data-setup": "save", title: k.title, disabled: k.disabled && !k.held,
    onclick: () => setupSave() });
  deskHold(save, k.held);
  const dirty = setupKeyArgs(S).dirty;
  const revert = deskKey("setup-revert", "Revert", { "data-setup": "revert", disabled: !dirty || S.saving,
    title: "Put back what was read: nothing is written.", onclick: () => setupRevert() });
  const close = deskKey("setup-close", "Close", { "data-setup": "close", title: "Close the set-up screens.",
    onclick: () => setupClose() });
  // Live mode (Sonny, 24 Dec: a switch on the desk): `setLiveMode`.
  const lm = setupLiveView();
  const ui = state.liveModeUi;
  const held = R.playHeld(state.locked, "live_mode");
  const live = deskKey(`setup-live-key${lm.live ? " lit" : ""}`, lm.label, {
    "data-setup": "live-mode", "aria-label": lm.name, "aria-pressed": String(lm.live),
    title: ui.pending ? `Sending: live mode ${ui.asked ? "on" : "off"}…` : lm.title,
    disabled: ui.pending || !lm.can, onclick: () => { if (!held) setLiveMode(!lm.live); } });
  // Live in Play, so never held; asked all the same, as every desk key is.
  deskHold(live, held);
  return h("div", { class: "setup-head" },
    deskPlate("setup-views", "Set up", h("div", { class: "desk-row", role: "group", "aria-label": "Screens" }, views)),
    deskPlate("setup-rig-plate", "Rig", h("div", { class: "desk-row" }, rigPick)),
    deskPlate("setup-fits", "Fits Sushi", h("div", { class: "desk-row" }, fitWells)),
    deskPlate("setup-live", "Live", h("div", { class: "desk-row" }, live)),
    deskPlate("setup-file", "Files", h("div", { class: "desk-row" }, save, revert, close)));
}

function setupSaid(S) {
  const k = setupKeyArgs(S);
  let lines, refused = false;
  if (S.reading) lines = ["Reading…"];
  else if (S.said) { lines = S.said.lines; refused = S.said.refused; }
  else if (S.check && S.check.ok === false && (S.check.refused || []).length) { lines = S.check.refused.map((r) => `Refused: ${r}`); refused = true; }
  else {
    const words = R.setupSaveWords(S.check, { rig: S.rig, rigDirty: !!(S.draft && R.setupDirty(S.raw, S.draft)),
      machineDirty: !!R.setupMachineBody(S.edit, S.machine && S.machine.roles), running: S.running });
    lines = [words ? words.words : k.dirty ? "" : "Nothing changed. Each change is checked as it is made, and written only on Save."];
    // What the check could not check, refusing nothing: a kind with no
    // graph to check it against, a rig that does not come up either way.
    if (S.check && Array.isArray(S.check.warnings)) lines.push(...S.check.warnings.map((w) => `${w}.`));
  }
  const keys = S.said && S.said.stale
    ? [deskKey("setup-reread", "Read again", { "data-setup": "reread", title: "Read the machine file and the rig's file as they are now; what you changed here is let go.",
      onclick: () => setupRead() })] : [];
  return h("div", { class: `setup-said${refused ? " refused" : ""}`, role: "status", "data-setup-said": refused ? "refused" : "ok" },
    lines.map((l) => h("p", {}, l)), keys);
}

// ---- Inputs, tracks and outputs

function setupIo(S) {
  const el = h("div", { class: "setup-screen setup-io", hidden: S.view !== "io" });
  if (!S.draft) return el;
  const { roles } = setupNames(S);
  const layout = S.check && S.check.layout ? S.check.layout : S.layout;
  const stale = !(S.check && S.check.layout);
  const label = (key) => (key === "midi" ? "MIDI (a synth channel)" : roles[key] ? R.setupLabel(roles[key], key) : key || "—");
  const channels = (S.draft.channels || []).filter((c) => c && typeof c === "object");
  const byName = new Map(channels.map((c) => [c.name, c]));
  const form = R.setupAmpForm(S.draft, S.form);

  // Sushi's inputs: eight rows, each with the tracks on it and where it comes from.
  const inputRows = (layout ? layout.inputs : Array.from({ length: 8 }, (_, n) => ({ n, tracks: [] }))).map((row) => {
    const names = row.tracks;
    const channel = names.map((n) => byName.get(n)).find(Boolean);
    const tuner = names.includes("tuner");
    const source = layout ? (layout.tracks.find((t) => names.includes(t.name)) || {}).source : null;
    if (!names.length) {
      return h("button", { type: "button", class: "desk-well setup-row free", "data-setup": `in:${row.n}`, "data-input": row.n,
        title: "A channel added here, on the first named input; pick its input after.",
        onclick: () => setupAddChannel(S, roles) },
      h("span", { class: "setup-n" }, `in ${row.n}`), h("span", { class: "setup-cell" }, "free"), h("span", { class: "setup-cell" }, "+ a channel here"));
    }
    const words = [h("span", { class: "setup-n" }, `in ${row.n}`),
      h("span", { class: "setup-cell" }, names.join(", "),
        tuner ? h("small", {}, "the tuner, fixed: before any amp") : channel ? h("small", {}, setupAmpWords(S, channel, form)) : null),
      h("span", { class: "setup-cell" }, label(source), h("small", {}, tuner ? "always iD14 input 1" : ""))];
    if (tuner || !channel) return h("div", { class: "desk-well setup-row", "data-input": row.n, "data-fixed": tuner ? "tuner" : null }, words);
    return h("button", { type: "button", class: `desk-well setup-row${S.channel === channel.name ? " open" : ""}`, "data-setup": `in:${row.n}`,
      "data-input": row.n, onclick: () => { S.channel = channel.name; render(); } }, words);
  });
  const inputs = deskPlate("setup-inputs", "Sushi's inputs",
    h("div", { class: `setup-rows${stale ? " setup-stale" : ""}` }, inputRows), setupAmpFoot(S, roles, form));

  // The tracks: each channel (and the tuner and the master), or one channel's settings.
  const middle = S.channel && byName.has(S.channel) ? setupChannelPanel(S, byName.get(S.channel), roles, form)
    : h("div", { class: "setup-rows" }, channels.map((c) => {
      const track = layout ? layout.tracks.find((t) => t.name === c.name) : null;
      return h("button", { type: "button", class: "desk-well setup-row", "data-setup": `track:${c.name}`, "data-track": c.name,
        onclick: () => { S.channel = c.name; render(); } },
      h("span", { class: "setup-n" }, track && track.inputs.length ? `in ${track.inputs.join(",")}` : c.input === "midi" ? "MIDI" : "—"),
      h("span", { class: "setup-cell" }, c.name, h("small", {}, label(c.input))),
      h("span", { class: "setup-cell" }, setupAmpWords(S, c, form),
        h("small", {}, c.group ? `records in ${c.group}` : track && track.outputs.length ? `stem: out ${track.outputs.join(",")}` : "no stem of its own")));
    }).concat(R.setupGroupRows(S.draft, layout).map((g) => h("div", {
      class: `desk-well setup-row setup-group${g.empty ? " empty" : ""}`, "data-group": g.group, "data-kind": "group",
      "aria-disabled": g.empty ? "true" : null,
      title: g.empty ? `No channel records in ${g.group} yet: its stem would be silence. Pick it as a channel's group, or remove it.` : null },
    h("span", { class: "setup-n" }, "group"),
    h("span", { class: "setup-cell" }, g.group, h("small", {}, g.empty ? "no channel in it" : g.channels.join(", "))),
    h("span", { class: "setup-cell" }, "a recording group",
      h("small", {}, g.outputs && g.outputs.length ? `stem: out ${g.outputs.join(",")}` : ""))))));
  const tracks = deskPlate("setup-tracks", "Sushi's tracks", middle,
    h("div", { class: "setup-channel-keys" },
      deskKey("setup-add", "+ Channel", { "data-setup": "add-channel", onclick: () => setupAddChannel(S, roles) })));

  // Sushi's outputs: eight rows, then the master's output and the groups.
  const outputRows = (layout ? layout.outputs : Array.from({ length: 8 }, (_, n) => ({ n, tracks: [] }))).map((row) =>
    h("div", { class: `desk-well setup-row${row.tracks.length ? "" : " unused"}`, "data-output": row.n },
      h("span", { class: "setup-n" }, `out ${row.n}`), h("span", { class: "setup-cell" }, row.tracks.join(", ") || "free"),
      h("span", { class: "setup-cell" }, row.tracks.includes("master") ? label((S.draft.master || {}).output) : row.tracks.length ? "a stem in each take" : "")));
  const groups = S.draft.recording && Array.isArray(S.draft.recording.groups) ? S.draft.recording.groups : null;
  const outFoot = h("div", { class: "setup-foot" },
    h("div", { class: "setup-line" }, h("label", {}, "Master goes to"),
      setupSelect("master", "The master goes to", { groups: R.setupRoleGroups(roles, S.devices && S.devices.devices, "to"),
        value: (S.draft.master || {}).output, onchange: (v) => setupChange({ draft: R.setupWithMaster(S.draft, v) }) })),
    h("div", { class: "setup-line" }, h("label", {}, "Records"),
      setupSelect("recording", "How the rig records", {
        options: [{ value: "each", label: "A stem per channel" },
          { value: "groups", label: "In recording groups", disabled: !(groups && groups.length),
            title: "Add a group to record in groups" },
          { value: "master", label: "The master alone, no channel stems" }],
        value: R.setupRecording(S.draft),
        onchange: (v) => { if (v !== "groups") setupChange({ draft: R.setupWithRecording(S.draft, v) }); } })),
    ...(groups || []).map((g) => h("div", { class: "setup-line", "data-group-line": g },
      h("input", { class: "desk-lib-field", type: "text", "data-setup": `group:${g}`, "aria-label": `Recording group ${g}'s name`,
        value: g, onchange: (e) => {
          const done = R.setupRenamedGroup(S.draft, g, e.target.value);
          if (done.refused) { S.said = { refused: true, lines: [done.refused] }; render(); return; }
          setupChange({ draft: done.draft });
        } }),
      deskKey(`setup-remove-group-${g}`, "Remove", { "data-setup": `remove-group:${g}`,
        title: `Take ${g} away: its channels go back to a stem each${groups.length === 1 ? "; with no group left, the rig records a stem per channel" : ""}`,
        onclick: () => setupChange({ draft: R.setupWithoutGroup(S.draft, g) }) }))),
    h("div", { class: "setup-line" }, h("label", {}, "New group"),
      h("input", { class: "desk-lib-field", type: "text", "data-setup": "group-name", "aria-label": "A new recording group's name",
        placeholder: "new group", value: S.group, oninput: (e) => { S.group = e.target.value; } }),
      deskKey("setup-add-group", "+ Group", { "data-setup": "add-group", onclick: () => {
        const name = S.group.trim();
        if (!name) return;
        S.group = "";
        setupChange({ draft: R.setupWithGroup(S.draft, name) });
      } })));
  const outputs = deskPlate("setup-outputs", "Sushi's outputs", h("div", { class: `setup-rows${stale ? " setup-stale" : ""}` }, outputRows), outFoot);
  el.append(inputs, tracks, outputs);
  return el;
}

// The shared amp's model in the draft: none for an empty or blank `amp:`,
// which reads as the shared amp's and is the compiler's to refuse (#478).
function setupSharedModel(S) {
  const amp = S.draft && S.draft.amp;
  return amp && typeof amp === "object" && typeof amp.model === "string" ? amp.model : null;
}

function setupAmpWords(S, channel, form) {
  if (channel.input === "midi") return "a synth channel";
  const amp = R.setupChannelAmp(S.draft, channel, S.form);
  if (amp === "shared") return setupSharedModel(S) ? `the shared amp: ${setupModelName(setupSharedModel(S))}` : "the shared amp: no model";
  if (amp === "own") return `its own amp: ${setupModelName(channel.amp.model)}`;
  return form === "none" ? "no amp" : "no amp (dry)";
}

function setupModelName(model) {
  return String(model || "?").split("/").pop().replace(/\.nam$/, "");
}

// The amp models as a dropdown's options, by the path a rig file names; one
// the file names that is not in amp/models/ is kept, said missing.
function setupModelOptions(S, current) {
  const list = S.models.map((m) => ({ value: `${R.SETUP_MODELS_DIR}${m.model}`, label: m.name, disabled: m.usable === false,
    title: m.usable === false ? m.why : null }));
  if (current && !list.some((o) => o.value === current)) list.unshift({ value: current, label: `${setupModelName(current)} (not in amp/models)` });
  return list;
}

function setupFirstModel(S) {
  const m = S.models.find((x) => x.usable !== false);
  return m ? `${R.SETUP_MODELS_DIR}${m.model}` : null;
}

// Under the inputs: the Amps dropdown, and for one shared amp the input it
// sits on and its model; for an amp per channel, how many NAMs and the CPU.
function setupAmpFoot(S, roles, form) {
  const forms = ["none", ...((S.check && S.check.options && S.check.options.amp_forms) || ["shared", "channel"])];
  const lines = [h("div", { class: "setup-line" }, h("label", {}, "Amps"),
    setupSelect("amp-form", "Amps", { options: forms.map((f) => ({ value: f, label: R.SETUP_FORM_WORDS[f] })), value: form,
      onchange: (v) => setupToForm(S, v) }))];
  if (S.ampSaid) {
    lines.push(h("div", { class: `setup-line${S.ampSaid.refused ? " refused" : ""}`, role: S.ampSaid.refused ? "alert" : "status",
      "data-setup-amp-said": S.ampSaid.refused ? "refused" : "ok" },
      S.ampSaid.refused ? `Not converted: ${S.ampSaid.lines.join("; ")}.` : `${S.ampSaid.lines.join("; ")}.`));
  }
  if (form === "shared") {
    lines.push(h("div", { class: "setup-line" }, h("label", {}, "On"),
      setupSelect("shared-input", "The shared amp's input", { groups: R.setupRoleGroups(roles, S.devices && S.devices.devices, "from"),
        value: R.setupSharedInput(S.draft), onchange: (v) => setupChange({ draft: R.setupWithShared(S.draft, { input: v }) }) }),
      setupSelect("shared-model", "The shared amp's model", {
        options: setupSharedModel(S) ? setupModelOptions(S, setupSharedModel(S))
          : [{ value: "", label: "No model: choose one" }, ...setupModelOptions(S, null)],
        value: setupSharedModel(S) || "",
        onchange: (v) => { if (v) setupChange({ draft: R.setupWithShared(S.draft, { model: v }) }); } })));
  } else if (form === "channel") {
    const n = (S.draft.channels || []).filter((c) => c && c.amp && typeof c.amp === "object").length;
    lines.push(h("div", { class: `setup-line${n > 1 ? " warn" : ""}`, "data-setup-cpu": String(n) },
      `${n} NAM${n === 1 ? "" : "s"}, a process each${n > 1 ? ": their CPU on the rig is not measured yet" : ""}`));
  }
  return h("div", { class: "setup-foot" }, lines);
}

// The Amps dropdown: the draft in amp form `v`, converted by the agent
// (POST /rigs/{rig}/amps: the rig file's own conversion, not one of the
// page's), its notes said on the Amps line; or its refusal said there, the
// draft left as it was, so the dropdown shows the form the rig still has.
// An answer is kept only if it is the newest asked for and the draft it
// converted is still the draft (#445's review, L3): one that comes back
// after another conversion, or after an edit, would put back the draft as
// it was before them.
async function setupToForm(S, v) {
  const seq = (S.formSeq += 1);
  const draft = S.draft;
  const answer = await request("POST", `/rigs/${encodeURIComponent(S.rig)}/amps`, R.setupFormBody(draft, v, setupFirstModel(S)));
  if (state.setup !== S || seq !== S.formSeq || S.draft !== draft) return;
  if (!answer.ok) {
    const problems = answer.body && Array.isArray(answer.body.problems) ? answer.body.problems : [answer.reason];
    S.ampSaid = { refused: true, lines: problems };
    render();
    return;
  }
  S.form = v === "channel" ? "channel" : null;
  setupChange({ draft: answer.body.rig });
  const notes = answer.body.notes || [];
  S.ampSaid = notes.length ? { refused: false, lines: notes } : null;
  render();
}

function setupAddChannel(S, roles) {
  const first = R.setupRoleGroups(roles, S.devices && S.devices.devices, "from").flatMap((g) => g.options).find((o) => !o.disabled);
  const draft = R.setupWithChannelAdded(S.draft, first ? first.value : R.SETUP_TUNER_ROLE);
  S.channel = draft.channels[draft.channels.length - 1].name;
  setupChange({ draft });
}

// One channel's settings: where it comes from, its amp (and model), the
// group it records in, and Remove.
function setupChannelPanel(S, channel, roles, form) {
  const name = channel.name;
  const fields = [h("h3", {}, name)];
  if (channel.input === "midi") {
    fields.push(h("p", { class: "setup-why" }, `A synth channel, played by ${channel.device || "the pickup"}: it takes no Sushi input, and no amp.`));
  } else {
    fields.push(h("label", { class: "setup-field" }, "Comes from",
      setupSelect(`ch-input:${name}`, `${name} comes from`, { groups: R.setupRoleGroups(roles, S.devices && S.devices.devices, "from"),
        value: channel.input, onchange: (v) => setupChange({ draft: R.setupWithChannelInput(S.draft, name, v) }) })),
    h("p", { class: "setup-why" }, "A port not named yet is named on This machine's devices first, so every rig on this machine can use it."));
    const choices = R.setupAmpChoices(S.check && S.check.options, name, form);
    const now = R.setupChannelAmp(S.draft, channel, S.form);
    const ampPick = setupSelect(`ch-amp:${name}`, `${name}'s amp`, { options: choices, value: now,
      onchange: (v) => setupChange({ draft: R.setupWithChannelAmp(S.draft, name, v, setupFirstModel(S)) }) });
    const model = now === "own"
      ? setupSelect(`ch-model:${name}`, `${name}'s amp model`, { options: setupModelOptions(S, channel.amp.model), value: channel.amp.model,
        onchange: (v) => setupChange({ draft: R.setupWithChannelModel(S.draft, name, v) }) })
      : now === "shared" ? setupSelect(`ch-model:${name}`, `${name}'s amp model`, {
        options: [{ value: setupSharedModel(S) || "", label: setupSharedModel(S) ? setupModelName(setupSharedModel(S)) : "No model" }],
        value: setupSharedModel(S) || "", disabled: true, title: "The shared amp's model is set under the inputs." }) : h("span");
    const greyed = choices.filter((c) => c.disabled && c.title);
    fields.push(h("label", { class: "setup-field" }, "Amp", h("span", { class: "setup-pair" }, ampPick, model)),
      greyed.length ? h("p", { class: "setup-why", "data-setup-why": "amp" }, greyed.map((c) => `${c.label}: ${c.title}.`).join(" ")) : null);
  }
  const groups = (S.check && S.check.options && S.check.options.groups) || [null];
  fields.push(h("label", { class: "setup-field" }, "Records in",
    setupSelect(`ch-group:${name}`, `${name} records in`, {
      options: groups.map((g) => ({ value: g, label: g === null ? "None: heard in the master only" : g })),
      value: typeof channel.group === "string" ? channel.group : null,
      disabled: groups.length < 2, title: groups.length < 2 ? "This rig has no recording groups: add one under the outputs." : null,
      onchange: (v) => setupChange({ draft: R.setupWithChannelGroup(S.draft, name, v || null) }) })));
  fields.push(h("div", { class: "setup-channel-keys" },
    deskKey("setup-done", "Done", { "data-setup": "done", onclick: () => { S.channel = null; render(); } }),
    deskKey("setup-remove", "Remove", { "data-setup": `remove:${name}`, onclick: () => {
      S.channel = null;
      setupChange({ draft: R.setupWithChannelRemoved(S.draft, name) });
    } })));
  return h("div", { class: "setup-channel", "data-channel": name }, fields);
}

// ---- This machine's devices

function setupDevicesScreen(S) {
  const el = h("div", { class: "setup-screen setup-devices", hidden: S.view !== "devices" });
  if (!S.machine) return el;
  const { roles, controllers } = setupNames(S);
  const devices = S.devices && S.devices.devices;
  if (!devices) {
    el.append(deskPlate("setup-ports", "Devices", h("p", { class: "setup-why" },
      `No snapshot of this machine's ports: ${(S.devices && S.devices.graph_error) || "GET /devices was not answered"}.`),
    h("div", { class: "setup-channel-keys" }, deskKey("setup-refresh", "Refresh", { "data-setup": "refresh-devices",
      title: "Read this machine's devices again.", onclick: () => setupRefreshDevices() }))));
    return el;
  }
  // By default the devices with a port named, as the mock-up has it; the
  // rest behind a box.
  const named = (d) => d.ports.filter((p) => Object.values(roles).some((r) => r.ports.includes(p.alias))
    || Object.values(controllers).some((c) => c.port === p.alias)).length;
  const shown = devices.filter((d) => S.showAll || named(d));
  const device = shown.find((d) => d.name === S.device) || shown[0] || devices[0];
  const list = shown.map((d) => h("button", { type: "button", class: `desk-well setup-dev${d === device ? " open" : ""}`,
    "data-setup": `device:${d.name}`, "data-device": d.name, onclick: () => { S.device = d.name; render(); } },
  h("b", {}, d.name), h("small", {}, `${d.bus || d.api || ""} · ${named(d)} named`)));
  list.push(h("label", { class: "setup-line" }, h("input", { type: "checkbox", "data-setup": "show-all", checked: S.showAll,
    onchange: (e) => { S.showAll = e.target.checked; render(); } }), "Show devices with nothing named"));
  const rows = R.setupPortRows(device, roles, controllers).map((row) => setupPortRow(S, device, row, roles));
  const refresh = deskKey("setup-refresh", "Refresh", { "data-setup": "refresh-devices",
    title: "Read this machine's devices again: what is plugged in now.", onclick: () => setupRefreshDevices() });
  el.append(deskPlate("setup-devlist", "Devices", h("div", { class: "setup-rows" }, list), h("div", { class: "setup-channel-keys" }, refresh)),
    deskPlate("setup-ports", `Ports · ${device.name}`, h("div", { class: "setup-rows" }, rows),
      h("p", { class: "setup-why" }, "Save writes this machine's file, and nothing else does; its comments are kept. A name is what rigs use; the label is what the screens show.")));
  return el;
}

function setupPortRow(S, device, row, roles) {
  const dir = row.media === "midi" ? (row.way === "from" ? "MIDI in" : "MIDI out") : row.way === "from" ? "into the rig" : "out of the rig";
  const cells = [h("span", { class: "setup-alias", title: row.alias }, row.alias), h("span", {}, dir)];
  if (row.rightOf) {
    return h("div", { class: "desk-well setup-port paired", "data-port": row.alias }, ...cells,
      h("span", {}, `the right of ${R.setupLabel(roles[row.rightOf], row.rightOf)}`), h("span"), h("span"));
  }
  if (row.media === "midi") {
    const pick = setupSelect(`port:${row.alias}`, `${row.alias} is`, {
      options: [{ value: "", label: "Not used" }, ...row.controllers.map((c) => ({ value: c.value, label: c.label }))],
      value: row.controller || "", disabled: row.way !== "from" || !row.controllers.length,
      title: row.controllers.length ? null : "No controller in the machine file: the screen names a controller's port, and does not add one.",
      onchange: (v) => {
        let edit = S.edit;
        if (row.controller && row.controller !== v) edit = R.setupWithController(edit, row.controller, { port: null });
        if (v) edit = R.setupWithController(edit, v, { port: row.alias });
        setupChange({ edit });
      } });
    return h("div", { class: "desk-well setup-port", "data-port": row.alias }, ...cells,
      h("span", {}, row.controller ? R.setupLabel(setupNames(S).controllers[row.controller], row.controller) : "not named"),
      h("span", { class: "setup-picks" }, pick), h("span"));
  }
  const kindPick = setupSelect(`kind:${row.alias}`, `${row.alias} is`, {
    options: [{ value: "", label: "Not used" }, ...row.kinds.map((k) => ({ value: k, label: R.SETUP_KIND_WORDS[k] }))],
    value: row.role ? row.kind || "" : "", onchange: (v) => {
      if (!v) { if (row.role) setupChange({ edit: R.setupWithRole(S.edit, row.role, null) }); return; }
      if (row.role) { setupChange({ edit: R.setupWithRole(S.edit, row.role, { ...roles[row.role], kind: v }) }); return; }
      const key = R.setupRoleKey(device.name, row.alias, Object.keys(roles));
      setupChange({ edit: R.setupWithRole(S.edit, key, { ports: [row.alias], mono_to_stereo: false,
        label: `${device.name} ${row.short}`, kind: v }) });
    } });
  if (row.role && row.role && !row.kind) {
    // A role with no kind written: "Not used" is not what it is, so the
    // dropdown says what it is taken to be until one is picked.
    kindPick.prepend(h("option", { value: "?", selected: true, disabled: true }, "No kind written"));
  }
  const picks = [kindPick];
  if (row.role && (row.pair || row.pairable)) {
    picks.push(setupSelect(`pair:${row.alias}`, `${row.alias}: mono or stereo`, {
      options: [{ value: "mono", label: "Mono" }, { value: "stereo", label: "Stereo, with the next port" }],
      value: row.pair ? "stereo" : "mono", onchange: (v) => {
        const role = roles[row.role];
        // A pair is stereo by its two ports: `mono_to_stereo` is for one
        // port feeding both halves, and a pair with it is refused.
        setupChange({ edit: R.setupWithRole(S.edit, row.role, v === "stereo"
          ? { ...role, ports: [row.alias, row.next], mono_to_stereo: false } : { ...role, ports: [row.alias] }) });
      } }));
  }
  const name = row.role
    ? h("span", { class: "setup-picks" }, h("input", { class: "desk-lib-field", type: "text", "data-setup": `label:${row.alias}`,
      "aria-label": `${row.role}'s label`, value: row.label, maxlength: "40",
      onchange: (e) => setupChange({ edit: R.setupWithRole(S.edit, row.role, { ...roles[row.role], label: e.target.value.trim() || null }) }) }),
    h("small", { class: "setup-alias" }, `name: ${row.role}`))
    : h("span", {}, "not named");
  return h("div", { class: "desk-well setup-port", "data-port": row.alias, "data-role": row.role || null }, ...cells, name,
    h("span", { class: "setup-picks" }, picks), h("span"));
}

// ---------------------------------------------------------------- render

// An old screen's address (`R.deskAddress`): put back to the page's own, and
// what it meant opened on the desk once its frame is drawn. Read as the
// page loads and on every change of address.
let addressDue = null;
function takeAddress() {
  const said = R.deskAddress(location.hash);
  if (!said) return;
  history.replaceState(history.state, "", location.pathname + location.search);
  addressDue = said;
}

// What an old address meant, on the desk: #new-rig's New rig form, on the
// Rigs tab, as the Rig plate's name opens it (and only where it would: the
// Rigs tab is live in Play, the form is Edit's).
function openAddress() {
  const said = addressDue;
  addressDue = null;
  if (!said || said.open !== "newrig") return;
  const v = R.deskOpener("rig", { locked: state.locked, open: state.deskPanel.open });
  if (v.held) return;
  // New rig's part open under the Rigs tab's row in Edit (`R.deskRigOpen`);
  // in Play its form is held, so not left open for the Edit after.
  const dl = state.deskLib;
  if (!state.locked) dl.rigOpen = "new";
  else if (dl.rigOpen === "new") dl.rigOpen = null;
  if (!v.open) {
    deskArmClear();
    state.deskPanel.open = { kind: "library", name: v.tab, from: "rig" };
    deskLibraryOpened(v.tab);
  }
  if (dl.rigOpen === "new") { inBackground("roles", refreshRoles); inBackground("rig channels", () => refreshAllRigChannels(true)); }
}
takeAddress();

// How many draws began inside another (none should), for the browser tests.
let renderDepth = 0, rendersNested = 0;
function render() {
  renderDepth += 1;
  if (renderDepth > 1) rendersNested += 1;
  try {
    renderOnce();
  } finally {
    renderDepth -= 1;
  }
}

function renderOnce() {
  const app = document.getElementById("app");
  try {
    // The desk is the page, at every address and width (the plan's step
    // 14). Its frame is built on the first draw, and again only after a draw
    // that failed.
    if (state.screen !== "desk") {
      state.screen = "desk";
      deskAskStop();
      deskHeldForget();
      deskArmClear();
      // The desk's panel: only ever open on the desk it was opened on.
      state.deskPanel.open = null;
      document.documentElement.classList.remove("desk-still");
      state.updaters = [];
      state.ampUpdaters = [];
      state.rackParts = null;
      state.unitUpdaters = new Map();
      state.masterUpdaters = [];
      const built = deskFrame();
      app.replaceChildren(built.frame);
      // The desk is one screen high, so the visualiser's settings line at the
      // page's foot (screensaver.js) is not shown under it (style.css).
      document.documentElement.classList.add("on-desk");
      state.regions = built.regions;
    }
    if (addressDue) openAddress();
    settleEdits();
    settleDismissed();
    state.activity.items = [];
    const live = liveBody();
    const model = live ? R.rackModel(live, state.plugins, state.profiles) : null;
    const rig = state.health && state.health.ok ? state.health.body.rig : null;
    const amp = state.amp && state.amp.ok ? state.amp.body : null;
    const unsaved = live ? R.unsavedChanges(state.log, live, rig, amp, state.plugins) : { items: [], partial: false };
    const status = R.rigStatus(state.health, state.live, heldValue(state.muteUi));
    document.title = `${status.title} · sushi-rig`;
    renderDesk(state.regions, model, unsaved);
    setupDraw(state.regions.setup);
    const ctx = { live, seq: state.liveSeq, ampSeq: state.seq };
    if (live) {
      const units = [...state.unitUpdaters.values()].flat();
      for (const update of [...state.updaters, ...units, ...state.ampUpdaters]) update(ctx);
    } else if (state.regions.ampAlone && state.amp && state.amp.ok) {
      // The amp on its own (AMPALONE): its levels are Carla's, read from
      // GET /amp, not /live, so drawn, and turned, while Sushi does not
      // answer. Only while it is alone and GET /amp answered: with the agent
      // busy or not answering the poll asks nothing of the amp, and its
      // dials say what they last said, as every other's do.
      for (const update of DESK_AMP_UPDATERS.flatMap((k) => state.unitUpdaters.get(k) || [])) update(ctx);
    }
    // The master is drawn with no rig too: there, and off, saying so.
    for (const update of state.masterUpdaters) update(ctx);
  } catch (error) {
    // Loud: a page that drew nothing would read as a rig with nothing on it.
    app.replaceChildren(h("div", { class: "problem refused", role: "alert" },
      h("strong", {}, "The page failed to draw the rig"), h("span", {}, String(error && error.stack || error))));
    state.screen = null;
  }
}

// How many updaters the page holds, for the browser tests to see that the
// count stays flat as regions are rebuilt. Read-only, and nothing else.
window.sushiRigNestedRenders = () => rendersNested;
window.sushiRigUpdaters = () => ({ rack: state.updaters.length + [...state.unitUpdaters.values()].flat().length, amp: state.ampUpdaters.length,
  master: state.masterUpdaters.length });

// Another tab of the page dismissed a problem or brought one back (#261).
window.addEventListener("storage", (event) => {
  if (event.key !== R.DISMISSED_KEY && event.key !== null) return;
  state.dismissed = readDismissedNow() || {};
  render();
});

// Another tab saw a rig up: it is this browser's last rig too, so Start
// here starts it. Cleared there (or the storage cleared), this tab keeps
// what it had.
window.addEventListener("storage", (event) => {
  if (event.key !== R.DESK_LAST_RIG_KEY && event.key !== null) return;
  const read = readLastRig();
  if (!read || read === lastRig) return;
  lastRig = read;
  render();
});

// An old screen's address reached from the desk (`takeAddress`). Where it
// was reached from the page's own `/` (a link followed or the address typed
// on the desk), the browser has just added an entry for it: put back to `/`
// in place, that entry would be a second `/` after the first, and Back
// would seem to do nothing. So the page goes back to the `/` it came from
// instead, doing what the address meant all the same.
window.addEventListener("hashchange", (event) => {
  const said = R.deskAddress(location.hash);
  const here = location.pathname + location.search;
  let from = null;
  try { from = new URL(event.oldURL); } catch { from = null; }
  if (said && from && from.origin === location.origin && from.pathname + from.search === here && !from.hash) {
    addressDue = said;
    history.back();
  } else {
    takeAddress();
  }
  render();
});
setInterval(tickElapsed, TICK_MS);
// The profiles and the plugins' names from the start, beside the first poll:
// the first chain waits for the profiles (`profilesDue`).
inBackground("profiles", refreshProfiles);
inBackground("names", refreshNames);
// The fonts first (FONTS_MS at most), then the stream and the first poll.
function fontsIn() {
  if (!document.fonts || !document.fonts.load) return Promise.resolve();
  const loaded = Promise.all(FONTS.map((font) => document.fonts.load(font))).catch(() => { /* the system's own, then */ });
  return Promise.race([loaded, new Promise((resolve) => setTimeout(resolve, FONTS_MS))]);
}
fontsIn().then(() => { listen(); return poll(); }).then(pollLoad);
