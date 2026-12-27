// The web UI's decisions (#31), pure: no DOM, no network, no clock but what
// is passed in. app.js draws what these return; test_ui.py imports this module
// into a bare page and asserts on what it returns. See sushi_rig/ui/__init__.py
// for why the UI is plain files.

// ---------------------------------------------------------------- the rig's names
// The compiler's names and uids, as rigfile.py has them (MASTER, RETURN,
// SEND_SUFFIX, SEND_UID, RETURN_UID). The agent's /live/plugins says each
// processor's role from Sushi's uid; these are only the fallback for a page
// that could not read it, the same name rule live.protected_processor applies.
export const MASTER = "master";
export const RETURN = "master_return";
// The master's limiter (#137, rigfile.LIMITER): last on the master, the
// compiler's safety net, shown as one read-only line and never as a unit.
export const LIMITER = "master_limiter";
export const SEND_SUFFIX = "_send";
// The compiler's copy to stereo after a mono plugin (stereo.py: COPY_SUFFIX),
// a name nothing else may end in. Not shown: it goes with its plugin.
export const STEREO_SUFFIX = "_to_stereo";
// Its uid in Sushi's session (stereo.py: COPY_UID): Sushi's own mono_summing.
export const COPY_UID = "sushi.testing.mono_summing";

// A parameter read back is "the same" within this, as the agent's undo
// decides it (agent.PARAMETER_TOLERANCE): Sushi holds a float32.
export const TOLERANCE = 1e-4;

// A send's gain is dB from -120 to +24 in Sushi 1.3.0's send_plugin.cpp
// (rigfile.LEVEL_RANGE), so the real value of its normalised gain is dB
// already; this entry gives it the unit no profile can, sends having none.
const SEND_GAIN = { name: "gain", label: "Level", unit: "dB", scale: "linear", visibility: "primary" };

// A processor's role: "stereo" for the compiler's copy to stereo, "send" or
// "return" for the compiler's monitor path, "limiter" for the master's
// limiter (#137), null for a player's plugin. A
// copy is recognised by whatever says so first -- its uid, the reserved
// suffix no other name may carry (stereo.reserved_problem), or a role of
// "stereo" -- before any role /live/plugins gives: on the rig (2026-11-06)
// copies were drawn as ordinary plugins, and a role of null must never be
// able to say a copy is a plugin.
export function isCopy(name, plugin) {
  return name.endsWith(STEREO_SUFFIX) || !!(plugin && (plugin.uid === COPY_UID || plugin.role === "stereo"));
}

export function roleOf(track, name, plugin) {
  if (isCopy(name, plugin)) return "stereo";
  if (plugin && "role" in plugin) return plugin.role || null;
  if (name === track + SEND_SUFFIX) return "send";
  if (track === MASTER && name === RETURN) return "return";
  if (track === MASTER && name === LIMITER) return "limiter";
  return null;
}

// "mono" for a plugin the compiler put a copy to stereo after, and, where it
// follows a stereo plugin on the same chain with nothing mono between, that
// plugin's name: Sushi gives a mono plugin channel 0 alone (#119), so the
// stereo width made before it is collapsed there. `units` are a track's
// plugins in order, each with `name`, `mono` and `width` (from /live/plugins,
// from plugin-ports.txt). Null for a plugin that is not mono.
export function monoNote(units, index) {
  const unit = units[index];
  if (!unit.mono) return null;
  let after = null;
  for (let i = index - 1; i >= 0; i--) {
    if (units[i].mono) break;
    if (units[i].width === "stereo") { after = units[i].name; break; }
  }
  return after
    ? { badge: "mono", warn: true, title: `after ${after}: this collapses its stereo width` }
    : { badge: "mono", warn: false, title: "mono: processes the left side and its output is copied to both" };
}

// A desk unit's mono mark (MONOMARK): the old row's badge (`monoNote`) as
// the desk draws it, under the unit's name, in a place of its own that is
// always there, shown only for a mono plugin, so it coming or going moves
// nothing. A warning where it follows a stereo plugin whose width it
// collapses. `{shown, label, warn, title}`.
export function deskMono(note) {
  if (!note) return { shown: false, label: "Mono", warn: false, title: "" };
  const title = note.warn ? `Mono, ${note.title}` : `Mono: ${String(note.title).replace(/^mono: /, "")}`;
  return { shown: true, label: "Mono", warn: !!note.warn, title };
}

// The plugin's own name under a desk unit's (PLUGNAME), as the old row's
// `.sub` says it: the library's (its bundle's doap:name, `names` by URI,
// GET /library's, which may answer after the rack is drawn), else the
// profile's, else the URI's last part; for a plugin Sushi did not name the
// URI of, that it is not known. `{text, title}`, the title all of it.
export function deskPluginName(unit, names = null) {
  if (!unit || !unit.uri) return { text: "Not known", title: "Sushi did not say which plugin this is." };
  const known = names && typeof names[unit.uri] === "string" && names[unit.uri] ? names[unit.uri] : null;
  const text = known || (unit.profile && unit.profile.name) || unit.uri.split("/").filter(Boolean).pop();
  return { text, title: `${text}\n${unit.uri}` };
}

// ---------------------------------------------------------------- values
// Sushi normalises every parameter linearly over its domain and ignores the
// LV2 logarithmic hint (found on the rig, for the retired Open Stage Control
// panel), so a real value is min + v * (max - min) whatever the profile's
// scale. The scale changes how a drag maps to the value and how it is
// written, never this.

const isNumber = (x) => typeof x === "number" && Number.isFinite(x);
const clamp01 = (x) => Math.min(1, Math.max(0, x));

// How much wider than its bottom a range must be for a control no profile
// judged to turn on a log scale. The retired panel turned on its faders'
// `logScale` at a top of 10 or more whatever the bottom (its
// LOG_SCALE_DOMAIN_THRESHOLD: a graphic EQ band's ~0.016 to ~63, a gain to
// 1000, whose useful range was a sliver at the bottom of a linear drag); a
// log knob needs a bottom above zero, so here it is a range above zero whose
// top is more than ten times its bottom.
export const LOG_RANGE_RATIO = 10;

// The scale a control is drawn on when no profile says one: a toggle for a
// port that says it is one, a log scale for a positive range wider than
// `LOG_RANGE_RATIO`, linear otherwise.
export function plainScale(min, max, toggled) {
  if (toggled) return "toggle";
  if (isNumber(min) && isNumber(max) && min > 0 && max / min > LOG_RANGE_RATIO) return "log";
  return "linear";
}

// What a profile entry says that is the plugin's own, not the profile's
// judgement: its unit, whether it is whole-numbered or a toggle, and its
// named values. A hidden parameter shown by a card's All is drawn from these
// alone, "plainly", as a plugin with no profile would be, but in its units.
// And its limit (#178), which is a judgement but not one of how it is drawn:
// a hidden parameter shown is capped as a shown one is, since the agent
// refuses past it either way.
export function plainEntry(entry) {
  if (!entry) return null;
  const points = Array.isArray(entry.scale_points) && entry.scale_points.length ? entry.scale_points : null;
  return { plain: true, unit: entry.unit || null, integer: !!entry.integer, toggled: !!entry.toggled,
    ...(points ? { scale_points: points } : {}), ...(entry.limit ? { limit: entry.limit } : {}) };
}

// A profile's limit (#178, profile.py "Limits") as the part of the range a
// control may set, in its own units, or null: none, not two numbers with min
// below max, or a control with no range from Sushi to hold it in. Each end
// inside the range.
export function limitOf(entry, min, max) {
  const l = entry && entry.limit;
  if (!l || !isNumber(l.min) || !isNumber(l.max) || !(l.min < l.max)) return null;
  if (!isNumber(min) || !isNumber(max) || !(max > min)) return null;
  const lo = Math.max(min, l.min), hi = Math.min(max, l.max);
  return lo < hi ? { min: lo, max: hi } : null;
}

export function makeControl(name, info, entry) {
  const min = info && isNumber(info.min_domain_value) ? info.min_domain_value : null;
  const max = info && isNumber(info.max_domain_value) ? info.max_domain_value : null;
  const hasRange = min !== null && max !== null && max > min;
  const choices = entry && Array.isArray(entry.scale_points) && entry.scale_points.length ? entry.scale_points : null;
  // No profile, or a hidden parameter drawn plainly: the plain rule. A
  // profile's own entry keeps the profile's scale (linear where it says none).
  const plain = !entry || entry.plain;
  let scale = plain ? plainScale(min, max, entry && entry.toggled)
    : entry.scale || (entry.toggled ? "toggle" : "linear");
  // A parameter drawn plainly whose plugin names its values is a selector of
  // those names, as a profile's enum is.
  if (plain && choices && scale !== "toggle") scale = "enum";
  const notes = [];
  // A log or dB drag needs a positive minimum; a profile is loaded unvalidated,
  // so one that says log over a range reaching zero is drawn linear, and says so.
  if ((scale === "log") && !(hasRange && min > 0)) {
    notes.push("log scale over a range reaching zero: drawn linear");
    scale = "linear";
  }
  let control = entry && entry.control;
  if (!control) control = scale === "toggle" ? "toggle" : (scale === "enum" && choices ? "selector" : "knob");
  if (control === "selector" && !choices) control = "knob"; // nothing to select from
  if (!hasRange && info) notes.push("Sushi gave no range: the value is normalised, 0 to 1");
  const limit = limitOf(entry, min, max);
  if (limit) notes.push(`held to ${limit.min} to ${limit.max}${entry.unit ? " " + entry.unit : ""} by its profile`);
  return {
    name,
    label: (entry && entry.label) || name,
    description: (entry && entry.description) || null,
    unit: (entry && entry.unit) || null,
    scale, control, min, max, hasRange, choices, limit,
    integer: !!(entry && entry.integer),
    group: entry && !entry.plain ? (entry.group ?? null) : null,
    visibility: (entry && !entry.plain && entry.visibility) || "primary",
    phone: entry && !entry.plain && isNumber(entry.phone) ? entry.phone : null,
    readOnly: info ? info.automatable === false : false,
    missing: !info,
    profiled: !!entry && !entry.plain,
    notes,
  };
}

// The plugin's own bypass or on switch: GxTS9's BYPASS, calf's Bypass,
// a-reverb's Enable, string-machine's Enabled (lv2_enabled), GxTape's On and
// Calf Multi Chorus's Active (symbol on). Profiles hide
// these because Sushi's bypass is what switches a pedal, and a second switch
// inside it is one a player can leave off and not find; so a card's All
// leaves them out too. No fact of a profile marks one (no designation is
// read), so it is the word, in any case, in the parameter's name or its
// port's symbol: bypass or enable(d) whole anywhere in it, `_` and other
// punctuation counting as a break; on or active only as the whole name or
// symbol, since with another word before it (an LFO's Active, an EQ band's
// F1 Active) it switches a part of the plugin, a control a player wants.
const OWN_SWITCH = /(^|[^a-z0-9])(bypass|enabled?)($|[^a-z0-9])/i;
const OWN_ON = /^\s*(on|active)\s*$/i;
export function ownSwitch(entry) {
  return [entry && entry.name, entry && entry.symbol].some(
    (s) => typeof s === "string" && (OWN_SWITCH.test(s) || OWN_ON.test(s)));
}

// ---------------------------------------------------------------- a control of several parameters
// A profile's control (profile.py, "Controls"): one knob whose travel, 0 to
// 100 %, sets several of the plugin's parameters, each along a curve from
// its real value at 0 % (`at_0`) to the one at 100 % (`at_1`). The knob's
// own value is its travel, 0 to 1, shown as a percentage, so every gesture,
// step and typed value of a parameter's knob works on it unchanged. It is
// set by setting each parameter it drives (`mixTargets`), and shown from
// what those parameters are (`mixPosition`): where they are not on its
// curve, at the curve's nearest point, and nothing is sent until it is
// turned.

// How far from at_0 to at_1 a driven parameter is at travel m, on `curve`:
// profile.curve_at, the same three.
export const CURVES = ["linear", "sine", "cosine"];

export function curveAt(curve, m) {
  const x = clamp01(m);
  if (curve === "sine") return Math.sin(x * Math.PI / 2);
  if (curve === "cosine") return 1 - Math.cos(x * Math.PI / 2);
  if (curve === "linear") return x;
  // As profile.curve_at: a curve this does not know is not guessed at.
  // `makeMix` will not make a control of one, so this is a programming error.
  throw new Error(`unknown curve ${JSON.stringify(curve)}; one of ${CURVES.join(", ")}`);
}

export function makeMix(entry, params) {
  params = params || {};
  const drives = (entry.drives || []).map((d) => ({
    parameter: d.parameter, curve: d.curve, at_0: d.at_0, at_1: d.at_1,
    ctrl: makeControl(d.parameter, params[d.parameter], null),
  }));
  const unknown = drives.filter((d) => !CURVES.includes(d.curve)).map((d) => `${d.parameter}'s curve ${JSON.stringify(d.curve)}`);
  const missing = !drives.length || unknown.length > 0 || drives.some((d) => d.ctrl.missing);
  const notes = unknown.length ? [`not drawn: ${unknown.join(", ")} is not a curve this page knows`] : [];
  const lacking = drives.filter((d) => d.ctrl.missing).map((d) => d.parameter);
  if (lacking.length && lacking.length < drives.length) notes.push(`drives ${lacking.join(", ")}, which the running plugin lacks`);
  return {
    name: entry.name, kind: "mix", drives,
    label: entry.label || entry.name,
    description: entry.description || null,
    unit: "%", scale: "linear",
    control: entry.control === "fader" ? "fader" : "knob",
    min: 0, max: 100, hasRange: true, choices: null, integer: false,
    group: entry.group ?? null,
    visibility: entry.visibility || "primary",
    phone: isNumber(entry.phone) ? entry.phone : null,
    readOnly: drives.some((d) => d.ctrl.readOnly),
    missing, profiled: true, notes,
  };
}

// What each driven parameter is set to at travel v (0 to 1): `[{parameter,
// value}]`, each value Sushi's normalised one over that parameter's range.
export function mixTargets(mix, v) {
  return mix.drives.map((d) => ({
    parameter: d.parameter,
    value: normalisedOf(d.ctrl, d.at_0 + (d.at_1 - d.at_0) * curveAt(d.curve, v)),
  }));
}

// Off the curve by more than this (the largest difference, as a fraction of
// a parameter's range) is said beside the knob.
export const MIX_OFF_CURVE = 0.005;

// Where the knob is for the driven parameters' values (`values`, by
// parameter, normalised): the travel whose targets are nearest them (least
// squares, each parameter as a fraction of its range), and how far the
// furthest is from its target there (`off`). Null where any value is not
// known. Pure: a grid of a thousand steps, then a narrowing search around
// the best, so a value on the curve comes back to within float error.
export function mixPosition(mix, values) {
  if (!mix.drives.length) return null;
  const now = mix.drives.map((d) => (values ? values[d.parameter] : null));
  if (now.some((x) => !isNumber(x))) return null;
  const cost = (m) => mixTargets(mix, m).reduce((s, t, i) => s + (t.value - now[i]) ** 2, 0);
  let best = 0, bestCost = Infinity;
  const N = 1000;
  for (let i = 0; i <= N; i++) {
    const c = cost(i / N);
    if (c < bestCost) { best = i / N; bestCost = c; }
  }
  let lo = Math.max(0, best - 1 / N), hi = Math.min(1, best + 1 / N);
  for (let k = 0; k < 60; k++) {
    const a = lo + (hi - lo) / 3, b = hi - (hi - lo) / 3;
    if (cost(a) <= cost(b)) hi = b; else lo = a;
  }
  const m = cost((lo + hi) / 2) < bestCost ? (lo + hi) / 2 : best;
  const off = Math.max(...mixTargets(mix, m).map((t, i) => Math.abs(t.value - now[i])));
  return { v: m, off };
}

// Where a turn from `anchor` takes the levels (#154, review of PR #159). A
// rig saved off the curve (the hall at dry 0.81, early 0.16, tail 0.09) is
// shown at its nearest point m0; turning from there along the curve itself
// would jump every level to the curve at the first step. Instead each level
// goes from where it is to the curve's own end, at the pace the curve goes
// from m0 to that end: for m above m0, level = L + (C(1) - L) * s, where s
// = (C(m) - C(m0)) / (C(1) - C(m0)) runs 0 to 1 as the curve does; below,
// the same towards C(0). So m0 leaves the levels exactly as they are, 0 and
// 100 % are the curve's own ends, and each level moves one way only on each
// side of m0, as its curve does (turning up never raises dry, nor turning
// down a wet level, since C(1) is dry's floor and C(0) the wets'). On the
// curve, L is C(m0) and this is the curve. `anchor` is `{m0, levels}`, real
// values by parameter: `mixAnchor` makes one from what the parameters are.
export function mixAnchor(mix, values) {
  const at = mixPosition(mix, values);
  if (!at) return null;
  const levels = {};
  for (const d of mix.drives) levels[d.parameter] = realOf(d.ctrl, values[d.parameter]);
  return { m0: at.v, levels, off: at.off };
}

export function mixPath(mix, anchor, v) {
  if (!anchor) return mixTargets(mix, v);
  const m = clamp01(v), m0 = anchor.m0;
  return mix.drives.map((d) => {
    const C = (x) => d.at_0 + (d.at_1 - d.at_0) * curveAt(d.curve, x);
    const L = anchor.levels[d.parameter];
    const end = m >= m0 ? C(1) : C(0);
    const span = end - C(m0);
    const s = Math.abs(span) < 1e-12 ? (m === m0 ? 0 : 1) : (C(m) - C(m0)) / span;
    return { parameter: d.parameter, value: normalisedOf(d.ctrl, L + (end - L) * clamp01(s)) };
  });
}

// Whether `values` are where `mixPath(anchor, v)` put them: then the knob is
// at v, though the levels are off the curve.
export function onMixPath(mix, anchor, v, values) {
  if (!anchor || !isNumber(v)) return false;
  return mixPath(mix, anchor, v).every((t) => isNumber(values[t.parameter]) && Math.abs(values[t.parameter] - t.value) <= TOLERANCE);
}

export function realOf(ctrl, v) {
  return ctrl.hasRange ? ctrl.min + v * (ctrl.max - ctrl.min) : v;
}

// A real value as Sushi's normalised one, clamped to the range and, for a
// control with a profile's limit (#178), to the limit: every value the page
// makes for a control (a drag, a step, a scroll, a typed value, a toggle) is
// made here, so none goes past it, and a knob turned further stays there.
export function normalisedOf(ctrl, real) {
  if (ctrl.limit && isNumber(real)) real = Math.min(ctrl.limit.max, Math.max(ctrl.limit.min, real));
  return ctrl.hasRange ? clamp01((real - ctrl.min) / (ctrl.max - ctrl.min)) : clamp01(real);
}

const logMapped = (ctrl) => (ctrl.scale === "log" || ctrl.scale === "db") && ctrl.hasRange && ctrl.min > 0;

// Where a knob points (0 to 1) for normalised value v, and back. Linear unless
// the profile's scale is log or dB over a positive range, where equal travel
// is an equal ratio: a wide gain's useful range is otherwise a sliver at the
// bottom (panel.py's LOG_SCALE_DOMAIN_THRESHOLD found the same).
export function positionOf(ctrl, v) {
  if (!logMapped(ctrl)) return clamp01(v);
  const real = Math.max(ctrl.min, realOf(ctrl, v));
  return clamp01(Math.log(real / ctrl.min) / Math.log(ctrl.max / ctrl.min));
}

export function valueAt(ctrl, position) {
  const p = clamp01(position);
  if (ctrl.scale === "toggle") return normalisedOf(ctrl, p >= 0.5 ? ctrl.max ?? 1 : ctrl.min ?? 0);
  let real = logMapped(ctrl) ? ctrl.min * Math.pow(ctrl.max / ctrl.min, p) : realOf(ctrl, p);
  if ((ctrl.integer || ctrl.scale === "enum") && ctrl.hasRange) real = Math.round(real);
  return normalisedOf(ctrl, real);
}

// Whether a two-state control (a toggle, by scale or by the profile's
// control) is on: past half its travel, as a click flips it. Not from the
// text, which is a number for a toggle control on a linear scale.
export function isOn(ctrl, v) {
  return isNumber(v) && positionOf(ctrl, v) >= 0.5;
}

const minus = (text) => text.replace(/^-/, "−");

export function formatValue(ctrl, v) {
  if (ctrl.missing || !isNumber(v)) return "—";
  if (!ctrl.hasRange) return v.toFixed(3);
  const real = realOf(ctrl, v);
  if (ctrl.scale === "toggle") return real >= (ctrl.min + ctrl.max) / 2 ? "on" : "off";
  if (ctrl.choices) {
    const point = ctrl.choices.find((c) => Math.abs(c.value - real) < 1e-6 * Math.max(1, Math.abs(real)));
    if (point) return String(point.label);
  }
  if (ctrl.scale === "db") {
    if (real <= 0) return "−∞ dB";
    return minus((20 * Math.log10(real)).toFixed(1)) + " dB";
  }
  const span = ctrl.max - ctrl.min;
  // As panel.py's readout: enough digits to see a change, not so many that it
  // jitters. dB spans ~48 and wants a decimal, Hz spans thousands and wants none.
  const decimals = ctrl.integer || ctrl.scale === "enum" ? 0 : span >= 100 ? 0 : span >= 10 ? 1 : 2;
  let text = real.toFixed(decimals);
  if (/^-0(\.0+)?$/.test(text)) text = text.slice(1); // never "-0.0"
  return minus(text) + (ctrl.unit ? " " + ctrl.unit : "");
}

// ---------------------------------------------------------------- setting a value (2026-11-06)
// How a knob, a fader or a value's text field turns a gesture into a value.
// On the rig a knob went from end to end in 200 px of travel in either
// direction, so a value could hardly be set, and only by dragging; these
// make a full sweep a long, deliberate drag, give the wheel and the keys a
// step each, take a value typed as text, and hold a whole number briefly so
// one can be landed on. All in the control's own terms: a position is the
// knob's travel (0 to 1, `positionOf`), a value is Sushi's normalised one,
// and a display value is what the text shows (dB for a `db` scale).

// Pixels of vertical drag for a knob's whole travel: long and deliberate, a
// thumb's sweep and more. Shift, or a second finger, divides by FINE_DIVISOR.
export const DRAG_PIXELS = 320;
export const FINE_DIVISOR = 10;
// A wheel notch, in pixels as Chromium reports one (`deltaMode` 0); a
// trackpad's small deltas add up to one. A notch of lines (`deltaMode` 1,
// Firefox's three) or a page (2) is converted first.
export const NOTCH_PIXELS = 100;
// The sticky band of a whole number, in display units: within SNAP_BAND of
// one, a drag or a scroll lands on it, and stays on it until it is HOLD_BAND
// away, so a whole number holds for a little further travel than it took.
export const SNAP_BAND = 0.15;
export const HOLD_BAND = 0.35;

const clampTo = (x, lo, hi) => Math.min(hi, Math.max(lo, x));

// What the text shows, as a number: the real value, or dB for a `db` scale
// (a linear gain shown as dB), or the normalised value for a parameter Sushi
// gave no range for. Null where there is none; -Infinity for a gain of 0.
export function displayOf(ctrl, v) {
  if (!isNumber(v)) return null;
  if (!ctrl.hasRange) return v;
  const real = realOf(ctrl, v);
  if (ctrl.scale === "db") return real <= 0 ? -Infinity : 20 * Math.log10(real);
  return real;
}

// And back: a display value as a normalised value, clamped to the range.
export function fromDisplay(ctrl, d) {
  if (!ctrl.hasRange) return clamp01(d);
  let real = ctrl.scale === "db" ? (d === -Infinity ? 0 : Math.pow(10, d / 20)) : d;
  real = clampTo(real, ctrl.min, ctrl.max);
  if ((ctrl.integer || ctrl.scale === "enum") && ctrl.hasRange) real = clampTo(Math.round(real), ctrl.min, ctrl.max);
  return normalisedOf(ctrl, real);
}

// The grid a drag or scroll is held to, in display units: whole numbers for
// dB, percent and plain numbers; 0.01 for a normalised 0-to-1 parameter
// with no unit (snapping one to 0 or 1 would be useless: it is quantised to
// what its text shows instead). Null for what is whole already (an integer,
// an enum, a toggle) or has choices.
export function snapGrid(ctrl) {
  if (ctrl.scale === "toggle" || ctrl.scale === "enum" || ctrl.integer || ctrl.choices) return null;
  const span = ctrl.hasRange ? ctrl.max - ctrl.min : 1;
  if (!ctrl.unit && ctrl.scale !== "db" && span <= 1) return 0.01;
  return 1;
}

// A value moved by a drag or a scroll, held to the grid: `{v, held}`, where
// `held` is the whole number it is held on (or null), carried from one step
// of the gesture to the next. Pure. Typed values never come through here
// (what is typed is exact), nor a fine drag (a tenth of the speed is for the
// values between whole numbers, which a snap would make unreachable).
export function sticky(ctrl, v, held = null) {
  const grid = snapGrid(ctrl);
  const d = displayOf(ctrl, v);
  if (grid === null || d === null || !Number.isFinite(d)) return { v, held: null };
  if (grid < 1) {
    const q = Math.round(d / grid) * grid;
    return { v: fromDisplay(ctrl, q), held: null };
  }
  if (held !== null && Math.abs(d - held) <= HOLD_BAND) return { v: fromDisplay(ctrl, held), held };
  const near = Math.round(d);
  if (Math.abs(d - near) <= SNAP_BAND) return { v: fromDisplay(ctrl, near), held: near };
  return { v, held: null };
}

// Where a vertical drag of `dy` pixels (down is positive, as the pointer
// reports it) takes a knob at position `p`: up raises it, a full sweep is
// DRAG_PIXELS, a tenth of that speed when `fine`. Pure.
export function dragPosition(p, dy, fine = false) {
  return clamp01(p - (dy / DRAG_PIXELS) / (fine ? FINE_DIVISOR : 1));
}

// One step's travel as a position, where steps are positions: one step of
// an integer or an enum, else a hundredth of the travel (a log or dB knob,
// whose equal travel is an equal ratio).
export function stepOf(ctrl) {
  if ((ctrl.integer || ctrl.scale === "enum") && ctrl.hasRange && !logMapped(ctrl)) return 1 / (ctrl.max - ctrl.min);
  return 0.01;
}

// A wheel notch or key press of a linear control, in display units: about
// 1 % of its range, rounded down to 1, 2 or 5 times a power of ten, so steps
// land on the values a player would type (a send's 144 dB steps 1 dB, the
// overdrive's 24 dB Level 0.2 dB, a 0-to-1 Drive 0.01, a 900 Hz Tone 5 Hz).
// The profiles give no step of their own. Null where steps are positions:
// a log or dB scale, an integer, an enum, a toggle, no range.
export function niceStep(ctrl) {
  if (!ctrl.hasRange || logMapped(ctrl) || ctrl.scale === "db" || ctrl.scale === "toggle"
    || ctrl.scale === "enum" || ctrl.integer || ctrl.choices) return null;
  const raw = (ctrl.max - ctrl.min) / 100;
  const power = Math.pow(10, Math.floor(Math.log10(raw)));
  const nice = [5, 2, 1].map((m) => m * power).find((m) => m <= raw * (1 + 1e-9));
  return nice || power;
}

const tidy = (x, size) => Number((Math.round(x / size) * size).toFixed(10));

// `x` put on the grid of `size` when it is within a thousandth of a step of
// a line: Sushi holds a value as a float32, so 7 reads back as 6.9999998,
// and a step taken from that by floor or ceil landed on 7 again (review,
// 2026-11-07: a slow wheel or the arrow keys stuck there for good). A
// thousandth of a step is far above float32's error on any range here
// (about 1e-5 of a unit on a send's 144 dB) and far below a step.
export function onGrid(x, size) {
  const k = Math.round(x / size);
  return Math.abs(x / size - k) <= 1e-3 ? tidy(k * size, size) : x;
}

// The value `steps` steps from `v` (negative is down), a tenth of a step
// each when `fine` (never less than one whole step of an integer). A linear
// control steps from the step grid (`niceStep`): a value typed off it moves
// to the next grid line in that direction, then by whole steps. The keys'
// stepping: exact, never snapped.
export function stepped(ctrl, v, steps, fine = false) {
  const start = isNumber(v) ? v : 0;
  const step = niceStep(ctrl);
  if (step === null) {
    const whole = (ctrl.integer || ctrl.scale === "enum") && ctrl.hasRange;
    const size = stepOf(ctrl) / (fine && !whole ? FINE_DIVISOR : 1);
    const next = valueAt(ctrl, positionOf(ctrl, start) + steps * size);
    // An integer on a log scale steps a hundredth of the travel, as a log
    // knob does, and `valueAt` rounds that to a whole number: near the bottom
    // of 1 to 64, a hundredth is under one, so it rounded back to where it
    // was and the wheel and keys never moved it (review of #139). A step
    // moves it by at least one whole number, the way it was turned.
    if (whole && logMapped(ctrl) && steps !== 0) {
      const from = Math.round(realOf(ctrl, start)), to = realOf(ctrl, next);
      if ((steps > 0 && to < from + 1) || (steps < 0 && to > from - 1)) {
        return normalisedOf(ctrl, clampTo(from + Math.sign(steps), ctrl.min, ctrl.max));
      }
    }
    return next;
  }
  const size = step / (fine ? FINE_DIVISOR : 1);
  // In whole steps, never by dividing a grid value back (7.1 / 0.1 is
  // 70.999..., whose floor is a step short): on the grid within a
  // thousandth of a step (`onGrid`'s tolerance), else the grid line behind.
  const q = displayOf(ctrl, start) / size;
  const k = Math.round(q);
  const index = Math.abs(q - k) <= 1e-3 ? k : steps > 0 ? Math.floor(q) : Math.ceil(q);
  return normalisedOf(ctrl, clampTo(tidy((index + steps) * size, size), ctrl.min, ctrl.max));
}

// A scroll's notches: `stepped`, then, if that step crossed or reached a
// whole number in the units shown, the value lands on that whole number
// (the first one in the scroll's direction). So a notch always moves the
// value the way it was turned, and a scroll still stops on whole numbers
// it passes. Stateless: a notch starts from the value as it is, so no pause
// and no float32 read-back can make a notch undo itself (review,
// 2026-11-07: a slow scroll at 4.0 in 0.05 steps snapped back to 4.0 every
// time; and both the step and the whole number it starts from are read
// through `onGrid`, so a float32 read-back of a whole number is that whole
// number). `fine` is for the values between, and never snaps.
export function scrolled(ctrl, v, notches, fine = false) {
  const start = isNumber(v) ? v : 0;
  const raw = stepped(ctrl, start, notches, fine);
  if (fine || snapGrid(ctrl) !== 1) return raw;
  const d0 = onGrid(displayOf(ctrl, start), 1), d1 = displayOf(ctrl, raw);
  if (!Number.isFinite(d0) || !Number.isFinite(d1) || d0 === d1) return raw;
  const up = d1 > d0;
  const whole = up ? Math.floor(d0) + 1 : Math.ceil(d0) - 1;
  const crossed = up ? whole <= d1 + 1e-9 : whole >= d1 - 1e-9;
  return crossed ? fromDisplay(ctrl, whole) : raw;
}

// Whether a wheel event over a control is the control's (and so turns it)
// or the page's (and so scrolls it). Only a settable control's dial or
// fader takes it, and only when meant: it has the focus, or the pointer has
// rested on it WHEEL_REST_MS since it arrived and since the page last
// scrolled. Without the rest, a scroll down a rack of knobs stopped dead at
// the first knob under the pointer and turned it (review, 2026-11-07). Pure.
export const WHEEL_REST_MS = 300;
export function takesWheel({ settable, focused, now, enteredAt, scrolledAt }) {
  if (!settable) return false;
  if (focused) return true;
  if (!isNumber(enteredAt)) return false;
  return now - Math.max(enteredAt, isNumber(scrolledAt) ? scrolledAt : -Infinity) >= WHEEL_REST_MS;
}

// Whole notches from a wheel event, with what is left over for the next:
// `{notches, rest}`, up the page (negative deltaY) positive. A trackpad's
// small deltas add up; a single coarse event of at least half a notch (a
// mouse whose notch is under NOTCH_PIXELS, as Chromium on Linux reports
// some) counts as one, so no notch is ever lost.
export function wheelNotches(rest, deltaY, deltaMode = 0) {
  const px = deltaMode === 1 ? deltaY * (NOTCH_PIXELS / 3) : deltaMode === 2 ? deltaY * NOTCH_PIXELS * 10 : deltaY;
  const total = (isNumber(rest) ? rest : 0) - px;
  const notches = Math.trunc(total / NOTCH_PIXELS);
  if (notches !== 0) return { notches, rest: total - notches * NOTCH_PIXELS };
  if (Math.abs(px) >= NOTCH_PIXELS / 2) return { notches: px < 0 ? 1 : -1, rest: 0 };
  return { notches: 0, rest: total };
}

// A value typed into a control's text field: `{ok: true, v, clamped}` with
// the normalised value, clamped to the range, or `{ok: false, why}`. Lenient:
// with or without the unit, a typographic minus, a comma for a point, "inf"
// and "∞"; a choice by its label; a toggle by on and off. Exact, never
// snapped; an integer parameter is rounded, being one.
export function parseTyped(ctrl, text) {
  const raw = String(text ?? "").trim();
  const bad = { ok: false, why: `“${raw}” is not a value${ctrl.unit ? ` in ${ctrl.unit}` : ""}` };
  if (!raw) return { ok: false, why: "Type a value." };
  if (ctrl.choices) {
    const point = ctrl.choices.find((c) => String(c.label).toLowerCase() === raw.toLowerCase());
    if (point) return { ok: true, v: normalisedOf(ctrl, point.value), clamped: false };
  }
  if (ctrl.scale === "toggle") {
    if (/^(on|1|true)$/i.test(raw)) return { ok: true, v: normalisedOf(ctrl, ctrl.max ?? 1), clamped: false };
    if (/^(off|0|false)$/i.test(raw)) return { ok: true, v: normalisedOf(ctrl, ctrl.min ?? 0), clamped: false };
    return bad;
  }
  let t = raw.replace(/[−–]/g, "-").replace(/,/g, ".").replace(/\s+/g, "");
  const units = [ctrl.unit, ctrl.scale === "db" ? "dB" : null, "db"].filter(Boolean);
  for (const u of units) {
    if (t.toLowerCase().endsWith(u.toLowerCase())) { t = t.slice(0, t.length - u.length); break; }
  }
  let d;
  if (/^-(inf|infinity|∞)$/i.test(t)) d = -Infinity;
  else if (/^\+?(inf|infinity|∞)$/i.test(t)) d = Infinity;
  else if (/^[+-]?(\d+\.?\d*|\.\d+)(e[+-]?\d+)?$/i.test(t)) d = Number(t);
  else return bad;
  let v;
  if (!ctrl.hasRange) v = clamp01(d);
  else if (ctrl.scale === "db") v = fromDisplay(ctrl, d);
  else v = fromDisplay(ctrl, clampTo(d, ctrl.min, ctrl.max));
  const back = displayOf(ctrl, v);
  const clamped = Number.isFinite(d) ? Math.abs(back - d) > 1e-9 * Math.max(1, Math.abs(d)) : true;
  return { ok: true, v, clamped };
}

// ---------------------------------------------------------------- what a card shows

// A processor's controls. With a profile: its groups, its primary controls in
// them, `advanced` for the rest, `hidden` left out as the profile decided, and
// two lists the profile did not foresee, each said rather than dropped: what
// the profile names that the running plugin lacks (`missing`), and what the
// plugin has that the profile does not name (in `advanced`, marked). Without
// one: every parameter Sushi reports, in its own order, read-only ones too.
//
// `hidden` is what the profile hides that the running plugin has and can be
// set (automatable), each drawn plainly (`plainEntry`): what a card's All
// shows (#139: the retired Open Stage Control panel had a fader for every
// automatable parameter, and a hidden one was otherwise out of reach). A
// control of several parameters the profile hides is not among them: it has
// no parameter of its own, and its parameters are. Nor is the plugin's own
// bypass or on switch (`ownSwitch`).
export function unitPanel(params, profile) {
  params = params || {};
  if (!profile) {
    const controls = Object.entries(params).map(([n, info]) => makeControl(n, info, null));
    return { mode: "plain", groups: [{ id: null, label: null, controls }], advanced: [], missing: [], hidden: [] };
  }
  const groups = profile.groups.map((g) => ({ id: g.id, label: g.label, controls: [] }));
  const other = { id: null, label: "Other", controls: [] };
  const byId = new Map(groups.map((g) => [g.id, g]));
  const advanced = [], missing = [], hidden = [], listed = new Set();
  for (const entry of profile.parameters) {
    if (Array.isArray(entry.drives)) {
      // A control of several parameters: none of its own in Sushi.
      if (entry.visibility === "hidden") continue;
      const mix = makeMix(entry, params);
      if (mix.missing) missing.push(mix);
      else if (entry.visibility === "advanced") advanced.push(mix);
      else (byId.get(entry.group) || other).controls.push(mix);
      continue;
    }
    listed.add(entry.name);
    if (entry.visibility === "hidden") {
      const info = params[entry.name];
      if (info && info.automatable !== false && !ownSwitch(entry)) {
        hidden.push(makeControl(entry.name, info, plainEntry(entry)));
      }
      continue;
    }
    const ctrl = makeControl(entry.name, params[entry.name], entry);
    if (ctrl.missing) missing.push(ctrl);
    else if (entry.visibility === "advanced") advanced.push(ctrl);
    else (byId.get(entry.group) || other).controls.push(ctrl);
  }
  for (const [n, info] of Object.entries(params)) {
    if (listed.has(n)) continue;
    const ctrl = makeControl(n, info, null);
    ctrl.notes.push("not in the profile");
    advanced.push(ctrl);
  }
  if (other.controls.length) groups.push(other);
  return { mode: "profile", groups: groups.filter((g) => g.controls.length), advanced, missing, hidden };
}

export function primaryControls(panel) {
  return panel.groups.flatMap((g) => g.controls);
}

// The rack: one entry per track in Sushi's order, each with its chain's
// plugins as units and its send, return and limiter apart, since those are
// the compiler's, not the player's (they cannot be moved, removed, bypassed
// or retuned from here). A mono plugin's copy to stereo (role "stereo") is the
// compiler's too and is not shown at all: the agent moves and removes it
// with its plugin, so a unit's neighbours here are the neighbours a move
// steps past. `chain` keeps Sushi's whole chain, copies included, because
// the agent's log records chains that way.
// A recording group's track (#400), as rigfile.is_group_chain tells one: a
// name of the compiler's, a chain of its return and then its send, and both
// Sushi's own by their uids in `plugins` (GET /live/plugins). By name alone
// a channel a rig without that group called `group_x`, with a plugin called
// `group_x_return`, would be taken for one and lose its strip (#416's
// re-review): without the uids, no track is taken for a group's.
export const GROUP_PREFIX = "group_";
export const SEND_UID = "sushi.testing.send";
export const RETURN_UID = "sushi.testing.return";
export function isGroupTrack(track, chain, plugins) {
  if (!(typeof track === "string" && track.startsWith(GROUP_PREFIX) && Array.isArray(chain)
    && chain.length === 2 && chain[0] === track + "_return" && chain[1] === track + SEND_SUFFIX)) return false;
  const uid = (name) => (plugins && plugins[name] ? plugins[name].uid : null);
  return uid(chain[0]) === RETURN_UID && uid(chain[1]) === SEND_UID;
}

export function rackModel(live, plugins, profiles) {
  const info = (live && live.parameter_info) || {};
  const processors = (live && live.processors) || {};
  const tracks = [];
  for (const [track, chain] of Object.entries((live && live.tracks) || {})) {
    // A recording group's track (#400) is the compiler's and no channel: the
    // agent leaves it out of /live, and a reading that has one gets no strip.
    if (isGroupTrack(track, chain, plugins)) continue;
    const units = [];
    let send = null, ret = null, limiter = null;
    for (const name of chain) {
      const plugin = plugins ? plugins[name] || null : null;
      const role = roleOf(track, name, plugin);
      if (role === "stereo") continue;
      const uri = plugin ? plugin.uri || null : null;
      const profile = uri && profiles ? profiles[uri] || null : null;
      const unit = {
        name, track, role, uri,
        // A copy to stereo after it, on the chain or by the session's word.
        mono: chain.includes(name + STEREO_SUFFIX),
        width: plugin ? plugin.width || null : null,
        profile: profile ? { file: profile.file, name: profile.name } : null,
        bypassed: processors[name] ? processors[name].bypassed ?? null : null,
        panel: role === "send"
          ? { mode: "send", groups: [{ id: null, label: null, controls: [makeControl("gain", (info[name] || {}).gain, SEND_GAIN)] }], advanced: [], missing: [] }
          : unitPanel(info[name], profile),
      };
      if (role === "send") send = unit;
      else if (role === "return") ret = unit;
      else if (role === "limiter") limiter = unit;
      else units.push(unit);
    }
    units.forEach((u, i) => { u.monoNote = monoNote(units, i); });
    tracks.push({ name: track, isMaster: track === MASTER, units, send, ret, limiter, chain: [...chain] });
  }
  return { tracks };
}

// Whether a unit may be asked to move a step. Among the plugins only: the
// send and return are not offered (the agent refuses them anyway), and the
// ends of the run of plugins stop there. Whatever this offers, the agent
// decides; a refusal comes back with its reason.
export function canMove(track, index, direction) {
  return direction === "up" ? index > 0 : index < track.units.length - 1;
}

export function valueOf(live, processor, parameter) {
  const p = live && live.parameter_info && live.parameter_info[processor];
  return p && p[parameter] && isNumber(p[parameter].value) ? p[parameter].value : null;
}

// The master's limiter (#137) as the Master tab's one line about it: what it
// is and that it is fixed, from what Sushi holds. Null where the master has
// none (a rig running from before it, or a v1 run): then the line says that
// a restart puts it in, since every compiled rig has one.
export const LIMITER_CEILING_DBFS = -1;
export function limiterLine(track, live) {
  if (!track || !track.isMaster) return null;
  if (!track.limiter) {
    return { present: false, text: "No limiter on this master: the rig was started before every rig had one. Restart it to put the limiter in." };
  }
  const bypassed = track.limiter.bypassed === true;
  const thresh = valueOf(live, track.limiter.name, "Thresh");
  // mda/Limiter's threshold is 10^(2*Thresh - 2): 0.975 is -1 dBFS.
  const at = isNumber(thresh) ? 20 * (2 * thresh - 2) : null;
  const where = at === null ? `${LIMITER_CEILING_DBFS} dBFS` : `${minus(at.toFixed(1))} dBFS`;
  return {
    present: true, bypassed, ceiling: where, read: at !== null,
    text: bypassed
      ? `Limiter: bypassed in Sushi, which the rig never does. Restart the rig to put it right.`
      : `Limiter: mda Limiter at ${where}, last on the master. A safety net the rig always has: it does not change the sound below ${where}, and is not set from here.`,
  };
}

// ---------------------------------------------------------------- which rig is shown

// The live switches the page has seen, from one GET /live/log answer after
// another (`seen` is the last call's, null to begin; `log` the answer's
// body, or null when it was not read; `agent` /health's `agent.started_at`,
// which names the agent's own start). A live switch to another rig is
// already a new `config_name` in /health; this is for one /health cannot
// tell apart (#93 writes the state file's `switched_at`, which /health does
// not carry), and counts one only on a positive sign: an `op: "rig"` entry
// newer than every entry seen before it. Absent is never a sign: the log
// keeps its last 500 entries, so a rig entry is trimmed away by ordinary
// knob turns, and one /live/log that fails says nothing; either counted as
// "another rig" cleared the plugins and held the chain back (re-review of
// #135). Entries are numbered from `first`, the same number for the same
// entry across answers of one agent; an agent started again (its start not
// the one seen, or a log whose newest is older than one seen) begins again
// from 0 and keeps Sushi running, and any rig entry in its log happened
// since the page last saw the agent before, so it counts. An unread log
// changes nothing, the agent's start with it, so that a log read later
// from the new agent is still known as one. Returns {agent, max, count}.
export function switchesSeen(seen, log, agent = null) {
  if (!log || !Array.isArray(log.log)) return seen;
  const first = isNumber(log.first) ? log.first : 0;
  const last = first + log.log.length - 1;
  let rig = null;
  for (let i = log.log.length - 1; i >= 0; i--) {
    if (log.log[i] && log.log[i].op === "rig") { rig = first + i; break; }
  }
  if (!seen) return { agent, max: Math.max(rig ?? -1, last), count: 0 };
  if (agent !== seen.agent || last < seen.max) {
    return { agent, max: Math.max(rig ?? -1, last), count: seen.count + (rig !== null ? 1 : 0) };
  }
  if (rig !== null && rig > seen.max) return { agent, max: Math.max(rig, last), count: seen.count + 1 };
  return { agent, max: Math.max(seen.max, last), count: seen.count };
}

// ---------------------------------------------------------------- the rack's tabs and rows (#135)
// The rack's centre shows one chain at a time, behind tabs, and a bypassed
// plugin as a slim row. What is a tab, which is open, where the amp goes,
// what a closed tab must still say, and how big a row is, are decided here;
// app.js draws them and holds what the player opened.

// The role the amp is in front of (patchbay.GUITAR_ROLE): the amp and the
// recorder's dry tap both key off the channel that takes it.
export const GUITAR_ROLE = "guitar-in";

// Where the shared amp sits, from GET /amp's answer (#128's review, M3):
// `role`, the rig amp's `input:` (the guitar's when it names none), and
// `dry`, the channels on it with `amp: none`, which it is not in front of.
// The guitar's and none while the answer does not say.
export function ampPlace(answer) {
  const b = (answer && answer.body) || {};
  return {
    role: typeof b.role === "string" && b.role ? b.role : GUITAR_ROLE,
    dry: Array.isArray(b.dry) ? b.dry.filter((n) => typeof n === "string") : [],
  };
}

// The tabs: one per channel in the rig's order, then the master's, labelled
// Master. A rig of one channel has two, so the layout is the same on every
// rig of channels; a v1 run has its tracks and no Master, having no master.
export function rackTabs(model) {
  const tracks = (model && model.tracks) || [];
  return [...tracks.filter((t) => !t.isMaster), ...tracks.filter((t) => t.isMaster)]
    .map((t) => ({ id: t.name, label: t.isMaster ? "Master" : t.name, master: !!t.isMaster }));
}

// The tab that is open: the one wanted when the rig has it, else the first
// (the first channel), else none.
export function openTab(tabs, wanted) {
  if (tabs.some((t) => t.id === wanted)) return wanted;
  return tabs.length ? tabs[0].id : null;
}

// What the browser keeps of the open tab, and reads back: one record, the
// rig it was chosen on and the tab. Another rig's is not this rig's (a
// channel called vocal there says nothing of the one here), so a rig that
// changes opens on its first channel. Anything unreadable is nothing kept.
export function tabToRemember(rig, tab) {
  return JSON.stringify({ rig, tab });
}

export function rememberedTab(stored, rig) {
  if (typeof stored !== "string" || typeof rig !== "string") return null;
  let kept = null;
  try { kept = JSON.parse(stored); } catch { return null; }
  return kept && typeof kept === "object" && kept.rig === rig && typeof kept.tab === "string" ? kept.tab : null;
}

// The tab a key moves to from `current`, as a tablist's keys go: the arrows
// to the next and the one before, round the ends, Home and End to the ends.
// Null for any other key.
export function tabKey(tabs, current, key) {
  const i = tabs.findIndex((t) => t.id === current);
  if (!tabs.length || i < 0) return null;
  const to = key === "ArrowRight" ? (i + 1) % tabs.length
    : key === "ArrowLeft" ? (i + tabs.length - 1) % tabs.length
      : key === "Home" ? 0 : key === "End" ? tabs.length - 1 : null;
  return to === null ? null : tabs[to].id;
}

// The tab the amp's card is in: the channel the amp is in front of, which is
// the first channel the RUNNING rig plays from GUITAR_ROLE. What the running
// rig plays from each role is GET /machine/roles's `used_by` (`rolesAnswer`,
// {ok, body}), read from the running config's own wiring, so it does not
// change when Change input writes the file: until the restart the amp is
// still in front of the channel it was (review of #135). It can say only
// when the agent read the running config (`running` set, no `wiring_note`:
// otherwise every `used_by` is empty, and says nothing). Only when it
// cannot say (the answer failed, the running config was unread, or no such
// role) is the rig's file asked (`channelsAnswer`, GET
// /rigs/<rig>/channels's). A run that has nothing on that role, or no rig
// file at all (`filed` false: a v1 run), leaves the amp with the first
// channel. Null while an answer it needs is still to come: app.js then
// waits, a bounded while, rather than draw the card in one tab and then
// move it to another.
export function ampTab(tabs, rolesAnswer, channelsAnswer, filed, place = ampPlace(null)) {
  const channels = tabs.filter((t) => !t.master);
  if (!tabs.length) return null;
  const first = (channels[0] || tabs[0]).id;
  if (!filed) return first;
  if (!rolesAnswer) return null;
  // The amp's own role, and not a channel on it with `amp: none` (`ampPlace`).
  const behind = (name) => !place.dry.includes(name);
  const said = rolesAnswer.ok && rolesAnswer.body.running && !rolesAnswer.body.wiring_note;
  const role = said ? (rolesAnswer.body.roles || []).find((r) => r && r.name === place.role) : null;
  if (role) {
    const fed = channels.find((t) => (role.used_by || []).includes(t.id) && behind(t.id));
    return fed ? fed.id : first;
  }
  if (!channelsAnswer) return null;
  const inFile = channelsAnswer.ok ? channelsAnswer.body.channels || [] : [];
  const fed = inFile.find((c) => c.input === place.role && c.amp !== "none" && behind(c.name)
    && channels.some((t) => t.id === c.name));
  return fed ? fed.name : first;
}

// Everything the amp's card says is wrong, for its tab's mark (`ampCard`'s
// view): what a closed tab would otherwise hide.
export function ampFaults(amp) {
  if (!amp) return [];
  if (amp.state === "failed") return [`The amp could not be read: ${amp.why}`];
  if (amp.state !== "up") return [];
  const out = [];
  if (amp.down) out.push("Carla is not running: restart the rig to bring the amp back.");
  if (amp.unwired) out.push(amp.unwired.title);
  if (amp.model && amp.model.problem) out.push(amp.model.problem);
  if (amp.model && amp.model.warning) out.push(amp.model.warning);
  if (amp.listProblem) out.push(`The amp's models could not be listed: ${amp.listProblem}`);
  return out;
}

// What each tab says of what is behind it, open or not: a closed panel must
// not hide what matters (principle 8). Two things do and are said nowhere
// else: a change the agent refused, marked beside its control (`failed`, the
// keys of the controls whose last change was refused, as app.js keys them),
// and anything wrong with the amp (`amp`, `ampCard`'s view, `ampFaults`), on
// its tab (`ampOn`). While the amp's tab is not known yet (`ampOn` null and
// the card held back), its faults are on every channel's tab, so that no
// tab hides them meanwhile. {tab id: the note, or null}.
export function tabMarks(tabs, model, { failed = [], unconfirmed = [], amp = null, ampOn = null } = {}) {
  // A change that may still have been made (`unconfirmed`, keys among
  // `failed`: `writeUncertain`) is said so; a refusal of the same plugin
  // beside it, certain, is what the tab says.
  const maybe = new Set(unconfirmed);
  const refused = new Set();
  const unsure = new Set();
  let ampRefused = false, ampUnsure = false;
  for (const key of failed) {
    const [kind, name] = String(key).split("\u0000");
    const uncertain = maybe.has(key);
    if (kind === "a") { if (uncertain) ampUnsure = true; else ampRefused = true; }
    else if (kind === "p" || kind === "b") (uncertain ? unsure : refused).add(name);
  }
  const said = (what, no, unsureOf) => no ? `A change to ${what} was refused.`
    : unsureOf ? `A change to ${what} may not have been applied.` : null;
  const ampSaid = said("the amp", ampRefused, ampUnsure);
  const ampNotes = [...ampFaults(amp), ...(ampSaid ? [ampSaid] : [])];
  const tracks = new Map(((model && model.tracks) || []).map((t) => [t.name, t]));
  const out = {};
  for (const tab of tabs) {
    const notes = [];
    if (tab.id === ampOn || (ampOn === null && !tab.master)) notes.push(...ampNotes);
    const track = tracks.get(tab.id);
    for (const unit of track ? track.units : []) {
      const note = said(unit.name, refused.has(unit.name), unsure.has(unit.name));
      if (note) notes.push(note);
    }
    out[tab.id] = notes.length ? notes.join(" ") : null;
  }
  return out;
}

// The desk's rack tabs, marked as the old rack's are (TABMARKS): what
// `tabMarks` says of each tab, a dot in a place of its own on the tab and
// the note in its title after the tab's name (the name is cut where the
// tab is narrow, so it comes first). {tab id: {marked, title}}.
export function deskTabMarks(tabs, model, opts = {}) {
  const notes = tabMarks(tabs, model, opts);
  const out = {};
  for (const tab of tabs) {
    const note = notes[tab.id];
    out[tab.id] = { marked: !!note, title: note ? `${tab.label}\n${note}` : tab.label };
  }
  return out;
}

// ---------------------------------------------------------------- the Library drawer (#130)
// Adding a plugin from the library, and taking one out. The agent decides
// (POST /live/add, /live/remove); these say what the drawer lists, where an
// add goes, what it is called, and what it would do to the chain's width,
// before anything is sent.

// The mono badge's own words, the same in the drawer as on a row.
export const MONO_TITLE = "mono: processes the left side and its output is copied to both";

// The library's plugins by kind, in the drawer's order (the answer's `kinds`,
// library.KINDS), then "Other" for every plugin whose bundle declares none of
// them or was not read: a kind is the plugin's own LV2 class, never a guess
// from its name. Within a group, by name. A group with nothing in it is left
// out. `library` is GET /library's body.
export function libraryGroups(library) {
  const kinds = (library && library.kinds) || [];
  const known = new Set(kinds.map((k) => k.id));
  const groups = [...kinds.map((k) => ({ id: k.id, label: k.label, entries: [] })), { id: null, label: "Other", entries: [] }];
  const byId = new Map(groups.map((g) => [g.id, g]));
  for (const entry of (library && library.plugins) || []) {
    byId.get(known.has(entry.kind) ? entry.kind : null).entries.push(entry);
  }
  const byName = (a, b) => a.name.localeCompare(b.name, undefined, { sensitivity: "base" }) || a.uri.localeCompare(b.uri);
  for (const g of groups) g.entries.sort(byName);
  return groups.filter((g) => g.entries.length);
}

// Whether an entry is what the search asks for: every word of it in the
// plugin's name, its bundle or its group's name, in any case and order.
export function libraryMatch(entry, groupLabel, query) {
  const words = String(query || "").toLowerCase().split(/\s+/).filter(Boolean);
  const text = [entry.name, entry.bundle || "", groupLabel || ""].join(" ").toLowerCase();
  return words.every((w) => text.includes(w));
}

// What an entry shows: its name, its bundle (or that it is not in plugins/),
// a mono badge where plugin-ports.txt gives it one output, and why it cannot
// be added where the library says so (the amp). Anything else is sent, and
// the agent's refusal shown in place: the agent is what decides.
export function libraryEntry(entry) {
  const audio = entry.audio || null;
  return {
    uri: entry.uri, name: entry.name,
    bundle: entry.bundle || "not in plugins/",
    mono: !!audio && audio.out === 1,
    width: !audio ? null : audio.out === 1 ? "mono" : audio.out >= 2 ? "stereo" : null,
    addable: entry.addable !== false,
    why: entry.addable === false ? entry.why_not || "the library says it cannot be added" : null,
  };
}

// The places an add can go on a track's chain: at the start, and after each
// plugin shown (a mono plugin's copy is not shown, and the agent puts what
// follows it past the copy). The start is `first` and not `after`, since
// nothing precedes the first plugin; the agent keeps the master's return in
// front of it. `index` is where the new plugin lands among the units.
export function addSlots(track) {
  if (!track) return [];
  return [
    { key: "\u0000start", first: true, after: null, index: 0, label: "Add at the start…" },
    ...track.units.map((u, i) => ({ key: u.name, first: false, after: u.name, index: i + 1, label: `Add after ${u.name}…` })),
  ];
}

// A processor name from a plugin's, as the agent derives one
// (agent.derive_name): lower case, each run of anything but a-z and 0-9 one
// "_", at most 64 characters.
export function deriveName(pluginName) {
  const name = String(pluginName || "").toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
  return name.slice(0, 64).replace(/_+$/, "");
}

// The name an add sends, or null to let the agent name it. The agent names
// a plugin from its library name (`deriveName`) when none is given, and
// refuses (409) a name already on the rig: Sushi's names are one namespace,
// tracks included, and a mono plugin's copy (`<name>_to_stereo`) needs its
// own. So the derived name when it is free, and sent as null; else that name
// and a number (`mda_delay_2`), the first free. `live` is GET /live's body;
// `also`, names taken that it may not show yet (this page's adds in flight).
// `shown` is the name either way, for the slot to say what is being added.
export function addName(entry, live, also = []) {
  const taken = new Set(also);
  for (const [track, chain] of Object.entries((live && live.tracks) || {})) {
    taken.add(track);
    for (const name of chain) taken.add(name);
  }
  const mono = libraryEntry(entry).mono;
  const ok = (name) => NAME_RE.test(name) && !name.endsWith(STEREO_SUFFIX)
    && !taken.has(name) && !(mono && taken.has(name + STEREO_SUFFIX));
  let base = deriveName(entry.name);
  // The suffix is the compiler's, which no plugin of the player's may end in.
  if (base.endsWith(STEREO_SUFFIX)) base = base.slice(0, -STEREO_SUFFIX.length).replace(/_+$/, "");
  if (!NAME_RE.test(base)) base = "plugin";
  if (ok(base) && base === deriveName(entry.name)) return { name: null, shown: base };
  if (ok(base)) return { name: base, shown: base };
  for (let n = 2; ; n++) {
    const suffix = `_${n}`;
    const name = base.slice(0, 64 - suffix.length).replace(/_+$/, "") + suffix;
    if (ok(name)) return { name, shown: name };
  }
}

// The request an add from `slot` (`addSlots`) makes.
export function addCall(track, slot, entry, name) {
  const json = { track, uri: entry.uri };
  if (name) json.name = name;
  if (slot.first) json.first = true;
  else json.after = slot.after;
  return { path: "/live/add", json };
}

// What adding `entry` at `slot` would do to the chain's stereo width, said
// before it is added (#119: Sushi gives a mono plugin channel 0 alone): a
// mono plugin after a stereo one collapses that one's width, and a stereo
// plugin put in front of a mono one has its own collapsed there. Each is a
// width collapsed that is not collapsed now; null when there is none. The
// words are the rack's badge's (`monoNote`).
export function addWarning(track, slot, entry, shown = "the new plugin") {
  if (!track || !slot) return null;
  const view = libraryEntry(entry);
  const added = { name: shown, mono: view.mono, width: view.width, added: true };
  const units = [...track.units.slice(0, slot.index), added, ...track.units.slice(slot.index)];
  const before = new Map(track.units.map((u, i) => [u.name, monoNote(track.units, i)]));
  for (let i = 0; i < units.length; i++) {
    const note = monoNote(units, i);
    if (!note || !note.warn) continue;
    if (units[i].added) return { warn: true, text: note.title };
    const was = before.get(units[i].name);
    if (!was || !was.warn) return { warn: true, text: `${units[i].name} comes after it and collapses its stereo width` };
  }
  return null;
}

// Why the drawer cannot add anything now, or null: no rig to add to (the
// agent's routes need a running rig, and a command running holds them), the place it was opened for gone (the
// plugin it was to follow removed, here or from elsewhere), or Play, which
// holds an add (`playHeld`, "add"), said in the desk's words. The drawer
// still opens and lists everything, to browse.
export function addBlocked({ health, track, slot, locked }) {
  if (!health || !health.ok) return "The agent is not answering, so nothing can be added.";
  const rig = health.body.rig || {}, agent = health.body.agent || {};
  if (agent.busy) return `${agent.busy} is running: adding waits until it is done.`;
  if (!rig.running) return "No rig is running, so nothing can be added: start one under RIGS.";
  if (!track) return "That chain is not on the rig now: close this and open another tab's.";
  if (slot && !slot.first && !track.units.some((u) => u.name === slot.after)) {
    return `${slot.after} is no longer on ${track.name}: close this and choose another place.`;
  }
  const held = playHeld(locked, "add");
  return held ? held.title : null;
}

// What an add's answer says, for its slot: the plugin added, or the agent's
// reason for refusing it, shown in place.
export function addOutcome(shown, answer) {
  if (answer.ok) return { ok: true, name: answer.body.args ? answer.body.args.name : shown };
  // The agent's words for a name taken tell its client to give one, which
  // the page has already done: what the player can do is try again.
  if (answer.code === "name_taken") {
    return { ok: false, reason: `Not added: the name ${shown} was taken on the rig as this was sent, from somewhere else. Try again: another is chosen for you.` };
  }
  return { ok: false, reason: `Not added: ${answer.reason}` };
}

// The request a remove makes, and whether a unit offers one: only a
// player's plugin, never the compiler's send, return or copy to stereo (the
// agent refuses them too), none of which is a unit on the rack.
export function removeCall(name) {
  return { path: "/live/remove", json: { processor: name } };
}

export function removable(unit) {
  return !!unit && unit.role === null && !isCopy(unit.name, null);
}

// ---------------------------------------------------------------- unsaved

const sameChain = (a, b) => Array.isArray(a) && Array.isArray(b) && a.length === b.length && a.every((x, i) => x === b[i]);
// A remove's shape: the processor in `args`, and in `previous` the track and
// the chain it was taken from. An undo of an add is one too (the agent logs
// an undo shaped as what it applied), so nothing here asks which it was.
const removeShaped = (e) => {
  const p = e.previous;
  return !!(p && !Array.isArray(p) && typeof p.track === "string" && Array.isArray(p.chain));
};
// Which track a logged move was on. The log does not say, so: a later
// remove of the processor says where it was; else where it is now; else the
// track that still holds another processor of the chain the move started
// from. Null only for a chain left with nothing of what it had.
function moveTrack(log, i, processor, previous, live) {
  for (let j = i + 1; j < log.length; j++) {
    const later = log[j];
    if (removeShaped(later) && (later.args || {}).processor === processor) return later.previous.track;
  }
  const now = trackOf(live, processor);
  if (now) return now;
  const others = Array.isArray(previous) ? previous.filter((p) => p !== processor) : [];
  for (const [t, chain] of Object.entries((live && live.tracks) || {})) {
    if (others.some((p) => chain.includes(p))) return t;
  }
  return null;
}

const trackOf = (live, processor) => {
  for (const [t, chain] of Object.entries((live && live.tracks) || {})) if (chain.includes(processor)) return t;
  return null;
};

// What has changed since the rig came up or was last saved, from the agent's
// log, netted: a value moved and moved back is not a change. Each key's
// baseline is what the oldest change to it since then replaced; it is
// unsaved where the rig now differs. A save (`op: "save"`, POST /rig/save)
// is a baseline as the rig's start is: what it captured is in the file, so
// only what came after it counts, an undo after it included (undo passes
// over a save, so it puts back what the file does not have).
//
// The baseline is only what the agent saw. A MIDI mapping inside Sushi, or a
// `sushi-rig save` since, is not in the log,
// and the log is lost when the agent restarts; `partial` says when the log
// was trimmed past the rig's start, so the list may be short. Entries before
// the last rig switch, or older than the rig's start (a restart reloads its
// file), are another rig's; entries before the last save are in the file.
//
// The amp's changes (op "amp" and "amp_model") are compared with `amp`, GET
// /amp's answer: what the agent last sent Carla, which is all there is to
// compare with (amp_live.py). Without one they are left out, not guessed.
export function unsavedChanges(logAnswer, live, rig, amp = null, plugins = null) {
  const log = (logAnswer && logAnswer.log) || [];
  const first = (logAnswer && logAnswer.first) || 0;
  let start = 0;
  // A save Undo took back (`withdrawn`, #209) is no baseline: its file is as before it.
  for (let i = log.length - 1; i >= 0; i--) if (log[i].op === "rig" || (log[i].op === "save" && !log[i].withdrawn)) { start = i + 1; break; }
  // The log's `at` is to the second, the rig's start finer: compare seconds.
  const since = rig && rig.started_at ? Math.floor(Date.parse(rig.started_at) / 1000) * 1000 : NaN;
  const keys = new Map();
  // Every name the log says is a copy to stereo (an add's `copy`, a
  // remove's `previous.copy`): a copy known only by its uid has left
  // /live/plugins once removed, and must not be listed as removed then.
  const copies = new Set();
  for (const e of log) {
    if (e.args && typeof e.args.copy === "string") copies.add(e.args.copy);
    if (e.previous && !Array.isArray(e.previous) && typeof e.previous.copy === "string") copies.add(e.previous.copy);
  }
  const note = (key, kind, fields, previous, entry) => {
    if (!keys.has(key)) keys.set(key, { kind, ...fields, from: previous });
    keys.get(key).source = entry.source || null;
  };
  for (let i = start; i < log.length; i++) {
    const e = log[i];
    const at = Date.parse(e.at);
    if (!Number.isNaN(since) && !Number.isNaN(at) && at < since) continue;
    const op = e.op === "undo" ? e.args.of : e.op;
    const a = e.args || {};
    if (op === "parameter") note(`p\u0000${a.processor}\u0000${a.parameter}`, "parameter", { processor: a.processor, parameter: a.parameter }, e.previous, e);
    else if (op === "parameters") {
      // Several of one processor's at once (a profile's control, #154): each
      // is a parameter of its own here, as if set one by one.
      for (const parameter of Object.keys(a.parameters || {})) {
        const was = e.previous && typeof e.previous === "object" ? e.previous[parameter] : null;
        note(`p\u0000${a.processor}\u0000${parameter}`, "parameter", { processor: a.processor, parameter }, was ?? null, e);
      }
    }
    else if (op === "bypass") note(`b\u0000${a.processor}`, "bypass", { processor: a.processor }, e.previous, e);
    else if (op === "move") {
      // The move's own `previous` is the chain before it; only its track's
      // name has to be found, and the processor may be gone since.
      const t = moveTrack(log, i, a.processor, e.previous, live);
      if (t) note(`c\u0000${t}`, "chain", { track: t }, e.previous, e);
    } else if (op === "add" || op === "remove") {
      // By shape, not by op: an add's undo is a remove and a remove's an add,
      // each logged in the shape of what it applied.
      if (removeShaped(e)) note(`c\u0000${e.previous.track}`, "chain", { track: e.previous.track }, e.previous.chain, e);
      else if (Array.isArray(e.previous) && typeof a.track === "string") note(`c\u0000${a.track}`, "chain", { track: a.track }, e.previous, e);
    } else if (op === "amp") note(`a\u0000${a.name}`, "amp", { name: a.name }, e.previous, e);
    else if (op === "amp_model") note("m", "amp_model", {}, e.previous, e);
  }
  const items = [];
  for (const item of keys.values()) {
    if (item.kind === "parameter") {
      const now = valueOf(live, item.processor, item.parameter);
      if (now === null) continue; // gone from the rig: its track's chain says so
      if (!isNumber(item.from) || Math.abs(now - item.from) > TOLERANCE) items.push({ ...item, to: now });
    } else if (item.kind === "bypass") {
      const p = live && live.processors && live.processors[item.processor];
      if (!p) continue;
      const now = p.bypassed ?? null;
      if (now !== item.from) items.push({ ...item, to: now });
    } else if (item.kind === "amp") {
      const now = ampValueOf(amp, item.name);
      if (now === null) continue; // no amp read: not said either way
      if (!isNumber(item.from) || Math.abs(now - item.from) > TOLERANCE) items.push({ ...item, to: now });
    } else if (item.kind === "amp_model") {
      const now = amp && amp.model ? amp.model.stored : null;
      if (now !== null && now !== item.from) items.push({ ...item, to: now });
    } else {
      const now = live && live.tracks ? live.tracks[item.track] : undefined;
      if (now) items.push(...chainChanges(item, now, plugins, copies));
    }
  }
  // Trimmed (`first` > 0) with no rig switch kept and the oldest entry kept
  // from this rig's life: what came before it, a baseline among it, is gone.
  const oldest = log.length ? Date.parse(log[0].at) : NaN;
  const partial = first > 0 && start === 0 && log.length > 0
    && (Number.isNaN(since) || Number.isNaN(oldest) || oldest >= since);
  return { items, partial };
}

// What differs between a track's chain at its baseline and now, as the
// player made it: each plugin there now that was not ("added X to <track>"),
// each that was there and is not ("removed X from <track>"), and, when the plugins in
// both are in another order, the chain itself. A copy to stereo comes and
// goes with its plugin and is not a change of its own; nor are the send and
// return, which never come or go. Netted like the rest: added and removed
// again is nothing.
function chainChanges(item, now, plugins = null, copies = new Set()) {
  // A baseline the log does not have (a move Sushi did not say the chain of)
  // says nothing of what came or went: one row, the chain from "unknown",
  // never every plugin on the track as added (review of #32).
  if (!Array.isArray(item.from)) return sameChain(now, item.from) ? [] : [{ ...item, to: [...now] }];
  const from = item.from;
  const was = new Set(from), is = new Set(now);
  // A copy by `isCopy`, as everywhere: its uid where /live/plugins said it.
  const own = (n) => !copies.has(n) && !isCopy(n, plugins ? plugins[n] : null);
  const base = { track: item.track, source: item.source };
  const out = [
    ...now.filter((n) => own(n) && !was.has(n)).map((n) => ({ kind: "added", processor: n, ...base })),
    ...from.filter((n) => own(n) && !is.has(n)).map((n) => ({ kind: "removed", processor: n, ...base })),
  ];
  const kept = (chain) => chain.filter((n) => own(n) && was.has(n) && is.has(n));
  if (!sameChain(kept(from), kept(now))) {
    out.push({ kind: "chain", track: item.track, from: item.from, to: [...now], source: item.source });
  }
  return out;
}

// ---------------------------------------------------------------- the rig's state

export function duration(seconds) {
  if (!isNumber(seconds) || seconds < 0) return null;
  const s = Math.floor(seconds);
  if (s < 60) return `${s} s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m} min`;
  return `${Math.floor(m / 60)} h ${m % 60} min`;
}

// How long a GET may wait for the agent (the rig review of 4 Dec 2026, B2a:
// a hung agent, or the laptop's Wi-Fi gone, left the page frozen on "Up",
// as `fetch` has no limit of its own). /health, the poll's first question:
// slow past HEALTH_SLOW_MS, and said so while the desk keeps what the agent
// said last, its keys and its lamps (`deskHeard`); given up at
// HEALTH_TIMEOUT_MS, and only then is the agent not answering. On the rig
// /health can take seconds (its `describe` is synchronous: the first wiring
// look waits on pw-dump and pw-link, a setlist adds its files), and a 4 s
// limit took a busy rig for a gone one (review of #345). /live and
// /live/plugins 45 s, longer than the agent's own 20 s to reach Sushi and
// 20 s for its snapshot, so a slow Sushi is said in the agent's words;
// every other GET 30 s; never for ever. A write has no limit but Mute all's
// (`MUTE_TIMEOUT_MS`, 15 s) and live mode's (`LIVE_MODE_TIMEOUT_MS`, 30 s):
// what it asks (a switch, a restart) can take its time, and it is the
// agent's to end.
// In ms, or null for none. The limit covers the body too: headers in time
// and a body that never ends are the agent not answering, not "200 OK".
export const HEALTH_SLOW_MS = 4000;
export const HEALTH_TIMEOUT_MS = 15000;
export const LIVE_TIMEOUT_MS = 45000;
export const GET_TIMEOUT_MS = 30000;
// Mute all's press: 15 s, then said as not confirmed (`muteOutcome`): a
// hung POST held the key faded, unsaid, and landed whenever the agent got to
// it (the re-review of #345). Its body names the state asked for, so a late
// one cannot invert what a later press set.
export const MUTE_TIMEOUT_MS = 15000;
// An Undo's press (#393's review): the keys that wait for it wait no
// longer than this. Past the longest an Undo holds the agent, a restart's
// (`supervisor.LIFECYCLE_TIMEOUT`, 120 s, past which the agent answers 504
// itself), so it is only an agent that never answers.
export const UNDO_TIMEOUT_MS = 150000;
export function requestTimeout(method, path) {
  if (method === "POST" && path === "/rig/mute") return MUTE_TIMEOUT_MS;
  if (method === "POST" && path === "/undo") return UNDO_TIMEOUT_MS;
  if (method === "POST" && path === "/live-mode") return LIVE_MODE_TIMEOUT_MS;
  if (method !== "GET") return null;
  if (path === "/health") return HEALTH_TIMEOUT_MS;
  return path === "/live" || path.startsWith("/live/plugins") ? LIVE_TIMEOUT_MS : GET_TIMEOUT_MS;
}

// Whether `health` is a question the agent never answered (no status: the
// page's own limit, or the network), not an answer that refused.
export function agentUnheard(health) {
  return !!health && !health.ok && !health.status;
}

function agoWords(ms) {
  const s = Math.max(0, Math.floor(ms / 1000));
  return s < 60 ? `${s} s` : s < 3600 ? `${Math.floor(s / 60)} min` : `${Math.floor(s / 3600)} h`;
}

// What the Rig plate says of the agent's answers (B2a), in the place
// "Unmeasured" goes with a rig up, or null for nothing to say. `heardAt`
// is when /health last had an answer of any kind, `pollAt` when the poll
// still running began (null for none: a poll's every question, /health and
// then /live, /live/plugins and the rest; not a push's own read of /health,
// which may end while the poll's still waits: the re-review of #345), `now`
// the same clock (`performance.now()`, which a laptop or phone asleep does
// not move), all ms. While a poll is slow past HEALTH_SLOW_MS: "Slow · 6 s",
// counting, with the desk as the agent last said it. Once one is given up (`health` not ok): "5 s ago", when the agent
// was last heard, so a stale page says how stale it is; "Never" where no
// answer came since the page opened.
export function deskHeard(health, heardAt, now, pollAt = null) {
  if (!health) return null;
  if (health.ok) {
    if (!isNumber(pollAt) || now - pollAt < HEALTH_SLOW_MS) return null;
    const ago = agoWords(now - pollAt);
    return { label: `Slow · ${ago}`, slow: true,
      title: `No full answer from the rig for ${ago}. The desk shows what it said last and keeps its keys.` };
  }
  if (!isNumber(heardAt)) return { label: "Never", title: "The agent has not answered since this page opened." };
  const ago = agoWords(now - heardAt);
  return { label: `${ago} ago`, title: `Last heard from the agent ${ago} ago.` };
}

// Whether to ask /live at all (#111). Only for a rig the agent says is up and
// not changing: with none up, /live can only answer 503, and asking once a
// second filled the console with errors (110 in one session on the rig
// laptop) that buried any real one. A rig going up or down is 409 busy, the
// same noise. Asked whenever the rig is up, so a /live failure then is the
// error it is, and is shown as one (`rigStatus`).
export function readsLive(health) {
  if (!health || !health.ok) return false;
  const rig = health.body.rig || {};
  const agent = health.body.agent || {};
  return !!rig.running && !agent.busy;
}

// How often the poll reads /live while the agent's push stream is open
// (the rig review of 4 Dec 2026, A3): each read is a full read of Sushi on
// the laptop that plays, and every change the agent makes or hears is
// pushed, a CC Sushi maps included (`moves_sushi`), and read at once. The
// OSC panel that talked to Sushi past the agent is retired (#139, #218).
export const LIVE_STREAM_MS = 5000;

// Whether this poll reads /live (`readsLive` first): always with the stream
// down (`streaming` false), when asked (`asked`: a push, a gesture, the
// stream opened again), and when the page holds no good answer of this run
// (`had`); else once the last read began (`lastAt`, ms, as `now`) LIVE_STREAM_MS
// ago less the wait between polls (`pollMs`): a poll starts that long after
// the last one ends, so a read is due by LIVE_STREAM_MS and a poll's own time
// (the review of #356), not a poll's second later. /health stays at the
// poll's second.
export function pollReadsLive(health, { streaming = false, asked = false, had = false, lastAt = null, now = 0, pollMs = 0 } = {}) {
  if (!readsLive(health)) return false;
  if (!streaming || asked || !had || !isNumber(lastAt)) return true;
  return now - lastAt >= LIVE_STREAM_MS - pollMs;
}

// An open push stream with nothing on it for this many polls is taken for
// gone (the review of #356). An EventSource is OPEN for as long as its
// connection is, and one whose far end went without closing it (a phone that
// roamed off the Wi-Fi, a laptop that vanished) stays OPEN with nothing on
// it, the page reading /live every 5 s meanwhile. The agent sends a
// `heartbeat` event every 15 s on a quiet stream (`HEARTBEAT`, events.py),
// besides the `hello` that opens it and each `changed`, so a stream that is
// fine is never this quiet. Thirty polls, each a second or more after the
// last ends: twice the heartbeat at least, and counted in polls, not by the
// clock, so a clock that jumps (a laptop woken) is not thirty seconds of
// nothing.
export const STREAM_QUIET_POLLS = 30;

// The push stream as the poll takes it: `streaming` (pollReadsLive's) while
// it is open and has handed the page an event (hello, changed, heartbeat)
// within STREAM_QUIET_POLLS
// (`heardAt`, the poll's number then; `now`, this poll's); `reopen` once it
// is open and nothing has come on it for that many since that event, or
// since it was made (`since`) if none. A stream not yet heard on is not
// trusted: /live at the poll's second.
export function streamHeard({ open = false, heardAt = null, since = 0, now = 0 } = {}) {
  const quiet = now - (isNumber(heardAt) ? heardAt : since) >= STREAM_QUIET_POLLS;
  return { streaming: open && isNumber(heardAt) && !quiet, reopen: open && quiet };
}

// The state line. `tone` is off, down, busy or up, and never "measured":
// green is for a rig whose sound was measured (principle 8, #49), and
// nothing measures it yet, so an up rig is shown as up and unmeasured, not as
// fine. `off` is a rig that is simply not running, a state the player chose;
// `down` is a failure: an agent not answering, or a rig up whose Sushi does
// not (#111: the two looked the same, and the first is no error).
// `health` and `live` are the page's last answers: {ok, status, body, reason};
// `live` is null when it was not asked (`readsLive`).
// `held`, a boolean: Mute all's press answered, until a poll begun after it
// reads the rig again, as the Mute key shows it (`muteView`'s `asked`).
export function rigStatus(health, live, held = null) {
  if (!health || !health.ok) {
    return { tone: "down", title: "Agent not answering", detail: (health && health.reason) || "no answer yet", measured: false };
  }
  const rig = health.body.rig || {};
  const agent = health.body.agent || {};
  const name = rig.config_name || "rig";
  if (agent.busy === "amp_model") return { tone: "busy", title: name, detail: "The amp is restarting on another model: its sound is cut until it is back", measured: false };
  if (agent.busy) return { tone: "busy", title: name, detail: `${agent.busy} is running`, measured: false };
  if (!rig.running) return { tone: "off", title: "Rig down", detail: rig.message || rig.verdict || "not running", measured: false };
  if (live && !live.ok) return { tone: "down", title: name, detail: `Up, but Sushi did not answer: ${live.reason}`, measured: false };
  const up = duration(rig.uptime_seconds);
  // Mute all (#224): said first, in a word, and the dot red, so a silent
  // rig is never read as a healthy one. Sushi's own word (`mutedNow`).
  if (typeof held === "boolean" ? held : mutedNow(health, live)) {
    return { tone: "muted", title: name, detail: `Muted · Up${up ? " " + up : ""} · sound not measured`, measured: false };
  }
  return { tone: "up", title: name, detail: `Up${up ? " " + up : ""} · sound not measured`, measured: false };
}

// ---------------------------------------------------------------- Mute all (#224)
// The master out to the monitors muted, from D on the board or the page's
// Mute all; the takes keep recording every channel. /health says whether
// (`rig.muted`, the state file's) and its last change (`agent.mute`: muted,
// by "page" or the control pressed, at). Not an Undo step, and not behind
// the page's lock: Unmute is one tap, locked or not.

// What a key says while the agent is not answering and it shows the last
// answer (`muteView`, `liveModeView`), and while it shows a press's answer
// (their `asked`): both where both hold (#482's review).
const UNHEARD_NOTE = " The agent is not answering: this is as it last said, and a press is still sent.";
const HELD_NOTE = "As the agent answered this page: the next poll reads it again.";
function unheardNote(health, kept) {
  return agentUnheard(health) && kept && kept.health && kept.health.ok ? UNHEARD_NOTE : "";
}

const MUTED_TITLE = "Muted: the monitors hear nothing from the master, and takes keep recording every channel. Unmute brings it back.";
export const MUTE_TITLE = "Mute all: mutes the master out to the monitors. Takes keep recording every channel, and a channel muted on its own stays muted after Unmute. Held through a rig switch and a restart. Not an Undo step: Unmute, or D on the board, brings it back.";

// Whether Mute all holds, as Sushi has it: the master's own `mute`, read with
// the rig (GET /live, `live` the page's answer), and the state file's word
// (`rig.muted`) only where Sushi could not be read. The file is what a
// restart brings back; Sushi is what the monitors hear, so a mute the file
// missed (its write failed, a call that timed out after Sushi took it, a
// /live/parameter change) is still shown, and Unmute still offered.
export function mutedNow(health, live) {
  const rig = health && health.ok ? health.body.rig || {} : {};
  if (!rig.running) return false;
  const value = valueOf(live && live.ok ? live.body : null, MASTER, "mute");
  return value !== null ? value >= 0.5 : rig.muted === true;
}

// What the page shows of it: `{muted, by, since, can, label, title, file}`.
// `muted` is Sushi's (`mutedNow`); `file` is the state file's word where it
// differs from Sushi's, else null. `by` is the pedal that muted it ("D"),
// null for the page or not known; `can` whether a tap would be sent (a rig
// up, nothing running).
// `asked`, a boolean: what a press of this page's was answered with, shown
// until a poll begun after the answer has read the rig again, as live
// mode's (#482's review: a second press resent the first).
export function muteView(health, live = null, kept = null, asked = null) {
  if (typeof asked === "boolean") {
    const v = muteView(health, live, kept);
    // Dropped only with no rig up: faded for an Undo or a switch under way
    // (`can` false), the key still says what the press was answered with,
    // and stays faded (#410's review).
    const seen = agentUnheard(health) && kept && kept.health && kept.health.ok ? kept.health : health;
    const up = !!(seen && seen.ok && (seen.body.rig || {}).running);
    if (!up || v.muted === asked) return v;
    return { ...v, muted: asked, by: null, since: null, file: null, label: asked ? "Unmute" : "Mute all",
      title: `${asked ? MUTED_TITLE : MUTE_TITLE} ${HELD_NOTE}${unheardNote(health, kept)}` };
  }
  // Never faded or unlit on the agent not answering alone (review of #345):
  // as it last said (`kept`: the last answered poll's {health, live}), and
  // a press is still sent, and said if it does not land.
  if (agentUnheard(health) && kept && kept.health && kept.health.ok) {
    const was = muteView(kept.health, kept.live);
    return { ...was,
      title: `${was.title}${UNHEARD_NOTE}` };
  }
  const rig = health && health.ok ? health.body.rig || {} : {};
  const agent = health && health.ok ? health.body.agent || {} : {};
  const muted = mutedNow(health, live);
  const file = rig.running && (rig.muted === true) !== muted ? (rig.muted === true ? "muted" : "unmuted") : null;
  const last = agent.mute || null;
  const by = muted && last && last.muted && typeof last.by === "string" && last.by !== "page" ? pedalName(last.by) : null;
  const can = !!rig.running && !agent.busy;
  const differs = file ? ` The state file says ${file}, so a restart would come back ${file}: ${muted ? "Unmute" : "Mute all"} puts the two together again.` : "";
  const title = (!rig.running ? "No rig is up to mute."
    : muted ? (by ? `Muted by ${by}: the monitors hear nothing from the master, and takes keep recording every channel. Unmute brings it back, as ${by} does.` : MUTED_TITLE)
      : MUTE_TITLE) + differs;
  const since = muted && last && last.muted ? last.at || null : null;
  return { muted, by, since, can, label: muted ? "Unmute" : "Mute all", title, file };
}

export function muteCall(muted) {
  return { path: "/rig/mute", json: { muted: !!muted } };
}

// What a tap said, for the activity zone: a word, the rest in `detail`.
// "Not confirmed" where the press may have landed: past the page's own
// limit, and wherever a write's failure may have been done
// (`writeUncertain`, #366's review): the agent's 502 `not_held` (Mute all
// goes to Sushi as a set of the master, which Sushi may confirm late), a
// 504, or the connection dropped. A refusal is "Not muted".
export function muteOutcome(muted, answer) {
  const body = (answer && answer.body) || {};
  const which = muted ? "Mute all" : "the unmute";
  if (answer && answer.timedOut) {
    return { ok: false, title: "Not confirmed",
      reason: `the agent did not answer in ${MUTE_TIMEOUT_MS / 1000} s, so ${which} may or may not have landed: the key shows what the agent says next` };
  }
  if (writeUncertain(answer)) {
    return { ok: false, title: "Not confirmed",
      reason: `${answer.reason || "no answer"}: ${which} may or may not have landed: the key shows what the agent says next` };
  }
  if (!answer || !answer.ok) {
    return { ok: false, title: muted ? "Not muted" : "Not unmuted", reason: (answer && answer.reason) || "the agent did not answer" };
  }
  const word = body.muted ? "Muted" : "Unmuted";
  const detail = body.muted
    ? "The master out to the monitors is muted. Takes keep recording every channel."
    : "The master is back in the monitors. A channel muted on its own is still muted.";
  return { ok: true, title: word, detail: body.kept === false && body.why ? `${detail} ${body.why}` : detail,
    kept: body.kept !== false };
}

// ---------------------------------------------------------------- Live mode
// Recording off for the night (Sonny, 24 Dec: a switch on the desk): the
// agent's own state, not a rig's (docs/reference/agent.md, "Live mode"),
// read from /health's `agent.live` and `agent.live_mode` on every poll and
// set with POST /live-mode. The switch sits on the set-up screen's head, in
// the place kept for it. As Mute all, the switch it is most like, it is no
// Undo step (the agent keeps none for it) and is not held by Play: it is
// pressed at the end of a set, and one more press turns it back.

// What the record key and its well say while live mode is on.
export const LIVE_MODE_WORDS = "Live mode is on: takes are off";

// A press past this is said not confirmed (`liveModeOutcome`): longer than
// the recorder's own 20 s to stop a take (recorder_process.STOP_TIMEOUT),
// which turning live mode on waits for, so a slow stop is said in the
// agent's words. Turning it on also waits for the agent's record lock,
// which whatever holds it may hold for longer (a Keep being written, up to
// KEEP_TIMEOUT's 30 s; a switch finishing a take), with no one bound the
// page could add up. Past 30 s the press is "Not confirmed", the line lets
// it go at the next poll, and the switch shows what that poll and each
// after it read: off until the agent's wait ends, then on.
export const LIVE_MODE_TIMEOUT_MS = 30000;

export function liveModeCall(live) {
  return { path: "/live-mode", json: { live: !!live } };
}

function clockAt(iso) {
  const d = typeof iso === "string" ? new Date(iso) : null;
  if (!d || Number.isNaN(d.getTime())) return null;
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

// The switch: `{live, known, can, label, name, title, problem}`. `live` as
// the agent last said it; `known` false where no answer has said it; `can`
// whether a press is sent. As Mute all's (`muteView`), the agent not
// answering alone leaves it as it last said (`kept`, the last answered
// poll's {health}), and a press is still sent, and said if it does not land.
// `asked`, a boolean: what a press of this page's was answered with, shown
// until a poll begun after the answer has read /health (#482's review: the
// key read the poll before it, and a second press sent the first again).
export function liveModeView(health, kept = null, asked = null) {
  if (typeof asked === "boolean") {
    const v = liveModeView(health, kept);
    if (!v.known || v.live === asked) return v;
    const w = liveModeWords(asked, null, v.problem);
    return { ...w, can: v.can, title: `${w.title}\n${HELD_NOTE}${unheardNote(health, kept)}` };
  }
  if (agentUnheard(health) && kept && kept.health && kept.health.ok) {
    const was = liveModeView(kept.health);
    return { ...was, title: `${was.title}${UNHEARD_NOTE}` };
  }
  const agent = health && health.ok ? health.body.agent || {} : null;
  if (!agent || typeof agent.live !== "boolean") {
    return { live: false, known: false, can: false, label: "Off", name: "Live mode",
      title: agent ? "Live mode: this agent does not say whether it is on." : "Live mode: the agent is not answering, so whether it is on is not known.",
      problem: null };
  }
  const status = agent.live_mode || {};
  const problem = typeof status.problem === "string" && status.problem ? status.problem : null;
  return liveModeWords(agent.live, agent.live ? clockAt(status.since) : null, problem);
}

function liveModeWords(live, at, problem) {
  const title = live
    ? `${LIVE_MODE_WORDS}${at ? ` (since ${at})` : ""}. Nothing of the sound changes. Press to turn it off and record again. Not an Undo step.`
    : "Live mode: off, and takes can be recorded. Press to turn recording off for the night: a take recording is stopped and finished first, and nothing of the sound changes. Not an Undo step.";
  return { live, known: true, can: true, label: live ? "On" : "Off", name: "Live mode",
    title: problem ? `${title}\n${problem}` : title, problem };
}

// What a press said, for the message line, as Mute all's (`muteOutcome`):
// "Not confirmed: live mode on" where it may have landed (past
// LIVE_MODE_TIMEOUT_MS, no answer, a 504: `writeUncertain`), "Not changed:
// live mode on" for a refusal (`failedTitle`). `ok` false too where it was
// done but the agent has a problem to say (its state file not written).
export function liveModeOutcome(live, answer) {
  const what = live ? "live mode on" : "live mode off";
  const title = failedTitle("Not changed", what, answer);
  if (answer && answer.timedOut) {
    return { ok: false, title, reason: `the agent did not answer in ${LIVE_MODE_TIMEOUT_MS / 1000} s, so ${what} may or may not have landed: the switch shows what the agent says next` };
  }
  if (writeUncertain(answer)) {
    return { ok: false, title, reason: `${answer.reason || "no answer"}: ${what} may or may not have landed: the switch shows what the agent says next` };
  }
  if (!answer || !answer.ok) return { ok: false, title, reason: (answer && answer.reason) || "the agent did not answer" };
  const body = answer.body || {};
  const on = body.live === true;
  // The take stopped to turn it on: finished, or stopped with something
  // wrong (`ok` false, `stopped` true: #482's review), said in the
  // recorder's words through the agent's, and not good.
  const take = body.stopped && body.stopped.name ? body.stopped : null;
  const stopWrong = take && take.ok === false
    ? ` ${(typeof take.reason === "string" && take.reason.trim()) || "the recorder did not say what went wrong"}` : null;
  const stopped = !take ? ""
    : stopWrong !== null ? `The take recording, ${take.name}, was stopped, and its stop went wrong:${stopWrong.replace(/[.\s]*$/, "")}. `
      : `The take recording, ${take.name}, was stopped and finished first. `;
  const detail = on ? `${stopped}Takes are off until live mode is turned off. Nothing of the sound changed.`
    : "Takes can be recorded again. Nothing of the sound changed.";
  const problem = typeof body.problem === "string" && body.problem ? body.problem : null;
  return { ok: !problem && stopWrong === null, title: on ? "Live mode on" : "Live mode off",
    detail: problem ? `${detail} ${problem}` : detail };
}

// A child of the rig that exited, from the agent's crash record
// (`agent.supervisor.crashed`, supervisor.exit_record), as a problem a player
// can act on: which process, what that means, and what to do. On the rig on
// 2026-11-02 a killed tuner was in /health, `status` and the agent's terminal
// and nowhere on either screen. What each process is and what its exit means
// are the record's own (`label`, `means`, supervisor.CHILD_ROLES), not a copy
// kept here.
//
// `rig` is /health's rig. A crash outlives its rig in the record, so it is
// the running rig's only when its group and start are the running rig's
// (supervisor.same_run); one of an earlier run is said as past, quietly, with
// nothing to restart (`kind: "page"`, the muted box).
const capital = (text) => text ? text[0].toUpperCase() + text.slice(1) : text;

// A child the rig no longer starts (state.RETIRED_CHILDREN): the tuner,
// removed in #262. Only an agent from before then could have a crash record
// of one, and this page can be served to it from the checkout it runs from
// (its files are read from disk, not held), so such a record is passed over
// quietly: not a problem box, not Broken, never a tuner said to be broken.
const RETIRED_CHILDREN = new Set(["fmit"]);

export function retiredChild(record) {
  return !!record && RETIRED_CHILDREN.has(record.name);
}

export function sameRun(record, rig) {
  return !!(rig && rig.running && record.pgid !== null && record.pgid !== undefined
    && record.pgid === rig.pgid && record.started_at === rig.started_at);
}

export function crashProblem(record, rig) {
  const what = capital(record.label || record.name);
  const how = record.signal ? `was killed by ${record.signal}` : `exited with status ${record.returncode}`;
  const where = record.config_name ? ` in ${record.config_name}` : "";
  const when = record.phase === "startup" ? " while it was starting" : "";
  const log = record.log ? ` Its log is ${record.log}.` : "";
  if (!sameRun(record, rig)) {
    return {
      kind: "page", title: `${what} exited in an earlier run`,
      reason: `${what} ${how}${when}${where}, a run that is no longer the one up.${log}`, at: record.at || null,
    };
  }
  const means = record.means ? `; ${record.means}` : "";
  return {
    title: `${what} exited`,
    reason: `${what} ${how}${when}${where}${means}. Restart the rig to bring it back: nothing restarts it on its own.${log}`,
    at: record.at || null,
  };
}

// The agent's `last_error` as a problem box. `rig` is /health's rig and
// `live` the page's GET /live answer, for a failed read's steady key below.
export function lastErrorProblem(e, rig = null, live = null) {
  const problem = { title: `Last error${e.command ? " (" + [].concat(e.command).join(" ") + ")" : ""}`, reason: e.message, at: e.at || null };
  const id = live && live.ok ? null : liveReadKey(e, rig);
  return id ? { ...problem, id } : problem;
}

// A read of Sushi that failed (#261, PR #263's review): `last_error` of kind
// "live" and a GET, as GET /live is every poll. While Sushi stays out the
// agent writes it again on every failed read, with a new `at` and, but for
// an outage it already holds, new words, so a dismissal keyed on them would
// be back a second later. Its key is the command, the kind of failure (by
// the agent's own words for each: `liveReadClass`) and the run, not its words
// or `at`, while /live is not answering (unread counts as not). Once /live
// answers that key is not current, so it is forgotten and the next outage
// is said again; a record the agent keeps after it (all but an outage's,
// until a live change works) is keyed by its words and `at` again, which no
// longer change, and the page carries the dismissal over to it
// (`carryLiveRead`). Null for any other last error.
export function liveReadKey(e, rig) {
  const command = Array.isArray(e && e.command) ? e.command : [];
  if (!e || e.kind !== "live" || command[0] !== "GET") return null;
  return JSON.stringify(["failed read", command.join(" "), liveReadClass(e.message),
    (rig && rig.config_name) || null, (rig && rig.started_at) || null]);
}

// The kind of a failed read, from the start of the agent's words for it
// (agent.py `_sushi`, `_unreachable_while_up`): Sushi gone, Sushi not
// answering in time, or anything else (a refusal, a failure). Not answering
// in time is said two ways: a call that ran out its 20 s ("Sushi did not
// answer within"), and GET /live's first question, its version, that ran
// out its 2 s deadline (live.py, the rig review's B2c: a 504 "Sushi is not
// answering: …"). Both are one outage, so one class: a dismissal of the
// one holds while the agent's words turn into the other.
export function liveReadClass(message) {
  const text = typeof message === "string" ? message : "";
  if (/^the rig is up but Sushi is not reachable/.test(text)) return "unreachable";
  if (/^Sushi did not answer within|^Sushi is not answering\b/.test(text)) return "timeout";
  return "failed";
}

// When /live answers again and the agent still holds the failed read's
// record, the dismissal of its steady key is carried to the record's own
// key, so the box the owner hid during the outage does not come back once
// it is over. `dismissed` unchanged when there is nothing to carry.
export function carryLiveRead(dismissed, health, live) {
  if (!dismissed || !health || !health.ok || !live || !live.ok) return dismissed;
  const agent = health.body.agent || {};
  const e = agent.last_error;
  const steady = e ? liveReadKey(e, health.body.rig || {}) : null;
  if (!steady || !keyDismissed(dismissed, steady)) return dismissed;
  const own = problemKey(lastErrorProblem(e, health.body.rig || {}, live));
  return keyDismissed(dismissed, own) ? dismissed : dismiss(dismissed, [own], "agent");
}

// The agent's own record of what last went wrong, the rig's children that
// exited and the supervisor's problems, and a MIDI listener that failed: all
// belong in the same glance as everything else (rule 2), and the crashes as
// loudly as the last error.
export function agentProblems(health, live = null) {
  if (!health || !health.ok) return [];
  const agent = health.body.agent || {};
  const rig = health.body.rig || {};
  const supervisor = agent.supervisor || {};
  const out = [];
  const crashes = (Array.isArray(supervisor.crashed) ? supervisor.crashed : [])
    .filter((record) => record && typeof record === "object" && !retiredChild(record))
    .map((record) => crashProblem(record, rig));
  // The running rig's first, as loudly as the last error; earlier runs' last.
  out.push(...crashes.filter((c) => !c.kind));
  for (const p of Array.isArray(supervisor.problems) ? supervisor.problems : []) {
    if (p && typeof p === "object") out.push({ title: "The rig's supervisor", reason: p.message || p.kind || "a problem with no message", at: p.at || null });
  }
  if (agent.last_error) out.push(lastErrorProblem(agent.last_error, rig, live));
  // What `up` warned of as the running rig came up, and an amp whose links
  // are not made (#246): by every other measure such a rig looks healthy.
  // Each in a word or two, the whole of it on hover.
  const warned = warningsTag(boxedWarnings(agent.warnings));
  const unwired = wiringTag(agent.amp_wiring);
  if (unwired) out.push({ title: unwired.text, reason: unwired.title, at: null });
  if (warned && !(unwired && warned.text === unwired.text)) out.push({ title: warned.text, reason: warned.title, at: null });
  if (agent.midi && agent.midi.state === "failed") out.push({ title: "Pedals", reason: agent.midi.problem || "the MIDI listener failed", at: null });
  if (agent.stuck_live_calls) out.push({ title: "Sushi", reason: `${agent.stuck_live_calls} call(s) to Sushi never returned`, at: null });
  out.push(...crashes.filter((c) => c.kind));
  return out;
}

// ---------------------------------------------------------------- dismissing a problem (#261)
// The owner, 29 Nov: "Is there a way I can get rid of an error message on
// the bottom bar once it appears? e.g. the 'Tuner exited' error." Each
// problem box, and the Broken band, has an × that hides it in this browser
// until it happens again. Nothing on the rig changes, so it is not behind
// the lock and there is no agent route: what is hidden is kept in
// localStorage (DISMISSED_KEY), as the lock and the open tab are.
//
// A problem's identity is its title, its reason and when it happened (`at`):
// a crash again is a new `at`, a warning that changes is a new reason, and
// either shows again. A problem with no `at` (a warning, an amp not wired,
// the pedals failed) is its reason, so the same standing warning stays
// hidden until it changes or clears. A box in the status zone and the band
// that says the same fault share the key (`brokenView`), so one × hides
// both: one problem, one dismissal.
export const DISMISSED_KEY = "sushi-rig.dismissed";
// More than a rig has problems at once: a cap on what a browser keeps, should
// the clearing below never run (storage written by another page, say).
export const DISMISSED_MAX = 200;

// A problem may carry its own `id` instead (a failed read, `liveReadKey`).
export function problemKey(problem) {
  return problem.id ?? JSON.stringify([problem.title ?? "", problem.reason ?? "", problem.at ?? null]);
}

// What is kept: {key: from}, `from` the source the problem was read from
// ("agent": /health; "live": GET /live, Broken's "Sushi unreachable";
// "file": GET /rig/reload; "page": the page's own reads, the profiles and
// which plugin each processor is), so that `keepDismissed` forgets a key
// only once its source has been read and the problem is not in it.
export function readDismissed(text) {
  let parsed = null;
  try { parsed = JSON.parse(text); } catch { return {}; }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return {};
  const entries = Object.entries(parsed).filter(([, from]) => typeof from === "string");
  return Object.fromEntries(entries.slice(-DISMISSED_MAX));
}

export function keyDismissed(dismissed, key) {
  return !!dismissed && Object.prototype.hasOwnProperty.call(dismissed, key);
}

// `dismissed` with `keys` added, each from `from`; the oldest dropped past
// DISMISSED_MAX.
export function dismiss(dismissed, keys, from) {
  const out = { ...(dismissed || {}) };
  for (const key of keys) { delete out[key]; out[key] = from; }
  return Object.fromEntries(Object.entries(out).slice(-DISMISSED_MAX));
}

// `dismissed` without `keys`: "Show N hidden".
export function undismiss(dismissed, keys) {
  const out = { ...(dismissed || {}) };
  for (const key of keys) delete out[key];
  return out;
}

// Once a dismissed problem has cleared, its key is forgotten, so the list
// does not grow and the same words coming back later show again. `current`
// is every problem's key now (the boxes' and the band's), `settled` the
// sources whose reads are in: a key whose source is not (the page just
// loaded, the agent busy or not answering, the reload not read yet) is kept,
// since its problem's absence there means nothing.
export function keepDismissed(dismissed, current, settled) {
  const now = new Set(current);
  return Object.fromEntries(Object.entries(dismissed || {}).filter(([key, from]) => !settled.includes(from) || now.has(key)));
}

// ---------------------------------------------------------------- load and xruns

// The xruns the page has seen happen, counted per node by name, from one
// GET /rig/load answer after another: `seen` is the last step's (null to
// begin), and the answer is {seen, added}, `added` what this sample added.
//
// pw-top's counts are cumulative since each node appeared and never reset,
// so what is new is each node's rise since its last sample. A node absent
// from a sample keeps its last count and adds nothing; back again, it is
// compared with that, not taken as new (one sum over every node did that,
// and showed a node's whole lifetime as new and rising: found by review). A
// count that falls is a node that appeared afresh, all of whose xruns
// happened since. A node's first sample is its baseline, adding nothing.
export function xrunsStep(seen, body) {
  const last = { ...((seen && seen.last) || {}) };
  let count = (seen && seen.count) || 0;
  let added = 0;
  for (const n of (body && body.nodes) || []) {
    if (!isNumber(n.xruns)) continue;
    const before = last[n.name];
    if (isNumber(before)) added += n.xruns >= before ? n.xruns - before : n.xruns;
    last[n.name] = n.xruns;
  }
  count += added;
  return { seen: { last, count }, added };
}

// The LOAD and XRUNS tiles from GET /rig/load's answer (`top.load_report`),
// as {k, v, s, title, tone}; tone is "", "warn", "over" or "failed". `up` is
// whether a rig is up; `xruns` is this answer's `xrunsStep`, or null.
//
// Load is the sum of the rig's nodes' B/Q, the fraction of each block they
// used, as `sushi-rig top` totals it; never 0 % unless pw-top measured 0.
// Xruns: how many since the page began watching, and "rising" when the last
// sample added some: what predicts trouble (top.py) is a count that climbs,
// not its size.
export function loadTiles(answer, up, xruns) {
  const none = (s, title, tone = "") => [
    { k: "LOAD", v: "—", s, title, tone },
    { k: "XRUNS", v: "—", s, title, tone },
  ];
  if (!up) return none("rig down", "Read from pw-top while a rig is up");
  if (!answer) return none("reading", "Asking the agent for a pw-top sample");
  if (!answer.ok) return none("unreadable", `pw-top could not be read: ${answer.reason}`, "failed");
  const b = answer.body;
  const budget = b.budget || {};
  const notes = [];
  if ((b.missing || []).length) notes.push(`pw-top does not list ${b.missing.join(", ")}`);
  if ((b.drivers || []).length > 1) notes.push(`split across ${b.drivers.length} clocks (${b.drivers.join(", ")}): not one graph cycle`);
  const unmeasured = (b.nodes || []).filter((n) => n.load === null).map((n) => n.name);
  if (unmeasured.length) notes.push(`no timing for ${unmeasured.join(", ")}`);
  let load;
  if (b.total_load === null || b.total_load === undefined) {
    load = { k: "LOAD", v: "—", s: "not measured", tone: "warn" };
  } else {
    const tone = b.total_load >= 1 ? "over" : b.total_load >= b.warn_at ? "warn" : "";
    const block = isNumber(budget.block_ms) ? `of ${budget.block_ms.toFixed(1)} ms` : "no block size";
    load = { k: "LOAD", v: `${Math.round(b.total_load * 100)}%`, s: tone === "over" ? "over budget" : block, tone };
  }
  if (notes.length && !load.tone) load.tone = "warn";
  const perNode = (b.nodes || []).map((n) => `${n.name} ${n.load === null ? "—" : Math.round(n.load * 100) + "%"}`).join(", ");
  load.title = [perNode || "no rig node in pw-top", budget.quantum ? `quantum ${budget.quantum} @ ${budget.rate} Hz` : null,
    budget.driver ? `clocked by ${budget.driver}` : null, ...notes].filter(Boolean).join(" · ");
  if (!(b.nodes || []).length) load.s = "no rig nodes";
  const total = (b.nodes || []).reduce((sum, n) => sum + (isNumber(n.xruns) ? n.xruns : 0), 0);
  const rising = !!(xruns && xruns.added > 0);
  const xrun = {
    k: "XRUNS", v: String(xruns ? xruns.seen.count : 0), s: rising ? "rising" : "since opened",
    tone: rising ? "warn" : "",
    title: `${total} in all since each node appeared (pw-top never resets them): ` +
      ((b.nodes || []).map((n) => `${n.name} ${n.xruns}`).join(", ") || "no rig nodes"),
  };
  return [load, xrun];
}

// ---------------------------------------------------------------- start, stop, switch

const VERBS = { start: "Starting", stop: "Stopping", switch: "Switching to", restart: "Restarting" };

// The request for a lifecycle gesture. A start is a rig of channels
// (config/rigs/, `rig: true`).
export function lifecycleCall(op, name, { discard = false, amp = false } = {}) {
  // A start names no setlist: the agent plays on in the one the rig was
  // playing when it stopped (`deskStartResume`), whatever page sent it.
  if (op === "start") return { path: "/rig/up", json: { config_name: name, rig: true } };
  if (op === "stop") return { path: "/rig/down", json: {} };
  if (op === "switch") return { path: "/rig/switch", json: { config_name: name } };
  // Offered after an edit of the running rig's file (the rig files below):
  // the agent's restart brings the rig back from its file, as it was run.
  // It refuses one that would drop unsaved changes (409 `unsaved`) unless
  // told `discard`, which the page sends only from a second, explicit tap.
  // `amp` (#246): the amp card's Amp on, the restart with the amp on, for a
  // rig started with none whose file has one.
  if (op === "restart") return { path: "/rig/restart", json: { ...(discard ? { discard: true } : {}), ...(amp ? { amp: true } : {}) } };
  throw new Error(`unknown lifecycle gesture ${op}`);
}

// What `up` warned of, in a word or two (#246): `{text, title}`, the whole
// lines the title, or null for none. The amp's first, since its absence is
// a sound: "No amp" for one that did not start, exited or is missing,
// "Amp not wired" for one whose links are not made, "Links not made" for
// a channel's links, "N warnings" for the rest. A switch by restart, a revert, a channel load, an Undo or a pedal
// all come up through `up`, and these were lost on the way.
const NO_AMP = /NO AMP|^amp did not start|^amp exited|amp model not found|^amp parameters not restored/i;
const UNWIRED = /AMP IS NOT WIRED|NAM:(Input|Output)/;
const UNLINKED = /link\(s\) in .* were not made/;
// The laptop not in the performance power profile while the rig's power
// hold runs (/health's `agent.power.warning`, Sonny's crackle of 22 Dec): a
// profile changed by hand, or a power-saver hold that outranks the rig's.
const POWER = /^the laptop is in \S+, not performance/;
// Doctor's `id14-volume` fault (#136, `doctor.ID14_HEARD`): the iD14's volume
// fix is missing, so its right side plays quiet.
const ID14 = /^the iD14's right side will be quiet or silent/;

// The warnings that are a box for the whole run (#246's review, #245's
// scrolling): the amp's, and links not made, which are a channel or the amp
// silent, and the power profile, which can bring the crackle back mid-set
// with nothing else on the desk saying so. The rest ("no machine file ...")
// are on the notice of the start or switch that said them, and in /health's
// `agent.warnings`.
export function boxedWarnings(lines) {
  return (Array.isArray(lines) ? lines : []).filter((l) => typeof l === "string"
    && (NO_AMP.test(l) || UNWIRED.test(l) || UNLINKED.test(l) || POWER.test(l) || ID14.test(l)));
}

export function warningsTag(lines) {
  const list = (Array.isArray(lines) ? lines : []).filter((l) => typeof l === "string" && l);
  if (!list.length) return null;
  const said = list.join("\n");
  const noAmp = list.some((l) => NO_AMP.test(l));
  const unwired = list.some((l) => UNWIRED.test(l));
  const text = noAmp ? "No amp" : unwired ? "Amp not wired" : list.every((l) => UNLINKED.test(l)) ? "Links not made"
    : list.every((l) => POWER.test(l)) ? "Not in Performance" : list.every((l) => ID14.test(l)) ? "Right side quiet"
    : list.length === 1 ? "1 warning" : `${list.length} warnings`;
  return { text, title: said };
}

// The amp's links as GET /amp and /health say them (`wiring`, #246):
// `{text, title}` when they are not made, else null. Not when they could not
// be looked at (`wired` null): the rig is not called unwired on a guess.
export function wiringTag(wiring) {
  if (!wiring || wiring.wired !== false) return null;
  const problems = (wiring.problems || []).filter(Boolean);
  return { text: "Amp not wired", title: problems.length ? `The amp is not wired: ${problems.join("; ")}` : "The amp is not wired" };
}

// The rig picker: the rigs of config/rigs/ (GET /rigs's answer), which one is
// up (from /health) and which is chosen, and what can be done. `pending` is this page's
// command in flight ({op, name}) or null; the agent's own `busy` covers one
// another client started. Either way nothing is offered while one runs (the
// agent would answer 409 busy), and what is running is said.
export function rigPicker(health, rigsAnswer, chosen, pending) {
  const agentUp = !!(health && health.ok);
  const rig = agentUp ? health.body.rig || {} : {};
  const busy = agentUp ? (health.body.agent || {}).busy || null : null;
  const running = rig.running ? rig.config_name || null : null;
  const names = rigsAnswer && rigsAnswer.ok ? rigsAnswer.body.rigs : [];
  const pick = chosen && names.includes(chosen) ? chosen : null;
  const view = {
    rows: names.map((name) => ({ name, up: name === running, chosen: name === pick })),
    problem: rigsAnswer && !rigsAnswer.ok ? `config/rigs/ could not be listed: ${rigsAnswer.reason}` : null,
    busy: pending ? `${VERBS[pending.op]} ${pending.name || "the rig"}…` : busy ? `${busy} is running` : null,
    actions: [],
  };
  if (!agentUp) { view.problem = view.problem || "The agent is not answering, so no rig can be started or stopped."; return view; }
  const idle = !pending && !busy;
  // `short`: the word on the rack's rig box (#257), where the whole label is
  // the button's name and title; the stage's buttons show the whole label.
  if (!rig.running) {
    view.actions.push({ op: "start", name: pick, label: pick ? `Start ${pick}` : "Choose a rig to start", short: "Start", disabled: !idle || !pick, primary: true });
  } else {
    if (pick && pick !== running) view.actions.push({ op: "switch", name: pick, label: `Switch to ${pick}`, short: "Switch", disabled: !idle, primary: true });
    view.actions.push({ op: "stop", name: running, label: `Stop ${running || "the rig"}`, short: "Stop", disabled: !idle, primary: false });
  }
  return view;
}

// `text` as a sentence: a full stop added where it has none, so a reason
// the agent ends with one is not said with two.
export function fullStop(text) {
  return /[.!?]$/.test(text) ? text : `${text}.`;
}

// What a lifecycle answer says, for the page to show: {ok, title, text} for
// a notice, or {ok: false, title, reason} for a failure, the agent's reason
// as it gave it. A switch says how it was made and, for a restart, why.
export function lifecycleOutcome(op, name, answer) {
  const body = answer.body || {};
  const why = (body.why || []).map((r) => `${r.code}: ${r.detail}`).join("; ");
  const secs = isNumber(body.seconds) ? ` in ${body.seconds < 10 ? body.seconds.toFixed(1) : Math.round(body.seconds)} s` : "";
  // `up`'s warnings, in a word or two on the notice itself, every line in
  // its title (#246).
  const tag = warningsTag(body.warnings);
  const tagged = (title, text) => (tag ? { title: `${title} · ${tag.text}`, text: `${text} Warnings: ${body.warnings.join("; ")}` } : { title, text });
  if (op === "switch") {
    if (answer.ok) {
      // `notes`: what a live switch did that nothing else shows, a channel
      // moved while the keep buffer holds every stem (#400's review, L2).
      const notes = (body.notes || []).filter((n) => typeof n === "string");
      // The title is what the notice shows; the text is its hover, which a
      // touch screen never sees, so a note goes in both (#448's review).
      const noted = notes.length ? ` Note: ${notes.join("; ")}.` : "";
      return body.how === "live"
        ? { ok: true, title: `Switched to ${name}${notes.length ? ` · Note: ${notes.join("; ")}` : ""}`,
          text: `Switched to ${name} live${secs}: Sushi was not restarted.${noted}` }
        : { ok: true, ...tagged(`Switched to ${name}`, `Switched to ${name} by restart${secs}, because ${why || "the agent gave no reason"}.`) };
    }
    return { ok: false, title: `Not switched to ${name}${body.how === "restart" ? " (by restart)" : ""}`,
      reason: answer.reason + (body.how === "restart" && why ? `. It restarted because ${why}` : "") };
  }
  if (op === "start") {
    if (!answer.ok) return { ok: false, title: `Not started: ${name}`, reason: answer.reason };
    // Played on in the setlist the rig was playing when it stopped, or not,
    // and why (the agent's `resumed`, `not_resumed`).
    const r = body.resumed;
    if (r && typeof r === "object") {
      return { ok: true, ...tagged(`Plays on in setlist ${r.name}, song ${r.song + 1}`,
        `Started ${name}: it plays on in the setlist ${r.name}, song ${r.song + 1}${r.title ? ` (${r.title})` : ""}, `
        + "where it was when the rig stopped.") };
    }
    if (typeof body.not_resumed === "string") {
      return { ok: true, ...tagged(`Started ${name} · no setlist`, `Started ${name}. ${fullStop(body.not_resumed)}`) };
    }
    return { ok: true, ...tagged(`Started ${name}`, `Started ${name}.`) };
  }
  if (op === "restart") {
    return answer.ok ? { ok: true, ...tagged(`Restarted ${name}`, `Restarted ${name} from its file.`) }
      : { ok: false, title: `Not restarted: ${name}`, reason: answer.reason };
  }
  return answer.ok ? { ok: true, title: "Stopped", text: `Stopped ${name || "the rig"}.` }
    : { ok: false, title: `Not stopped: ${name || "the rig"}`, reason: answer.reason };
}

// ---------------------------------------------------------------- deleting a rig (#129)
// POST /rigs/<rig>/delete moves the file into config/rigs/.deleted/, out of
// the picker and the Program Change list, and POST /rigs/<rig>/restore puts
// it back. The agent decides (the running rig is refused, a name must be
// plain); these say what the rack's picker offers and what an answer means.

// Which row is the running rig's file: the agent's own answer in GET /rigs
// (`running`), the rig it refuses to delete, never a guess from a name.
export function runningListed(rigsAnswer) {
  return rigsAnswer && rigsAnswer.ok && typeof rigsAnswer.body.running === "string" ? rigsAnswer.body.running : null;
}

// What the page reads of the run to know when to ask GET /rigs again: the
// running rig can change under the page (a pedal, another page).
export function runKeyOf(health) {
  const rig = health && health.ok ? health.body.rig || {} : {};
  return JSON.stringify([!!rig.running, rig.rig || null, rig.config_name || null, rig.started_at || null]);
}

// Each row's Delete: off, with the reason, on the running rig's row.
export function deleteAction(name, running, busy = false) {
  if (name === running) {
    return { name, disabled: true, label: "Delete", aria: `Delete ${name}: not while it is the running rig`,
      why: `${name} is the running rig, so it cannot be deleted: switch to another rig, or stop it, first.` };
  }
  return { name, disabled: !!busy, label: "Delete", aria: `Delete ${name}`, why: null };
}

export function deleteCall(rig, dryRun = false) {
  return { path: `/rigs/${encodeURIComponent(rig)}/delete`, json: dryRun ? { dry_run: true } : {} };
}

// "electric-delay moves from program 6 to 5", for each rig whose number
// moves; none when none does.
export function programMoves(programs) {
  return programs && Array.isArray(programs.moved)
    ? programs.moved.map((m) => `${m.rig} moves from program ${m.from} to ${m.to}`) : [];
}

// What git holds of the file, in a sentence: a committed rig comes back
// with a `git checkout` too, a rig never committed only from the bin.
function binGitText(git, note) {
  if (!git) return `${note || "What git holds of it is not known"}.`;
  if (!git.committed) return "It is not committed, so the bin holds the only copy.";
  return `It is committed, so \`${git.restore}\` restores it too`
    + (git.same === false ? ", as it was last committed: the changes since are only in the bin." : ".");
}

// A refusal that may not hold a moment later: the agent busy with another
// command, or not answering. Trying again is offered, in place.
function passing(answer) {
  return answer.code === "busy" || !answer.status;
}

// What a delete said: `{ok, title, text, binned}` with what Undo needs, or
// `{ok: false, title, reason, code, retry}`.
export function deletedOutcome(rig, answer) {
  if (!answer.ok) return { ok: false, title: `Not deleted: ${rig}`, reason: answer.reason, code: answer.code || null, retry: passing(answer) };
  const b = answer.body || {};
  const moves = programMoves(b.programs);
  // The setlists with a song on it (#224), which keep that song as missing.
  const setlists = Array.isArray(b.setlists) ? b.setlists.filter((n) => typeof n === "string") : [];
  return {
    ok: true, title: `Deleted ${rig}`,
    text: `${b.file} is now ${b.binned.file}. ${binGitText(b.git, b.git_note)}${moves.length ? ` ${moves.join("; ")}.` : ""}`,
    binned: { rig, entry: b.binned.entry, file: b.binned.file },
    setlists,
    inSetlists: setlists.length ? {
      said: setlists.length === 1 ? `In ${setlists[0]}` : `In ${setlists.length} setlists`,
      detail: `${setlists.join(", ")} ${setlists.length === 1 ? "keeps its song" : "each keep their song"} on ${rig}, `
        + "shown as missing until the rig is back: C skips it. Undo puts the rig back.",
    } : null,
  };
}

// What this browser once kept for the page and no longer reads: the Undos
// of deletes, kept across reloads until #189. Removed as the page loads.
export const RETIRED_KEYS = ["sushi-rig.binned"];

// ---------------------------------------------------------------- saving (S4)
// POST /rig/save: the running rig into its own file of config/rigs, or "save
// as" a new one, which then is the running rig. The agent decides what can be
// saved and says why not (a run from a v1 config, taken, a chain changed live...); these
// only say what the page offers and what an answer means.

// A rig's name, as save.validate_name checks it (save.NAME_PATTERN): it
// becomes config/rigs/<name>.yaml. test_ui.py pins the two as one rule.
export const NAME_PATTERN = "^[a-z0-9][a-z0-9_-]{0,63}$";
const NAME_RE = new RegExp(NAME_PATTERN);

// Why a save-as name will not do, or null. `running` is the running rig's
// name: saving "as" it is a plain save, which the Save button is for.
export function checkRigName(name, running = null) {
  const n = typeof name === "string" ? name : "";
  if (!n) return "Name the new rig: it becomes config/rigs/<name>.yaml.";
  if (!NAME_RE.test(n)) {
    return "A rig's name is lowercase letters, digits, '-' and '_', starting with a letter or digit, "
      + "at most 64 characters: it becomes config/rigs/<name>.yaml.";
  }
  if (running && n === running) return `${n} is the running rig: Save writes into it.`;
  return null;
}

export function saveCall(name = null) {
  return { path: "/rig/save", json: name ? { name } : {} };
}

// The newest save in the log, or null: `{file, rig, how, at, library}`.
export function lastSave(logAnswer) {
  const log = (logAnswer && logAnswer.log) || [];
  for (let i = log.length - 1; i >= 0; i--) {
    const e = log[i];
    if (e.op === "save" && !e.withdrawn) return { ...(e.args || {}), at: e.at };
  }
  return null;
}

// Since when the agent's log can say what changed: the newest of the last
// save, the rig's start and the agent's own start (a change made before the
// agent started is not in its log). An ISO time, or null.
export function seenSince(health, logAnswer) {
  const body = health && health.ok ? health.body : {};
  const last = lastSave(logAnswer);
  const times = [last && last.at, (body.rig || {}).started_at, (body.agent || {}).started_at]
    .filter((t) => typeof t === "string" && !Number.isNaN(Date.parse(t)));
  if (!times.length) return null;
  return times.reduce((a, b) => (Date.parse(b) > Date.parse(a) ? b : a));
}

// What the Save buttons offer. Both are offered whenever a rig that can be
// saved from here is up and nothing is running: the unsaved list is only
// what the agent saw (not pedals mapped in Sushi, nor anything before the
// agent started, nor an amp change while GET /amp failed), so an empty list
// is no proof the file holds what is playing. Not offered, with why and how
// to save instead, for a run an older `up` started from a v1 config (`rig.rig`
// null), which the agent refuses (v1 configs are retired, #218), nor for one
// an older `up` started with the retired panel (`rig.panel`), whose SAVE
// listener still runs beside it until it is restarted.
// `fmt` writes a time.
export function saveView(health, unsaved, pending, logAnswer = null, fmt = (iso) => iso) {
  const agentUp = !!(health && health.ok);
  const rig = agentUp ? health.body.rig || {} : {};
  const busy = agentUp ? (health.body.agent || {}).busy || null : null;
  const running = rig.running ? rig.config_name || null : null;
  const count = unsaved && unsaved.items ? unsaved.items.length : 0;
  const idle = !pending && !busy;
  const file = rig.running && rig.rig ? rig.rig : null;
  let blocked = null;
  if (!running) blocked = "No rig is running to save.";
  else if (!file) {
    blocked = `${running} was started from a v1 config by an older sushi-rig, so it has no rig file to save into. `
      + `Restart it, which runs config/rigs/${running}.yaml, and save that.`;
  } else if (rig.panel) {
    blocked = `${running} was started with the retired panel by an older sushi-rig, and its panel and SAVE `
      + "listener still run beside it. Restart it, which stops them, and save from here.";
  }
  const since = seenSince(health, logAnswer);
  const off = !!blocked || !idle;
  const seen = since ? fmt(since) : "the agent started";
  return {
    running, file, blocked, since,
    // `label` is Save's name and `short` the word it shows (#257).
    save: { label: running ? `Save to ${running}` : "Save", short: "Save", disabled: off },
    saveAs: { label: "Save as…", title: running ? `Save ${running} as a new rig` : "Save as a new rig", disabled: off },
    revert: { label: "Revert…", title: running ? `Revert ${running} to a previous save` : "Revert to a previous save", disabled: off },
    // The quiet indicator on the Save button, the one sign of unsaved work
    // now the itemised list is gone (2026-11-06: labels that came and went
    // as values changed were what the player asked to be rid of). A count
    // in a box of its own width, always there, empty at none, so nothing
    // moves as it changes; its title says what it counts.
    dot: {
      count, text: count ? String(Math.min(count, 99)) + (count > 99 ? "+" : "") : "",
      title: (count === 0 ? `No unsaved changes seen since ${seen}.`
        : `${count} unsaved change${count === 1 ? "" : "s"} made through the agent since ${seen}.`)
        + (unsaved && unsaved.partial ? " The agent's log was trimmed since the rig came up, so older ones may be missing." : "")
        + " The agent does not see the panel's changes, pedals mapped in Sushi, or anything before it started, so Save is always offered.",
      spoken: count ? `, ${count} unsaved change${count === 1 ? "" : "s"}` : "",
    },
    // One note whatever the count, so the column does not reflow as values
    // change: what Save does, said once.
    note: blocked ? blocked
      : pending ? (pending.name ? `Saving as ${pending.name}…` : `Saving ${running}…`)
        : busy ? `${busy} is running: saving waits for it.`
          : `Save writes ${file} in place, keeping its comments. It is not committed: that is yours to do.`,
  };
}

// What git says of a save (`library`: take.library_state's `{commit,
// dirty}` and save.file_git_state's `{file, others}`, or null). The file is
// said from its own state; `dirty` is the whole checkout's, so it is not
// read as the file's.
export function commitText(library) {
  const tail = " sushi-rig does not commit: that is yours to do.";
  if (!library || !library.commit) {
    return "Not committed. Which commit it sits on is not known: git could not be read in the checkout." + tail;
  }
  const short = String(library.commit).slice(0, 7);
  const others = library.others === true ? " Other tracked files have uncommitted changes too." : "";
  switch (library.file) {
    case "untracked": return `Not committed: a new file git does not track yet, on commit ${short}.${others}${tail}`;
    case "changed": return `Not committed: changed on top of commit ${short}.${others}${tail}`;
    case "unchanged": return `Nothing to commit: the file is as commit ${short} has it.${others}`;
    case "ignored": return `Not committed: git ignores this file (on commit ${short}).${others}`;
    default: return `Not committed, on commit ${short}: whether this file differs from it could not be read.${tail}`;
  }
}

// ---------------------------------------------------------------- revert to a previous save
// GET /rigs/<rig>/saves lists the revert points: every save from here
// (a snapshot of the file as it was written, saves.py) and every commit
// that changed the file. POST /rigs/<rig>/revert writes one back, byte for
// byte, and plays it on the running rig through the live switch. The only
// view of history the rack has (2026-11-06).

// How long ago, in words a glance can take: "just now", "5 min ago",
// "3 h ago", "2 days ago". Null for a time that cannot be read.
export function agoText(iso, now) {
  const then = Date.parse(iso);
  if (Number.isNaN(then) || !isNumber(now)) return null;
  const s = Math.max(0, Math.floor((now - then) / 1000));
  if (s < 45) return "just now";
  const m = Math.round(s / 60);
  if (m < 60) return `${m} min ago`;
  const hours = Math.round(m / 60);
  if (hours < 36) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  return `${days} day${days === 1 ? "" : "s"} ago`;
}

export function savesCall(rig) {
  return { path: `/rigs/${encodeURIComponent(rig)}/saves` };
}

// `restart`: false (the page's first tap) has a revert that would restart
// Sushi refused as `restarts`, to be asked "Restart?" (#235's review), true
// once it was; left out, as curl leaves it, the switch restarts where it must.
export function revertCall(rig, id, discard = false, restart = null) {
  const json = discard ? { save: id, discard: true } : { save: id };
  if (restart !== null) json.restart = !!restart;
  return { path: `/rigs/${encodeURIComponent(rig)}/revert`, json };
}

// The list a "Revert…" opens, from GET /rigs/<rig>/saves: each point by
// time with how long ago, newest first as the agent gives them, the one the
// file is now marked. `fmt` writes a time, `now` is the page's clock.
export function revertRows(answer, now, fmt = (iso) => iso) {
  if (!answer) return { rows: [], loading: true, problem: null, notes: [], empty: false };
  if (!answer.ok) return { rows: [], loading: false, problem: `The saves could not be listed: ${answer.reason}`, notes: [], empty: false };
  const b = answer.body;
  const current = (b.current || {}).kept_as || null;
  const rows = (b.points || []).map((p) => {
    const ago = agoText(p.at, now);
    if (p.kind === "commit") {
      return { id: p.id, kind: "commit", title: `Commit ${String(p.sha).slice(0, 7)}`,
        sub: [p.subject, ago].filter(Boolean).join(" · "), when: fmt(p.at), ago, current: false };
    }
    return { id: p.id, kind: "save", title: `Saved ${fmt(p.at)}`,
      sub: [ago, p.how === "new" ? "saved as this rig" : null].filter(Boolean).join(" · "),
      when: fmt(p.at), ago, current: p.id === current };
  });
  const notes = [];
  if (b.git_note) notes.push(`No commits listed: ${b.git_note}.`);
  for (const problem of b.problems || []) notes.push(problem);
  notes.push(`The newest ${b.keep} saves of ${b.rig} are kept, in ${b.kept_in}/, which git ignores.`);
  return { rows, loading: false, problem: null, notes, empty: rows.length === 0 };
}

// What a revert answered: {ok, title, text, commit} or {ok: false, title,
// reason, code, written}: the file can be written and the rig not switched.
export function revertOutcome(rig, answer) {
  const b = answer.body || {};
  const what = (b.point && b.point.what) || "as it was";
  if (!answer.ok) {
    const title = b.written ? `Reverted the file, but ${rig} is not playing it` : `Not reverted: ${rig}`;
    return { ok: false, title, reason: answer.reason, code: answer.code || null, written: !!b.written };
  }
  const why = (b.why || []).map((r) => `${r.code}: ${r.detail}`).join("; ");
  const secs = isNumber(b.seconds) ? ` in ${b.seconds < 10 ? b.seconds.toFixed(1) : Math.round(b.seconds)} s` : "";
  let text = `${b.file} is ${what} again, byte for byte.`;
  if (!b.running) text += ` ${rig} is not running: it plays as reverted when it is next started.`;
  else if (b.how === "live") text += ` The rig was switched to it live${secs}: Sushi was not restarted.`;
  else text += ` The rig was switched to it by restart${secs}, because ${why || "the agent gave no reason"}.`;
  if (b.discarded) text += " The unsaved changes were dropped.";
  // What the live switch did that nothing else shows (a group move's cut,
  // #400): in the title, which shows, and the text, the hover (#462's review).
  const cut = switchNotes(b);
  if (cut.length) text += ` Note: ${cut.join("; ")}.`;
  return { ok: true, title: `Reverted ${rig}${noteSuffix(cut)}`, text, commit: commitText(b.library) };
}

// The notes a live switch answered with (`notes`: the keep buffer's cut at
// a group move, #400), for a reload, revert, load or Undo that switched:
// [] for one that restarted, which has no such cut.
export function switchNotes(body) {
  if (!body || body.how === "restart") return [];
  return (body.notes || []).filter((n) => typeof n === "string");
}

// The notes in a few visible words: " · Note: a; b", or "".
export function noteSuffix(notes) {
  return notes.length ? ` · Note: ${notes.join("; ")}` : "";
}

// What a save's answer says, for the page: `{ok: true, title, text, commit}`
// or `{ok: false, title, reason}` with the agent's reason as it gave it.
export function saveOutcome(name, answer) {
  const body = answer.body || {};
  if (!answer.ok) {
    // A save-as that wrote its file and could not make it the running rig
    // (`recorded: false`): the file is there, so "not saved" would be untrue.
    const written = body.recorded === false && body.file;
    const title = written ? `Written, but not running: ${body.file}` : name ? `Not saved as ${name}` : "Not saved";
    return { ok: false, title, reason: answer.reason, code: answer.code || null };
  }
  const amp = body.amp || {};
  const ampText = amp.saved ? ` The amp is saved as the agent last sent it (${modelName(amp.model)}): Carla cannot be read back.`
    : amp.why ? ` The amp is not saved: ${amp.why}.` : "";
  const title = body.how === "new" ? `Saved as ${body.rig}` : `Saved ${body.rig}`;
  let text = body.how === "new"
    ? `Wrote ${body.file}, a new rig, which is now the running rig. It starts without the comments of ${body.previous}, which keeps them.${ampText}`
    : `Wrote ${body.file} in place, keeping its comments.${ampText}`;
  // A save-as whose file waits for a restart (a pedal or a channel written
  // for it, #192): the rig plays as it was loaded until then, and the
  // restart is offered, as an edit of the rig's file offers it.
  let offer = null;
  if (body.restart) {
    const why = (body.restart.why || []).map((r) => r.detail).join("; ");
    text += ` It plays as it was loaded until it restarts${why ? ` (${why})` : ""}.`;
    offer = { op: "restart", name: body.rig, label: `Restart ${body.rig} to play it` };
  }
  return { ok: true, title, text, commit: commitText(body.library), file: body.file, offer };
}

// ---------------------------------------------------------------- volume: the master's and each channel's (2026-11-06)
// One fader for a gain in dB, on both screens: the master's on each header
// (the master track's own gain: rigfile.py's master `level`, compiled to it
// as a channel's level is to its send's), and each channel's at the top of
// its row in the rack and in the stage's levels (its send's gain, the
// channel's `level:`, #101). Set through POST /live/parameter like any knob,
// so it is in the log, undone by Undo, saved as `level:`, and a live step
// of a switch, not a restart.
//
// Its range is clamped to what is safe to reach from a phone in the dark:
// -60 to +6 dB for a channel and -60 to 0 dB for the master (#137: its gain
// comes after the limiter), and below that one notch of -∞, which is the gain's own
// floor (-120 dB on the -120 to +24 range a track's gain and a send's
// have: 10^-6, below hearing), not a mute parameter, so one parameter is
// the volume, one undo puts it back and one line of the file holds it.

export const VOLUME_MIN_DB = -60;
export const VOLUME_MAX_DB = 6;
// The master's top (#137, rigfile.MASTER_LEVEL_MAX): unity. Sushi applies the
// master's gain after its limiter, so above 0 dB it would lift what the
// limiter let through; the agent refuses more. A channel's volume keeps +6.
export const MASTER_VOLUME_MAX_DB = 0;
// The fader's bottom notch, below VOLUME_MIN_DB: -∞.
export const VOLUME_OFF_SLIDER = VOLUME_MIN_DB - 1;
// One wheel notch or arrow key: half a dB, a tenth of that with shift.
export const VOLUME_STEP_DB = 0.5;
// A track's gain and a send's, as rigfile.LEVEL_RANGE records them, for a
// page that has not read the processor's parameter_info yet.
const GAIN_RANGE = { automatable: true, value: null, min_domain_value: -120, max_domain_value: 24 };

// A processor's `gain` as a volume control, its range from Sushi's
// parameter_info: the master track's, or a channel's send's.
export function gainControl(live, processor, label = "Volume") {
  const info = live && live.parameter_info && live.parameter_info[processor] && live.parameter_info[processor].gain;
  return makeControl("gain", info && isNumber(info.min_domain_value) ? info : GAIN_RANGE,
    { name: "gain", label, unit: "dB", scale: "linear", visibility: "primary" });
}

export function masterControl(live) {
  return gainControl(live, MASTER, "Master");
}

// The channels a MIDI blend drives, by channel, with the control that drives
// it (GET /rigs/<rig>/channels's `blended`, from rigfile.blend_controls):
// their volume follows the pedal. Shown, said, and not settable from here:
// a fader moved would be undone by the pedal's next move, and a save does
// not write a blended channel's gain as its level (rigfile.fold_state), so
// it would be a change that is neither kept nor heard for long.
export function blendedBy(channelsAnswer, channel) {
  const blended = channelsAnswer && channelsAnswer.ok ? channelsAnswer.body.blended || {} : {};
  return typeof blended[channel] === "string" ? blended[channel] : null;
}

// The master's value in dB, -Infinity at the gain's floor; null unknown.
export function volumeDb(ctrl, v) {
  if (!isNumber(v)) return null;
  const db = realOf(ctrl, v);
  return db <= ctrl.min + 1e-3 ? -Infinity : db;
}

// A dB value as the fader may hold it: clamped to -60 .. `max` (+6, or the
// master's 0), or -∞.
export function volumeClamp(db, max = VOLUME_MAX_DB) {
  if (db === -Infinity) return -Infinity;
  if (!isNumber(db)) return null;
  return clampTo(db, VOLUME_MIN_DB, max);
}

// The normalised value that sets the master to `db` (-∞ is the floor).
export function volumeValueOf(ctrl, db) {
  return db === -Infinity ? 0 : normalisedOf(ctrl, clampTo(db, ctrl.min, ctrl.max));
}

// What a fader says of a level above its top (#137: a master from before
// the cap, at what its file said), or null: it is not set from here, and
// only coming down moves it.
export function overTopNote(db, max) {
  if (!isNumber(db) || db <= max + 1e-6) return null;
  return `at ${volumeText(db)}, over the ${volumeText(max)} it now stops at (the rig was started before the cap): ` +
    `up does nothing, and any move down brings it to ${volumeText(max)} or below`;
}

export function volumeText(db) {
  if (db === null || db === undefined) return "—";
  if (db === -Infinity) return "−∞ dB";
  let text = db.toFixed(1);
  if (/^-0(\.0+)?$/.test(text)) text = text.slice(1);
  return minus(text) + " dB";
}

// The fader's position for a dB value, and back: one notch below the range
// is -∞, and only -∞; a value outside the range (a file may hold -80 or +10)
// sits at that end of it, its text saying what it is.
export function volumeSlider(db, max = VOLUME_MAX_DB) {
  if (db === null || db === undefined || db === -Infinity) return VOLUME_OFF_SLIDER;
  return clampTo(db, VOLUME_MIN_DB, max);
}

export function volumeOfSlider(x, max = VOLUME_MAX_DB) {
  return x < VOLUME_MIN_DB - 0.5 ? -Infinity : clampTo(x, VOLUME_MIN_DB, max);
}

// A dragged fader's dB, held to whole dB as a knob's are (`sticky`): `{db, held}`.
export function volumeSticky(db, held = null) {
  if (db === -Infinity || !isNumber(db)) return { db, held: null };
  if (held !== null && Math.abs(db - held) <= HOLD_BAND) return { db: held, held };
  const near = Math.round(db);
  if (Math.abs(db - near) <= SNAP_BAND) return { db: near, held: near };
  return { db, held: null };
}

// A volume `steps` notches from `db`, never against the direction turned
// (review, 2026-11-07: +10 dB a notch up was clamped to +6, -80 a notch up
// went to -∞). Inside -60 .. +6 it moves by VOLUME_STEP_DB, sticky to whole
// dB, and down from -60 is -∞, up from -∞ is -60. Outside the range (a file
// may hold +10 or -80) it steps toward the range, and away from it not at
// all, except down below -60, which is -∞. `{db, held}`, and `unchanged`
// where a step up from above the range leaves it where it is: then nothing
// is sent (review of PR #172: one notch up sent the clamped top, and a master
// at +6 dB from before the cap dropped 6 dB on a scroll up). With `hard`, a
// top nothing above may be set (the master's 0 dB, #137), a step down from
// above it goes to the top, the first level the agent will take.
export function volumeStepped(db, steps, fine = false, held = null, max = VOLUME_MAX_DB, hard = false) {
  if (db === -Infinity || db === null || db === undefined) {
    return steps > 0 ? { db: VOLUME_MIN_DB, held: null } : { db: -Infinity, held: null };
  }
  const size = VOLUME_STEP_DB / (fine ? FINE_DIVISOR : 1);
  const next = db + steps * size;
  if (db > max) {
    if (steps > 0) return { db, held: null, unchanged: true };
    return { db: hard ? max : next, held: null };
  }
  if (db < VOLUME_MIN_DB) return steps > 0 ? { db: next, held: null } : { db: -Infinity, held: null };
  if (next < VOLUME_MIN_DB - 1e-9) return { db: -Infinity, held: null };
  const kept = clampTo(next, VOLUME_MIN_DB, max);
  return fine ? { db: kept, held: null } : volumeSticky(kept, held);  // fine is for the values between
}

// What a key does to a volume fader at `db` (the rack's, the stage's and the
// desk's, one rule): ArrowUp and ArrowRight a step up, ArrowDown and
// ArrowLeft a step down, PageUp and PageDown ten, each `volumeStepped`'s
// (a tenth of a step with `shift`); Home the -∞ notch; End the top, never
// down to it from over it (#137). `{db, held, unchanged}`, `unchanged` where
// nothing is to be sent; null for a key a fader does not take.
export const VOLUME_KEY_STEPS = { ArrowUp: 1, ArrowRight: 1, ArrowDown: -1, ArrowLeft: -1, PageUp: 10, PageDown: -10 };
export function volumeKey(key, db, { shift = false, max = VOLUME_MAX_DB, hard = false } = {}) {
  if (Object.hasOwn(VOLUME_KEY_STEPS, key)) return volumeStepped(db, VOLUME_KEY_STEPS[key], shift, null, max, hard);
  if (key === "Home") return { db: -Infinity, held: null };
  if (key === "End") return db > max ? { db, held: null, unchanged: true } : { db: max, held: null };
  return null;
}

// What is typed into the master's field: a number of dB (with or without
// the unit), or -∞ as "-inf", "−∞", "mute" or "off"; clamped to -60 .. `max`
// (+6, or the master's 0). Exact, never snapped.
export function parseVolume(text, max = VOLUME_MAX_DB) {
  const raw = String(text ?? "").trim();
  const t = raw.replace(/[−–]/g, "-").replace(/,/g, ".").replace(/\s+/g, "").replace(/db$/i, "");
  if (/^(-(inf|infinity|∞)|mute|off)$/i.test(t)) return { ok: true, db: -Infinity, clamped: false };
  if (!/^[+-]?(\d+\.?\d*|\.\d+)$/.test(t)) return { ok: false, why: raw ? `“${raw}” is not a level in dB` : "Type a level in dB." };
  const db = Number(t);
  const kept = volumeClamp(db, max);
  return { ok: true, db: kept, clamped: kept !== db };
}

// ---------------------------------------------------------------- the amp
// GET /amp is what the agent last SENT Carla (amp_live.py): Carla cannot be
// read back, so nothing here says what the amp "is at", only what was sent,
// and a value never sent is said as not sent rather than as a default.

export const MODEL_WARNING = "Changing the model restarts the amp: the sound cuts out for a moment while it does. The rest of the rig keeps playing.";
// A channel's own amp's (ADR-0003, "A model change says which channel's amp
// restarts"): its Carla alone restarts, so that channel alone goes quiet.
export function channelModelWarning(channel) {
  return `Changing the model restarts ${channel}'s amp alone: ${channel}'s sound cuts out for a moment while it does. `
    + "The other channels keep playing.";
}
const QUALITY_NOTE = "not on a fader: it trades CPU for accuracy (a lite or a full path), not tone";

export function modelName(stored) {
  if (typeof stored !== "string" || !stored) return "none";
  return stored.split("/").pop().replace(/\.nam$/, "");
}

export function ampValueOf(amp, name) {
  const p = amp && (amp.parameters || []).find((x) => x.name === name);
  return p && isNumber(p.value) ? p.value : null;
}

// A value in the parameter's own unit: a decimal for dB's -20 to +20, two
// for Quality's 0 to 1, as panel.py's readout chooses by span.
export function ampText(param, v) {
  if (!isNumber(v)) return "not sent";
  const span = isNumber(param.max) && isNumber(param.min) ? param.max - param.min : 1;
  let text = v.toFixed(span >= 10 ? 1 : 2);
  if (/^-0(\.0+)?$/.test(text)) text = text.slice(1);
  return minus(text) + (param.unit ? " " + param.unit : "");
}

// What the rack's amp card shows (`answer` is GET /amp's, `models` GET
// /amp/models's, both {ok, status, body, reason, code} or null). `state`:
// "hidden" (no rig, or one changing), "none" (a rig with no amp, said why),
// "failed" (the read failed, said why), "up". Faders for the panel
// parameters, Quality shown and not on one; and the model picker, with why
// it cannot be used when it cannot.
// `channel` (ADR-0003): `answer` is that channel's own amp's, GET
// /channels/<channel>/amp, the same shape with the channel; the card says
// `channel`, the model playing is the one that answer names (amp/models'
// `playing` is the shared amp's), and nothing is offered where it has none
// (adding one is the channel panel's, `deskChannelAmpKey`). One it no
// longer finds (`no_channel_amp`, a restart onto a file without it) is
// hidden, the unit keeping what it showed until /health says it is gone.
export function ampCard(answer, models, { pending = null, channel = null } = {}) {
  if (!answer) return { state: "hidden" };
  if (!answer.ok) {
    if (answer.code === "no_rig" || answer.code === "busy") return { state: "hidden" };
    if (channel && answer.code === "no_channel_amp") return { state: "hidden" };
    if (channel && answer.code === "no_amp") return { state: "none", why: answer.reason, ampOn: null, addAmp: null, channel };
    if (channel) return { state: "failed", why: answer.reason, channel };
    if (answer.code === "no_amp") {
      // Started with --no-amp, on a rig whose file has an amp (#246): the
      // card offers Amp on, a restart with the amp, asked first. A rig whose
      // file has no `amp:` (`add_amp`) is offered Add amp instead, since a
      // restart from that file would bring none: a model, then "Restart?".
      const b = answer.body || {};
      const rig = typeof b.rig === "string" && b.rig ? b.rig : null;
      const addAmp = b.add_amp === true && rig ? addAmpOffer(rig, models, { pending }) : null;
      const ampOn = !addAmp && b.amp_on === true && rig
        ? { rig, why: pending ? "Wait for the amp." : null } : null;
      return { state: "none", why: answer.reason, ampOn, addAmp };
    }
    return { state: "failed", why: answer.reason };
  }
  const b = answer.body;
  // A rig an older sushi-rig started with the retired Open Stage Control
  // panel, whose listener still writes to Carla (amp_live KNOWN_PANEL): the
  // agent refuses every write until the rig is restarted, so nothing is offered.
  const panel = b.known === "panel";
  const down = !!(b.carla && b.carla.alive === false);
  const writable = !panel && !down;
  const params = b.parameters || [];
  const faders = params.filter((p) => p.panel).map((p) => ({
    name: p.name, label: p.name, min: p.min, max: p.max, unit: p.unit,
    step: isNumber(p.max) && isNumber(p.min) && p.max - p.min >= 10 ? 0.1 : 0.01, disabled: !writable,
  }));
  const shown = params.filter((p) => !p.panel).map((p) => ({
    name: p.name, text: ampText(p, p.value), note: p.name === "Quality" ? QUALITY_NOTE : null,
  }));
  // A model is named by its file, here as on the stage and in the log
  // (`modelName`); the name the file gives itself is its description
  // (`declared`), never its title: the two screens named one model two ways
  // on the rig (2026-11-02, amp_live.declared_name).
  const model = b.model ? {
    name: modelName(b.model.stored), stored: b.model.stored, description: b.model.description || null,
    declared: b.model.declared || null,
    problem: b.model.problem || null, warning: b.model.warning || null,
  } : null;
  const listed = models && models.ok ? models.body.models : [];
  // A channel's amp plays the model its own answer names, by file name.
  const isPlaying = (m) => (channel ? !!model && modelName(m.model) === model.name : !!m.playing);
  const options = listed.map((m) => ({
    model: m.model, playing: isPlaying(m), usable: !!m.usable && !isPlaying(m),
    label: modelName(m.model) + (isPlaying(m) ? " (playing)" : !m.usable ? " (cannot be played here)" : ""),
    why: m.why || null, declared: m.declared || null,
  }));
  const whose = channel ? `${channel}'s amp` : "the amp";
  let why = null;
  if (panel) why = "The rig was started with the retired panel, which still writes to the amp: restart the rig to change it here.";
  else if (down) why = `${channel ? `${channel}'s Carla` : "Carla"} is not running, so ${whose} cannot be changed: restart the rig.`;
  else if (!b.held) why = `This agent did not start the running rig, so it cannot restart ${whose} alone: start the rig from here to change its model.`;
  else if (pending) why = `Loading ${modelName(pending)}…`;
  else if (models && !models.ok) why = `amp/models could not be listed: ${models.reason}`;
  return {
    ...(channel ? { channel } : {}),
    state: "up", known: b.known, note: b.known_note, panel, down, model, faders, shown,
    override: b.override || null,
    // Carla runs and its links are not made (#246): the guitar goes in dry.
    unwired: down ? null : wiringTag(b.wiring),
    // Said on the picker too, as `why` when nothing more pressing is; kept
    // apart so the amp's tab can mark it (`ampFaults`).
    listProblem: models && !models.ok ? models.reason : null,
    picker: { options, canChange: !why, why, warning: channel ? channelModelWarning(channel) : MODEL_WARNING },
  };
}

// Add amp (#246): `{rig, why, options}` for a rig whose file has no `amp:`.
// The models are GET /amp/models', as the card's picker lists them, each
// with `usable` and `why` not; `why` says why none can be added now (a
// change in flight, a list that could not be read or is empty). Play holds
// Add amp on the desk (`playHeld`, "add_amp"), not this.
export function addAmpOffer(rig, models, { pending = null } = {}) {
  const listed = models && models.ok ? models.body.models || [] : [];
  const options = listed.map((m) => ({
    model: m.model, usable: !!m.usable, why: m.why || null, declared: m.declared || null,
    label: modelName(m.model) + (!m.usable ? " (cannot be played here)" : ""),
  }));
  let why = null;
  if (pending) why = "Wait for the amp.";
  else if (!models) why = "Reading amp/models…";
  else if (!models.ok) why = `amp/models could not be listed: ${models.reason}`;
  else if (!options.some((o) => o.usable)) why = "amp/models has no model that can be played here.";
  return { rig, why, options };
}

// POST /amp/add: `model` (a file of amp/models) written into `rig`'s file
// as its `amp:`, then the rig restarted with it; `discard` once a refusal
// for unsaved work was answered.
export function addAmpCall(rig, model, { discard = false } = {}) {
  const json = { model, rig };
  if (discard) json.discard = true;
  return { path: "/amp/add", json };
}

// What an amp added said: `{ok, title, text}`, the restart's warnings in a
// word or two on the title (`warningsTag`), or `{ok: false, title, reason,
// offer}`, with "Add anyway" for unsaved work.
export function addAmpOutcome(rig, model, answer) {
  const body = answer.body || {};
  const name = modelName(model);
  if (!answer.ok) {
    const out = { ok: false, title: `Amp not added: ${name}`, reason: answer.reason, offer: null };
    if (answer.code === "unsaved") out.offer = { label: "Add anyway", discard: true };
    return out;
  }
  const tag = warningsTag(body.warnings);
  const text = `${name} added to ${body.file || rig}; ${rig} restarted with it. Not committed.`
    + (tag ? ` Warnings: ${body.warnings.join("; ")}` : "");
  return { ok: true, title: `Amp: ${name}${tag ? ` · ${tag.text}` : ""}`, text };
}

export function ampParameterCall(name, value) {
  return { path: "/amp/parameter", json: { name, value } };
}

export function ampModelCall(model) {
  return { path: "/amp/model", json: { model } };
}

// A channel's own amp's calls (#128 part 4): its routes, by its name.
function channelAmpPath(channel, what) {
  return `/channels/${encodeURIComponent(channel)}/amp/${what}`;
}
export function channelAmpParameterCall(channel, name, value) {
  return { path: channelAmpPath(channel, "parameter"), json: { name, value } };
}
export function channelAmpModelCall(channel, model) {
  return { path: channelAmpPath(channel, "model"), json: { model } };
}

// What a model change answered, for the page: {ok, text} or {ok: false,
// title, reason}, the agent's words, and whether the previous model is back.
// `channel`: a channel's own amp's, said as that channel's, its Carla alone
// restarted and the other channels playing on.
export function ampModelOutcome(model, answer, channel = null) {
  const body = answer.body || {};
  const who = channel ? `${channel}'s amp` : "Amp";
  if (answer.ok) {
    if (body.changed === false) return { ok: true, title: `${who}: ${modelName(model)}`, text: body.message || `${modelName(model)} is already playing.` };
    return { ok: true, title: `${who}: ${modelName(model)}`, text: body.message
      || (channel ? `${channel}'s amp now plays ${modelName(model)}; the other channels played on.` : `The amp now plays ${modelName(model)}.`) };
  }
  const back = body.restored === true ? " The previous model was brought back."
    : body.restored === false ? ` ${channel ? `${channel}'s amp` : "The amp"} did not come back: restart the rig.` : "";
  return { ok: false, title: `${who} model not changed: ${modelName(model)}`, reason: answer.reason + (answer.reason.includes("brought back") ? "" : back) };
}

// ---------------------------------------------------------------- sending

// Whether a write that failed may still have been done (#358's review): no
// answer at all (status 0, as `request` says it: the connection dropped,
// the write perhaps made), a 504, or a 502 the agent marks `not_held`
// (Sushi did not confirm the set within about 0.5 s, and the value may land
// after; the code is #359's, matched by code alone, never by its words).
// Every other failure is a refusal, certain: nothing was done. Any other
// 502 is one too (Sushi refused it, or the agent put back what it had set),
// as is an answer with no status (the page's own refusal, never sent).
export function writeUncertain(answer) {
  if (!answer || !Number.isInteger(answer.status)) return false;
  return answer.status === 0 || answer.status === 504 || (answer.status === 502 && answer.code === "not_held");
}

// The first words said of a write that failed: "Not confirmed" where it may
// have been done (`writeUncertain`), "Not changed" where it was refused.
export function writeFailedWord(answer) {
  return writeUncertain(answer) ? "Not confirmed" : "Not changed";
}

// A control's last change that failed, as its title says it: "Refused: "
// and the reason, or "Not confirmed: " where it may have been done.
export function failedLine(reason, uncertain = false) {
  return `${uncertain ? "Not confirmed" : "Refused"}: ${reason}`;
}

// The line's words for a write that failed, by the same decision: `word`
// and what ("Not moved: delay up") for a refusal, "Not confirmed: " and
// `verb` and what ("Not confirmed: move delay up") where it may have been
// done (`writeUncertain`), so the line and the key's title agree (#366's
// re-review).
export function failedTitle(word, what, answer, verb = null) {
  return writeUncertain(answer) ? `Not confirmed: ${verb ? `${verb} ` : ""}${what}` : `${word}: ${what}`;
}

// Sends a control's changes as they happen, one request in flight per control:
// a drag makes changes faster than a round trip, and the newest wins, so
// while one is in flight only the latest is kept to send next. The value
// shown is the one being sent until a poll that began after the agent
// confirmed it, so an older poll cannot pull the knob back mid-gesture.
// A refused change is dropped, and its reason given to `onFailure`: the
// knob then shows the rig's value with the reason beside it, not quietly.
// `run()` names the rig the page shows: a change is sent only to the rig it
// was made on, and one still waiting when that changes is dropped, never
// sent to the next rig (#135's review), whose plugin may share the name.
export class Sender {
  constructor(post, { pollSeq = () => 0, onFailure = () => {}, onSent = () => {}, run = () => null } = {}) {
    this.post = post;
    this.pollSeq = pollSeq;
    this.run = run;
    this.onFailure = onFailure;
    this.onSent = onSent;
    this.state = new Map();
  }

  change(key, value, body) {
    let s = this.state.get(key);
    if (!s) { s = { want: value, body, inFlight: false, confirmedAt: null }; this.state.set(key, s); }
    s.want = value; s.body = body; s.confirmedAt = null; s.run = this.run();
    if (!s.inFlight) this._send(key, s);
  }

  async _send(key, s) {
    if (s.run !== this.run()) { this.state.delete(key); return; }  // made on a rig no longer the one shown
    s.inFlight = true;
    const value = s.want;
    const result = await this.post(s.body(value));
    s.inFlight = false;
    if (this.state.get(key) !== s) return;
    if (!result.ok) {
      // Said either way. A newer value asked for while this one was in
      // flight is still sent (review of PR #159: it was dropped, and the
      // control showed the rig's value with the player's last move lost);
      // with none, the control goes back to showing the rig's.
      this.onFailure(key, result);
      if (this.state.get(key) !== s) return;
      if (s.want !== value) { this._send(key, s); return; }
      this.state.delete(key);
      return;
    }
    this.onSent(key, result);
    if (s.want !== value) { this._send(key, s); return; }
    s.confirmedAt = this.pollSeq();
  }

  displayed(key, live, seq) {
    const s = this.state.get(key);
    if (!s) return live;
    if (s.confirmedAt !== null && seq > s.confirmedAt) { this.state.delete(key); return live; }
    return s.want;
  }

  busy(key) {
    return this.state.has(key);
  }
}

// ---------------------------------------------------------------- recording (S7, S8)
// The record bar asks the agent (GET /record), which asks the recorder, and
// shows what it says: whether a take is running is the recorder's to decide,
// never this page's, so a page reloaded mid-take, or a second page, shows the
// take running (the reason #57 made RECORD and STOP two buttons, not a toggle).

// Seconds as a clock: 0:07, 1:47, 1:02:03. Null for no time.
export function clockText(seconds) {
  if (!isNumber(seconds) || seconds < 0) return null;
  const s = Math.floor(seconds);
  const pad = (n) => String(n).padStart(2, "0");
  if (s < 3600) return `${Math.floor(s / 60)}:${pad(s % 60)}`;
  return `${Math.floor(s / 3600)}:${pad(Math.floor(s / 60) % 60)}:${pad(s % 60)}`;
}

// How long the running take has been going, now: what the recorder said
// (`elapsed`, by its own clock) plus how long ago it said it, by this page's.
// The page's clock only measures the gap between polls, so a phone whose
// clock is wrong still shows the take's length right.
export function elapsedNow(base, now) {
  if (!base || !isNumber(base.elapsed)) return null;
  return base.elapsed + Math.max(0, (now - base.at) / 1000);
}

export function recordCall(name) {
  const n = typeof name === "string" ? name.trim() : "";
  return { path: "/record/start", json: n ? { name: n } : {} };
}

export const STOP_CALL = { path: "/record/stop", json: {} };

// What the page holds of GET /record after a stop: the agent accepted it,
// so the recorder is ready, and the bar stays ready (its stems, space and
// names as last read, the take stopped among the names) until GET /record
// answers, never "Asking" between. A stop refused keeps what was read.
export function recordStopped(record, answer) {
  if (!answer || !answer.ok) return record;
  const was = record && record.ok && record.body ? record.body : {};
  const { name, elapsed, started_at: _s, doing, said, default_name: _d, levels: _l, ...kept } = was;
  const names = Array.isArray(was.names) ? was.names : [];
  const stopped = (answer.body && answer.body.name) || name;
  return { ok: true, status: 200,
    body: { ...kept, state: "idle", names: stopped && !names.includes(stopped) ? [...names, stopped] : names } };
}

// Why a take name will not do, or null. Empty is fine: the agent names the
// take (`default_name` below). The rule is a config's (take.check_name,
// NAME_PATTERN).
export function checkTakeName(name) {
  const n = typeof name === "string" ? name.trim() : "";
  if (!n) return null;
  if (!NAME_RE.test(n)) {
    return "A take's name is lowercase letters, digits, '-' and '_', starting with a letter or digit, at most 64 characters.";
  }
  return null;
}

function stemsText(stems) {
  const files = (stems || []).map((s) => s.file);
  return files.length ? `${files.length} stem${files.length === 1 ? "" : "s"}: ${files.join(", ")}` : "";
}

// The record bar, from /health, GET /record's answer (whose `names` are the
// takes already in the folder, and `default_name` what the agent would call
// a take started now without a name), the name typed and the start or stop
// in flight from this page. Record and
// Stop are both always there; each is enabled when it would be acted on.
// Neither is touched by the performance lock: recording is a stage action.
//
// `default` is the agent's name for the next take, `<rig>-<date>-take-<nn>`
// (#134): the field shows it until the player types, and it is the agent's
// to work out, never this page's, so two pages show the same one.
export function recordBar(health, answer, typed, pending) {
  const agentUp = !!(health && health.ok);
  const rig = agentUp ? health.body.rig || {} : {};
  const busy = agentUp ? (health.body.agent || {}).busy || null : null;
  const body = answer && answer.ok ? answer.body : null;
  const off = (reason) => ({
    state: "unavailable", title: "Recording is off", reason, name: null, stems: "",
    record: { label: "Record", disabled: true }, stop: { label: "Stop", disabled: true }, note: null,
  });
  if (!agentUp) return off("The agent is not answering.");
  if (!rig.running) return off("No rig is running to record.");
  if (busy) return { ...off(`${busy} is running: recording waits for it.`), state: "busy", title: "Record" };
  if (answer && !answer.ok) return off(`The recorder could not be asked: ${answer.reason}`);
  if (!body) return { ...off("Asking the recorder…"), state: "unknown", title: "Record" };
  if (body.state === "recording") {
    const trouble = recordTrouble(body);
    return {
      state: "recording", title: "Recording", reason: null, name: body.name, stems: stemsText(body.stems),
      record: { label: "Record", disabled: true },
      stop: { label: pending === "stop" || body.doing === "stopping" ? "Stopping…" : "Stop", disabled: pending === "stop" || body.doing === "stopping" },
      note: trouble ? trouble.text : body.said && body.said !== `recording ${body.name}` ? body.said : null,
      ...(trouble ? { noteTitle: trouble.title, bad: true, trouble } : {}),
    };
  }
  if (body.state !== "idle") return off(body.reason || "The recorder did not say why.");
  const name = typeof typed === "string" ? typed.trim() : "";
  const problem = checkTakeName(name);
  const replaces = name && !problem && (body.names || []).includes(name);
  const starting = pending === "start" || body.doing === "starting";
  const fallback = typeof body.default_name === "string" && body.default_name ? body.default_name : null;
  return {
    state: "idle", title: "Record", reason: null, name: null, stems: stemsText(body.stems),
    default: fallback,
    record: { label: starting ? "Starting…" : "Record", disabled: !!problem || starting },
    stop: { label: "Stop", disabled: true },
    // A few words (#209); the whole of it is `noteTitle`, for a hover.
    note: problem ? shortSaid(problem) : replaces ? `Replaces ${name}` : null,
    noteTitle: problem ? problem : replaces ? `Will replace the earlier ${name}, which moves to _archive/${name}/.` : null,
    bad: !!problem,
  };
}

// What has gone wrong with a take while it runs (#344's page half), from
// GET /record's recording answer: `error`, the writer's (null while it
// writes: a disk that filled, a file that could not be written), and
// `lost_frames` so far (recorder_process `_trouble`). `{text, word, title}`
// or null when nothing has: `text` for the bar's note, `word` for the
// Record plate and its lamp, `title` the whole of it. A take that stopped
// writing keeps running and loses what it captures until it is stopped, so
// the title says to stop it; frames lost while it still writes (the writer
// fell behind) are said as lost, with how long that is at the take's rate.
export function recordTrouble(body) {
  if (!body || body.state !== "recording") return null;
  const name = body.name || "The take";
  const frames = isNumber(body.lost_frames) && body.lost_frames > 0 ? body.lost_frames : 0;
  const rate = isNumber(body.rate) && body.rate > 0 ? body.rate : null;
  const lost = frames ? `${frames} frame${frames === 1 ? "" : "s"}${rate ? ` (${lostTime(frames / rate)})` : ""} lost so far.` : "";
  if (typeof body.error === "string" && body.error) {
    return { text: "Not writing", word: "Not writing",
      title: [`${name} stopped writing: ${body.error}.`, lost,
        "It is still running and loses what it captures until it is stopped: press Stop."].filter(Boolean).join(" ") };
  }
  if (frames) {
    return { text: "Audio lost", word: "Audio lost",
      title: `${name} is losing audio: ${lost} It is still writing; the take will say what it lost when it stops.` };
  }
  return null;
}
const lostTime = (s) => (s < 1 ? `${Math.max(1, Math.round(s * 1000))} ms` : s < 120 ? `${Math.round(s)} s` : duration(Math.round(s)));

// A RECORD refused for want of room (409 `space`, recorder_process
// `_short_of_space`): "only 42 s of takes fit in /takes (… bytes free, …
// bytes a second): a take needs room for at least 60 s; free some space
// there first". The line says the cause, "Disk full", since the line is
// the title alone (`deskMessage`); the seconds that would fit are its
// text, and the agent's whole sentence the detail.
function spaceRefused(reason) {
  const m = /^only (\d+) s of takes fit\b/.exec(typeof reason === "string" ? reason : "");
  return m ? `Only ${m[1]} s of takes fit` : null;
}

// What a start or a stop said, for the line under the buttons.
export function recordOutcome(op, answer) {
  const body = answer.body || {};
  if (op === "start") {
    if (!answer.ok && answer.code === "space") {
      return { ok: false, title: "Disk full · not recording", text: spaceRefused(answer.reason), reason: answer.reason, code: "space" };
    }
    if (!answer.ok) return { ok: false, title: "Not recording", reason: answer.reason, code: answer.code || null };
    return { ok: true, title: `Recording ${body.name}`, text: body.replaced ? body.said : null };
  }
  if (!answer.ok && !body.name) return { ok: false, title: "Not stopped", reason: answer.reason, code: answer.code || null };
  // The take's folder, where the takes are looked at now that the rack does
  // not list them (#189); a take with problems is not ok, so it is shown as
  // the refusal colour, with `take check`'s first problem. A stop that
  // failed (502, the take stopped) is never called whole: its verdict is
  // said only when `take check` found problems, and its reason only when it
  // is not the read-back failure a problem already says (`summary_error`).
  const problems = (body.problems || []).length;
  const folder = typeof body.folder === "string" && body.folder ? body.folder : null;
  if (!answer.ok) {
    return { ok: false, title: `Recorded ${body.name}`, text: problems ? takeVerdict(body) : null,
      reason: problems && body.summary_error ? null : answer.reason, folder };
  }
  return { ok: !problems, title: `Recorded ${body.name}`, text: takeVerdict(body), reason: null, folder };
}

// A take's verdict in a line: `take check`'s first problem, or that it is
// whole. Lost audio and a take cut off are among the problems, said as
// `take check` says them, never smoothed into "fine".
export function takeVerdict(take) {
  const problems = take.problems || [];
  const len = clockText(take.seconds);
  const stems = (take.stems || []).length;
  if (!problems.length) {
    return `${len ? `${len} · ` : ""}Whole · ${stems} stem${stems === 1 ? "" : "s"} · nothing lost`;
  }
  const lost = isNumber(take.lost_ms) && take.lost_ms > 0 ? ` · ${take.lost_ms} ms of audio lost` : "";
  return `${len ? `${len} · ` : ""}${problems.length === 1 ? "1 problem" : `${problems.length} problems`}${lost}: ${problems[0]}`;
}

// The rack's line naming the takes folder (#189), from /health's
// `agent.takes`: the folder, and Open folder only when the agent says this
// page is on its own machine (`can_open`: the request came from a loopback
// peer, the one POST /takes/open serves), so a phone sees the path and no
// button. `open` is this page's open in flight (`pending`) and what the last
// one said (`result`, `openFolderOutcome`).
export function takesFolder(health, open = {}) {
  const takes = health && health.ok ? (health.body.agent || {}).takes : null;
  const result = open.result || null;
  if (!takes || typeof takes.dir !== "string" || !takes.dir) return { dir: null, button: null, result };
  return {
    dir: takes.dir,
    button: takes.can_open === true ? { label: open.pending ? "Opening…" : "Open folder", disabled: !!open.pending } : null,
    result,
  };
}

export const OPEN_FOLDER_CALL = { path: "/takes/open", json: {} };

// What an open said: the agent's own sentence, or its reason for refusing
// (no opener installed, no folder yet, the opener's failure), said as it is.
export function openFolderOutcome(answer) {
  const body = answer.body || {};
  if (!answer.ok) return { ok: false, title: "Not opened", reason: answer.reason, code: answer.code || null };
  return { ok: true, title: "Opened the takes folder", text: body.said || null };
}

// ---------------------------------------------------------------- the record bar's space, meters and takes (#139)

// Seconds of takes left as a word or two: "41 h", or under two hours
// "52 min", rounded down as doctor's disk check is, so the bar never says
// more room than there is.
export function hoursLeft(seconds) {
  if (!isNumber(seconds) || seconds < 0) return null;
  if (seconds >= 7200) return `${Math.floor(seconds / 3600)} h`;
  return `${Math.floor(seconds / 60)} min`;
}

const gigabytes = (bytes) => `${(bytes / 1e9).toFixed(bytes >= 1e11 ? 0 : 1)} GB`;

// GET /record's `space` (the agent's): how much free space the takes
// folder's filesystem has, and how long a take of the stems it would record
// now fits in it. `{text, title, tone}`: "41 h left", with the free space,
// where, and what a second of take costs in the title; tone "warn" under an
// hour (doctor's `MIN_RECORDING_HOURS`), "over" under ten minutes. Null when
// the agent said nothing of it (a recorder off, an older agent).
export const SPACE_WARN_S = 3600;
export const SPACE_LOW_S = 600;
export function spaceView(space) {
  if (!space || typeof space !== "object") return null;
  const where = typeof space.dir === "string" && space.dir ? ` at ${space.dir}` : "";
  if (!isNumber(space.free_bytes)) {
    return { text: "Space unknown", tone: space.problem ? "over" : "warn",
      title: space.problem || `How much space is free${where} could not be read.` };
  }
  const free = `${gigabytes(space.free_bytes)} free${where}`;
  const rate = isNumber(space.bytes_per_second) && space.bytes_per_second > 0 ? space.bytes_per_second : null;
  const left = hoursLeft(space.seconds_left);
  if (!rate || !left) return { text: `${gigabytes(space.free_bytes)} free`, tone: "", title: free };
  const tone = space.seconds_left < SPACE_LOW_S ? "over" : space.seconds_left < SPACE_WARN_S ? "warn" : "";
  const each = `${(rate / 1e6).toFixed(2)} MB a second: the stems a take records now, in float32`;
  return { text: `${left} left`, tone, title: `${free}: about ${duration(space.seconds_left)} of takes at ${each}` };
}

// The meters: each stem's peak, as GET /record/levels gives it (each
// channel's peak in dBFS since the last read, measured by the recorder as
// it writes), with a hold. The bar is the peak, falling back at
// `fallDbPerS` between reads, so a transient shows and then settles; the
// hold mark stays at the highest peak for `holdMs`; a stem goes red at
// `clipDbfs` and stays red for `clipMs`, so a clip a glance missed is still
// there for the next one. `floorDb` is the bar's empty end. Chosen, not
// measured: the clip at -0.1 dBFS, as an interface's converter clips at its
// full scale, which a float stem can pass but an input cannot.
export const METER = { floorDb: -60, clipDbfs: -0.1, holdMs: 1500, fallDbPerS: 24, clipMs: 3000 };

const stemLabel = (file) => (typeof file === "string" ? file.replace(/\.wav$/i, "") : "?");

// One step of the meters: `prev` is the last step's (null to begin),
// `stems` the answer's, `now` the page's monotonic clock in ms. A stem whose
// `peaks_dbfs` is null (nothing measured since the last read: the meter was
// only now asked) keeps its last step, falling.
export function meterStep(prev, stems, now) {
  const before = new Map((prev || []).map((m) => [m.file, m]));
  return (Array.isArray(stems) ? stems : []).filter((s) => s && typeof s.file === "string").map((s) => {
    const was = before.get(s.file) || { db: -Infinity, hold: -Infinity, holdAt: -Infinity, clipAt: -Infinity, at: now };
    const fallen = was.db - METER.fallDbPerS * Math.max(0, now - was.at) / 1000;
    const peaks = Array.isArray(s.peaks_dbfs) ? s.peaks_dbfs.map((p) => (isNumber(p) ? p : -Infinity)) : null;
    const peak = peaks ? Math.max(-Infinity, ...peaks) : -Infinity;
    const db = Math.max(peak, fallen);
    const held = peak >= was.hold || now - was.holdAt > METER.holdMs;
    return {
      file: s.file, label: stemLabel(s.file), channels: s.channels, peaks, at: now, db,
      hold: held ? Math.max(peak, db) : was.hold, holdAt: held ? now : was.holdAt,
      clipAt: peak >= METER.clipDbfs ? now : was.clipAt,
    };
  });
}

const dbText = (db) => (isNumber(db) ? minus(db.toFixed(1)) : "−∞");

// What a meter draws: the bar's and the hold's place, 0 to 100 along the
// scale; red while clipped; its words for the title and a screen reader.
export function meterView(m, now) {
  const at = (db) => (isNumber(db) ? Math.round(1000 * Math.min(1, Math.max(0, (db - METER.floorDb) / -METER.floorDb))) / 10 : 0);
  const clip = now - m.clipAt <= METER.clipMs;
  const each = (m.peaks || []).length > 1 ? ` (${m.peaks.map(dbText).join(", ")})` : "";
  return {
    label: m.label, fill: at(m.db), hold: at(m.hold), clip,
    title: `${m.file}: peak ${dbText(m.db)} dBFS${each}, held ${dbText(m.hold)}${clip ? " · clipped" : ""}`,
  };
}

// ---------------------------------------------------------------- the tuner (#58)
// GxTuner hears the guitar before the amp and every effect, always on; the
// agent reads it (GET /tuner) and names the note, octave and cents against
// A4 at 440 Hz (tuner.py `note_of`). This is what the page draws of an
// answer: the note and octave, the cents as a signed whole number ("+3¢",
// "−22¢"), a needle over −50 to +50 cents, green within ±3 cents as shown
// and amber outside, and no note (nothing heard, or nothing read) greyed
// with "—" and no needle, never hidden. Hidden only where there is no tuner
// to show: no rig up, or one with no channel on the guitar's role. Cents
// only: the hertz, the reference and where it listens are in `title`.

export const TUNER = { inTuneCents: 3, rangeCents: 50, a4: 440 };
// The answers that mean there is no tuner to show, not a tuner hearing nothing;
// and those that mean a tuner read. Any other (starting, busy, unreachable,
// stale) leaves it as it was: shown greyed where it was shown, and never
// shown first by a rig that turns out to have none.
const TUNER_ABSENT = ["no_tuner", "no_rig", "unavailable"];
const TUNER_READ = ["note", "quiet"];
const TUNER_WHERE = "It hears the guitar before the amp and every effect.";

// How long the page waits between asks: ten a second while a tuner is
// shown, once a second while the agent says there is none (a rig switched to
// one with a guitar channel brings it back), as tuner.TUNER_PERIOD_S reads.
export function tunerPollMs(answer) {
  const body = answer && answer.ok ? answer.body : null;
  return body && TUNER_ABSENT.includes(body.state) ? 1000 : 100;
}

// `before` is whether the tuner was shown before this answer.
export function tunerView(answer, before = false) {
  const body = answer && answer.ok ? answer.body : null;
  const said = body && typeof body.state === "string" ? body.state : null;
  const shown = TUNER_READ.includes(said) || (!!before && !!said && !TUNER_ABSENT.includes(said));
  const has = said === "note" && typeof body.note === "string" && isNumber(body.cents) && Number.isInteger(body.octave);
  if (!has) {
    const why = !body ? "" : said === "quiet" ? " Nothing played, or nothing it can name."
      : body.reason ? ` ${body.reason[0].toUpperCase()}${body.reason.slice(1)}.` : "";
    return {
      shown, has: false, note: "—", octave: "", cents: null, centsText: "—", needle: null, tone: "none", verdict: "No note",
      title: `Tuner: no note.${why} ${TUNER_WHERE} A4 = ${TUNER.a4} Hz.`,
    };
  }
  // The nearest whole cent, a half rounded away from zero, decided on the
  // size alone, so the in-tune zone is the same either side: Math.round(-3.5)
  // is -3 but Math.round(3.5) is 4. tuner.py's `shown_cents` is the same rule.
  const cents = Math.sign(body.cents) * Math.floor(Math.abs(body.cents) + 0.5) || 0;  // never −0
  const centsText = `${cents > 0 ? "+" : cents < 0 ? "−" : ""}${Math.abs(cents)}¢`;
  const inTune = Math.abs(cents) <= TUNER.inTuneCents;
  const clamped = Math.max(-TUNER.rangeCents, Math.min(TUNER.rangeCents, body.cents));
  const hz = isNumber(body.hz) ? `${body.hz.toFixed(1)} Hz, ` : "";
  return {
    shown: true, has: true, note: body.note, octave: String(body.octave), cents, centsText,
    // 0 to 100 along the scale, −50 cents at 0 and +50 at 100.
    needle: Math.round(1000 * (50 + 50 * clamped / TUNER.rangeCents)) / 1000,
    tone: inTune ? "in" : "off", verdict: inTune ? "In tune" : cents < 0 ? "Flat" : "Sharp",
    title: `Tuner: ${body.note}${body.octave}, ${hz}${centsText.slice(0, -1)} cents against A4 = ${TUNER.a4} Hz`
      + `${inTune ? ", in tune" : cents < 0 ? ": flat, tune up" : ": sharp, tune down"}. ${TUNER_WHERE}`,
  };
}

// A take's file, as the agent serves it (GET /takes/{take}/{file}):
// `download` asks for it to be saved rather than played.
export function takeFileUrl(take, file, download = false) {
  return `/takes/${encodeURIComponent(take)}/${encodeURIComponent(file)}${download ? "?download=1" : ""}`;
}

// ---------------------------------------------------------------- a take's cover (#228)
// A frame of the visualiser, as cover.png in the take's folder. When a take
// stops, a page that has the visualiser drawing, or drew it during the
// take, sends one (app.js `takeStopped`, screensaver.js `coverFrame`); the
// agent keeps the first (POST /record/cover). No page, or no visualiser
// during the take, is no cover, and nothing is said of it.

export const COVER_FILE = "cover.png";
// The square a frame is scaled to: small, and a picture the agent takes.
export const COVER_SIDE = 512;

export function coverCall(take, takeId) {
  const id = typeof takeId === "string" && takeId ? `&take_id=${encodeURIComponent(takeId)}` : "";
  return `/record/cover?take=${encodeURIComponent(take)}${id}`;
}

// A take's cover as the agent serves it, with which cover it is (`?v=`, the
// agent's `cover_v`): a retake under the same name, the earlier one
// archived, has another cover at another address, so a page that showed
// the first shows the second, not the picture it has already.
export function coverUrl(take, version) {
  const url = takeFileUrl(take, COVER_FILE);
  return typeof version === "string" && version ? `${url}?v=${encodeURIComponent(version)}` : url;
}

// When the take a GET /record answer said was running began, by this
// page's clock (`base` is app.js's `recordBase`: the recorder's `elapsed`
// and when this page read it), for a frame kept since then. Null for none.
export function takeBegan(base) {
  if (!base || !isNumber(base.elapsed) || !isNumber(base.at)) return null;
  return base.at - base.elapsed * 1000;
}

// The take that has just stopped, from what this page held of GET /record
// before (`was`, its `recordBase`: the take running and its time) and the
// answer now: `{name, since, run}` when the take running before is running
// no longer, by an answer that says so (another take recording, by
// `otherTake`, is one: a take of the same name started from another page
// between two polls too); null otherwise. `run` is which take of that name
// it was (`takeRun`: its `take_id`, or the recorder's `started_at`), so a
// retake under the same name is another take, not one already seen. An
// answer that failed (the agent not answering) says nothing of the take, so
// is not a stop; nor is one that says the recorder did not answer
// (`RECORDER_SILENT`): the take may be running still, and a page that took
// a missed poll for a stop sent its cover early, was refused, and was not
// asked again at the real stop.
// The other `unavailable` answers are the run's own (no rig, an old run),
// which no take outlives: the agent finishes one before the rig goes down.
export const RECORDER_SILENT = ["no_recorder", "recorder_timeout"];
export function takeEnded(was, answer) {
  if (!was || typeof was.name !== "string" || !was.name) return null;
  if (!answer || !answer.ok || !answer.body) return null;
  const body = answer.body;
  if (body.state === "unavailable" && RECORDER_SILENT.includes(body.code)) return null;
  if (body.state === "recording" && !otherTake(was, body)) return null;
  return { name: was.name, since: takeBegan(was), run: takeRun(was) };
}

// What tells one take from another: GET /record's `name`, `started_at`,
// and `take_id`, the start's own (a start may replace a take of the same
// name, and `started_at` is to the second). Two takes are different when a
// field said on both sides differs. One missing on either side, as a
// recorder that says none would leave it, is no difference. Used for the
// meters' reads (app.js) and for a take's end (`takeEnded`).
export const TAKE_FIELDS = ["name", "started_at", "take_id"];
const takeSaid = (v) => typeof v === "string" && v !== "";
export function otherTake(one, two) {
  return !!one && !!two && TAKE_FIELDS.some((k) => takeSaid(one[k]) && takeSaid(two[k]) && one[k] !== two[k]);
}

// Which take of its name `was` was, for its cover's once-a-take: its
// `take_id` where said, else its `started_at`, else null.
function takeRun(was) {
  if (takeSaid(was.take_id)) return was.take_id;
  return typeof was.started_at === "string" ? was.started_at : null;
}

// The last take's cover, for the Record plate while the recorder is idle:
// GET /record's `last_take` (the take this agent last stopped) once the
// agent says it has one. Null otherwise: no take stopped yet, one
// recording, or none was sent.
export function takeCover(body) {
  const last = body && body.state === "idle" ? body.last_take : null;
  if (!last || typeof last.name !== "string" || !last.name || !last.cover) return null;
  return { src: coverUrl(last.name, last.cover_v), name: last.name,
    title: `${last.name}: a frame of the visualiser as the take stopped` };
}

// The takes the player offers (GET /takes's answer, newest first): each
// one's name, a few words (its length, whole or not), and its stems, each
// to play and to save. `recording` is the name of the take running now,
// which is said as such. A folder that is not a take has nothing to play
// and is left out.
export function takeChoices(answer, recording = null) {
  const takes = answer && answer.ok && Array.isArray(answer.body.takes) ? answer.body.takes : [];
  return takes.filter((t) => t && t.take !== false && typeof t.name === "string").map((t) => {
    const len = clockText(t.seconds);
    const said = t.name === recording ? "recording" : (t.problems || []).length ? "problems" : t.complete ? null : "unfinished";
    return {
      name: t.name, text: [t.name, len, said].filter(Boolean).join(" · "),
      title: [t.folder, (t.problems || [])[0]].filter(Boolean).join(" · ") || null,
      stems: (t.stems || []).map((file) => ({ file, label: stemLabel(file), src: takeFileUrl(t.name, file),
        save: takeFileUrl(t.name, file, true) })),
      cover: t.cover === true ? coverUrl(t.name, t.cover_v) : null,
    };
  });
}

// ---------------------------------------------------------------- Broken (S9, #139)
// What the page shows when the rig is broken: what is wrong in a word or
// two, the whole of it in the title, the log, and the one thing that
// recovers it. Not a screen of its own: a band on the stage and the rack
// alike, under the activity zone (web-ui.md says why).
//
// Broken is: Sushi not answering with the rig up; a child of the running
// rig that exited (`agent.supervisor.crashed`, this run's only); a start
// that failed, the rig down; the amp missing or not wired; a channel's
// links not made. The worst is the word; how many more is said beside it.
// Not broken: a rig simply down, an agent not answering (nothing here
// could act on it), a command running.

// A child's name in a word, for "<it> exited".
const CHILD_WORD = { sushi: "Sushi", amp: "Amp", qpwgraph: "Patchbay", recorder: "Recorder",
  "group holder": "Group holder", vistap: "Visualiser tap" };
// The worse first: no sound at all, then a start that never came up, then
// the amp, a channel's links, and what plays on without it.
const CHILD_RANK = { sushi: 0, amp: 2 };

export function brokenView(health, live, dismissed = null) {
  if (!health || !health.ok) return null;
  const agent = health.body.agent || {};
  const rig = health.body.rig || {};
  if (agent.busy) return null;
  // Each fault keyed as the status zone's box that says it (`problemKey`),
  // so a dismissal there is one here and the other way round.
  const faults = [];
  if (rig.running && live && !live.ok) {
    const detail = `The rig is up, but Sushi did not answer: ${live.reason}`;
    faults.push({ rank: 0, word: "Sushi unreachable", detail, key: unreachableKey(live, rig), from: "live" });
  }
  const crashes = Array.isArray((agent.supervisor || {}).crashed) ? agent.supervisor.crashed : [];
  for (const record of crashes) {
    if (!record || typeof record !== "object" || retiredChild(record) || !sameRun(record, rig)) continue;
    const name = record.name || "?";
    const problem = crashProblem(record, rig);
    faults.push({ rank: CHILD_RANK[name] ?? 4, word: `${CHILD_WORD[name] || capital(name)} exited`,
      detail: problem.reason, log: record.log || null, key: problemKey(problem), from: "agent" });
  }
  const failed = agent.last_error && agent.last_error.kind === "lifecycle" ? agent.last_error : null;
  const command = failed && Array.isArray(failed.command) ? failed.command : [];
  const restartFailed = command[0] === "restart";
  if (failed && !rig.running && (command[0] === "up" || restartFailed)) {
    faults.push({ rank: 1, word: restartFailed ? "Restart failed" : "Start failed",
      detail: [failed.message, ...(failed.also || [])].filter(Boolean).join("\n"),
      start: command[0] === "up" && typeof command[1] === "string" ? command[1] : null,
      key: problemKey(lastErrorProblem(failed)), from: "agent" });
  }
  if (rig.running) {
    const unwired = wiringTag(agent.amp_wiring);
    // Not the power profile: Restart cuts the sound and fixes nothing when
    // a power-saver hold outranks the rig's, and `powerprofilesctl set
    // performance` fixes a hold dropped by hand without a gap. The sound
    // goes last; the problem box says it (`agentProblems`).
    // Nor the iD14's volume fix (#136): it is the laptop's, and a restart
    // leaves it as it was.
    const warned = warningsTag(boxedWarnings(agent.warnings).filter((l) => !POWER.test(l) && !ID14.test(l)));
    const tagKey = (tag) => problemKey({ title: tag.text, reason: tag.title, at: null });
    if (unwired) faults.push({ rank: 2, word: unwired.text, detail: unwired.title, key: tagKey(unwired), from: "agent" });
    if (warned && !(unwired && warned.text === unwired.text)) {
      faults.push({ rank: warned.text === "Links not made" ? 3 : 2, word: warned.text, detail: warned.title, key: tagKey(warned),
        from: "agent" });
    }
  }
  if (!faults.length) return null;
  faults.sort((a, b) => a.rank - b.rank);
  const said = (list) => list.map((f) => `${f.word}: ${f.detail}`).join("\n\n");
  // What the band says is what is not dismissed (#261). With every fault
  // dismissed the view is still there, `word` null: the rig is still broken
  // (the header keeps its red), only the band is hidden.
  const shown = faults.filter((f) => !keyDismissed(dismissed, f.key));
  const hidden = faults.filter((f) => !shown.includes(f));
  const keys = faults.map((f) => f.key);
  // Where each fault was read from, for its dismissal (`keepDismissed`).
  const from = Object.fromEntries(faults.map((f) => [f.key, f.from]));
  if (!shown.length) {
    return { word: null, more: 0, title: said(faults), log: null, actions: [], keys, shownKeys: [], from,
      hidden: hidden.map((f) => f.word) };
  }
  const worst = shown[0];
  const log = worst.log || shown.map((f) => f.log).find(Boolean) || (rig.running ? rig.log_dir || null : null);
  const actions = [];
  if (rig.running) {
    actions.push({ op: "restart", name: rig.config_name || null, label: "Restart", primary: true });
    actions.push({ op: "stop", name: rig.config_name || null, label: "Stop", primary: false });
  } else if (worst.start) {
    actions.push({ op: "start", name: worst.start, label: "Start again", primary: true });
  }
  return {
    word: worst.word, more: shown.length - 1,
    title: said(shown) + (log ? `\n\nLog: ${log}` : ""),
    log, actions, keys, shownKeys: shown.map((f) => f.key), from, hidden: hidden.map((f) => f.word),
  };
}

// "Sushi unreachable"'s key (#261): GET /live's failure, which has no `at`
// and whose reason is not steady from poll to poll (elkpy's text for a Sushi
// gone is gRPC's, and the agent's record of an outage keeps its start but
// lets its words follow), so its reason would bring it back on any poll.
// Its identity is the kind of failure, by the answer's status (503 Sushi not
// reachable, 504 not answering in time, anything else failed), and the run:
// the key of the status zone's "Last error (GET /live)" box for the same
// failure (`liveReadKey`), so one × hides both. A dismissal holds for one
// outage of one run, which ends when /live answers again (the fault clears,
// and the key is forgotten), and the next is said again.
export function unreachableKey(live, rig) {
  const status = live && live.status;
  const kind = status === 503 ? "unreachable" : status === 504 ? "timeout" : "failed";
  return JSON.stringify(["failed read", "GET /live", kind, (rig && rig.config_name) || null, (rig && rig.started_at) || null]);
}

// ---------------------------------------------------------------- notices that go by themselves (#189)
// What says something worked leaves after NOTICE_MS: the takes folder
// opened, a whole take stopped, and the one Undo's few words (#209). A
// refusal stays until it is dismissed, so an error is never gone unread.
// Each notice carries `at`, the page's monotonic clock (`performance.now`)
// when it was shown, so a wall clock stepped back cannot hold one; the page
// sets one timer for the soonest due (`nextNoticeIn`) and, when it fires,
// drops what is done and sets it again for the rest.
export const NOTICE_MS = 15000;

// Whether notice `n` (`{ok, at}`) has had its time: only one that worked, and
// only once it has been shown NOTICE_MS.
export function noticeDone(n, now) {
  return !!n && n.ok === true && typeof n.at === "number" && now - n.at >= NOTICE_MS;
}

// How long until the soonest of `notices` (each `{ok, at}`, or null) has had
// its time, in ms and never below 0; null when none of them will go.
export function nextNoticeIn(notices, now) {
  const due = notices.filter((n) => !!n && n.ok === true && typeof n.at === "number")
    .map((n) => Math.max(0, NOTICE_MS - (now - n.at)));
  return due.length ? Math.min(...due) : null;
}

// ---------------------------------------------------------------- rig files (the New rig screen)
// GET /machine/roles, GET /rigs/<rig>/channels, POST /rigs/new, and
// POST /rigs/<rig>/channels/add and /channels/<channel>/input. Every rule
// about what a rig may be is the agent's compiler's (rig.compile_rig_draft):
// what the page says before sending is a hint, drawn from the agent's own
// answers -- the ceiling and each role's widths come from /machine/roles,
// which asked the compiler and the patchbay -- and the agent's refusal,
// shown in place, is the answer.

// The machine file's input roles for the pickers: every role not named as an
// output (the agent reads direction from the name, since the machine file
// does not say), each labelled with its ports.
export function roleChoices(answer) {
  if (!answer) return { inputs: [], problem: null, loading: true, ceiling: null, output: null, machine: null };
  if (!answer.ok) {
    return { inputs: [], problem: `The machine file's roles could not be read: ${answer.reason}`, loading: false,
      ceiling: null, output: null, machine: null };
  }
  const body = answer.body;
  const inputs = (body.roles || []).filter((r) => r.direction !== "output").map((r) => ({
    name: r.name, label: `${r.name} · ${r.ports.join(" + ")}`, ports: r.ports,
    monoToStereo: !!r.mono_to_stereo, widths: r.widths, usedBy: r.used_by || [],
  }));
  return {
    inputs, loading: false, ceiling: body.ceiling || null, output: body.output || null, machine: body.machine || null,
    problem: inputs.length ? null : `${body.machine} has no input roles: add one under roles: (sushi-rig does not edit it).`,
  };
}

// Mono and stereo for a role: each offered where the role allows it, with
// the patchbay's reason where not (a stereo channel on one port needs
// mono_to_stereo; one port into a mono channel, two into a stereo one).
export function widthOptions(choices, role) {
  const found = (choices.inputs || []).find((r) => r.name === role);
  return ["mono", "stereo"].map((width) => {
    if (!found) return { width, ok: false, why: "Choose an input first." };
    const said = found.widths[width] || {};
    return { width, ok: !!said.ok, why: said.ok ? null : said.why || "The agent did not say." };
  });
}

// A channel's name from its role, as the committed rigs name theirs
// (guitar-in plays the guitar channel), unique among `taken`.
export function suggestName(role, taken = []) {
  const base = String(role || "").replace(/-in$/, "").toLowerCase().replace(/[^a-z0-9_-]+/g, "-").replace(/^[-_]+/, "") || "channel";
  if (!taken.includes(base)) return base;
  for (let n = 2; ; n++) if (!taken.includes(`${base}-${n}`)) return `${base}-${n}`;
}

// A fresh channel for the form: the first input no channel uses yet (or the
// first), mono where it can be, named from its role.
export function newChannel(choices, channels = []) {
  const inputs = choices.inputs || [];
  const used = channels.map((c) => c.input);
  const role = (inputs.find((r) => !used.includes(r.name)) || inputs[0] || {}).name || "";
  const widths = widthOptions(choices, role);
  const width = (widths.find((w) => w.ok) || widths[0]).width;
  return { name: role ? suggestName(role, channels.map((c) => c.name)) : "", input: role, width, from: null };
}

// Why a channel's name will not do, as a hint (the agent's compiler decides):
// the naming rule a channel shares with a rig's, and a name used twice.
export function checkChannelName(name, others = []) {
  const n = typeof name === "string" ? name : "";
  if (!n) return "Name the channel: it is the track's name and its stem's file name in a take.";
  if (!NAME_RE.test(n)) return "A channel's name is lowercase letters, digits, '-' and '_', starting with a letter or digit.";
  if (others.includes(n)) return `Another channel is called ${n}.`;
  return null;
}

// What the New rig form offers: whether another channel can be added (and
// the compiler's reason when not), each channel's hint, and Create.
export function newRigView(draft, rolesAnswer, rigsAnswer, health, pending) {
  const choices = roleChoices(rolesAnswer);
  const agentUp = !!(health && health.ok);
  const busy = agentUp ? (health.body.agent || {}).busy || null : null;
  const rigs = rigsAnswer && rigsAnswer.ok ? rigsAnswer.body.rigs : [];
  const max = choices.ceiling ? choices.ceiling.channels : null;
  const count = draft.channels.length;
  let nameProblem = checkRigName(draft.name);
  if (!nameProblem && rigs.includes(draft.name)) nameProblem = `${draft.name} is already a rig in config/rigs/: choose another name.`;
  const channels = draft.channels.map((c, i) => {
    const others = draft.channels.filter((_, j) => j !== i).map((o) => o.name);
    const widths = widthOptions(choices, c.input);
    const width = widths.find((w) => w.width === c.width);
    const problem = checkChannelName(c.name, others) || (!c.input ? "Choose its input." : null)
      || (width && !width.ok ? `${c.width} on ${c.input}: ${width.why}` : null);
    return { problem, widths };
  });
  const blocked = !agentUp ? "The agent is not answering." : busy ? `${busy} is running: creating waits for it.` : null;
  return {
    choices, channels, nameProblem, blocked,
    count, max,
    countText: max === null ? `${count} channel${count === 1 ? "" : "s"}` : `${count} of at most ${max}`,
    add: max !== null && count >= max ? { refused: `No more channels: ${choices.ceiling.why}.` } : { refused: null },
    create: {
      disabled: !!pending || !!blocked || !!nameProblem || count === 0 || channels.some((c) => c.problem),
      label: pending ? "Creating…" : draft.name && !nameProblem ? `Create ${draft.name}` : "Create",
    },
  };
}

// Every channel of every rig of config/rigs, as GET /rigs/<rig>/channels
// gave them (`byRig`: rig -> that answer), one group a rig, each labelled
// `rig / channel`: what "Start from" (Add channel, New rig) and a strip's
// Load… offer (#208). `except`, `{rig, channel}`, is left out: the channel
// a load would go onto.
export function sourceChoices(rigsAnswer, byRig, except = null) {
  const rigs = rigsAnswer && rigsAnswer.ok ? rigsAnswer.body.rigs : [];
  return rigs.map((rig) => {
    const answer = byRig[rig];
    const channels = answer && answer.ok ? answer.body.channels : [];
    return {
      rig, label: answer && !answer.ok ? `${rig} (could not be read)` : rig,
      problem: answer && !answer.ok ? answer.reason : null,
      options: channels.filter((c) => !(except && except.rig === rig && except.channel === c.name)).map((c) => ({
        rig, channel: c.name, value: sourceValue({ rig, channel: c.name }), disabled: false,
        title: `${c.plugins.length} plugin${c.plugins.length === 1 ? "" : "s"}`, label: `${rig} / ${c.name}`,
      })),
    };
  });
}

// A choice's value in a picker, and back: `rig\u0000channel`.
export function sourceValue(from) {
  return from ? `${from.rig}\u0000${from.channel}` : "";
}

export function sourceFrom(value) {
  if (!value) return null;
  const [rig, channel] = value.split("\u0000");
  return { rig, channel };
}

function channelJson(c) {
  const out = { name: c.name, input: c.input, width: c.width };
  if (c.from) out.from = { rig: c.from.rig, channel: c.from.channel };
  return out;
}

export function newRigCall(name, channels) {
  return { path: "/rigs/new", json: { name, channels: channels.map(channelJson) } };
}

export function inputCall(rig, channel, change) {
  return { path: `/rigs/${encodeURIComponent(rig)}/channels/${encodeURIComponent(channel)}/input`, json: change };
}

// A channel one place up or down in its rig's file (#142).
export function moveChannelCall(rig, channel, direction) {
  return { path: `/rigs/${encodeURIComponent(rig)}/channels/${encodeURIComponent(channel)}/move`, json: { direction } };
}

// Whether channel `name` of the file's channels (`filed`, GET
// /rigs/<rig>/channels' order) can go `direction`: not the first up, not
// the last down, nor one the file does not have.
export function canMoveChannel(filed, name, direction) {
  const names = (filed || []).map((c) => c.name);
  const at = names.indexOf(name);
  if (at < 0) return false;
  return direction === "up" ? at > 0 : at < names.length - 1;
}

// What a rig-file answer says: `{ok: true, title, text, commit, offer}` or
// `{ok: false, title, reason, hint}`, the agent's reason as it gave it and,
// for a role the machine file lacks, the lines it says to add. `offer` is
// the lifecycle gesture that plays the change: start or switch to a new
// rig, restart the running one after an edit of its file.
export function rigFileOutcome(op, what, answer) {
  const body = answer.body || {};
  const titles = {
    new: [`Made ${what}`, `Not made: ${what}`],
    add: [`Added ${what}`, `Not added: ${what}`],
    input: [`Changed ${what}`, `${writeFailedWord(answer)}: ${what}`],
    move: [`Moved ${what}`, `Not moved: ${what}`],
    amp: [`Changed ${what}`, `${writeFailedWord(answer)}: ${what}`],
  }[op];
  if (!answer.ok) return { ok: false, title: titles[1], reason: answer.reason, hint: body.machine_hint || null, code: answer.code || null };
  let text, offer = null;
  if (op === "new") {
    text = `Wrote ${body.file}, a new rig with ${(body.channels || []).length} channel${(body.channels || []).length === 1 ? "" : "s"}.`;
    const copied = (body.channels || []).filter((c) => c.from).map((c) => `${c.name} from ${c.from.rig} / ${c.from.channel}`);
    if (copied.length) text += ` Chains copied: ${copied.join(", ")}.`;
    offer = { op: body.offer === "switch" ? "switch" : "start", name: body.rig,
      label: body.offer === "switch" ? `Switch to ${body.rig}` : `Start ${body.rig}` };
    // A new file can move every later rig's Program Change number: said,
    // with the rigs that moved, before and after.
    if (body.programs && body.programs.moved && body.programs.moved.length) {
      return { ok: true, title: titles[0], text, commit: commitText(body.library), offer, file: body.file,
        programs: { note: body.programs.note, rows: body.programs.moved.map((m) => ({ rig: m.rig, from: m.from, to: m.to })) } };
    }
  } else {
    text = `Wrote ${body.file} in place, keeping its comments.`;
    if (body.running && body.offer === "reload") {
      // #142: the rig plays the edit once it is reloaded, live or by a
      // restart, as the agent's diff says (`how_reload`, `why`).
      const how = body.how_reload === "live" ? "live" : "restart";
      const why = (body.why || []).map((r) => r.detail).join("; ");
      text += how === "live" ? ` ${body.rig} keeps playing as it was until it is reloaded: Reload plays it live.`
        : ` ${body.rig} keeps playing as it was until it is reloaded: Reload restarts it${why ? ` (${why})` : ""}.`;
      offer = { op: "reload", name: body.rig, label: "Reload", how, why: body.why || [] };
    } else if (body.running) {
      const why = (body.why || []).map((r) => r.detail).join("; ");
      text += ` ${body.rig} keeps playing as it was until it restarts${why ? ` (${why})` : ""}.`;
      offer = { op: "restart", name: body.rig, label: `Restart ${body.rig} to play it` };
    } else {
      text += ` ${body.rig} is not the running rig: it plays as edited when it is next started or switched to.`;
    }
  }
  return { ok: true, title: titles[0], text, commit: commitText(body.library), offer, file: body.file };
}

// What the rack offers for the running rig's file: its channels as the file
// has them (GET /rigs/<rig>/channels), with each one's input and width.
// Only for a rig of channels; a v1 run has no rig file to edit.
//
// When there is no rig file to edit, `{blocked}` says why and what to do
// instead, so the INPUTS heading is always there: on the rig (2026-11-06) a
// v1 run drew nothing at all, and nothing said why a vocal channel could not
// be added.
export function wiringView(health, channelsAnswer, unsaved) {
  const agentUp = !!(health && health.ok);
  const rig = agentUp ? health.body.rig || {} : {};
  if (!agentUp) return { blocked: "The agent is not answering, so the rig's file cannot be read or edited." };
  if (!rig.running) {
    return { blocked: "No rig is running: start a rig of channels from the picker to add a channel or change an input, or use New rig…" };
  }
  if (!rig.rig) {
    const name = rig.config_name || "The running config";
    return { blocked: `${name} was started from a v1 config by an older sushi-rig, which has no rig file to edit: `
      + "start it from the picker, or make a rig with New rig…" };
  }
  const name = rig.config_name;
  return {
    rig: name,
    problem: channelsAnswer && !channelsAnswer.ok ? `${name}'s channels could not be read: ${channelsAnswer.reason}` : null,
    channels: channelsAnswer && channelsAnswer.ok ? channelsAnswer.body.channels : [],
    file: channelsAnswer && channelsAnswer.ok ? channelsAnswer.body.file : null,
    // A hint, said whether or not there is unsaved work, so it does not
    // come and go as values change (2026-11-06): the agent refuses an edit
    // of the running rig's file while it saw unsaved work, since the
    // restart that plays an edit would drop it.
    unsaved: `An edit plays once ${name} is reloaded from its file, which drops unsaved changes: with any on ${name}, save first.`,
  };
}

// ---------------------------------------------------------------- a channel from another rig (#208)
// A strip's Load…: a channel of any rig of config/rigs (`sourceChoices`)
// loaded onto a channel of the running rig (POST /rig/channels/<c>/load).

// `rig` is the rig the page drew the channel in: the agent refuses the load
// (`changed`) when another is running by then.
// `withAmp` (#246): the source rig's `amp:` comes too, onto a rig with none.
export function channelLoadCall(channel, from, { discard = false, dropMidi = false, withAmp = false } = {}, rig = null) {
  const json = { from: { rig: from.rig, channel: from.channel } };
  if (rig) json.rig = rig;
  if (discard) json.discard = true;
  if (dropMidi) json.drop_midi = true;
  if (withAmp) json.with_amp = true;
  return { path: `/rig/channels/${encodeURIComponent(channel)}/load`, json };
}

// Whether a strip's Load… offers "Load with amp" (#246): the channel chosen
// is of a rig whose file has an `amp:`, and the running rig `rig`'s file has
// none, as GET /rigs/<name>/channels says each (`amp`). Not when either is
// not known.
export function loadWithAmp(byRig, from, rig) {
  if (!from || !rig || from.rig === rig) return false;
  const source = (byRig || {})[from.rig];
  const target = (byRig || {})[rig];
  return !!(source && source.ok && source.body.amp === true && target && target.ok && target.body.amp === false);
}

// What a load said: `{ok, title, text, notes, offer}`, the agent's reason
// as it gave it. A refusal a second tap answers offers it: unsaved work
// (drop it), MIDI mappings the load would orphan (drop them, each named).
// `asked` is what the call already said yes to, kept by a second refusal.
// A load that may have been made (`writeUncertain`) is "Not confirmed: load
// …", as the Load key's title says it (`failedTitle`, #371's review).
export function loadOutcome(channel, from, answer, asked = {}) {
  const body = answer.body || {};
  const name = `${from.rig} / ${from.channel}`;
  if (!answer.ok) {
    const out = { ok: false, title: failedTitle("Not loaded", `${name} onto ${channel}`, answer, "load"), reason: answer.reason,
      notes: [], offer: null };
    if (body.midi_note) out.notes.push(`${body.midi_note}.`);
    if (answer.code === "unsaved") out.offer = { ...asked, label: "Load anyway", discard: true };
    if (answer.code === "midi") {
      const mappings = body.mappings || [];
      out.notes = mappings.map((m) => `${m.control}: ${m.binding} ${m.target}. ${m.why}.`);
      out.offer = { ...asked, label: `Drop ${mappings.length} and load`, dropMidi: true };
    }
    return out;
  }
  const notes = [];
  // A load with amp (#246): the amp the source rig plays through came too.
  if (body.amp_copied) notes.push(`${body.amp_copied.from}'s amp came too: ${modelName(body.amp_copied.model)}.`);
  if (body.amp && body.amp.note) notes.push(`${body.amp.note}.`);
  if (body.width) notes.push(`${body.width}.`);
  for (const f of body.followed || []) notes.push(`MIDI ${f.control} follows its plugin: ${f.from} is now ${f.to}.`);
  for (const d of body.dropped || []) notes.push(`Dropped MIDI ${d.control} (${d.binding} ${d.target}).`);
  if (body.provenance_note) notes.push(`Where the chain came from is not written in the file: ${body.provenance_note}.`);
  if (body.discard && body.discard.note) notes.push(`${body.discard.note}.`);
  // A group move's cut (#400): in the title, which shows, and the notes.
  const cut = switchNotes(body);
  notes.push(...cut.map((n) => `Note: ${n}.`));
  const how = body.how === "live" ? "Played live."
    : `Played by a restart${(body.why || []).length ? ` (${body.why.map((r) => r.detail).join("; ")})` : ""}.`;
  const kept = body.kept_before && body.kept_before.id ? " Revert… goes back." : "";
  return { ok: true, title: `Loaded ${name} onto ${channel}${body.amp_copied ? " with amp" : ""}${noteSuffix(cut)}`, notes, offer: null,
    text: `${how} Wrote ${body.file}; not committed.${kept}` };
}

// ---------------------------------------------------------------- a channel removed (#190)
// A strip's Remove: the channel out of the running rig, its chain and send
// with it (POST /rig/channels/<c>/remove). Asked first ("Remove?"), naming
// what goes; a refusal's second tap drops unsaved work or the MIDI controls
// that name it, and a removal that restarts Sushi asks "Restart?" first.

// `restart: false` until "Restart?" was answered Yes, as the one Undo's.
export function channelRemoveCall(channel, { discard = false, dropMidi = false, restart = false } = {}, rig = null) {
  const json = { restart: !!restart };
  if (rig) json.rig = rig;
  if (discard) json.discard = true;
  if (dropMidi) json.drop_midi = true;
  return { path: `/rig/channels/${encodeURIComponent(channel)}/remove`, json };
}

// The controls of a rig's MIDI map (GET /midi's `assignments.controls`)
// that name `channel`, as rigedit.midi_naming finds them: a parameter or a
// bypass of its plugin, its mute or volume, a blend of it and another.
export function midiNaming(controls, channel) {
  const out = [];
  for (const c of Array.isArray(controls) ? controls : []) {
    if (!c || typeof c !== "object") continue;
    const binding = ["parameter", "bypass", "mute", "volume", "blend"].find((b) => b in c);
    if (!binding) continue;
    const t = c[binding];
    const named = binding === "blend" ? Array.isArray(t) && t.includes(channel)
      : binding === "mute" || binding === "volume" ? t === channel
        : typeof t === "string" && t.split("/")[0] === channel;
    if (named) out.push({ control: c.control, binding, target: t });
  }
  return out;
}

// What goes with channel `c` (the file's: `{name, plugins}`), for the ask:
// `{words, title, midi}`. `words` is on the page ("vocal · 2 plugins ·
// 1 MIDI"), the rest its title. `controls` is null when the map is not known.
export function channelGoes(c, controls) {
  const plugins = (c && c.plugins) || [];
  const midi = midiNaming(controls, c.name);
  const words = [c.name, `${plugins.length} plugin${plugins.length === 1 ? "" : "s"}`, ...(midi.length ? [`${midi.length} MIDI`] : [])].join(" · ");
  const said = midi.map((m) => `${m.control} (${m.binding} ${Array.isArray(m.target) ? m.target.join(", ") : m.target})`);
  const title = `${c.name}, its chain (${plugins.join(", ") || "empty"}) and its send (${c.name}_send)`
    + (midi.length ? `, and MIDI ${said.join(", ")}` : "") + " go.";
  return { words, title, midi };
}

// What a removal said: `{ok, title, text, reason, notes, offer, ask}`. A
// refusal a second tap answers offers it: unsaved work (drop it), MIDI
// controls that name the channel (drop them, each named on the page); a
// removal that restarts Sushi asks (`ask: "restart"`). `asked` is what the
// call already said yes to, kept by the next.
export function removeOutcome(channel, answer, asked = {}) {
  const body = answer.body || {};
  if (!answer.ok) {
    // Written, and the rig not made to play it (`not_switched`): said as
    // that, since the file no longer has the channel. One that may have been
    // made (`writeUncertain`: no answer, a 504) is "Not confirmed: remove
    // vocal", as the Remove key's title says it (#371's review).
    const title = writeUncertain(answer) ? `Not confirmed: remove ${channel}` : body.written ? "Not switched" : "Not removed";
    const out = { ok: false, title, reason: answer.reason, notes: [], offer: null, ask: null };
    if (body.midi_note) out.notes.push(`${body.midi_note}.`);
    if (answer.code === "unsaved") out.offer = { ...asked, label: "Remove anyway", discard: true };
    if (answer.code === "midi") {
      const mappings = body.mappings || [];
      out.notes = mappings.map((m) => `${m.control}: ${m.binding} ${Array.isArray(m.target) ? m.target.join(", ") : m.target}. ${m.why}.`);
      out.midi = mappings.map((m) => m.control).join(", ");
      out.offer = { ...asked, label: `Drop ${mappings.length} and remove`, dropMidi: true };
    }
    if (answer.code === "restarts") {
      out.ask = "restart";
      out.offer = { ...asked, restart: true };
    }
    return out;
  }
  const notes = [];
  for (const d of body.dropped || []) notes.push(`Dropped MIDI ${d.control} (${d.binding} ${Array.isArray(d.target) ? d.target.join(", ") : d.target}).`);
  if (body.discard && body.discard.note) notes.push(`${body.discard.note}.`);
  // `file`: a channel not yet playing, taken out of the file alone.
  const how = body.how === "live" ? "Live." : body.how === "file" ? "Removed from file."
    : `Restarted${(body.why || []).length ? ` (${body.why.map((r) => r.detail).join("; ")})` : ""}.`;
  const kept = body.kept_before && body.kept_before.id ? " Revert… goes back." : "";
  return { ok: true, title: `Removed ${channel}`, notes, offer: null, ask: null,
    text: `${how} Wrote ${body.file}; not committed.${kept}` };
}

// ---------------------------------------------------------------- a reload (#142)
// The running rig's file played as it is now (POST /rig/reload): live where
// the agent's diff can, by restart where it cannot, asked first. Offered
// after a rack edit of the running rig's file, and whenever GET
// /rig/reload says the file differs from what plays ("File changed").

// `restart: false` until "Restart?" was answered Yes, as a removal's.
export function reloadCall({ discard = false, restart = false } = {}, rig = null) {
  const json = { restart: !!restart };
  if (rig) json.rig = rig;
  if (discard) json.discard = true;
  return { path: "/rig/reload", json };
}

// What a reload would do, in a word: "Live", or "Restart?" (asked first).
export function reloadWord(how) {
  return how === "live" ? "Live" : "Restart?";
}

// The reasons a reload restarts, as one line for a title.
function whyText(why) {
  return (why || []).map((r) => r.detail).join("; ");
}

// What GET /rig/reload says, for the status zone and the bar: null while the
// file is what plays, or not known; else `{title, word, how, why, detail,
// problem}`. A file that will not compile says so in its own word, and
// offers no reload (the agent would refuse it).
export function fileChanged(answer) {
  const body = answer && answer.ok ? answer.body : null;
  if (!body || body.changed !== true || !body.rig) return null;
  if (body.problem) {
    return { title: "File changed", word: "Won't load", how: null, why: [], problem: body.problem,
      detail: `${body.file} differs from what ${body.rig} plays, and cannot be reloaded: ${body.problem}` };
  }
  const how = body.how === "live" ? "live" : "restart";
  const why = whyText(body.why);
  return { title: "File changed", word: reloadWord(how), how, why: body.why || [], problem: null,
    detail: `${body.file} differs from what ${body.rig} plays: ` + (how === "live" ? "Reload plays it live."
      : `Reload restarts it${why ? ` (${why})` : ""}.`) + (body.unsaved ? ` ${body.unsaved} unsaved change${body.unsaved === 1 ? "" : "s"}: a reload drops them.` : "") };
}

// What a reload said: `{ok, title, said, text, offer, ask}`. A refusal a
// second tap answers offers it: unsaved work (drop it); a reload that
// restarts Sushi asks (`ask: "restart"`). `asked` is what the call already
// said yes to, kept by the next. A reload that may have been made
// (`writeUncertain`) is "Not confirmed: reload" and the rig (`rig`, when
// known), as the Reload key's title says it (#371's review).
export function reloadOutcome(answer, asked = {}, rig = null) {
  const body = answer.body || {};
  if (!answer.ok) {
    const title = writeUncertain(answer) ? `Not confirmed: reload${rig ? ` ${rig}` : ""}`
      : answer.code === "not_switched" || body.code === "not_switched" ? "Not switched" : "Not reloaded";
    const out = { ok: false, title, said: shortSaid(answer.reason || "", 40, title), text: null, reason: answer.reason,
      notes: [], offer: null, ask: null };
    if (body.midi_note) out.notes.push(`${body.midi_note}.`);
    if (answer.code === "unsaved") out.offer = { ...asked, label: "Reload anyway", discard: true };
    if (answer.code === "restarts") {
      out.ask = "restart";
      out.offer = { ...asked, restart: true };
      out.why = body.why || [];
    }
    return out;
  }
  if (body.how === "unchanged") {
    return { ok: true, title: "Unchanged", said: null, text: `${body.note || "Nothing to reload"}.`, notes: [], offer: null, ask: null };
  }
  const notes = [];
  if (body.discard && body.discard.note) notes.push(`${body.discard.note}.`);
  const live = body.how === "live";
  const why = whyText(body.why);
  // What a live reload did that nothing else shows (the keep buffer's cut
  // at a group move, #400): in `said`, which shows, as well as the notes,
  // which are the hover (#448's review).
  const cut = (body.notes || []).filter((n) => typeof n === "string");
  notes.push(...cut.map((n) => `Note: ${n}.`));
  const said = (live ? "Live" : "Restarted") + (live && cut.length ? ` · Note: ${cut.join("; ")}` : "");
  return { ok: true, title: "Reloaded", said, notes, offer: null, ask: null,
    text: live ? `Played ${body.file} live, with no restart.` : `Restarted to play ${body.file}${why ? ` (${why})` : ""}.` };
}

// ---------------------------------------------------------------- the user guide (#167)
// The agent serves docs/guide/ at /help/ (sushi_rig/guide.py). A Help link
// on each screen opens it, and a feature with a guide of its own links to
// that guide, or to the heading in it: page and anchor as docs/guide/ names
// them (the anchor GitHub gives the heading), which test_guide.py holds to
// the guide as served. `from` is the screen the link is on, so the guide's
// "Back to the rig" comes back to it.

export const HELP = {
  guide: { page: "README", label: "Help" },
  stage: { page: "playing-live", label: "Help" },
  stageRigs: { page: "playing-live", anchor: "switch-to-another-rig", label: "About switching rigs" },
  rigs: { page: "building-a-rig", label: "About rigs" },
  newRig: { page: "building-a-rig", anchor: "make-a-new-rig", label: "Help" },
  record: { page: "recording", label: "About recording" },
  takes: { page: "recording", anchor: "find-your-takes", label: "About takes" },
  save: { page: "saving", label: "About saving" },
  loadChannel: { page: "channel-from-another-rig", label: "Help" },
  amp: { page: "shaping-a-sound", anchor: "set-the-amp", label: "About the amp" },
  pedals: { page: "playing-live", anchor: "pedals", label: "About pedals" },
  setlists: { page: "setlists", label: "About setlists" },
};

// The screens the guide can go back to: the desk, the one screen left (the
// guide's Back still reads an old screen's `from`, from a link kept elsewhere).
const HELP_FROM = { desk: "desk" };

// Where feature `which` of HELP is served, opened from `screen`, and what
// the link says: `{href, label, aria}`. The README is the guide's front
// page, /help/. Unknown features and screens are a mistake to see, not a
// link to guess at: null.
export function helpLink(which, screen) {
  const entry = HELP[which];
  if (!entry) return null;
  const path = entry.page === "README" ? "/help/" : `/help/${encodeURIComponent(entry.page)}`;
  const from = HELP_FROM[screen];
  const href = `${path}${from ? `?from=${from}` : ""}${entry.anchor ? `#${entry.anchor}` : ""}`;
  const aria = entry.label === "Help" ? (entry.page === "README" ? "Help: the user guide" : `Help: ${entry.page.replace(/-/g, " ")}`)
    : `${entry.label}, in the user guide`;
  return { href, label: entry.label, aria };
}

// ---------------------------------------------------------------- the visualiser (#176)
// A screensaver on the laptop: after a while with no pointer, touch or key
// on the page, a MilkDrop visualisation (butterchurn, vendored) fills the
// window and moves with the music. The browser captures an input itself,
// through PipeWire's PulseAudio server (getUserMedia): first the rig's own
// output, "Sushi rig output" (the visualiser tap, vistap.py: Sushi's master
// after its limiter, which the agent starts while the visualiser listens,
// visualiser-tap.js), then the guitar's input. Nothing is added to the
// signal's path, though the capture and the tap do a little work in Sushi's
// cycle (visualiser.js says what that risks, and what watches it).
// screensaver.js is the DOM, visualiser.js the drawing; these are its
// decisions.

export const VISUALISER = {
  // Seconds without input before it starts: 30 since 8 Dec 2026, the owner's
  // (10 before). A browser that kept its own idle time keeps it
  // (`visualiserSettings` reads what was kept first).
  idleDefault: 30,
  idleMin: 3,
  idleMax: 600,
  minWidth: 900,       // CSS px: a phone's stage screen is never covered
  fps: 30,             // a frame at most this often: the GPU is shared with nothing, the CPU with Sushi
  maxPixels: 1280 * 800,  // the drawing buffer at most this big, scaled up to the window
  // The machine file's role the guitar comes in on: patchbay.GUITAR_ROLE,
  // held to it by test_ui_visualiser.py.
  guitarRole: "guitar-in",
  // What the browser names the visualiser tap's source: vistap.SOURCE_LABEL,
  // held to it by test_ui_visualiser.py.
  tapLabel: "Sushi rig output",
  // Each look's time when they come in a random order (#196): somewhere in
  // these seconds, never the same twice running.
  lookMin: 30,
  lookMax: 60,
  // A flash or strobe on a loud attack comes at most this often: never
  // closer than this many seconds, nor this many frames (frames are at least
  // 31.3 ms apart at the 30 fps cap, so 16 are at least 0.5 s), so no second
  // ever holds more than two, under the photosensitivity guidance of three
  // (WCAG 2.3.1). At 14 frames a second could hold three (frames 0, 14, 28).
  // Both, since butterchurn's own clock is its estimate of the frame rate,
  // not the wall.
  flashGap: 0.55,
  flashFrames: 16,
  // Shown while a rig is brought up (#230) for at most this many seconds: a
  // start that hangs is not hidden behind it. A restart's silence is about
  // five seconds; a start that fails says so long before this.
  restartMax: 60,
};

// The idle time a field was given, in whole seconds within the bounds, or
// null for anything that is not a number.
export function visualiserIdle(value) {
  const n = typeof value === "number" ? value : typeof value === "string" && value.trim() !== "" ? Number(value) : NaN;
  if (!Number.isFinite(n)) return null;
  return Math.min(VISUALISER.idleMax, Math.max(VISUALISER.idleMin, Math.round(n)));
}

// The settings kept in this browser (localStorage), from what was kept:
// `{on, idle, idleSet, input: {deviceId, label} | null, channel: 0 | 1 | null,
// look}`, `look` one of `lookChoices()`'s values (random unless one was
// picked). On unless turned off; anything unreadable is the default, never
// a throw. `idleSet`: the idle time was set by hand (Help's Idle time). The
// whole object was always kept, so most browsers hold the old default, 10
// s, as if chosen: one not set by hand is taken as the default now (30 s,
// #333's review), and kept so at the next write.
export const VISUALISER_OLD_IDLE = 10;
export function visualiserSettings(text) {
  const out = { on: true, idle: VISUALISER.idleDefault, idleSet: false, input: null, channel: null, look: "random" };
  let kept = null;
  try { kept = JSON.parse(text); } catch { return out; }
  if (!kept || typeof kept !== "object" || Array.isArray(kept)) return out;
  if (kept.on === false) out.on = false;
  out.idleSet = kept.idleSet === true;
  out.idle = visualiserIdle(kept.idle) ?? out.idle;
  if (!out.idleSet && out.idle === VISUALISER_OLD_IDLE) out.idle = VISUALISER.idleDefault;
  if (kept.input && typeof kept.input.deviceId === "string" && kept.input.deviceId)
    out.input = { deviceId: kept.input.deviceId, label: typeof kept.input.label === "string" ? kept.input.label : "" };
  if (kept.channel === 0 || kept.channel === 1) out.channel = kept.channel;
  out.look = lookChoice(kept.look);
  return out;
}

// Whether /health says a rig is running: the visualiser runs only then.
export function visualiserRigRunning(health) {
  return !!(health && health.ok && health.body && (health.body.rig || {}).running);
}

// The agent's commands (its `busy`) that bring a rig up. A Start (`up`)
// brings one from nothing. The rest can take a rig down and bring it, or
// the next, back (agent.py: each runs a restart or a switch by restart),
// so they bring a rig up only when one was up as they began. With none,
// none of them brings one: a restart or a switch is refused ("nothing to
// restart", `no_rig`), and a revert, or an undo of a file's write, writes
// the file alone, which can take a moment. Every other
// command (a Stop, a setlist's or a rig file's edit, a save, the amp's
// model, the pedals followed) never brings a rig up, and runs with none.
export const VISUALISER_STARTS = ["up"];
export const VISUALISER_RESTARTS = ["restart", "switch", "reload", "amp add", "revert", "undo",
  "song change", "channel load", "channel remove"];

// Whether the agent is bringing a rig up (#230): a command that does so
// runs and no rig is up yet. `wasUp`: whether a rig was up as the command
// began (`visualiserCommand`). That is a restart's or a switch's silence
// between its down and its up, and a Start; not a switch that goes live
// (the rig stays up throughout), a restart refused before anything stopped
// (#324: "Nothing was stopped", the rig up throughout), a Stop (the rig is
// up until the command is done, and then nothing runs), nor any command
// run with no rig. Over the moment the command ends, however it ended: the
// rig back, the previous rig brought back (#324), or the failure, which
// the desk then shows.
export function visualiserRestarting(health, wasUp = false) {
  if (!(health && health.ok && health.body)) return false;
  const busy = (health.body.agent || {}).busy;
  if (typeof busy !== "string" || (health.body.rig || {}).running) return false;
  return VISUALISER_STARTS.includes(busy) || (wasUp === true && VISUALISER_RESTARTS.includes(busy));
}

// The page's account of the agent's command, from one /health answer to
// the next: `{busy, wasUp, running, restarting}`, `prior` the last one
// (null at first). `wasUp` is whether a rig was up at the last answer
// before the command was seen; a page opened during one takes it as not.
// An answer that did not come keeps the last account whole, so one missed
// poll does not close a showing and open another with a fresh ceiling.
export function visualiserCommand(prior, health) {
  const none = { busy: null, wasUp: false, running: false, restarting: false };
  if (!(health && health.ok && health.body)) return prior || none;
  const raw = (health.body.agent || {}).busy;
  const busy = typeof raw === "string" && raw !== "" ? raw : null;
  const running = !!(health.body.rig || {}).running;
  // Only an answer between commands says whether a rig was up as this one
  // began: one read in another command's middle (a Stop's, the rig still up)
  // says nothing of it, so not up (#333's review).
  const wasUp = !busy ? false : prior && prior.busy === busy ? prior.wasUp
    : !!(prior && prior.busy === null && prior.running);
  return { busy, wasUp, running, restarting: visualiserRestarting(health, wasUp) };
}

// Whether it may show for a rig being brought up: `visualiserGate`, but
// for the rig (there is none yet, which is the point) and the microphone
// (it hears nothing then: see screensaver.js).
export function visualiserRestartGate(s) {
  return visualiserGate({ ...s, running: true, permission: null });
}

// Whether a showing for a rig being brought up, begun at `since` (ms), has
// lasted long enough (`VISUALISER.restartMax`) to give the desk back.
export function visualiserRestartOver(since, now) {
  return typeof since === "number" && now - since >= VISUALISER.restartMax * 1000;
}

// A WebGL renderer's name that is software: drawing in it takes the CPU,
// which Sushi needs. Measured 2026-11-18 in Chromium on SwiftShader: 1.6 cores
// of four at 640 by 360, 30 frames a second (tool/spikes/visualiser_audio/).
export function softwareRenderer(name) {
  return typeof name === "string" && /swiftshader|llvmpipe|softpipe|software|basic render/i.test(name);
}

// Whether the visualiser may start now, and if not, why, in words for the
// settings line: `{ok, why}`. `why` is null only when ok. The order is what
// the player can do least about first.
export function visualiserGate(s) {
  const no = (why) => ({ ok: false, why });
  if (!s.on) return no("Off.");
  if (s.stopped) return no(s.stopped);
  if (s.reducedMotion) return no("Off while the system asks for reduced motion.");
  if (!s.secure || !s.media)
    return no("Only on the rig's own laptop, at http://localhost: a browser elsewhere cannot hear the rig.");
  if (s.webgl === false) return no("This browser has no WebGL 2, which the visualiser draws with.");
  if (softwareRenderer(s.renderer))
    return no(`This browser draws WebGL in software (${s.renderer}), which would take the CPU Sushi needs.`);
  if (s.permission === "denied")
    return no("The browser was told not to let this page hear its inputs: allow the microphone for this page in the browser's site settings.");
  if (!(s.width >= VISUALISER.minWidth)) return no(`Only in a window at least ${VISUALISER.minWidth} px wide.`);
  if (!s.running) return no("Starts only while a rig is running.");
  return { ok: true, why: null };
}

// Whether the rig's xruns rose while the visualiser listened: `base` is the
// page's count when the capture was opened, `seen` the latest, each
// `{count, run}` (app.js's, from pw-top; `run` is the rig run they count
// for). The reason to stop, in words for the line; "rebase" when `base`
// cannot be compared (none yet, or another run); null when nothing rose.
// Any rise counts, whatever its cause: the capture stream is in Sushi's
// cycle, and a glitch while it is there is not worth a second.
// `tapped`: it was listening to the rig's output, whose tap is let go with
// the capture. The agent stops it then unless another page holds it, which
// this page cannot know when it says so.
export function visualiserTripped(base, seen, tapped = false) {
  if (!seen || typeof seen.count !== "number") return null;
  if (!base || typeof base.count !== "number" || base.run !== seen.run) return "rebase";
  if (seen.count <= base.count) return null;
  return `Stopped: the rig glitched while the visualiser was listening (xruns went from ${base.count} to ${seen.count}). `
    + (tapped ? "Its tap on the rig's output was let go with it: the agent stops that now, unless another page is listening to it. " : "")
    + "It stays off until this page is reloaded or Visualiser is switched off and on again in Help.";
}

// Whether to ask the agent for the rig's output before choosing an input:
// unless an input was chosen here by hand, and it is not that one (by its
// name, or the name the agent last gave it, `offered`).
export function visualiserWantsTap(settings, offered = null) {
  const input = settings && settings.input;
  return !input || input.label === VISUALISER.tapLabel || (!!offered && input.label === offered);
}

// Whether `idle` seconds have passed since the last input at `last` (ms).
export function idleDue(last, now, idle) {
  return now - last >= idle * 1000;
}

// Whether a frame is due at `now`, the last having been drawn at `last` (ms),
// at most `fps` a second. A small allowance, so a 60 Hz display's frames at
// 16.7 ms land on every other one rather than drifting.
export function frameDue(last, now, fps = VISUALISER.fps) {
  return last == null || now - last >= 1000 / fps - 2;
}

// The drawing buffer for a window of `width` by `height` CSS px: the window
// itself, or scaled down to `maxPixels`, whole pixels, never under 1.
export function drawSize(width, height, maxPixels = VISUALISER.maxPixels) {
  const w = Math.max(1, Math.round(width)), h = Math.max(1, Math.round(height));
  const scale = Math.min(1, Math.sqrt(maxPixels / (w * h)));
  return { width: Math.max(1, Math.floor(w * scale)), height: Math.max(1, Math.floor(h * scale)) };
}

// Where the guitar is, from GET /machine/roles's roles: the device as the
// browser names it and which of the two channels the browser is given.
// `{device, channel, port}`, or null. The browser's capture is stereo, and
// PipeWire hands it a multichannel input's first two channels in order
// (measured 2026-11-18 on PipeWire 1.0.5: AUX0 left, AUX1 right), so AUX0
// or FL is 0, AUX1 or FR is 1; any other is null, both channels heard.
export function guitarInput(roles) {
  const role = Array.isArray(roles) ? roles.find((r) => r && r.name === VISUALISER.guitarRole) : null;
  const port = role && Array.isArray(role.ports) && typeof role.ports[0] === "string" ? role.ports[0] : null;
  const at = port ? port.lastIndexOf(":") : -1;
  if (at <= 0) return null;
  const name = port.slice(at + 1).replace(/^(capture|input)_/, "").toUpperCase();
  const channel = name === "AUX0" || name === "FL" ? 0 : name === "AUX1" || name === "FR" ? 1 : null;
  return { device: port.slice(0, at), channel, port };
}

// Which input to listen to, from the browser's inputs (enumerateDevices'
// `audioinput`s: `{deviceId, label}`), the one chosen here before
// (`settings.input`, `settings.channel`), the guitar's (`guitarInput`) and
// the rig's output (`output`, POST /visualiser/tap's `source`: `{node,
// label}`, null when the agent did not start one): `{deviceId, label,
// channel, how}`. A choice made here wins while that input is there; then
// the rig's output, by the name the browser lists it under, both channels;
// then the guitar's device by name (its label, or its label
// with more after a space, as PipeWire's "Audient iD14 Multichannel" is the
// JACK client "Audient iD14"; never a "Monitor of"); then the browser's
// default, both channels. `how` says which, for the settings line.
export function pickInput(devices, settings, guitar, output = null) {
  const inputs = (devices || []).filter((d) => d && typeof d.deviceId === "string" && d.deviceId);
  const kept = settings && settings.input ? inputs.find((d) => d.deviceId === settings.input.deviceId) : null;
  if (kept) {
    // The rig's output chosen by hand is still the rig's output: said as
    // that, and its lease kept (review of PR #200: it was given back at once).
    const tapped = kept.label === VISUALISER.tapLabel || (output && output.label && kept.label === output.label);
    return { deviceId: kept.deviceId, label: kept.label || settings.input.label, channel: settings.channel ?? null, how: tapped ? "output" : "chosen" };
  }
  if (output && typeof output.label === "string" && output.label) {
    const tap = inputs.find((d) => d.label === output.label);
    if (tap) return { deviceId: tap.deviceId, label: tap.label, channel: null, how: "output" };
  }
  if (guitar && guitar.device) {
    const named = inputs.find((d) => typeof d.label === "string" && !/^monitor of /i.test(d.label)
      && (d.label === guitar.device || d.label.startsWith(`${guitar.device} `)));
    if (named) return { deviceId: named.deviceId, label: named.label, channel: guitar.channel, how: "guitar" };
  }
  const first = inputs.find((d) => d.deviceId === "default") || inputs[0] || null;
  return { deviceId: first ? first.deviceId : null, label: first ? first.label : "", channel: null, how: "default" };
}

// How an input is said on the settings line.
export function inputWords(pick) {
  if (!pick || !pick.deviceId) return "no input yet";
  const label = pick.label || (pick.deviceId === "default" ? "the browser's default input" : "an input");
  const side = pick.channel === 0 ? ", left channel" : pick.channel === 1 ? ", right channel" : "";
  const how = pick.how === "output" ? " (the rig's output: the master, after its limiter)"
    : pick.how === "guitar" ? ` (the machine file's ${VISUALISER.guitarRole})` : pick.how === "default" ? " (the browser's choice)" : "";
  return `${label}${side}${how}`;
}

// Whether a pointer move is a move: the same place again is not (a browser
// may send one when what is under a still pointer changes, as the
// visualiser appearing does).
export function pointerMoved(before, now) {
  return !before || before.x !== now.x || before.y !== now.y;
}

// ---------------------------------------------------------------- the visualiser's looks (#196)
// What the visualiser shows: butterchurn's looks (visualiser-presets.js, all
// written for the rig) and the page's own equaliser looks (visualiser-eq.js,
// drawn from the capture's spectrum). Named here, not there, since the
// settings line offers them before either file is loaded; the tests hold
// the two files to these names. `mono`: black and white, or one colour.

export const VISUALISER_LOOKS = [
  { name: "Embers", kind: "milkdrop", mono: false },
  { name: "Tide", kind: "milkdrop", mono: false },
  { name: "Bloom", kind: "milkdrop", mono: false },
  { name: "Tunnel", kind: "milkdrop", mono: true },
  { name: "Shutter", kind: "milkdrop", mono: true },
  { name: "Smoke", kind: "milkdrop", mono: true },
  { name: "Mirror", kind: "milkdrop", mono: true },
  { name: "Storm", kind: "milkdrop", mono: true },
  { name: "Eclipse", kind: "milkdrop", mono: true },
  { name: "Bars", kind: "eq", mono: false },
  { name: "Curve", kind: "eq", mono: false },
  { name: "Aurora", kind: "eq", mono: false },
  { name: "Mono bars", kind: "eq", mono: true },
];

// The Look choice on the settings line: three random selections, then each
// look by name, which holds it. `{value, text}`.
export function lookChoices() {
  return [
    { value: "random", text: "random" },
    { value: "random-mono", text: "random, monochrome" },
    { value: "random-eq", text: "random, equalisers" },
    ...VISUALISER_LOOKS.map((l) => ({ value: l.name, text: l.name })),
  ];
}

// A kept choice, or "random" for anything that is not one.
export function lookChoice(value) {
  return lookChoices().some((c) => c.value === value) ? value : "random";
}

// The looks a choice draws from, by name: one, for a look held by name.
export function lookPool(choice) {
  const c = lookChoice(choice);
  if (c === "random") return VISUALISER_LOOKS.map((l) => l.name);
  if (c === "random-mono") return VISUALISER_LOOKS.filter((l) => l.mono).map((l) => l.name);
  if (c === "random-eq") return VISUALISER_LOOKS.filter((l) => l.kind === "eq").map((l) => l.name);
  return [c];
}

// A random number generator from a seed (mulberry32): the same seed, the
// same numbers, so the order and the variations can be tested. Each call
// gives a number in [0, 1).
export function seededRandom(seed) {
  let s = (Math.floor(Number(seed)) >>> 0) || 0x9e3779b9;
  return () => {
    s = (s + 0x6d2b79f5) >>> 0;
    let t = s;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// The next look from `pool`, never `current` while there is another.
export function nextLook(pool, current, rng) {
  const names = Array.isArray(pool) ? pool : [];
  const others = names.filter((n) => n !== current);
  const from = others.length ? others : names;
  if (!from.length) return null;
  return from[Math.min(from.length - 1, Math.floor(rng() * from.length))];
}

// How long a look is shown, in seconds, a tenth at most: between
// VISUALISER.lookMin and lookMax.
export function lookSeconds(rng) {
  const s = VISUALISER.lookMin + rng() * (VISUALISER.lookMax - VISUALISER.lookMin);
  return Math.min(VISUALISER.lookMax, Math.round(s * 10) / 10);
}

// A look's variation each time it comes on: for each `[low, high]` of its
// `bounds` (its colour and motion, as each look declares them), a value
// within them. `{}` for none.
export function lookVariation(bounds, rng) {
  const out = {};
  for (const [key, range] of Object.entries(bounds || {})) {
    const [lo, hi] = range;
    out[key] = Math.min(hi, Math.max(lo, Math.round((lo + rng() * (hi - lo)) * 1e4) / 1e4));
  }
  return out;
}

// ---------------------------------------------------------------- the equaliser looks (#196)
// Bars, Curve, Aurora and Mono bars, drawn from the capture's spectrum
// (two AnalyserNodes on it). Read on a log frequency axis with a fixed width
// per octave: eight octaves, from 46.875 Hz (12 kHz / 256) to 12 kHz, each
// with a colour of its own, the same in every look, so where a colour is and
// how bright it is says what range is sounding. No number or label is drawn.

export const VISUALISER_EQ = {
  low: 12000 / 256,  // 46.875 Hz: below the low E (82 Hz) and drop tunings
  high: 12000,
  octaves: 8,
  // Below `split` the long FFT (8192 points: 5.9 Hz a bin at 48 kHz, 171 ms
  // a window), for the low bands' resolution; from it up the short one (4096
  // points: 85 ms), so a pick attack shows in a frame or two.
  split: 750,
  longFft: 8192,
  shortFft: 4096,
  span: 54,      // dB from the top of the display to its foot
  // The foot never below this (dB, a band's power), however low the top:
  // mains hum at -60 dBFS peak, with its second and third harmonics, read at
  // most -74 dB in a band (measured in Chromium at 50 and 60 Hz), and with
  // the foot at the top's floor less the span (-104) it lit half the
  // display in silence (PR #201's review). Hum at -50 dBFS peak (-64) shows.
  bottom: -70,
  floor: -40,    // the top never falls below this (dB): a quiet input reads over at least 30 dB
  topFall: 3,    // dB a second the top falls back after the loudest band
  attack: 0.015, // seconds: a level rises at once
  release: 0.5,  // and falls back over about this (PR #201: 0.2 swung choked staccato bright to dark)
  hold: 0.8,     // seconds a peak cap waits
  capFall: 0.4,  // then falls, display heights a second
  glowRise: 1.2, // Aurora's lingering glow: seconds to build on a sustained level
  glowFall: 2.5, // and to fade
  // The equaliser canvas is drawn at this fraction of the drawing buffer's
  // width and height, and scaled up by CSS: its lines and bars lose little,
  // and it is drawn in a quarter of the time (PR #201: Curve took 15 ms a
  // frame in software at full size).
  scale: 0.5,
  // If the median of its last frames took longer than this (ms), the
  // equaliser looks draw at `slowFps`, not VISUALISER.fps.
  slowFrameMs: 10,
  slowFps: 15,
};

// The equaliser canvas's size for a drawing buffer of `width` by `height`.
export function eqDrawSize(width, height) {
  const s = VISUALISER_EQ.scale;
  return { width: Math.max(1, Math.round(width * s)), height: Math.max(1, Math.round(height * s)) };
}

// The frame rate the equaliser looks draw at, from how long their recent
// frames took (ms): the usual, or half of it if the median is over
// VISUALISER_EQ.slowFrameMs. Fewer than ten frames: the usual.
export function eqFps(times) {
  const E = VISUALISER_EQ;
  const t = (Array.isArray(times) ? times : []).filter(Number.isFinite).slice().sort((a, b) => a - b);
  if (t.length < 10) return VISUALISER.fps;
  return t[Math.floor(t.length / 2)] > E.slowFrameMs ? E.slowFps : VISUALISER.fps;
}

// Each octave's colour, from the bottom: what it is called on the help page,
// and what sounds there on a guitar. The same in Bars, Curve and Aurora.
export const EQ_COLOURS = [
  { name: "deep red", rgb: [178, 0, 46], range: "the lowest notes: the low E and drop tunings, boom and thump" },
  { name: "red", rgb: [255, 48, 24], range: "the low strings' fundamentals" },
  { name: "orange", rgb: [255, 134, 0], range: "low-mids, mud, and the high strings' open notes" },
  { name: "yellow", rgb: [246, 220, 0], range: "boxiness, and notes high up the neck" },
  { name: "green", rgb: [56, 214, 74], range: "the mids: honk and nasal tones" },
  { name: "cyan", rgb: [0, 206, 224], range: "upper mids: bite, where a guitar cuts through a band" },
  { name: "blue", rgb: [46, 104, 255], range: "presence: pick attack and edge, where fizz starts" },
  { name: "violet", rgb: [168, 72, 255], range: "fizz, hiss and air" },
];

// Where `freq` (Hz) sits across the display, 0 at its left to 1 at its
// right, each octave the same width; held to the ends.
export function eqX(freq) {
  const E = VISUALISER_EQ;
  if (!(freq > 0)) return 0;
  return Math.min(1, Math.max(0, Math.log2(freq / E.low) / E.octaves));
}

// Which octave `freq` is in, 0 (deep red) to 7 (violet); held to the ends.
export function eqOctave(freq) {
  return Math.min(VISUALISER_EQ.octaves - 1, Math.floor(eqX(freq) * VISUALISER_EQ.octaves));
}

// The display's bands for a context at `sampleRate`, `perOctave` to an
// octave (6 for Bars: two to a third-octave), from the bottom: each
// `{lo, hi, centre, octave, x0, x1, fft, bins}`, `fft` "long" or "short",
// and `bins` its FFT's bins as `[index, weight]`: the share of that bin's
// width inside the band, so the bands share out every bin's power once.
export function eqBands(sampleRate, perOctave) {
  const E = VISUALISER_EQ;
  const n = E.octaves * perOctave;
  const bands = [];
  for (let i = 0; i < n; i += 1) {
    const lo = E.low * 2 ** (i / perOctave), hi = E.low * 2 ** ((i + 1) / perOctave);
    const fft = hi <= E.split * (1 + 1e-9) ? "long" : "short";
    const df = sampleRate / (fft === "long" ? E.longFft : E.shortFft);
    const bins = [];
    for (let k = Math.floor(lo / df + 0.5); k <= Math.floor(hi / df + 0.5); k += 1) {
      const overlap = Math.min(hi, (k + 0.5) * df) - Math.max(lo, (k - 0.5) * df);
      if (overlap > 0) bins.push([k, overlap / df]);
    }
    bands.push({ lo, hi, centre: Math.sqrt(lo * hi), octave: Math.floor(i / perOctave), x0: i / n, x1: (i + 1) / n, fft, bins });
  }
  return bands;
}

// A band's level in dB from its FFT's (AnalyserNode.getFloatFrequencyData,
// dB a bin): the power of its bins, weighted, summed. -200 for none.
export function eqBandDb(db, band) {
  let power = 0;
  for (const [k, w] of band.bins) {
    const v = db[k];
    if (Number.isFinite(v)) power += w * 10 ** (v / 10);
  }
  return power > 0 ? Math.max(-200, 10 * Math.log10(power)) : -200;
}

// The top of the display (dB): up at once to the loudest band, back down
// slowly, never under VISUALISER_EQ.floor, so a quiet input still reads.
export function eqTop(top, loudest, dt) {
  const E = VISUALISER_EQ;
  const fallen = (Number.isFinite(top) ? top : E.floor) - E.topFall * Math.max(0, dt);
  return Math.max(E.floor, Number.isFinite(loudest) ? Math.max(loudest, fallen) : fallen);
}

// A band's height on the display, 0 to 1, from its dB and the top: the
// foot is the span below the top, but never under VISUALISER_EQ.bottom, so
// hum and the input's own noise stay dark.
export function eqLevel(db, top) {
  const E = VISUALISER_EQ;
  const foot = Math.max(top - E.span, E.bottom);
  return Math.min(1, Math.max(0, (db - foot) / Math.max(1, top - foot)));
}

// A level after `dt` seconds moving to `target`: quickly up, slower down.
export function eqSmooth(prev, target, dt, attack = VISUALISER_EQ.attack, release = VISUALISER_EQ.release) {
  const p = Number.isFinite(prev) ? prev : 0;
  const tau = target > p ? attack : release;
  return target + (p - target) * Math.exp(-Math.max(0, dt) / tau);
}

// A peak cap `{value, held}` after `dt` seconds with the bar at `level`: up
// with it at once, held a while, then falling back slowly, never under it.
export function eqPeak(peak, level, dt) {
  const E = VISUALISER_EQ;
  const p = peak && Number.isFinite(peak.value) ? peak : { value: 0, held: 0 };
  if (level >= p.value) return { value: level, held: 0 };
  const held = p.held + Math.max(0, dt);
  const value = held > E.hold ? Math.max(level, p.value - E.capFall * Math.max(0, dt)) : p.value;
  return { value, held };
}

// Aurora's lingering glow after `dt` seconds with the band at `level`: it
// builds only on a level that stays, and fades slowly, so a short note
// barely shows in it and a build-up (mud) does.
export function eqGlow(prev, level, dt) {
  const E = VISUALISER_EQ;
  const p = Number.isFinite(prev) ? prev : 0;
  const tau = level > p ? E.glowRise : E.glowFall;
  return level + (p - level) * Math.exp(-Math.max(0, dt) / tau);
}

// ---------------------------------------------------------------- where a phone opens it (#181)

// The rack's "Agent on …" line: where a phone opens the page when the agent
// listens on the network, and that it is this machine's alone when it does
// not. `listen` is /health's `agent.listen` ({host, port, network, urls});
// null, from an agent older than #181 or none answering, keeps the line as
// it was. `here` is the page's own location.host. Returns `{text, urls,
// after}`: app.js draws `text`, each of `urls` ({url, label}) as a link with
// its interface, then `after`.
export function agentLine(listen, here) {
  // A few words on the page (#209); what they mean is the `title`.
  const same = "Phone and laptop see the same rig.";
  if (!listen || typeof listen !== "object") return { text: `Agent on ${here}`, urls: [], after: "", title: same };
  if (!listen.network) {
    return { text: "This machine only", urls: [], after: "",
      title: `Agent on ${here}, for this machine only: a phone cannot reach it. For one, start the agent with sushi-rig agent --phone.` };
  }
  const urls = (Array.isArray(listen.urls) ? listen.urls : []).filter((u) => u && typeof u.url === "string")
    .map((u) => ({ url: u.url, label: [u.kind, u.interface].filter(Boolean).join(", ") }));
  if (!urls.length) {
    return { text: "No network", urls: [], after: "",
      title: `Agent on ${here}, open to the network, but this machine has no network address: join Wi-Fi or the phone's hotspot.` };
  }
  return { text: "Phone:", urls, after: "",
    title: `Agent on ${here}. On a phone on the same network, open one of these. ${same} No password: anyone on the network can change it.` };
}

// The address to open on a phone, in the desk's Help (PHONEURL): the old
// rack's "Agent on …" line (`agentLine`) as the desk says it. `{word, urls,
// title}`: each URL to open, `{url, label}` (its interface, for its title),
// or, where there is none, a word or two ("Localhost only", "No network",
// "Not said" for an agent too old to say), the detail in `title`.
export function deskPhone(listen, here) {
  const line = agentLine(listen, here);
  const word = line.urls.length ? null
    : line.text === "This machine only" ? "Localhost only" : line.text === "No network" ? "No network" : "Not said";
  const title = word === "Not said"
    ? `The agent did not say where it listens: this page is on ${here}. ${line.title}` : line.title;
  return { word, urls: line.urls, title };
}

// ---------------------------------------------------------------- pedals (#192)
// Assigning a device control (a footswitch, the expression pedal) to a target
// on the rack: an effect's on/off (`bypass`), a channel's on/off (`mute`) or
// volume, a blend of two channels (#222, below), an effect's parameter. What a control may take is GET /midi's
// `takes` (rigfile.takes on the agent); whether the target names anything the
// rig has is the compiler's, said when POST /rig/midi/assign refuses. Nothing
// here is a learn: the board is never asked what it sends.

// How long a control's light stays on after a message from it is seen, and
// how recent a message must be to light it on the first sight of it.
export const PEDAL_LIT_MS = 1500;
const PEDAL_LIT_AGO = 1.5;

// A control's name as the board's own label: "c" is C, "pedal" stays.
export function pedalName(control) {
  return typeof control === "string" && control.length === 1 ? control.toUpperCase() : String(control);
}

// A target as the summary says it.
export function pedalSaid(binding, target) {
  if (binding === "bypass") return `${target} on/off`;
  if (binding === "mute") return `${target} on/off`;
  if (binding === "volume") return `${target} volume`;
  if (binding === "parameter") return String(target);
  if (binding === "blend") return Array.isArray(target) ? `blend ${target[0]} → ${target[1]}` : "a blend";
  return "nothing";
}

function sameTarget(a, b) {
  return JSON.stringify(a) === JSON.stringify(b);
}

// GET /midi's answer as the rack uses it: the device the running rig's map is
// for (its `controller`, else the machine's one device with a type), its
// controls, and the assignments as `{control, binding, target}`. `choose`
// lists the typed devices when the map names none and there are several:
// the page asks which (`chosen`, the player's pick, else the first) and
// sends it with the assignment (`ask`), as the agent would otherwise ask.
export function pedalBoard(answer, chosen = null) {
  if (!answer || !answer.ok) return { ok: false, problem: answer ? answer.reason : null, controller: null, choose: [], ask: false, controls: [], assignments: [] };
  const body = answer.body || {};
  const controllers = Array.isArray(body.controllers) ? body.controllers : [];
  const map = body.assignments || null;
  const typed = controllers.filter((c) => c.type);
  const ask = !(map && map.controller) && typed.length > 1;
  const named = map && map.controller ? map.controller : typed.length === 1 ? typed[0].name
    : ask ? (typed.some((c) => c.name === chosen) ? chosen : typed[0].name) : null;
  const device = controllers.find((c) => c.name === named) || null;
  // The file's lines on a switch with a job (#266, GET /midi's `ignored`):
  // not used, since the job wins on every rig, so not an assignment here.
  // PEDALS says "Not used" and offers to drop them.
  const ignored = Array.isArray(body.ignored) ? body.ignored.filter((i) => i && typeof i.control === "string") : [];
  const assignments = [];
  for (const entry of (map && map.controls) || []) {
    const binding = Object.keys(PEDAL_WORDS).find((k) => k in entry);
    if (binding && !ignored.some((i) => i.control === entry.control)) {
      // A blend's cuffs (#222), as the file writes them: `blendCuffs` reads them.
      assignments.push({ control: entry.control, binding, target: entry[binding], ...(binding === "blend" && entry.fades ? { fades: entry.fades } : {}) });
    }
  }
  return {
    ok: true, rig: body.rig || null, problem: body.machine_problem || body.rig_problem || null,
    controller: device ? device.name : null, mapController: map ? map.controller || null : null,
    choose: ask ? typed.map((c) => c.name) : [], ask,
    controls: device ? device.controls.map((c) => ({ name: c.name, kind: c.kind, takes: c.takes || [], job: c.job || null,
      range: Array.isArray(c.range) && c.range.length === 2 ? c.range : null })) : [],
    assignments, ignored, machine: body.machine || null,
    // The running rig's Sushi mappings are behind its file (#210): only a
    // restart loads them, so the Pedals section offers it.
    behindRestart: !!(body.behind && body.behind.restart),
    // Only the ranges moved (a Save that moved a level, #210's review).
    behindRanges: !!(body.behind && body.behind.ranges && !body.behind.unconfirmed),
    // A blend still on Sushi's old straight line (#267): the rig was
    // compiled before the agent served blends, and plays it until restarted.
    behindCurve: !!(body.behind && body.behind.curve && !body.behind.unconfirmed),
  };
}

// What the Pedals section says when the file's mappings wait for a restart
// (#210, GET /midi's `behind`), with its offer; null when they do not. A few
// words and a one-word offer (#209); the rest is the `title`.
export function pedalBehind(board) {
  if (!board.ok || !board.behindRestart || !board.rig) return null;
  const offer = { op: "restart", name: board.rig, label: "Restart" };
  if (board.behindCurve) {
    return { text: "New blend curve",
      title: `The blend plays its old straight-line fade until ${board.rig} restarts, which brings the equal-power crossfade.`, offer };
  }
  if (board.behindRanges) {
    return { text: "Ranges changed", title: `Pedal ranges changed: they apply when ${board.rig} restarts.`, offer };
  }
  return { text: "Not playing yet",
    title: `This file's pedal mappings are not playing yet: Sushi loads them when ${board.rig} restarts.`, offer };
}

const PEDAL_WORDS = { bypass: true, mute: true, volume: true, parameter: true, blend: true };

// A switch's job (#224, the machine file's `job`), in a word or two: it does
// it on every rig (#266). `previous-rig` is an older machine file's A.
const JOB_WORDS = { next: "Next", "mute-all": "Mute all", keep: "Keep that", "previous-rig": "Previous" };
const JOB_TITLES = {
  next: "Next: on to the next rig in config/rigs/, and from the last round to the first.",
  "mute-all": "Mute all: the master out to the monitors muted, or unmuted, on each press. Takes keep recording every channel.",
  keep: "Keep that: the last minute or so you played, saved as a take named like any other. Off unless the machine file's recorder: keep turns it on.",
  "previous-rig": "Previous: back one rig in config/rigs/, stopping at the first (an older machine file's job).",
};

export function jobWord(job) {
  return JOB_WORDS[job] || String(job);
}

// The control on a target, or null.
export function pedalOn(board, binding, target) {
  const found = board.assignments.find((a) => a.binding === binding && sameTarget(a.target, target));
  return found ? found.control : null;
}

// What a control does on this rig, or null.
export function pedalUse(board, control) {
  return board.assignments.find((a) => a.control === control) || null;
}

// What a switch takes (rigfile.TAKES's switch), for showing a switch with a
// job, which takes nothing (#266), in the selects it would otherwise be in.
const SWITCH_TAKES = ["bypass", "mute"];

// Why a switch with a job is not offered, for its option's `title` (#266).
export function jobReason(board, control) {
  const name = pedalName(control.name);
  const file = board.machine || "the machine file";
  return `${name} is ${jobWord(control.job)} on every rig: its job is ${file}'s, and a job always wins over a rig's pedal map. Give it another job, or none, in ${file} to assign it here.`;
}

// The choices for a target: none, then each control that can take its
// binding, each saying what it does now when it does something else. A
// switch with a job (#224: C's Next, D's Mute all) is shown, disabled, as
// "C · Next" with the reason in its title: the job wins on every rig (#266).
export function pedalOptions(board, binding, target) {
  const options = [{ value: "", label: "none" }];
  for (const c of board.controls) {
    if (c.job && c.kind === "switch" && SWITCH_TAKES.includes(binding)) {
      options.push({ value: c.name, label: `${pedalName(c.name)} · ${jobWord(c.job)}`, disabled: true, title: jobReason(board, c) });
      continue;
    }
    if (!c.takes.includes(binding)) continue;
    const use = pedalUse(board, c.name);
    const elsewhere = use && !(use.binding === binding && sameTarget(use.target, target));
    const label = elsewhere ? `${pedalName(c.name)} (now ${pedalSaid(use.binding, use.target)})` : pedalName(c.name);
    options.push({ value: c.name, label });
  }
  return options;
}

// The parameters of a unit a pedal may sweep, in its panel's order and by
// its labels: every control of one parameter that Sushi lets be set, the
// advanced ones after. Not a profile's control of several parameters (a
// pedal drives one), nor one the profile hides (a plugin's own BYPASS).
export function pedalParameters(panel) {
  if (!panel) return [];
  return [...primaryControls(panel), ...(panel.advanced || [])]
    .filter((c) => c.kind !== "mix" && !c.readOnly && !c.missing && typeof c.name === "string")
    .map((c) => ({ value: c.name, label: c.label && c.label !== c.name ? `${c.label} (${c.name})` : c.name }));
}

// Whether a binding can be offered at all on this board.
export function pedalTakes(board, binding) {
  return board.controls.some((c) => c.takes.includes(binding));
}

// The request for an assignment, or for taking a control off (`control`
// with no binding). `controller` only when the page had to ask which.
export function pedalCall(control, binding, target, controller = null) {
  const json = binding ? { control, [binding]: target } : { control, none: true };
  if (controller) json.controller = controller;
  return { path: "/rig/midi/assign", json };
}

// What choosing `control` (or "" for none) for a target does: the call to
// make, and the confirm to ask first when the control is in use elsewhere
// (it moves, and the confirm names where from). A target losing another
// control is not asked about: choosing for it is choosing instead of that
// one. Null when nothing changes.
export function pedalChoice(board, binding, target, control, controller = null) {
  const now = pedalOn(board, binding, target);
  if ((control || null) === now) return null;
  if (!control) return { call: pedalCall(now, null, null), confirm: null, what: `${pedalName(now)} off ${pedalSaid(binding, target)}` };
  const use = pedalUse(board, control);
  const said = pedalSaid(binding, target);
  const confirm = use ? `${pedalName(control)} is on ${pedalSaid(use.binding, use.target)}. Move it to ${said}?` : null;
  return { call: pedalCall(control, binding, target, controller), confirm, what: `${pedalName(control)}: ${said}`,
    moveLabel: use ? `Move ${pedalName(control)}` : null };
}

// ---------------------------------------------------------------- a blend (#222)
// One expression control fading between two channels: its heel is the first
// channel alone, its toe the second alone (rigfile.compile_midi's `blend`).
// A channel strip's panel has a Blend row where the rig has two or more
// playing channels: the other channel (never the master) and the control.
// Seen from either side: each strip of the two shows the same blend.

// The blend `channel` is in, from either side, or null: its control and
// target, the other channel, and whether this one is the heel.
export function pedalBlend(board, channel) {
  const found = board.assignments.find((a) => a.binding === "blend" && Array.isArray(a.target) && a.target.includes(channel));
  if (!found) return null;
  const [heel, toe] = found.target;
  return { control: found.control, target: [heel, toe], heel, toe, other: heel === channel ? toe : heel, heelHere: heel === channel };
}

// What else drives a channel's volume on this rig, besides `except`: the
// control and how ("volume", or the blend), for the "(has Volume)" hint.
// The compiler refuses two drivers of one volume (midi.md "One driver per
// channel"); the page only says so ahead, and lets the agent refuse.
export function volumeDriver(board, channel, except = null) {
  const found = board.assignments.find((a) => a.control !== except
    && ((a.binding === "volume" && a.target === channel) || (a.binding === "blend" && Array.isArray(a.target) && a.target.includes(channel))));
  return found ? { control: found.control, binding: found.binding, target: found.target } : null;
}

// Whether a strip offers the row: a control that takes a blend, and two or
// more playing channels, this one among them (the master is never one).
export function blendOffered(board, channel, playing) {
  const channels = (playing || []).filter((c) => c !== MASTER);
  return pedalTakes(board, "blend") && channel !== MASTER && channels.includes(channel) && channels.length >= 2;
}

// The heel and toe in words, for a title.
export function blendSaid(heel, toe) {
  return `${heel} alone at the heel, ${toe} alone at the toe`;
}

// The row as the panel draws it: the other channel's choices (each playing
// channel but this one and the master; "choose" first while none is picked
// and there are several), the control's (none, then each that takes a
// blend), what each shows now, the Swap when a blend is on, and the row's
// title. `draft` is what was picked before both were: `{other, control}`.
export function blendRow(board, channel, playing, draft = null) {
  const now = pedalBlend(board, channel);
  const others = (playing || []).filter((c) => c !== channel && c !== MASTER);
  const other = now ? now.other : draft && others.includes(draft.other) ? draft.other : others.length === 1 ? others[0] : "";
  const control = now ? now.control : (draft && draft.control) || "";
  // A blend's other channel the rig does not play yet (in the file, not
  // reloaded) is still offered, so the row shows what the file says.
  const absent = now && !others.includes(now.other) ? now.other : null;
  const withOptions = [
    ...(other ? [] : [{ value: "", label: "choose", title: `Choose the channel to blend ${channel} with` }]),
    ...others.map((c) => {
      const driver = volumeDriver(board, c, now ? now.control : null);
      return { value: c, label: c, title: driver ? `${drivenWords(c, driver)} A channel's volume has one driver: blending ${c} with another control is refused, and with ${pedalName(driver.control)} moves it.`
        : `Blend ${channel} with ${c}` };
    }),
    ...(absent ? [{ value: absent, label: absent, title: `${absent} (not playing): the file blends it, and the rig plays it once reloaded.` }] : []),
  ];
  const own = volumeDriver(board, channel, now ? now.control : null);
  const title = (now
    ? `${pedalName(now.control)} blends ${now.heel} and ${now.toe}: ${blendSaid(now.heel, now.toe)}. Swap turns it round.`
    : `Blend ${channel} with another channel on one expression control: ${blendSaid(channel, other || "the other")}.`)
    + (own ? ` ${drivenWords(channel, own)} A channel's volume has one driver.` : "");
  return {
    other, control, now, title, withOptions,
    controlOptions: pedalOptions(board, "blend", now ? now.target : [channel, other]),
    swap: now ? { label: "Swap", title: `Swap heel and toe: ${blendSaid(now.toe, now.heel)}` } : null,
  };
}

// A channel's volume driver in a few words, for a title: "(has Volume)" for
// a pedal on its volume, "(already driven)" for a blend, as the refusal
// says it (`pedalRefusedWords`).
function drivenWords(channel, driver) {
  return `${channel} (${driver.binding === "volume" ? "has Volume" : "already driven"}): ${pedalName(driver.control)} is on ${pedalSaid(driver.binding, driver.target)}.`;
}

// What choosing in the row does: the call, or null when there is nothing to
// send yet (one of the two still to pick) or nothing changes. A new blend
// is this channel at the heel and the other at the toe; a blend already on
// keeps this channel where it is when the other or the control changes, so
// a control changed is the same target and the one it had comes off it.
// `control` "" takes the blend's control off.
export function blendChoice(board, channel, other, control, controller = null) {
  const now = pedalBlend(board, channel);
  if (!control) {
    return now ? { call: pedalCall(now.control, null, null), confirm: null, what: `${pedalName(now.control)} off ${pedalSaid("blend", now.target)}` } : null;
  }
  if (!other || other === channel || other === MASTER) return null;
  const target = now && !now.heelHere ? [other, channel] : [channel, other];
  if (now && now.control === control && sameTarget(now.target, target)) return null;
  return { call: pedalCall(control, "blend", target, controller), confirm: null, what: `${pedalName(control)}: ${pedalSaid("blend", target)}` };
}

// Swap: the same control on the same two channels, heel and toe the other
// way. Null with no blend on this channel.
export function blendSwap(board, channel, controller = null) {
  const now = pedalBlend(board, channel);
  if (!now) return null;
  const target = [now.toe, now.heel];
  return { call: pedalCall(now.control, "blend", target, controller), confirm: null, what: `${pedalName(now.control)}: ${pedalSaid("blend", target)}` };
}

// ---------------------------------------------------------------- a blend's cuffs (#222)
// Each blended channel fades over its own span of the pedal's travel, its
// two cuffs, in whole percent: 0 the pedal's heel, 100 its toe
// (midi_listener.blend_db). The heel channel is full before its span and
// silent after it; the toe channel silent before its own and full after.
// [0, 100] for both is the even crossfade, which the file writes as no
// `fades` at all. The cuffs sit on the blended channel's own volume fader,
// whose track is then the pedal's travel, heel at the left.

export const BLEND_FADE = [0, 100];

function isFade(f) {
  return Array.isArray(f) && f.length === 2 && f.every((v) => Number.isInteger(v) && v >= 0 && v <= 100) && f[0] < f[1];
}

function sameFade(a, b) {
  return !!a && !!b && a[0] === b[0] && a[1] === b[1];
}

// The pedal's position on its travel, in percent (0 at its `range`'s heel,
// 100 at its toe, clamped as the listener clamps it), from /health's last
// value of it (`pedalLights`); null when it has not been heard.
export function pedalTravel(value, range = null) {
  if (!isNumber(value)) return null;
  const [heel, toe] = Array.isArray(range) && range.length === 2 && range[1] > range[0] ? range : [0, 127];
  return clampTo(((value - heel) / (toe - heel)) * 100, 0, 100);
}

// The blend `channel` is in, with its cuffs: `fade` this channel's span,
// `fades` both channels' by name, `even` whether both are the whole travel,
// `pedal` where the pedal is now (`pedalTravel`, from `lights`), and the
// fader's `title`. Null when the channel is in no blend.
export function blendCuffs(board, channel, lights = null) {
  const now = pedalBlend(board, channel);
  if (!now) return null;
  const found = board.assignments.find((a) => a.binding === "blend" && a.control === now.control);
  const file = found && found.fades && typeof found.fades === "object" ? found.fades : {};
  const fadeOf = (c) => (isFade(file[c]) ? [file[c][0], file[c][1]] : [...BLEND_FADE]);
  const fades = { [now.heel]: fadeOf(now.heel), [now.toe]: fadeOf(now.toe) };
  const fade = fades[channel];
  const control = board.controls.find((c) => c.name === now.control);
  const seen = lights && lights[now.control] ? lights[now.control].value : null;
  const way = now.heelHere ? "out" : "in";
  return {
    ...now, channel, fade, fades, way,
    even: sameFade(fades[now.heel], BLEND_FADE) && sameFade(fades[now.toe], BLEND_FADE),
    pedal: pedalTravel(seen, control ? control.range : null),
    title: `Driven by ${pedalName(now.control)}, a blend: drag the cuffs to set where ${channel} fades ${way} `
      + `(${fade[0]}% to ${fade[1]}% of the pedal's travel, heel at the left).`,
  };
}

// A cuff's own words: its label, and its `title` with where it is.
export function cuffSaid(cuffs, which, fade = null) {
  const at = (fade || cuffs.fade)[which];
  const end = which === 0 ? "start" : "end";
  return { label: `${cuffs.channel} fade ${end}`, text: `${at}%`,
    title: `Where ${cuffs.channel}'s fade ${cuffs.way} ${which === 0 ? "starts" : "ends"}: ${at}% of the pedal's travel. Drag, or the arrow keys.` };
}

// `fade` with its cuff `which` (0 the start, 1 the end) moved to `pct`:
// whole percent, 0 to 100, and never onto or past the other cuff.
export function cuffMoved(fade, which, pct) {
  if (!isNumber(pct)) return [...fade];
  const v = Math.round(pct);
  return which === 0 ? [clampTo(v, 0, fade[1] - 1), fade[1]] : [fade[0], clampTo(v, fade[0] + 1, 100)];
}

// Which cuff a press on `pressed` drags, once it has moved `dx` pixels on a
// track `width` wide: the one pressed, unless the two are closer than a
// cuff's grab width (`CUFF_GRAB_PX`), where the first move decides, the
// start leftwards and the end rightwards, so a pair stacked at [99, 100]
// can be pulled apart (the end, drawn on top, could not move). Null while
// that is still to decide.
export const CUFF_GRAB_PX = 28;
export function cuffPick(fade, pressed, dx, width, grab = CUFF_GRAB_PX) {
  const apart = isNumber(width) && width > 0 ? ((fade[1] - fade[0]) * width) / 100 : Infinity;
  if (apart >= grab) return pressed;
  if (!dx) return null;
  return dx < 0 ? 0 : 1;
}

// A key on a cuff: the arrows move it 1%, Page Up and Down 10%, Home and
// End to as far as it goes. Null for any other key.
export function cuffKey(fade, which, key) {
  const steps = { ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1, PageDown: -10, PageUp: 10 };
  if (key in steps) return cuffMoved(fade, which, fade[which] + steps[key]);
  if (key === "Home") return cuffMoved(fade, which, 0);
  if (key === "End") return cuffMoved(fade, which, 100);
  return null;
}

// The call setting `channel`'s cuffs to `fade`: the blend as it is, with
// both channels' fades (the other's as it was). Null when nothing changes.
export function cuffCall(board, channel, fade, controller = null) {
  const cuffs = blendCuffs(board, channel);
  if (!cuffs || !isFade(fade) || sameFade(cuffs.fade, fade)) return null;
  const call = pedalCall(cuffs.control, "blend", cuffs.target, controller);
  call.json.fades = { ...cuffs.fades, [channel]: [...fade] };
  return { call, confirm: null, what: `${pedalName(cuffs.control)}: ${channel} fades ${cuffs.way} ${fade[0]}–${fade[1]}%` };
}

// Where the two lanes meet, in a line: both heard where they overlap,
// neither in a gap. The heel channel is heard below its fade's end, the
// toe channel above its fade's start.
export function blendNote(fades, heel, toe) {
  const heelEnd = fades[heel][1], toeStart = fades[toe][0];
  if (toeStart < heelEnd) return `Both play between ${toeStart}% and ${heelEnd}%.`;
  if (toeStart > heelEnd) return `A gap: neither plays between ${heelEnd}% and ${toeStart}%.`;
  return `No overlap: ${heel} hands over to ${toe} at ${heelEnd}%.`;
}

// The Blend row's Even: both channels back to the whole travel, one call;
// `disabled` when they are already even. Its title says where the two
// meet now (`blendNote`). Null with no blend on this channel.
export function blendEven(board, channel, controller = null) {
  const cuffs = blendCuffs(board, channel);
  if (!cuffs) return null;
  const note = blendNote(cuffs.fades, cuffs.heel, cuffs.toe);
  const call = pedalCall(cuffs.control, "blend", cuffs.target, controller);
  call.json.fades = { [cuffs.heel]: [...BLEND_FADE], [cuffs.toe]: [...BLEND_FADE] };
  return {
    label: "Even", disabled: cuffs.even,
    title: `${note} ${cuffs.even ? "Even already: each fades over the whole travel." : "Even: each fades over the whole travel again."} Drag the cuffs on ${cuffs.heel}'s and ${cuffs.toe}'s volume to change it.`,
    choice: cuffs.even ? null : { call, confirm: null, what: `${pedalName(cuffs.control)}: ${cuffs.heel} and ${cuffs.toe} fade evenly` },
  };
}

// A refusal of an assignment in a few words, beside "Not assigned", for the
// refusals a blend meets most: a second driver of a channel's volume (the
// channel, "vocal already driven"). Null for the rest, which their title says.
export function pedalRefusedWords(reason) {
  const m = typeof reason === "string" ? /both drive (.+?)'s volume/.exec(reason) : null;
  return m ? `${m[1]} already driven` : null;
}

// The device's state as the page says it, from /health's `agent.midi.feeds`
// for its controller: listening, not connected (absent), waiting (the rig's
// map needs it and it is not plugged in), or what else the agent says.
export function pedalDeviceState(health, controller) {
  const midi = health && health.ok ? ((health.body.agent || {}).midi || null) : null;
  if (!midi) return { state: "unknown", text: "not known: the agent did not answer" };
  const feed = (midi.feeds || []).find((f) => f.controller === controller);
  if (!feed) {
    if (midi.state === "off") return { state: "off", text: `not listened to: ${midi.reason || "no rig is up"}` };
    return { state: midi.state || "unknown", text: midi.problem || "not listened to on this rig" };
  }
  // Listening, and not linked to Sushi's own MIDI input though the rig's map
  // needs it (#210): what Sushi maps (a volume, a sweep, a blend) does not
  // hear the pedal, briefly while a rig comes up, or until the reason (`link`,
  // the title) is put right. A pedal Sushi maps nothing of needs no link.
  if (feed.state === "listening") {
    return feed.linked_to_sushi === false && feed.link_wanted !== false
      ? { state: "listening", text: "listening, not linked", link: feed.link || null }
      : { state: "listening", text: "listening" };
  }
  if (feed.state === "absent") return { state: "absent", text: "not connected" };
  if (feed.state === "waiting") return { state: "waiting", text: "waiting", title: "Waiting: this rig needs it, and it is not plugged in" };
  if (feed.state === "opening") return { state: "opening", text: "opening its port" };
  return { state: feed.state || "unknown", text: feed.problem || feed.state || "not known" };
}

// The lights: a control is lit for PEDAL_LIT_MS after its count is seen to
// change, or on the first sight of one heard within PEDAL_LIT_AGO seconds.
// `held` is the last call's answer ({control: {count, until}}), `now` ms.
// Counted, not timed by the agent's clock, so a phone's clock does not matter.
export function pedalLights(held, health, controller, now) {
  const midi = health && health.ok ? ((health.body.agent || {}).midi || null) : null;
  const seen = midi && midi.seen && controller ? midi.seen[controller] || {} : {};
  const out = {};
  for (const [control, s] of Object.entries(seen)) {
    const before = held ? held[control] : undefined;
    let until = before ? before.until : 0;
    if (before ? s.count !== before.count : s.ago <= PEDAL_LIT_AGO) until = now + PEDAL_LIT_MS;
    out[control] = { count: s.count, value: s.value, until };
  }
  return out;
}

// The summary: each control of the device in its order, what it does on this
// rig, and its light and, for the pedal, its value. A switch with a job
// (#224) does its job on every rig (#266), marked `fixed` ("every rig").
// Where the rig file still has a line on it (GET /midi's `ignored`), the row
// has `stale`, said on a line of its own under the row so that it is not
// read as the job not being used: "Old line" (the line and why in its
// `title`) and `drop`, the line taken out as taking a control off is
// (`pedalCall` with no binding), Undo-able and behind the lock.
export function pedalSummary(board, lights, now) {
  return board.controls.map((c) => {
    const use = pedalUse(board, c.name);
    const light = lights ? lights[c.name] : null;
    const job = c.job || null;
    const ignored = (board.ignored || []).find((i) => i.control === c.name) || null;
    const does = job ? jobWord(job) : use ? pedalSaid(use.binding, use.target) : "nothing on this rig";
    const blend = !job && use && use.binding === "blend" && Array.isArray(use.target) ? use.target : null;
    const title = job
      ? `${pedalName(c.name)}: ${JOB_TITLES[job] || jobWord(job)} On every rig: its job is ${board.machine || "the machine file"}'s, which is where it changes.`
      : blend ? `${pedalName(c.name)}: ${does}: ${blendSaid(blend[0], blend[1])}.` : null;
    // The line as the agent wrote it out (GET /midi's `said`).
    const line = ignored ? (typeof ignored.said === "string" ? ignored.said : `{control: ${ignored.control}}`) : null;
    const stale = ignored ? {
      text: "Old line",
      title: `Not used: ${board.rig || "this rig"}'s file says ${line}, and ${pedalName(c.name)} is ${jobWord(job || ignored.job)} on every rig. Drop takes the line out of the file (Undo puts it back).`,
      drop: { call: pedalCall(c.name, null, null), what: `${pedalName(c.name)}'s old line`, label: "Drop",
        title: `Drop ${line} from ${board.rig || "the rig"}'s file` },
    } : null;
    return { control: c.name, name: pedalName(c.name), does, assigned: !job && !!use, job: !!job, fixed: !!job,
      stale, title,
      lit: !!light && light.until > now, value: c.kind === "expression" && light ? light.value : null,
      heard: !!light };
  });
}

// What an assignment said, for the box under the summary.
export function pedalOutcome(what, answer) {
  const body = answer.body || {};
  if (!answer.ok) {
    // One that may have been made (no answer, a 504, a 502 `not_held`):
    // not confirmed, as a control's change is (#366's review).
    return { ok: false, title: `${writeUncertain(answer) ? "Not confirmed" : "Not assigned"}: ${what}`, reason: answer.reason,
      code: answer.code || null,
      controllers: Array.isArray(body.controllers) ? body.controllers : null };
  }
  const change = body.change || {};
  if (body.how === "unchanged") {
    return { ok: true, title: `Nothing to change: ${what}`, text: `${body.file} already says so: nothing was written.`,
      commit: commitText(body.library), offer: null, file: body.file };
  }
  let text = `Wrote ${body.file} in place, keeping its comments.`;
  const blendTo = change.binding === "blend" && Array.isArray(change.target) ? change.target : null;
  const blendFrom = change.moved && change.moved.from && Array.isArray(change.moved.from.blend) ? change.moved.from.blend : null;
  if (change.swapped && blendTo) text += ` Heel and toe swapped: ${blendSaid(blendTo[0], blendTo[1])}.`;
  // A blend to another blend by the same control (a new "with"): not "came off".
  if (blendTo && blendFrom) text += ` ${pedalName(change.control)} now blends ${blendTo[0]} and ${blendTo[1]}, not ${blendFrom[0]} and ${blendFrom[1]}.`;
  else if (change.moved) text += ` ${pedalName(change.control)} came off ${change.moved.said}.`;
  for (const r of change.replaced || []) text += ` ${pedalName(r.control)} came off it${r.fades ? ", and its cuffs were dropped" : ""}.`;
  if (change.controller_set) text += ` The rig's map is now written for ${change.controller}.`;
  let offer = null;
  if (body.how === "live") text += " It plays now.";
  else {
    const why = (body.why || []).map((r) => r.detail).join("; ");
    text += ` It plays when ${body.rig} restarts${why ? ` (${why})` : ""}; until then the pedals do what they did.`;
    offer = { op: "restart", name: body.rig, label: `Restart ${body.rig} to play it` };
  }
  return { ok: true, title: `Assigned ${what}`, text, commit: commitText(body.library), offer, file: body.file };
}

// ---------------------------------------------------------------- one Undo (#209)
// One button, on the rack and the stage, that steps back the newest change
// of any kind: GET /undo says what it would do (`next`), POST /undo does
// it. The history is the agent's (history.py), shared by every page and
// kept until the agent restarts, so a reload keeps it.
export const UNDO_CALL = { path: "/undo", json: {} };
// Whether this page's writes in flight hold GET /undo back (the review of
// #357): each is waited for, as the read would be stale until it lands,
// but only for `waitMs` from when it was sent (`starts`, ms, as `now`). One
// that hangs (a POST stuck on a dead phone connection, a long switch) no
// longer keeps the Undo key stale for as long as the agent takes.
export function writesHoldUndo(starts, now, waitMs) {
  return (starts || []).some((at) => isNumber(at) && now - at < waitMs);
}
// A press, for the step the button showed (`next`, GET /undo's): its `seq`,
// so a step another page or a later change put on top is refused
// (`changed`), not undone in its place. `restart: false` until "Restart?"
// was answered Yes, so a switch back that would restart Sushi is asked
// about first; `discard` once "Drop changes?" was.
export function undoCall(next, { discard = false, restart = false } = {}) {
  const json = { restart: !!restart };
  if (next && Number.isInteger(next.seq)) json.seq = next.seq;
  if (discard) json.discard = true;
  return { path: UNDO_CALL.path, json };
}
// What the lock holds is what the old lock held of the change itself:
// the rig's structure (a move, an add, a remove), the amp's model (it
// restarts the amp), a pedal's assignment, and what switches the rig back
// (a revert's, a channel load's or a channel removal's Undo: the rig's
// structure, as a load and a removal are; an amp added's, #246, which
// restarts the rig without it; a reload's, #142, which switches the rig back,
// and a channel move's, which the lock holds as it holds the move), and a
// setlist's edits (#224: made, its songs saved, renamed, deleted), which sit
// behind the lock, the playing setlist's above all.
// A knob, a fader and a bypass are let through, as they are locked, and so
// are the rack's file edits that are not behind the lock (a channel, an
// input, a save, a delete).
const UNDO_STRUCTURAL = ["move", "add", "remove", "amp_model"];
const UNDO_LOCKED_ACTS = ["pedal", "load", "revert", "remove_channel", "add_amp", "reload", "move_channel",
  "setlist_new", "setlist_songs", "setlist_rename", "setlist_delete"];

// The button: `{disabled, title, cant}`. `answer` is GET /undo's (request's
// shape); `locked` is Play.
export function undoButton(answer, { locked = false, pending = false } = {}) {
  if (pending) return { disabled: true, title: "Undoing…", cant: false };
  if (!answer || !answer.ok) return { disabled: true, title: "Undo unknown", cant: false };
  const next = answer.body.next;
  if (!next) return { disabled: true, title: "Nothing to undo", cant: false };
  const live = next.kind === "live";
  if (locked && (live ? UNDO_STRUCTURAL.includes(next.op) : UNDO_LOCKED_ACTS.includes(next.act))) {
    return { disabled: true, title: `Locked: ${next.label}`, cant: false };
  }
  if (next.can === false) return { disabled: false, title: `Can't undo: ${next.why || next.label}`, cant: true };
  return { disabled: false, title: `Undo ${next.label}`, cant: false };
}

// What a press said, in a few words: `{ok, text, title, offer}`; the whole
// reason, when there is one, is the `title`, for a hover.
export function undoOutcome(answer) {
  const body = answer.body || {};
  if (answer.ok) {
    const restart = body.how === "restart";
    // An Undo that switched the rig back live and moved a channel's group
    // (#400): its cut in the text, which shows, and the title (#462's review).
    const cut = switchNotes(body);
    const title = [body.reason, ...cut.map((n) => `Note: ${n}.`)].filter(Boolean).join(" ") || null;
    return { ok: true, text: restart ? `${body.said} · restart` : `${body.said}${noteSuffix(cut)}`, title,
      offer: restart && body.rig ? { op: "restart", name: body.rig } : null, ask: null };
  }
  const refused = (text) => ({ ok: false, text, title: answer.reason, offer: null, ask: null });
  // Held, not refused (#235's review): the page asks, and presses again.
  // `panel`: a rig an older sushi-rig started with the retired panel, whose
  // changes the agent cannot see; undoing with discard restarts it without.
  if (answer.code === "unsaved" || answer.code === "panel") return { ...refused("Drop changes?"), ask: "drop" };
  if (answer.code === "restarts") return { ...refused("Restart?"), ask: "restart" };
  // Which step was dropped, on the page, not only in the title a phone
  // cannot show.
  if (answer.code === "cant_undo") {
    const label = body.skipped && body.skipped.label;
    return refused(label ? `Can't undo: ${label}` : "Can't undo");
  }
  if (answer.code === "nothing_to_undo") return refused("Nothing to undo");
  if (answer.code === "changed") return refused("Changed: press again");
  if (answer.code === "busy") return refused("Busy");
  if (answer.status === 0) return refused("Agent not answering");
  if (answer.status === 502 || answer.status === 503) return refused("Sushi not answering");
  if (answer.status === 504) return refused("Timed out");
  return refused(`Not undone: ${shortSaid(answer.reason || "")}`);
}

// A refusal in a few words, for the page (#209): what comes before its
// first colon, semicolon, bracket or full stop, cut at a word under about
// forty characters. A leading "error: " or "nothing was written: " is passed over, and so
// is a leading `heading` (the title it is shown under, which the agent's
// words often begin with: "Not switched to x: ..."): what is wrong is what
// follows. The whole of it goes in the element's `title`.
export function shortSaid(text, max = 40, heading = null) {
  if (typeof text !== "string" || !text) return "";
  let rest = text;
  if (typeof heading === "string" && heading && rest.toLowerCase().startsWith(`${heading.toLowerCase()}: `)) {
    rest = rest.slice(heading.length + 2);
  }
  rest = rest.replace(/^error: /i, "").replace(/^nothing (?:was|is) (?:written|changed|started): /i, "");
  let cut = (rest || text).split(/: |; | \(|\. /)[0].trim();
  if (cut.length > max) cut = `${cut.slice(0, max).replace(/\s+\S*$/, "")}…`;
  return cut;
}

// ---------------------------------------------------------------- the activity zone (#245)
// The top of each screen is three zones: the rig's status (read only), the
// activity (what happened and what waits for an answer), and the controls
// (the master, the Lock, the links). The activity is decided here; app.js
// gathers what each region has to say (`items`, the results standing; `asks`,
// the questions open). The desk's message line says the results
// (`deskMessage`) and Messages lists them (`deskMessageRows`); the questions
// are only tracked (`activitySeen`).
//
// An item is `{id, ok, title, said, detail, channel, ...}`: `id` stays the
// same while it is the same result, so it keeps its place and its time. An
// ask is `{key, q, channel, ...}`. When each was first seen is the page's
// (`activitySeen`), a counter that only grows, so the newest is the one seen
// last, never a clock that can step back.

// How many past results the "+n" list keeps.
export const ACTIVITY_KEEP = 20;

const newestFirst = (a, b) => (b.n ?? 0) - (a.n ?? 0);

// What is kept of a result once it has gone (dismissed, expired, replaced):
// its words, for the "+n" list, and never its buttons.
export function activitySnap(item) {
  return { id: item.id, ok: item.ok !== false, title: item.title, said: item.said || null, detail: item.detail || null,
    channel: item.channel || null, elsewhere: !!item.elsewhere };
}

// The results and questions seen at this draw, against those of the last:
// each new one is numbered (`counter` on) and timed (`now`, wall clock, for
// the time shown), one seen before keeps its number and time (`times`, which
// outlives a result's absence, so one drawn only on the rack is not new
// again on coming back to it). Returns `{seen, times, gone, counter}`:
// `gone`, the results seen last time and not now, newest first, as kept.
export function activitySeen(before, items, asks, now, counter, times = new Map()) {
  const seen = { items: new Map(), asks: new Map() };
  const kept = new Map(times);
  let n = counter;
  for (const item of items) {
    const t = kept.get(item.id) || { n: ++n, at: now };
    // Moved to the end, so what is still seen is the last to be let go.
    kept.delete(item.id);
    kept.set(item.id, t);
    seen.items.set(item.id, { ...t, snap: activitySnap(item) });
  }
  // A question asked again is a new question: its time is its own.
  for (const ask of asks) {
    const was = before && before.asks.get(ask.key);
    seen.asks.set(ask.key, was || { n: ++n, at: now });
  }
  const gone = [];
  for (const [id, was] of before ? before.items : []) {
    if (!seen.items.has(id)) gone.push({ ...was.snap, n: was.n, at: was.at });
  }
  // The times kept are bounded: the longest unseen go first, never one seen now.
  for (const id of [...kept.keys()]) {
    if (kept.size <= 200) break;
    if (!seen.items.has(id)) kept.delete(id);
  }
  return { seen, times: kept, gone: gone.sort(newestFirst), counter: n };
}

// The past, with `gone` put in front, one entry an id, ACTIVITY_KEEP at most.
export function activityRemember(history, gone) {
  const out = [];
  const ids = new Set();
  for (const h of [...gone, ...history]) {
    if (ids.has(h.id)) continue;
    ids.add(h.id);
    out.push(h);
  }
  return out.sort(newestFirst).slice(0, ACTIVITY_KEEP);
}

// What is running, in a word or two, or null: this page's lifecycle command
// (as the picker said it, `rigPicker`'s busy), the agent's own (another
// page's, a pedal's), then this page's other writes in flight.
export function activityBusy({ pending = null, agentBusy = null, saving = false, undoing = false, amp = null,
  ampAdd = false, loading = false, removing = false, writing = false, assigning = false, deleting = false,
  reloading = false } = {}) {
  if (pending) return `${VERBS[pending.op]} ${pending.name || "the rig"}…`;
  if (agentBusy) return `${agentBusy} is running`;
  if (undoing) return "Undoing…";
  if (saving) return "Saving…";
  if (amp) return `Loading ${modelName(amp)}…`;
  if (ampAdd) return "Adding amp…";
  if (loading) return typeof loading === "string" ? `Loading onto ${loading}…` : "Loading…";
  if (removing) return typeof removing === "string" ? `Removing ${removing}…` : "Removing…";
  if (writing) return "Writing…";
  if (assigning) return "Assigning…";
  if (deleting) return "Deleting…";
  if (reloading) return "Reloading…";
  return null;
}
// Changes made elsewhere (#242's pushes): the log (GET /live/log) does not
// say who made a change, so the page says "elsewhere" of a change it did
// not make itself. Each of its own writes' answers carries the entry the
// agent logged for it (`answerEntry`), kept by its signature (`logSignature`);
// a new entry in the log of the kinds below whose signature is not one of
// those was made by another page, a pedal or the CLI. Knob, fader and
// bypass moves are left out: a pedal makes them by the dozen.
export const ELSEWHERE_OPS = ["rig", "save", "add", "remove", "move", "undo", "amp_model"];

export function logSignature(entry) {
  if (!entry || typeof entry.op !== "string") return null;
  return `${entry.op}|${entry.at}|${JSON.stringify(entry.args ?? null)}`;
}

// The log entries a write's answer carries: `logged`, every entry the
// request made (the agent adds it where the answer does not carry them
// already: an Undo's, #245's review), and the one inline or under `entry`.
export function answerEntries(body) {
  const out = [];
  if (body && typeof body === "object" && Array.isArray(body.logged)) {
    for (const e of body.logged) if (e && typeof e.op === "string") out.push({ op: e.op, at: e.at, args: e.args });
  }
  const one = answerEntry(body);
  if (one) out.push(one);
  return out;
}

// The log entry a write's answer carries: inline (a live change's, an undo's)
// or under `entry` (a switch's, a save's, a revert's), or null.
export function answerEntry(body) {
  if (!body || typeof body !== "object") return null;
  if (body.entry && typeof body.entry === "object" && typeof body.entry.op === "string") return body.entry;
  if (typeof body.op === "string" && "at" in body && "args" in body) return { op: body.op, at: body.at, args: body.args };
  return null;
}

// The log entries new since `seen` (`{agent, next}`, the agent's start and
// the number of the next entry to judge), of the kinds above, whose
// signature is not in `mine`. The first log seen, and the first of an agent
// started again, are where the page starts from, not news. An agent's start
// not known (`agent` null) is no sign of another agent: only a known start
// that differs from the last known one is. Returns `{seen, found}`.
export function elsewhereSeen(seen, log, mine, agent = null) {
  if (!log || !Array.isArray(log.log)) return { seen, found: [] };
  const first = isNumber(log.first) ? log.first : 0;
  const end = first + log.log.length;
  const known = agent ?? (seen ? seen.agent : null);
  const another = !!seen && agent !== null && seen.agent !== null && agent !== seen.agent;
  if (!seen || another || end < seen.next) return { seen: { agent: known, next: end }, found: [] };
  const found = [];
  for (let i = Math.max(seen.next, first); i < end; i++) {
    const entry = log.log[i - first];
    if (entry && ELSEWHERE_OPS.includes(entry.op) && !(mine && mine.has(logSignature(entry)))) found.push({ index: i, entry });
  }
  return { seen: { agent: known, next: end }, found };
}

// What a change made elsewhere is said as: `{title, detail, channel}`, the
// title a word (the UI's rule, #209), the rest its `detail`, for a hover.
export function elsewhereSaid(entry) {
  const a = (entry && entry.args) || {};
  const said = (title, detail, channel = null) => ({ title, detail, channel });
  switch (entry && entry.op) {
    case "rig": return said("Switched", `Switched to ${a.rig}`);
    case "save": return said("Saved", `Saved ${a.rig || a.file || "the rig"}`);
    case "add": return said("Added", `Added ${a.name}`, a.track || null);
    case "remove": return said("Removed", `Removed ${a.processor}`);
    case "move": return said("Moved", `Moved ${a.processor} ${a.direction}`);
    case "undo": return said("Undone", `Undone: ${a.of}`);
    case "amp_model": return said("Amp", `Amp model: ${modelName(a.model)}`);
    default: return said("Changed", entry && entry.op ? `Changed: ${entry.op}` : "Changed");
  }
}

// ---------------------------------------------------------------- setlists (#224, part 3)
// The rig column's Setlists side and the Library drawer's Rigs tab. A
// setlist is the agent's (`GET /setlists`, `GET /setlists/<name>`), and
// every edit here is the whole list sent again (`POST /setlists/<name>/songs`),
// one Undo step each, the agent's. Play and Leave are the agent's song
// routes (`POST /rig/setlist/play`, `/leave`), which are not Undo steps.
// Songs count from 0 in every route and from 1 on the page.

const clampIndex = (x, lo, hi) => Math.min(hi, Math.max(lo, Number.isInteger(x) ? x : hi));

// The songs as a save sends them: `rig`, and `name` only where the song has one.
export function songsBody(songs) {
  return (songs || []).map((s) => (typeof s.name === "string" && s.name ? { rig: s.rig, name: s.name } : { rig: s.rig }));
}

// The save of the whole list. `song` (from 0) says which song is current
// after it, for the playing setlist: the page knows where a song it moved
// went better than a match by rig and name, which two songs on one rig
// would confuse. Left out for a setlist that is not playing (the agent
// refuses it there) and for one the edit empties. `base` is what the edit
// was made on, `{songs, current}` as the page read them: the agent refuses
// the save (409 `changed`) when the file's songs, or the song playing, are
// no longer those (an Undo, another page, a press of C since).
export function setlistSongsCall(name, songs, song = null, base = null) {
  return { path: `/setlists/${encodeURIComponent(name)}/songs`,
    json: { songs: songsBody(songs), ...(Number.isInteger(song) ? { song } : {}),
      ...(base ? { base: { songs: songsBody(base.songs), song: Number.isInteger(base.current) ? base.current : null } } : {}) } };
}

// One edit of the list, pure: `{op: "add", rig, at}` (a new song at `at`,
// 0 the start, the length the end), `{op: "remove", index}` or `{op:
// "move", from, to, how?}` (`how: "drag"` says "Moved", ↑ and ↓ say "Moved
// up" or "Moved down"). `current` is the playing song's index, or null when
// this setlist is not playing. `{songs, at, rig, title, said, current}`:
// the list after, where the edited song is, the words for the activity bar
// ("Added" · "song 4"), and the current song after (null: not playing, or
// no songs left). The current song removed, the song that followed it is
// current, at the same place (the last song when none followed), as the
// agent's own rule has it. Null for an edit that changes nothing.
export function setlistEdit(songs, edit, current = null) {
  const list = (songs || []).map((s) => ({ rig: s.rig, name: typeof s.name === "string" && s.name ? s.name : null }));
  const n = list.length;
  const playing = Number.isInteger(current);
  if (edit.op === "add") {
    if (typeof edit.rig !== "string" || !edit.rig) return null;
    const at = clampIndex(edit.at, 0, n);
    list.splice(at, 0, { rig: edit.rig, name: null });
    return { songs: list, at, rig: edit.rig, title: "Added", said: `song ${at + 1}`,
      current: playing ? (at <= current ? current + 1 : current) : null };
  }
  if (edit.op === "remove") {
    if (!(Number.isInteger(edit.index) && edit.index >= 0 && edit.index < n)) return null;
    const [gone] = list.splice(edit.index, 1);
    return { songs: list, at: edit.index, rig: gone.rig, title: "Removed", said: `song ${edit.index + 1}`,
      current: !playing || !list.length ? null : current === edit.index ? Math.min(edit.index, list.length - 1)
        : edit.index < current ? current - 1 : current };
  }
  if (edit.op === "move") {
    const from = edit.from;
    if (!(Number.isInteger(from) && from >= 0 && from < n)) return null;
    const to = clampIndex(edit.to, 0, n - 1);
    if (to === from) return null;
    const [song] = list.splice(from, 1);
    list.splice(to, 0, song);
    let after = playing ? current : null;
    if (playing) {
      if (current === from) after = to;
      else if (from < current && to >= current) after = current - 1;
      else if (from > current && to <= current) after = current + 1;
    }
    return { songs: list, at: to, rig: song.rig, title: edit.how === "drag" ? "Moved" : to < from ? "Moved up" : "Moved down",
      said: `song ${to + 1}`, current: after };
  }
  return null;
}

// Where Add puts a rig (the drawer's Place): at the start, after each song,
// or at the end, which follows the list as it grows. `value` is the
// select's: "end", or the index the new song takes.
export function placeChoices(songs) {
  const list = songs || [];
  const out = list.length ? [{ value: "0", label: "At the start" }] : [];
  for (let k = 1; k < list.length; k++) out.push({ value: String(k), label: `After ${k} · ${list[k - 1].title || list[k - 1].rig}` });
  out.push({ value: "end", label: "At the end" });
  return out;
}

// The index a Place stands for in a list of `n` songs.
export function placeIndex(value, n) {
  if (value === "end" || value === null || value === undefined) return n;
  const at = Number.parseInt(value, 10);
  return Number.isInteger(at) ? Math.min(n, Math.max(0, at)) : n;
}

// The Place after an add at `at`: after the song just added, so the next Add
// follows it (the mock-up's "After 4 · electric-clean"), or still the end.
export function placeAfterAdd(value, at) {
  return value === "end" || value === null || value === undefined ? "end" : String(at + 1);
}

// What a Place shown before an edit is after it: the same place where it
// still is one, else the end.
export function placeKept(value, n) {
  if (value === "end" || value === null || value === undefined) return "end";
  const at = Number.parseInt(value, 10);
  return Number.isInteger(at) && at >= 0 && at < n ? String(at) : "end";
}

// The Library's Rigs tab: each rig of config/rigs/ (GET /rigs) with its
// channels in a word ("2 channels") and the detail on hover (each channel,
// its input and its plugins, from GET /rigs/<rig>/channels), and where it
// is in the setlist open: "in", "in ×2", or "song 4" for the rig just added.
export function rigShelf(rigsAnswer, byRig, songs, added = null) {
  const rigs = rigsAnswer && rigsAnswer.ok && Array.isArray(rigsAnswer.body.rigs) ? rigsAnswer.body.rigs : [];
  const list = songs || [];
  return rigs.map((name) => {
    const answer = byRig ? byRig[name] : null;
    const channels = answer && answer.ok && Array.isArray(answer.body.channels) ? answer.body.channels : null;
    const count = channels ? `${channels.length} channel${channels.length === 1 ? "" : "s"}` : answer ? "Unreadable" : "";
    const detail = channels
      ? channels.map((c) => `${c.name} (${c.input || "no input"}, ${c.width || "?"}): ${(c.plugins || []).filter(Boolean).join(", ") || "no plugins"}`).join("\n")
      : answer ? `${name} could not be read: ${answer.reason || "no reason given"}` : `${name}: reading its channels…`;
    const uses = list.map((s, i) => (s.rig === name ? i : -1)).filter((i) => i >= 0);
    const just = !!added && added.rig === name && list[added.at] && list[added.at].rig === name;
    const note = just ? `song ${added.at + 1}` : uses.length > 1 ? `in ×${uses.length}` : uses.length ? "in" : "";
    const noteTitle = uses.length ? `In the setlist as song${uses.length > 1 ? "s" : ""} ${uses.map((i) => i + 1).join(", ")}` : "";
    return { name, count, title: detail, uses, note, noteTitle, just };
  });
}

// The playing setlist, as /health says it (`rig.setlist`), or null.
export function setlistPlaying(health) {
  const rig = health && health.ok ? health.body.rig || {} : {};
  const band = rig.running ? rig.setlist : null;
  return band && typeof band.name === "string" && Number.isInteger(band.song) ? band : null;
}

// The rows of the setlist open: `{index, n, rig, title, missing, current, why}`,
// `why` the hover of a missing song.
export function setlistRows(songs, current = null) {
  return (songs || []).map((s, i) => ({
    index: i, n: i + 1, rig: s.rig, title: s.title || s.name || s.rig, named: !!s.name, missing: !!s.missing,
    current: i === current,
    why: s.missing ? `${s.rig} is not in config/rigs/ (deleted or renamed): C skips this song, and Play cannot start on it.` : null,
  }));
}

// What an edit is refused for before it is sent, or null: Play holds it
// (`playHeld`, "setlist"), said in the desk's words.
export function setlistEditBlocked({ locked = false, pending = false } = {}) {
  if (locked) return playHeld(true, "setlist").title;
  if (pending) return "One setlist change at a time: the last is still being written.";
  return null;
}

// A new setlist's name, as the agent checks it (save.validate_name, the
// rule a rig's name follows): the reason it will not do, or null.
export function checkSetlistName(name, taken = []) {
  const n = typeof name === "string" ? name : "";
  if (!n) return "Name the setlist: it becomes config/setlists/<name>.yaml.";
  if (!NAME_RE.test(n)) {
    return "A setlist's name is lowercase letters, digits, '-' and '_', starting with a letter or digit, "
      + "at most 64 characters: it becomes config/setlists/<name>.yaml.";
  }
  if (taken.includes(n)) return `A setlist called ${n} already exists: choose another name.`;
  return null;
}

// The setlists' select: each by name, one that will not read or has a song
// missing said after it. The one playing is said beside the select, as the
// mock-up has it, and in its option's title.
export function setlistChoices(listAnswer, playing = null) {
  const lists = listAnswer && listAnswer.ok && Array.isArray(listAnswer.body.setlists) ? listAnswer.body.setlists : [];
  return lists.map((s) => {
    const marks = [];
    const now = playing && playing.name === s.name ? " Playing now." : "";
    if (s.problem) marks.push("unreadable");
    else if (s.missing) marks.push(`${s.missing} missing`);
    return { value: s.name, label: marks.length ? `${s.name} · ${marks.join(" · ")}` : s.name,
      title: (s.problem ? `${s.file} cannot be used: ${s.problem}` : `${s.file}: ${s.count} song${s.count === 1 ? "" : "s"}.`) + now };
  });
}

// A song change's or an edit's refusal, in a few words: `{ok: false, title,
// said, detail}`. `title` is the page's ("Not added", "Not played").
// What a Leave that was answered says (`was`, the agent's: the setlist
// left, or null): with a rig up, that it stays up; with none (Leave of the
// setlist kept through a stop), that the next Start follows none, not that
// a rig stays up (the record's review).
export function setlistLeftSays(was, health) {
  if (!was || typeof was !== "object" || !was.name) return "No setlist was playing.";
  const rig = health && health.ok ? health.body.rig || {} : {};
  return rig.running
    ? `${was.name} is no longer followed: ${rig.config_name || "the rig that is up"} stays up, and C steps through every rig again.`
    : `${was.name} is no longer kept: the next Start follows no setlist.`;
}

export function setlistRefused(title, answer) {
  const reason = answer.reason || "no reason given";
  // Made on a list or a song that has changed since (409 `changed`): said
  // as that, and the page reads the setlist again rather than send it again.
  if (answer.code === "changed") return { ok: false, title: "Changed elsewhere", said: "Read again", detail: `${title}: ${reason}` };
  return { ok: false, title, said: answer.code === "busy" ? "Busy" : shortSaid(reason, 40, title), detail: reason };
}

// What a Play or a Go said: "Playing" · "song 3", with what plays in its title.
export function songChangeSaid(answer) {
  const b = answer.body || {};
  const how = b.how === "same rig" ? "on the rig already up: nothing switched"
    : b.how === "live" ? `switched to ${b.rig} live` : b.how === "restart" ? `switched to ${b.rig} by restart` : `on ${b.rig}`;
  return { ok: true, title: "Playing", said: `song ${(b.song ?? 0) + 1}`,
    detail: `${b.setlist}: song ${(b.song ?? 0) + 1} of ${b.count}, ${b.title}, ${how}. A song change is not an Undo step.` };
}

// ---------------------------------------------------------------- the stage's song band (#224, part 4)
// While a setlist plays, the band says "3 / 12", the song, and "C Next
// <song>", all from /health's `rig.setlist` (the agent's `setlist.band`):
// where C goes next is the agent's answer, missing songs skipped and round
// from the last to the first, never worked out here, and Back (the agent's
// `back`, round from the first song to the last). Neither is an Undo step.
// The desk's Song plate and Back key read it (`deskSong`, `deskBack`). The
// stage that showed it went with the old page, and with it the list of
// songs to jump to and the band's own Leave: Leave is the Setlists tab's.

// The switch whose job is Next on the device the agent reads (GET /midi),
// as the band names it ("C"), or null: no device, or none has the job.
export function nextControl(board) {
  const c = board && board.ok ? board.controls.find((x) => x.job === "next" && x.kind === "switch") : null;
  return c ? pedalName(c.name) : null;
}

// How many songs C's step from `from` to `to` passes over, round a list of
// `count`: the missing songs the agent skipped, since it never stops on one.
function songsPassed(from, to, count) {
  const steps = ((to - from) + count) % count;
  return Math.max(0, steps - 1);
}

// The band, or null with no setlist playing. `control` is `nextControl`'s,
// `pending` a song change under way. Labels are a word or two; the detail
// is in each `title`.
export function songBand(health, { control = null, pending = false } = {}) {
  const band = setlistPlaying(health);
  if (!band) return null;
  const rig = health.body.rig || {};
  const up = rig.config_name || null;
  const name = band.name;
  const who = control || "Next";
  if (band.problem || !Number.isInteger(band.count)) {
    const why = band.problem || `${name} cannot be read.`;
    return { name, song: band.song, count: null, countText: "—", title: "Unreadable", problem: why,
      hereTitle: `${name}: ${why}`, missing: false,
      next: { key: control, label: "Next", value: "—", song: null, title: `${who}: ${why}` },
      back: { label: "Back", disabled: true, song: null, title: why } };
  }
  const count = band.count;
  // A current song past the end (the file shortened by hand, #224's part 4
  // review) is counted as the last, as the agent steps from it
  // (`setlist.next_song`): "3 / 3", never "6 / 3".
  const past = band.song >= count;
  const at = Math.min(band.song, Math.max(0, count - 1));
  const n = count ? at + 1 : 0;
  const title = band.title || band.rig || "—";
  const busy = pending ? "Wait: a song change is under way." : null;
  const here = [past ? `${name} has ${count} song${count === 1 ? "" : "s"}, and the song playing was song ${band.song + 1}: `
    + "C counts it as the last." : `Song ${n} of ${count} of ${name}: ${title}${band.rig && band.rig !== title ? `, on ${band.rig}` : ""}.`];
  if (band.missing) here.push(`Its rig, ${band.rig}, is not in config/rigs/: the rig up stays, and C goes on.`);
  else if (band.on_song === false && up) here.push(`The rig up is ${up}, not this song's: C goes on to the song after.`);
  let next;
  if (!band.next) {
    next = { key: control, label: "Next", value: "None", song: null, round: false,
      title: `No next song: ${band.next_why || "none of the other songs can be played"}` };
  } else {
    const to = band.next;
    const round = to.song <= at;
    const passed = songsPassed(at, to.song, count);
    const said = `${to.title}${to.rig !== to.title ? ` (on ${to.rig})` : ""}`;
    let words = round ? `${who} goes round to song ${to.song + 1} of ${name}, ${said}. This is the last song${passed ? " whose rig is there" : ""}.`
      : `${who} goes on to song ${to.song + 1} of ${count}, ${said}.`;
    if (passed) words += ` It skips ${passed} missing song${passed === 1 ? "" : "s"}.`;
    next = { key: control, label: "Next", value: to.title, song: to.song, round, title: words };
  }
  let back;
  if (busy) back = { label: "Back", disabled: true, song: null, title: busy };
  else if (!band.back) {
    back = { label: "Back", disabled: true, song: null,
      title: `No song to go back to: ${band.back_why || "none of the other songs can be played"}` };
  } else {
    const to = band.back;
    // From past the end (one after the last song) Back is a step back, not round.
    const from = Math.min(band.song, count);
    const round = to.song >= from;
    const passed = (round ? from + count - to.song : from - to.song) - 1;
    back = { label: "Back", disabled: false, song: to.song,
      title: `Back to song ${to.song + 1} of ${count}, ${to.title}${round ? ", round from the first song to the last" : ""}`
        + `${passed ? `, skipping ${passed} missing song${passed === 1 ? "" : "s"}` : ""}: switches to ${to.rig} where it is not up. Not an Undo step.` };
  }
  return { name, song: band.song, count, countText: `${n} / ${count}`, title, problem: null, missing: !!band.missing,
    hereTitle: here.join(" "), next, back };
}

// ---------------------------------------------------------------- the desk (#desk)
// The new screen (the UI plan of 2 Dec 2026), built beside the rack and the
// stage until it can do all they do. Its top row is six plates that never
// change place or size: Rig, Status, Load, Master, Mute and Mode; under them
// one message line of fixed height, with Undo. What each shows is decided
// here, from the answers the rest of the page already reads: /health, GET
// /live, GET /rig/load, GET /undo. Nothing here is new to the agent.

// The Status plate's lamps, in their places on the panel: each is always
// there, green when its part is up and nothing is wrong with it, red when
// something is, dark when it is off or not known (REAL-RIG.md section 3,
// rule 1: a thing that can happen has a lamp that is always there, lit or
// dark). The owner's colours of 2 Dec: green means up and nothing wrong.
export const DESK_LAMPS = [
  ["agent", "Agent"], ["engine", "Engine"], ["amp", "Amp"],
  ["links", "Links"], ["pedals", "Pedals"], ["record", "Record"],
];
// Which lamp each child of the rig is (supervisor.CHILD_ROLES's names).
// One that exits lights its lamp red, but for two whose exit leaves the
// sound as it was: the group holder (the children play on; `status` reads
// the rig as orphaned) and the visualiser tap (only the page's visualiser
// stops hearing the rig). Each of those is said in its lamp's title and once
// on the message line (`deskPast`), and lights nothing. A child not named
// here is the Agent's.
const CHILD_LAMP = { sushi: "engine", "group holder": "engine", amp: "amp", qpwgraph: "links", recorder: "record", vistap: "agent" };
const CHILD_QUIET = { "group holder": "Group holder exited", vistap: "Visualiser tap exited" };

// What the agent is busy with, in a word, for the Rig plate and the lamps:
// never the agent's own name for it ("switch is running").
// The agent's `busy` on /health, or null: none heard.
export function agentBusy(health) {
  return health && health.ok ? (health.body.agent || {}).busy || null : null;
}

export function busyWord(busy) {
  if (!busy) return null;
  const words = { up: "Starting", down: "Stopping", restart: "Restarting", switch: "Switching", amp_model: "Amp loading",
    undo: "Undoing" };
  return words[busy] || "Busy";
}

// GET /record's `unavailable` codes (agent.py `record_route`,
// `record_refusal`), with a rig up: the word each lights the Record lamp
// red with. The owner's decision of 2 Dec 2026: the lamp is red whenever
// the recorder cannot record, whatever the reason, an old run (`v1`, the
// retired panel's) as much as a recorder gone; it was dark for an old run.
// Dark only where there is no rig to record (`no_rig`: the rig went down
// between /health and GET /record), as with no rig up at all, and in live
// mode (`live`): the owner's decision of 26 Dec 2026, narrowing that of
// 2 Dec, since live mode is chosen, not a fault, and red keeps meaning
// something is wrong. Red in live mode only where the agent has a problem
// with it to say (its state file not read or written), which is.
const RECORD_BAD = { no_recorder: "no recorder", recorder_timeout: "not answering", v1: "old run", panel: "old run" };
const RECORD_OFF = { no_rig: "off", live: "live mode" };

// The Record lamp's title in live mode, in the desk's words, not the
// agent's curl; with the agent's problem with it, where it has one.
function liveModeLampTitle(health) {
  const problem = liveModeView(health).problem;
  return `Record: ${LIVE_MODE_WORDS}.${problem ? ` ${problem}` : ""} Live, on the set-up screen, turns it off.`;
}

// The agent's last error, by its kind (agent.py `_remember`). Those it
// clears once they are over light a lamp while they hold: `lifecycle` (a
// start, stop, switch, revert or a save's restart that failed; cleared by
// the next that works) the Agent's; `live` (a call to Sushi or the recorder
// that failed; cleared when a live change works, or an outage ends) the
// Record lamp's for /record and /takes and the Engine's for the rest, and a
// failed read of /live only while /live is failing now (the agent keeps that
// record after Sushi answers again, and while it is busy /live is not read
// at all); `master` (the master left down after an edit; cleared when it is
// put right, with /health's `master_down`) the Engine's. The rest it keeps
// until another error replaces it, so they are past, however old: `mute`,
// `request` (an error the agent did not expect, the library's) and any kind
// not named here. Returns `{key, word}` to light, or null for past.
function lastErrorLamp(e, rig, live) {
  const command = Array.isArray(e.command) ? e.command : [];
  if (e.kind === "lifecycle") return { key: "agent", word: "last error" };
  if (e.kind === "master") return { key: "engine", word: "master down" };
  if (e.kind !== "live") return null;
  if (liveReadKey(e, rig)) return rig.running && live && !live.ok ? { key: "engine", word: "not answering" } : null;
  const path = typeof command[1] === "string" ? command[1] : "";
  return { key: /^\/(record|takes)\b/.test(path) ? "record" : "engine", word: "last error" };
}

// The six lamps and what is past, `{lamps, past}`. Each lamp is `{key,
// label, state, word, title}` in DESK_LAMPS's order: `state` "ok", "bad" or
// "off"; `word` says it in a word or two (for the message line,
// `deskLampItems`); `title` says the whole of it, the agent's own words
// included. `past` is what is said once on the message line and lights
// nothing (`deskPast`). Drawn from what the problem boxes are
// (`agentProblems`'s sources: the crashes, the supervisor's problems, the
// last error, `up`'s warnings, the amp's links, the pedals, stuck calls),
// from /health and /live themselves, and from GET /record (`record`, the
// page's answer, null when not read). A lamp is red whatever was dismissed
// on the rack (#261 hides what is said there, never that it is so).
function deskRead(health, live = null, record = null, heard = null) {
  const label = Object.fromEntries(DESK_LAMPS);
  const lamp = (key, state, word, title) => ({ key, label: label[key], state, word, title });
  if (!health || !health.ok) {
    const why = health ? `The agent is not answering: ${health.reason || "no reason given"}` : "Asking the agent for the rig";
    // When it was last heard (B2a), in the title: the lamp's word, and so
    // the line's, stays the same while it lasts.
    const when = heard ? ` ${heard.title}` : "";
    return { past: [], lamps: DESK_LAMPS.map(([key]) => key === "agent"
      ? lamp(key, health ? "bad" : "off", health ? "not answering" : "asking", `Agent: ${health ? "not answering" : "asking"}. ${why}.${when}`)
      : lamp(key, "off", "not known", `${label[key]}: not known. ${why}.`)) };
  }
  const agent = health.body.agent || {};
  const rig = health.body.rig || {};
  const up = !!rig.running;
  const busy = busyWord(agent.busy);
  const faults = Object.fromEntries(DESK_LAMPS.map(([key]) => [key, []]));
  // `tell`: the line's own words for it, where a refused start, stop,
  // switch or restart has a known cause (`deskLastErrorWords`), or the
  // rig has failed in a way a restart brings back (`deskBroken`).
  const fault = (key, word, said, tell = null) => faults[key].push({ word, said, tell });
  const broken = (word) => deskBroken(word, rig, busy);
  // What is past, or never lights a lamp: in a lamp's title, under "Also".
  const over = Object.fromEntries(DESK_LAMPS.map(([key]) => [key, []]));
  const past = [];
  const crashes = Array.isArray((agent.supervisor || {}).crashed) ? agent.supervisor.crashed : [];
  for (const record of crashes) {
    if (!record || typeof record !== "object" || retiredChild(record)) continue;
    const problem = crashProblem(record, rig);
    const said = `${problem.title}: ${problem.reason}`;
    const key = CHILD_LAMP[record.name] || "agent";
    if (problem.kind) { over.agent.push(said); continue; }
    if (CHILD_QUIET[record.name]) {
      over[key].push(said);
      past.push({ id: `past:crash:${problemKey(problem)}`, ok: false, title: CHILD_QUIET[record.name], detail: said });
      continue;
    }
    fault(key, "exited", said, broken(`${childWord(record.name)} exited`));
  }
  // Sushi's exit, this run's: the supervisor restarts nothing, so every read
  // of /live fails after it, and the agent records that read. One failure,
  // "Sushi exited", the read's words in its title, not a second fault.
  const sushiGone = crashes.some((r) => r && r.name === "sushi" && !retiredChild(r)
    && !crashProblem(r, rig).kind) ? faults.engine.find((f) => f.word === "exited") : null;
  // A child the state file says is not alive, where no crash record says so
  // (a rig this agent did not start: `status` reads it from its pid).
  const children = rig.children && typeof rig.children === "object" ? rig.children : {};
  if (up) {
    for (const [name, child] of Object.entries(children)) {
      const key = CHILD_LAMP[name];
      if (key && !CHILD_QUIET[name] && child && child.alive === false && !faults[key].length) {
        fault(key, "not running", `${capital(name)} is not running (its process ${child.pid ?? "?"} is gone).`,
          broken(`${childWord(name)} not running`));
      }
    }
  }
  for (const p of Array.isArray((agent.supervisor || {}).problems) ? agent.supervisor.problems : []) {
    if (!p || typeof p !== "object") continue;
    // Sushi's place in the audio graph (#344, the rig review's B2d): the
    // sound, so the Engine's, said as what is wrong and what to press.
    if (p.kind === "graph") {
      const g = graphWords(p.message);
      fault("engine", g.word, `The audio graph: ${p.message || "Sushi's place in it is wrong"}`, deskRestartTell(g.head, rig, busy, g.first));
      continue;
    }
    fault("agent", "a problem", `The rig's supervisor: ${p.message || p.kind || "a problem with no message"}`);
  }
  // Every link of the loaded patchbay (#347, B2e): `supervisor.links`, the
  // last look, null before the first. Links missing light the Links lamp
  // red; a look that could not be made is no finding (the plain lamp says
  // so, dark).
  const looked = up && !busy ? linksLook(agent.supervisor) : null;
  if (looked && looked.linked === false) {
    fault("links", "not linked", linksSaid(looked), deskRestartTell("Not linked", rig, busy, LINKS_FIRST));
  }
  if (up && live && !live.ok) {
    const said = `The rig is up, but Sushi did not answer: ${live.reason}`;
    if (sushiGone) sushiGone.said += `\n${said}`;
    else fault("engine", "not answering", said, broken("Sushi unreachable"));
  }
  if (agent.master_down) {
    fault("engine", "master down", `The master was left down: ${agent.master_down.message || "set the master volume again"}`);
  }
  const e = agent.last_error;
  if (e) {
    const problem = lastErrorProblem(e, rig);
    const said = `${problem.title}: ${[e.message, ...(Array.isArray(e.also) ? e.also : [])].filter(Boolean).join("; ")}`;
    const lit = lastErrorLamp(e, rig, live);
    // The same fault said once: /live's failure and the agent's record of
    // it, or the master down and its record.
    const same = lit && (faults[lit.key].find((f) => f.word === lit.word)
      || (lit.key === "engine" && lit.word === "not answering" ? sushiGone : null));
    if (same) same.said += `\n${said}`;
    else if (lit) fault(lit.key, lit.word, said, deskLastErrorWords(e, rig));
    else {
      over.agent.push(`Past: ${said}`);
      // A failed read that is over was said while it held; the rest once.
      if (!liveReadKey(e, rig)) past.push({ id: `past:error:${problemKey(problem)}`, ok: false, title: "Agent: an error", detail: said });
    }
  }
  if (agent.stuck_live_calls) fault("engine", "stuck", `${agent.stuck_live_calls} call(s) to Sushi never returned`);
  const unwired = wiringTag(agent.amp_wiring);
  if (unwired) fault("amp", "not wired", unwired.title);
  for (const line of boxedWarnings(agent.warnings)) {
    if (NO_AMP.test(line)) fault("amp", "not started", line, AMP_GONE.test(line) ? broken("No amp") : null);
    else if (UNWIRED.test(line)) { if (!unwired) fault("amp", "not wired", line); }
    else if (UNLINKED.test(line)) fault("links", "not made", line);
    // The sound's: the engine runs slow, and crackles.
    else if (POWER.test(line)) fault("engine", "not in Performance", line);
    // The interface's: its right side plays quiet until the fix is back.
    else if (ID14.test(line)) fault("engine", "right side quiet", line);
  }
  const midi = agent.midi || {};
  if (midi.state === "failed") fault("pedals", "failed", midi.problem || "the MIDI listener failed");
  // The recorder, as GET /record says it, while a rig is up and still.
  const rec = record && record.ok ? record.body || {} : null;
  if (up && !busy && record && !record.ok) fault("record", "not answering", `GET /record failed: ${record.reason}`);
  if (up && !busy && rec && rec.state === "unavailable" && !RECORD_OFF[rec.code]) {
    fault("record", RECORD_BAD[rec.code] || "can't record", `Record: ${rec.reason || "no take can be recorded"}`);
  }
  // Live mode is dark (`RECORD_OFF`), unless the agent has a problem with it.
  if (up && !busy && rec && rec.state === "unavailable" && rec.code === "live" && liveModeView(health).problem) {
    fault("record", RECORD_OFF.live, liveModeLampTitle(health));
  }
  // A take that stopped writing or is losing audio (#344's page half).
  const trouble = up && !busy ? recordTrouble(rec) : null;
  if (trouble) fault("record", trouble.word.toLowerCase(), `Record: ${trouble.title}`);

  const off = (key, word, title) => lamp(key, "off", word, title);
  const held = (key) => off(key, busy.toLowerCase(), `${label[key]}: not read while the agent is ${busy.toLowerCase()}.`);
  const down = (key) => off(key, "off", `${label[key]}: off. No rig is up.`);
  const hasAmp = !!(rig.amp_model || children.amp);
  const wiring = agent.amp_wiring || null;
  const plain = {
    agent: lamp("agent", "ok", "answering", "Agent: answering."),
    engine: !up ? down("engine") : busy ? held("engine") : !live ? off("engine", "not read", "Engine: not read yet.")
      : lamp("engine", "ok", "running", "Engine: Sushi is running and answers."),
    amp: !up ? down("amp") : busy ? held("amp")
      : hasAmp ? lamp("amp", "ok", "running", `Amp: running${rig.amp_model ? `, ${modelName(rig.amp_model)}` : ""}.`)
        : off("amp", "none", "Amp: this rig has none."),
    // With an amp, its links are looked at (`amp_wiring`): green only once
    // they were seen made; not looked at, or no way to tell, is dark.
    links: !up ? down("links") : busy ? held("links")
      : looked && looked.linked === null ? off("links", "could not look",
        `Links: could not look${looked.patchbay ? ` at ${looked.patchbay}` : ""}. ${looked.problem || "The agent did not say why."}`)
      : hasAmp && !(wiring && wiring.wired === true) ? off("links", "not looked at", "Links: the amp's links have not been looked at yet.")
        : lamp("links", "ok", "made", [hasAmp ? "Links: made, the amp's looked at." : "Links: none reported missing.",
          looked && looked.linked === true ? `Every link of ${looked.patchbay || "the patchbay"} is in the graph.` : null].filter(Boolean).join(" ")),
    pedals: midi.state === "listening" ? lamp("pedals", "ok", "heard", "Pedals: listening.")
      : off("pedals", midi.state === "absent" ? "not connected" : "off", `Pedals: ${midi.reason || midi.state || "off"}.`),
    record: !up ? down("record") : busy ? held("record") : !rec ? off("record", "not read", "Record: not read yet.")
      : rec.state === "unavailable" ? off("record", RECORD_OFF[rec.code] || "off",
        rec.code === "live" ? liveModeLampTitle(health) : `Record: ${rec.reason || "not here"}.`)
        : lamp("record", "ok", rec.state === "recording" ? "recording" : "ready",
          rec.state === "recording" ? "Record: a take is recording." : "Record: ready to record."),
  };
  const lamps = DESK_LAMPS.map(([key]) => {
    const list = faults[key];
    const after = over[key].length ? `\n\nAlso:\n${over[key].join("\n")}` : "";
    if (!list.length) return { ...plain[key], title: plain[key].title + after };
    const word = list.length === 1 ? list[0].word : `${list.length} problems`;
    const bad = { ...lamp(key, "bad", word, [`${label[key]}: ${word}.`, ...list.map((f) => f.said)].join("\n") + after),
      kinds: list.map((f) => f.word) };
    if (list.length === 1 && list[0].tell) {
      const t = list[0].tell;
      // A failure's title is what failed, all the lamp has of it (a failed
      // read's record said with it), then what to do on the desk.
      return { ...bad, tell: t.text, tellTitle: t.title || [`${t.head}.`, list[0].said, t.todo].join("\n") };
    }
    // Several faults on one lamp: said as the lamp's count, and where any
    // of them is one a restart brings back, what to do, after the rest.
    const todo = list.map((f) => f.tell && f.tell.todo).find(Boolean);
    return todo ? { ...bad, todo } : bad;
  });
  return { lamps, past };
}

export function deskLamps(health, live = null, record = null, heard = null) {
  return deskRead(health, live, record, heard).lamps;
}

// What is said once on the message line and lights nothing, `[{id, ok,
// title, detail}]` as the line takes results: a last error the agent never
// clears (its kind says so: `lastErrorLamp`), and a quiet child's exit (the
// group holder, the visualiser tap). The page shows each for NOTICE_MS from
// when it first sees it; its id is the record, so the same one is not said
// again.
export function deskPast(health, live = null, record = null) {
  return deskRead(health, live, record).past;
}

// The message line's result for each red lamp: `{id, ok, title, detail}`, as
// the activity zone takes results (`actResult`). Its id is the
// lamp and the kind of each fault on it ("stuck", "exited", the refusal's
// own words where it has them), never the whole of what it says: that
// changes from poll to poll (a count of stuck calls, an "Also:" line), and
// an id that changed with it would file each poll's words as a message of
// the past, pushing real ones out of the Messages tab. So the same fault
// keeps its id, its place and its time while it lasts, its words drawn in
// place; another fault is the newest thing said.
// A lamp red for one refused start, stop, switch or restart whose cause
// is known (its `tell`) says that cause in the words the page's own refusal
// is said in, "Interface not connected · plug it in", not "Agent: last
// error": the line shows whichever it saw last.
// A lamp red for a failure a restart brings back (`deskBroken`) says what
// failed and what to do the same way, "Amp exited · Stop, then Start"; with
// several faults on it, its count, and what to do at the end of its title.
export function deskLampItems(lamps) {
  return lamps.filter((l) => l.state === "bad").map((l) => ({
    id: `lamp:${l.key}:${l.tell || (l.kinds || [l.word]).join(" + ")}`, ok: false, holds: true, title: l.tell || `${l.label}: ${l.word}`,
    detail: l.tell ? l.tellTitle : [l.title, l.todo].filter(Boolean).join("\n"),
  }));
}

// The rig has failed, and a restart is what brings it back (the old page's
// Broken band, `brokenView`, said it with Restart and Stop beside it): a
// child of this run that exited or is not running, Sushi not answering,
// the amp not started. The desk has no Restart key and no key inside a
// message (the owner, 5 Dec 2026), so the line says what failed and which
// of the desk's own keys bring it back, Stop on the Rig plate and then
// Start, in words: `{text, head, todo}`, `text` for the line, `head` what
// failed, `todo` the sentence after its detail. Null while the agent is
// busy (a restart or a switch may be what is bringing it back) or no rig
// is up (Start is then what to press, and the lamps say why not).
const DESK_RESTART_KEYS = "Stop, then Start";
export function deskBroken(word, rig = null, busy = null) {
  if (busy || !rig || !rig.running) return null;
  const name = rig.config_name || "the rig";
  return { text: `${word} · ${DESK_RESTART_KEYS}`, head: word,
    todo: `To bring it back, press Stop (it asks: press it again), then Start, which starts ${name} again.` };
}

// The audio graph's fault and links missing (#344, #347): the agent's
// words name a Restart, which guards unsaved changes; the desk has no
// Restart key (the owner, 5 Dec 2026), so these say the desk's own keys,
// Stop then Start (`DESK_RESTART_KEYS`), and, since a Start reloads the
// rig file, to Save first where there are unsaved changes. The desk's
// Stop warns of unsaved changes as it arms, so that is not said twice.
// `first`: what to do before the keys, where there is something (PipeWire
// to restart). Null as `deskBroken` is.
const DESK_SAVE_FIRST = "If the rig has unsaved changes, Save first: Stop and Start reload the rig file.";
export function deskRestartTell(word, rig = null, busy = null, first = null) {
  const t = deskBroken(word, rig, busy);
  return t ? { ...t, todo: [first, t.todo, DESK_SAVE_FIRST].filter(Boolean).join(" ") } : null;
}

// A `kind: graph` problem in a word or two (supervisor.py
// `sushi_graph_problem`): Sushi gone from the graph (PipeWire restarted
// or dropped it), PipeWire not answering in time, or PipeWire not running.
// `{word, head, first}`: the lamp's word, the line's head, and for
// PipeWire what to do before Stop and Start.
const PIPEWIRE_FIRST = "Restart PipeWire first (systemctl --user restart pipewire); if Start is then refused as cannot be wired, wait a moment and try again.";
function graphWords(message) {
  const text = typeof message === "string" ? message : "";
  if (/^PipeWire is not running/.test(text)) return { word: "no PipeWire", head: "PipeWire not running", first: PIPEWIRE_FIRST };
  if (/^the audio graph is not answering/.test(text)) return { word: "PipeWire stalled", head: "PipeWire stalled", first: PIPEWIRE_FIRST };
  return { word: "not in graph", head: "Not in audio graph", first: null };
}

// The supervisor's last look at the patchbay's links, `{linked, missing,
// patchbay, problem}`, or null when there is none to read (no rig held,
// before the first look, an older agent).
function linksLook(supervisor) {
  const links = supervisor && typeof supervisor === "object" ? supervisor.links : null;
  if (!links || typeof links !== "object" || ![true, false, null].includes(links.linked)) return null;
  const missing = (Array.isArray(links.missing) ? links.missing : [])
    .filter((pair) => Array.isArray(pair) && pair.length === 2 && pair.every((n) => typeof n === "string"));
  return { linked: links.linked, missing, patchbay: typeof links.patchbay === "string" ? links.patchbay : null,
    problem: typeof links.problem === "string" ? links.problem : null };
}

// A port of the patchbay as the owner knows it: Sushi's numbered from 1,
// the amp's by its side, any other as its device and port.
export function portWords(port) {
  const [device, name] = String(port).split(/:(.*)/s);
  if (name === undefined) return String(port);
  const sushi = /^audio_(output|input)_(\d+)$/.exec(name);
  if (device === "sushi" && sushi) return `Sushi ${sushi[1] === "output" ? "out" : "in"} ${Number(sushi[2]) + 1}`;
  if (device === "NAM" && /^(Input|Output)$/.test(name)) return `Amp ${name === "Input" ? "in" : "out"}`;
  return `${device} ${name.replace(/_/g, " ")}`;
}

// Links missing, for the Links lamp's title: "Not linked: Sushi out 1 →
// iface playback FL", at most `LINKS_SHOWN` named, then how many more, and
// the patchbay's own names after, as the agent's log says them.
const LINKS_SHOWN = 4;
const LINKS_FIRST = "With qpwgraph running, a device that comes back is linked again by it, and this goes green.";
function linksSaid(looked) {
  const pairs = looked.missing;
  if (!pairs.length) return `Not linked: links of ${looked.patchbay || "the patchbay"} are missing.`;
  const named = pairs.slice(0, LINKS_SHOWN).map(([o, i]) => `${portWords(o)} → ${portWords(i)}`);
  const more = pairs.length > LINKS_SHOWN ? `, and ${pairs.length - LINKS_SHOWN} more` : "";
  return [`Not linked: ${named.join("; ")}${more}.`,
    `In ${looked.patchbay || "the patchbay"}: ${pairs.map(([o, i]) => `${o} -> ${i}`).join(", ")}.`].join("\n");
}

// A child of the rig in a word, for "<it> exited" (`brokenView`'s words).
function childWord(name) {
  return CHILD_WORD[name] || capital(String(name ?? "?"));
}
// The amp itself gone at a start (`up`'s warnings), not its settings.
const AMP_GONE = /NO AMP|^amp did not start|^amp exited/i;

// The Rig plate: the rig's name and its state in a word or two, `{name,
// word, tone, title}`. `tone` is "ok" (green: up, every lamp that is lit
// green), "bad" (a lamp red, or the agent not answering), "muted" (Mute all
// holds: a silent rig is never shown as a healthy one, as the rack's status
// has it), "busy" or "off". A rig up whose Sushi does not answer /live is
// "No sound", not its uptime (the rack says "Up, but Sushi did not answer").
// The name is never "rig": while a rig is switching, starting or stopping,
// or the agent does not answer, it is the rig switched to when this page
// asked for it (`pending`), else the last one seen (`last`), else a dash.
// `record` is GET /record's answer, for the lamps (`deskLamps`).
export function deskRig(health, live = null, { last = null, pending = null, record = null, held = null } = {}) {
  const lamps = deskLamps(health, live, record);
  const bad = lamps.some((l) => l.state === "bad");
  const known = (name) => (typeof name === "string" && name ? name : null);
  if (!health) return { name: known(last) || "—", word: "Asking", tone: "off", title: "Asking the agent for the rig" };
  if (!health.ok) {
    return { name: known(last) || "—", word: "Not answering", tone: "bad",
      title: `The agent is not answering: ${health.reason || "no reason given"}` };
  }
  const rig = health.body.rig || {};
  const agent = health.body.agent || {};
  const status = rigStatus(health, live, held);
  if (agent.busy) {
    const to = pending && (pending.op === "switch" || pending.op === "start") ? known(pending.name) : null;
    const from = known(rig.config_name) || known(last);
    const name = to || from || "—";
    const word = busyWord(agent.busy);
    return { name, word, tone: bad ? "bad" : "busy",
      title: to && from && to !== from ? `${word} from ${from} to ${to}` : `${name}: ${word.toLowerCase()}` };
  }
  if (!rig.running) {
    return { name: known(rig.config_name) || known(last) || "—", word: "Off", tone: bad ? "bad" : "off",
      title: `No rig is up: ${status.detail}` };
  }
  const name = known(rig.config_name) || "—";
  const title = `${known(rig.config_name) || "The rig"}: ${status.detail}`;
  if (live && !live.ok) return { name, word: "No sound", tone: "bad", title };
  const up = duration(rig.uptime_seconds);
  return { name, word: up ? `Up ${up}` : "Up", tone: bad ? "bad" : status.tone === "muted" ? "muted" : "ok", title };
}

// Beside Up on the Rig plate, what the old glance said after it ("Up 12 min
// · sound not measured", `rigStatus`; NOTMEASURED): nothing measures the
// rig's sound yet (#49), so an up rig is up, never "fine". Said where the
// old line said it, a rig up whose Sushi answers, muted or not; else
// nothing, its place kept. `{label, title}`, the label a word.
export const DESK_SOUND_NOTE = "Nothing measures the rig's sound yet (#49). Load and xruns say whether the rig keeps up with "
  + "its blocks, not whether it sounds right.";
export function deskMeasured(health, live = null) {
  const status = rigStatus(health, live);
  const said = /sound not measured$/.test(status.detail || "") && !status.measured;
  return said ? { label: "Unmeasured", title: `Sound not measured. ${DESK_SOUND_NOTE}` } : { label: "", title: "" };
}

// The Load plate: what the rack's LOAD and XRUNS tiles show (`loadTiles`'s
// two), `{load, xruns, loadTone, xrunsTone, title}`. A tone is "bad" over
// the budget, near it, or with xruns rising; "off" when nothing is
// measured; "" otherwise. Its plate is a fixed width, and its widest values
// fit it whole (REVIEW.md 19: the tiles were crushed to "LO" and "XR"):
// past 999% and 9999 xruns it says ">999%" and ">9999", the count itself in
// its title.
export const DESK_LOAD_MAX = { load: 999, xruns: 9999 };
export function deskLoad(tiles) {
  const [load, xrun] = Array.isArray(tiles) && tiles.length >= 2 ? tiles : loadTiles(null, false, null);
  const tone = (t) => (t.tone === "over" || t.tone === "warn" ? "bad" : t.v === "—" ? "off" : "");
  const line = (t, k) => [`${k} ${t.v}`, t.s, t.title].filter(Boolean).join(" · ");
  const percent = /^(\d+)%$/.exec(load.v);
  const shownLoad = percent && Number(percent[1]) > DESK_LOAD_MAX.load ? `>${DESK_LOAD_MAX.load}%` : load.v;
  const shownXruns = /^\d+$/.test(xrun.v) && Number(xrun.v) > DESK_LOAD_MAX.xruns ? `>${DESK_LOAD_MAX.xruns}` : xrun.v;
  return { load: shownLoad, xruns: `${shownXruns} xruns`, loadTone: tone(load), xrunsTone: tone(xrun),
    title: `${line(load, "Load")}\n${line(xrun, "Xruns")}` };
}

// ---------------------------------------------------------------- Play and Edit
// The desk's two modes (the plan's pull request 4; DESIGN-REVIEW.md 4.1: two
// modes, not two screens and a lock). **Play is today's lock, on; Edit is
// the lock off.** One flag, `locked`, kept in this browser under the lock's
// own key (app.js, LOCK_KEY), and one arming, so the rack, the stage and
// the desk agree whichever of them sets it.
//
// What a press on the Mode plate's keys, or on the rack's Lock button, does
// (`key` "play", "edit", or "lock" for the rack's one button): "lock" (to
// Play), "arm" (the first of Edit's two presses), "unlock" (the second, to
// Edit), "disarm" (Play pressed between Edit's two presses), or null
// (nothing). Into Edit takes two presses of the same button, as unlocking
// always has; back to Play takes one. The rack's button keeps its old
// behaviour exactly: off, a tap locks; on, a tap arms and a second unlocks.
export function modePress(locked, armed, key) {
  if (key === "lock") return !locked ? "lock" : armed ? "unlock" : "arm";
  if (key === "play") return !locked ? "lock" : armed ? "disarm" : null;
  if (key === "edit") return !locked ? null : armed ? "unlock" : "arm";
  return null;
}

// The Mode plate: its two keys, each in its place at its size whatever the
// mode, and only their words and lights change. `{play, edit, tell}`: each
// key's `{label, lit, armed, title}`, and `tell`, what the message line says
// while Edit waits for its second press (it tells; it never asks).
export function deskMode(locked, armed = false) {
  const play = !!locked;
  const waiting = play && !!armed;
  return {
    play: { label: "Play", lit: play, armed: false,
      title: play ? (waiting ? "Play: a press stays in Play and lets go of Edit's first press." : `Play: ${PLAY_SUMMARY}`)
        : `Back to Play: one press. ${PLAY_SUMMARY.charAt(0).toUpperCase()}${PLAY_SUMMARY.slice(1)}` },
    edit: { label: waiting ? "Edit?" : "Edit", lit: !play, armed: waiting,
      title: !play ? "Edit: the rig's shape can be changed. Play holds it again."
        : waiting ? "Press Edit again to edit. Left alone, it stays in Play."
          : "Edit: two presses, so a stray hand cannot. Then the rig's shape can be changed." },
    tell: waiting ? "Press Edit again to edit" : null,
  };
}
const PLAY_SUMMARY = "dials, a plugin's light, Mute, the master and Undo work; the rig's shape is held.";

// What Play holds: one rule, one row an action, and the one place the desk
// asks (`playRule`, `playHeld`). "live": works in both modes. "held": held in
// Play; its control stays where it is, unlit, its `title` saying why, and a
// press says so on the message line. Nothing in Play asks a second press
// of its own: an action not in the table is held, the side to err on.
//
// How it stands to the old screens' lock (`lockRefusal`, the rack's and the
// stage's rule, removed with them):
//  - everything that lock refused, on either screen, Play holds
//    (test_ui_desk.py holds that, against its list, `OLD_LOCK_OPS`);
//  - Play also holds what the rack let through locked, which DESIGN-REVIEW.md
//    4.1's table found two rules for: channel volumes (the stage held them,
//    the rack did not), switching rig from the rigs (likewise), a plugin's
//    other controls (#280.3; the stage opened them locked), a pedal's blend,
//    a channel added or its input changed, and the rigs' own management
//    (Revert, Save as, New rig, Delete), which the rack let through;
//  - picking a song, which the stage held and the rack did not, is allowed,
//    at once, even where it switches rig (the owner, 3 Dec 2026).
//  - its words are the desk's ("Held in Play", "Edit"), not the lock's.
// Undo works in both, and the step it would take back is held as what it
// takes back is (`undoAction`, `deskUndoHeld`): a superset of what
// `undoButton` holds locked.
export const PLAY_RULE = {
  // Live in both: what is played, not what the rig is built of.
  dial: { play: "live" },
  // The Song plate's Next (the plan's pull request 8): pedal C's job, which
  // never asks twice, so neither does the key that makes the same call.
  next: { play: "live" },
  // Its Back (the owner, 6 Dec 2026): a song back, one press as Next is.
  back: { play: "live" },
  bypass: { play: "live" },
  mute: { play: "live" },
  // Live mode's switch on the set-up screens: recording off for the night,
  // pressed at the end of a set, in Play, as Mute all is.
  live_mode: { play: "live" },
  master: { play: "live" },
  undo: { play: "live" },
  record: { play: "live" },
  tuner: { play: "live" },
  save: { play: "live" },
  start: { play: "live" },
  stop: { play: "live" },
  // Restart, beside a message that waits for a restart (the owner, 8
  // Dec 2026): a Stop and a Start in one, so live as they are, and asking
  // first as Stop does in Play.
  restart: { play: "live" },
  dismiss: { play: "live" },
  leave: { play: "live" },
  // The panel's Rigs and Setlists (the plan's pull request 10), opened by
  // the Rig plate's name and the Song plate: looking, which changes
  // nothing. What is in them is held or not by its own row.
  library: { play: "live" },
  // The panel's Takes (the plan's pull request 12, its second part): Open
  // folder, a take chosen, its stems played or saved, as the old page has
  // them locked. Nothing on the rig changes.
  takes: { play: "live" },
  // The visualiser's settings, in the panel's Help (the plan's pull request
  // 12, its third part): this browser's screensaver, as the old page's
  // foot line has them, which the lock never held. Nothing on the rig.
  visualiser: { play: "live" },
  // Picking a song from a setlist (the library's Go): live in both, one
  // press, even where it switches rig (the owner, 3 Dec 2026).
  song: { play: "live" },
  // Held in Play.
  add: { play: "held", why: "adding a plugin changes the rig's shape" },
  remove: { play: "held", why: "removing a plugin changes the rig's shape" },
  move: { play: "held", why: "moving a plugin changes the rig's shape" },
  pedal: { play: "held", why: "assigning a pedal changes what the board does" },
  amp_model: { play: "held", why: "changing the amp's model cuts the sound while it restarts" },
  amp_on: { play: "held", why: "turning the amp on restarts the rig" },
  add_amp: { play: "held", why: "adding an amp restarts the rig" },
  channel_volume: { play: "held", why: "a channel's volume is set in Edit, so a stray hand cannot move it" },
  panel: { play: "held", why: "a plugin's other controls open in Edit" },
  // A channel's More (the plan's pull request 9): its input, order, load
  // and remove, each held in Play already; the panel holding them opens in
  // Edit, as a plugin's does.
  channel_panel: { play: "held", why: "a channel's input, order, load and remove are changed in Edit" },
  blend: { play: "held", why: "a pedal's blend is set in Edit" },
  channel: { play: "held", why: "adding a channel changes the rig's shape" },
  input: { play: "held", why: "changing a channel's input changes the rig's shape" },
  // A channel's amp added or removed in its panel (ADR-0003): its file's
  // `amp:`, which Reload then plays.
  channel_amp: { play: "held", why: "adding or removing a channel's amp changes the rig's shape" },
  // The set-up screens (#408): opening them is looking, and every change
  // there is a draft until Save; Save itself is held, as every write of a
  // rig file or the machine file is.
  setup_save: { play: "held", why: "setting up inputs, amps and devices changes the rig's shape and the machine file" },
  load_channel: { play: "held", why: "loading a channel changes the rig's shape" },
  remove_channel: { play: "held", why: "removing a channel changes the rig's shape" },
  move_channel: { play: "held", why: "moving a channel changes the rig's shape" },
  reload: { play: "held", why: "a reload plays the rig's file as it is, which can change its shape" },
  setlist: { play: "held", why: "editing a setlist changes what C steps through" },
  switch: { play: "held", why: "switching rig changes the whole rig; a song can still be picked" },
  revert: { play: "held", why: "a revert switches the rig back to its file" },
  rig_file: { play: "held", why: "the rigs are made, saved as, renamed and deleted in Edit" },
};

// What Play does with `action`: "live" or "held".
export function playRule(action) {
  const row = Object.hasOwn(PLAY_RULE, action) ? PLAY_RULE[action] : null;
  return row ? row.play : "held";
}

// What the desk asks before it acts: null when the action goes ahead now
// (Edit, or live in Play), else what a held press says: `{text, title}`,
// `text` for the message line in two words, `title` the why, for the
// line's title and the held control's own.
export const PLAY_HELD_WORDS = "Edit first";
export function playHeld(locked, action) {
  if (!locked || playRule(action) !== "held") return null;
  return { text: PLAY_HELD_WORDS, title: `Held in Play: ${playWhy(action)}. Edit to change it.` };
}
function playWhy(action) {
  const row = Object.hasOwn(PLAY_RULE, action) ? PLAY_RULE[action] : null;
  return row && row.why ? row.why : "it changes the rig";
}

// The action an Undo step (GET /undo's `next`) would take back, by the
// rule's names: a live step by its `op`, the rest by their `act`. One not
// known is null, which the rule holds.
const UNDO_LIVE_ACTIONS = { parameter: "dial", parameters: "dial", amp: "dial", bypass: "bypass",
  move: "move", add: "add", remove: "remove", amp_model: "amp_model" };
const UNDO_FILE_ACTIONS = { pedal: "pedal", add_amp: "add_amp", load: "load_channel", revert: "revert",
  remove_channel: "remove_channel", reload: "reload", move_channel: "move_channel", channel: "channel",
  input: "input", save: "save", save_as: "rig_file", new_rig: "rig_file", delete: "rig_file" };
export function undoAction(next) {
  if (!next) return null;
  if (next.kind === "live") return UNDO_LIVE_ACTIONS[next.op] ?? null;
  if (typeof next.act === "string" && next.act.startsWith("setlist_")) return "setlist";
  return UNDO_FILE_ACTIONS[next.act] ?? null;
}

// The desk's Undo in Play, where the step it would take back is held:
// `{text, title}` as `playHeld`'s, the title in the desk's words, naming the
// step first ("move delay: held in Play, since moving a plugin changes the
// rig's shape. Edit to undo it."), or null (Edit, nothing to undo, or a
// step Play lets through). The rack's Undo keeps the lock's "Locked: …".
export function deskUndoHeld(answer, locked) {
  const next = answer && answer.ok && answer.body ? answer.body.next : null;
  if (!locked || !next) return null;
  const action = undoAction(next);
  if (!playHeld(true, action)) return null;
  return { text: PLAY_HELD_WORDS, title: `${next.label}: held in Play, since ${playWhy(action)}. Edit to undo it.` };
}

// The desk's Undo: the rack's Undo (`undoButton`'s view) on one key of
// fixed width. Where the agent holds a press for an answer (`ask`: "drop",
// unsaved changes; "restart", Sushi restarts), the key itself asks, as Stop
// will (DESIGN-REVIEW.md 4.2): it reads "Undo?" and a second press sends
// the answer. The message line tells why (`tell`); it never asks.
// Whether a held Undo (`ask`, `{what, seq}`: the step pressed, by its
// number) still stands: not once the next step is another (a change made
// since, here or elsewhere, or none left), nor once Undo cannot be pressed
// at all (`view`, `undoButton`'s, not pending: the lock on, nothing to
// undo). A second press then would answer for a step nobody was asked about.
export function deskAskStands(ask, answer, view) {
  if (!ask) return false;
  const next = answer && answer.ok && answer.body ? answer.body.next : null;
  return !view.disabled && !!next && next.seq === ask.seq;
}

// What Undo's last press said, for the message line (`undoOutcome`'s
// `{ok, text, title}`): `{ok, title, detail}`, the title in the page's own
// words. A refusal it could not name ("Not undone: " and the agent's reason
// cut short) is "Not undone", the reason in the detail.
export function deskUndoWords(said) {
  const title = !said.ok && /^Not undone: /.test(said.text) ? "Not undone" : said.text;
  return { ok: !!said.ok, title, detail: [title === said.text ? null : said.text, said.title].filter(Boolean).join("\n") || null };
}

// The desk's Undo while a drop's steps go (`name`, the plugin it moves):
// held, its title the busy word. A press between two steps of one run
// would take back the steps landed and the next with them (the agent keeps
// a run as one step), and the rest would land after it as a new one (the
// review of #300).
export function deskUndoMoving(name) {
  return { label: "Undo", disabled: true, armed: false, tell: null,
    title: `Moving ${name}…\nUndo waits until the move is done.` };
}

export function deskUndo(view, ask = null) {
  if (ask) {
    const tell = ask === "drop" ? "Undo again drops the unsaved changes" : "Undo again restarts the rig";
    return { label: "Undo?", disabled: false, armed: true, tell, title: `${tell}. Press again to do it; left alone, it is not done.` };
  }
  return { label: "Undo", disabled: !!view.disabled, armed: false, tell: null, title: view.title };
}

// The message line: one line that tells, of fixed height (REAL-RIG.md rule
// 3). The newest of what was said: the key that asks (`ask`, `{tell, n,
// at, tone}`: Undo's, red, or Edit's first press, `tone` "ask"), then what is running (`busy`, a few words), then the newest result
// (`items`, numbered and timed by `activitySeen`, as the activity zone's).
// `{text, title, tone, at}`: `text` is cut on the page, so `title` holds
// all of it; tone is "bad" (a refusal, a fault, a key asking), "busy", "ok"
// or "rest" (nothing to say), or the item's own `tone` where it has one
// (Muted: red, as the Mute key, though nothing was refused). The text is
// the result's title alone, the page's own few words ("Not muted"); what
// the agent said (`said`, `detail`: "500 Internal Server Error") is in the
// title only, never on the line.
// What waits or asks (an item of `tone` "info" or "ask": a pedal setting
// not playing yet) never holds the line over a failure that holds (`holds`,
// a red lamp's item, `deskLampItems`: the amp silent): the newest of those
// is said instead, and Messages has both. A refused press (a moment's, not
// the rig's state) and every other result are said newest first, as ever.
const DESK_WAITS = new Set(["info", "ask"]);
export function deskMessage(items, { ask = null, busy = null } = {}) {
  if (ask) return { text: ask.tell, title: ask.tell, tone: ask.tone || "bad", at: ask.at ?? null };
  if (busy) return { text: busy, title: busy, tone: "busy", at: null };
  const sorted = [...items].sort(newestFirst);
  const failing = sorted.find((i) => i.holds && i.ok === false);
  const newest = failing && sorted[0] && DESK_WAITS.has(sorted[0].tone) ? failing : sorted[0];
  if (!newest) return { text: "", title: "", tone: "rest", at: null };
  const text = newest.title;
  return { text, title: [text, newest.said, newest.detail].filter(Boolean).join("\n"),
    tone: newest.tone || (newest.ok ? "ok" : "bad"), at: newest.at ?? null };
}

// ---------------------------------------------------------------- the desk's rack (#desk)
// The rack on the desk (the UI plan of 2 Dec 2026, its pull request 5;
// #280's points 1, 5 and 6): a plugin is one rack unit of fixed height, its
// name at the left, up to three dials, its light at the far right. Eight
// units always show; fewer plugins leave blank plates, more scroll inside
// the rack's own frame. Which chain it shows is the rack's tabs
// (`rackTabs`): one per channel, then Master. app.js draws; these decide.

// Units showing, and dials a unit.
export const DESK_UNITS = 8;
export const DESK_DIALS = 3;

// A unit's dials: what can be turned, its own bypass or on switch left out
// (`ownSwitch`: the unit's light does that job, and two switches on one
// unit are one a player can leave off and not find). With a profile, its
// own choice of the most important, by its phone priorities (lowest first,
// among its primary controls), where it gives any; else, and with no
// profile, the first of what the rack's row shows (`primaryControls`, in its
// order). Up to `count`.
// A control the running plugin lacks or that Sushi will not set is not a
// dial: it could not be turned.
export function deskDials(unit, count = DESK_DIALS) {
  const panel = unit && unit.panel;
  if (!panel) return [];
  const turnable = (c) => !c.missing && !c.readOnly && !ownSwitch({ name: c.name });
  const primary = primaryControls(panel).filter(turnable);
  if (panel.mode === "profile") {
    const ranked = primary.filter((c) => c.phone !== null && c.visibility === "primary");
    if (ranked.length) return [...ranked].sort((a, b) => a.phone - b.phone).slice(0, count);
  }
  return primary.slice(0, count);
}

// The rack's places: the chain's units in order, then a blank plate (null)
// for each place left of the eight. Past eight, one place each, and the
// frame scrolls.
export function deskRackSlots(units, shown = DESK_UNITS) {
  const list = Array.isArray(units) ? units : [];
  return Array.from({ length: Math.max(shown, list.length) }, (_, i) => list[i] ?? null);
}

// A dial's pointer, in degrees from straight up, for a knob's travel `p`
// (0 to 1, `positionOf`): from 135° left of up to 135° right, as the
// rack's arcs sweep.
export function deskDialAngle(p) {
  return Math.round((-135 + clamp01(isNumber(p) ? p : 0) * 270) * 10) / 10;
}

// The marks round a desk dial (the owner's, 2 Dec 2026), so a setting is
// read at a glance: eleven, at 0, 10, ... 100 % of the pointer's own sweep
// (`deskDialAngle`), those at 0, 50 and 100 % long. `{at, angle, long}`.
export const DESK_DIAL_TICKS = 11;
export function deskDialTicks(count = DESK_DIAL_TICKS) {
  return Array.from({ length: count }, (_, i) => {
    const at = i / (count - 1);
    return { at, angle: deskDialAngle(at), long: i === 0 || i === (count - 1) / 2 || i === count - 1 };
  });
}

// A unit's light: lit when the plugin is on (`bypassed` false), dark when
// it is bypassed, and dark and not pressable when Sushi did not say (which
// way a press would go would be a guess). Its words: `label` for a screen
// reader, `title` what a press does.
export function deskLight(name, bypassed) {
  if (bypassed !== true && bypassed !== false) {
    return { on: false, known: false, label: `${name}: not known`, title: `Sushi did not say whether ${name} is on` };
  }
  return bypassed
    ? { on: false, known: true, label: `${name}: off`, title: `${name} is off. Press to switch it on.` }
    : { on: true, known: true, label: `${name}: on`, title: `${name} is on. Press to switch it off.` };
}

// A unit's own keys (the plan's pull request 6; #280's points 2 and 4):
// its ears, which move it (dragged, or ArrowUp and ArrowDown on the left
// one: the owner, 2 Dec 2026, in place of Move keys), Remove, and the
// pedal, between its dials and its light. Each is the old rack's own control
// and call (`move`, `removeUnit`, the pedal badge and its panel); these
// decide how each reads. `track` and `index`: the unit's chain and its place
// in it. `opts`: `locked` (Play), `removing` (its Remove sent and not yet
// answered), `removable` (`removable`'s, the old rack's), and `pedal`,
// `{shown, on}`: whether this rig has a pedal board at all (`pedalsShown`)
// and the controls on this unit (`pedalOnTarget`).
//
// Each: `held` (`playHeld`'s `{text, title}` in Play, else null: drawn in
// place, unlit, aria-disabled, a press says "Edit first"), `label` for a
// screen reader, `title` the detail. The ear: `up` and `down`, whether a
// step that way is possible (`canMove`), the title saying which is not at
// a chain's end. Remove: `off` when there is nothing a press could do (a
// unit that is the rig's own), `busy` while one is in flight; it is on every
// unit, the plugin on or off (#280.4). The pedal: `off` on a rig with no
// board, `lit` while a control is on it, as the light is lit while the
// plugin is on (#280.2).
export const DESK_DRAG_WORDS = "Drag to move";
export function deskUnitKeys(track, index, opts = {}) {
  const { locked = false, removing = false, removable: canRemove = true, pedal = {} } = opts;
  const units = track && Array.isArray(track.units) ? track.units : [];
  const name = units[index] ? units[index].name : "";
  const chain = track ? track.name : "";
  const moveHeld = playHeld(locked, "move");
  const up = canMove({ units }, index, "up"), down = canMove({ units }, index, "down");
  const end = !up && !down ? `${name} is alone in ${chain}: there is nowhere to move it.`
    : !up ? `${name} is first in ${chain}: it cannot go up.`
      : !down ? `${name} is last in ${chain}: it cannot go down.` : null;
  const removeHeld = playHeld(locked, "remove");
  const on = Array.isArray(pedal.on) ? pedal.on : [];
  const shown = !!pedal.shown;
  const pedalHeld = shown ? playHeld(locked, "pedal") : null;
  const said = on.map(pedalName).join(", ");
  const now = !shown ? "No pedal board on this rig." : on.length ? `${said} on ${name}.` : `No pedal on ${name}.`;
  const does = !shown ? null : on.length ? "Press to change it." : "Press to assign one.";
  return {
    ear: { held: moveHeld, up, down, label: `Move ${name}`,
      title: moveHeld ? `${DESK_DRAG_WORDS}.\n${moveHeld.title}`
        : [`${DESK_DRAG_WORDS}, or ArrowUp and ArrowDown. Undo puts it back.`, end].filter(Boolean).join("\n") },
    remove: { held: removeHeld, off: !canRemove, busy: !!removing, label: `Remove ${name}`,
      title: removeHeld ? removeHeld.title : !canRemove ? `${name} is the rig's own: it cannot be removed here.`
        : removing ? `Removing ${name}…` : `Remove ${name} from ${chain}, on or off. Undo puts it back.` },
    pedal: { held: pedalHeld, off: !shown, lit: shown && on.length > 0,
      label: `Pedal for ${name}: ${on.length ? said : "none"}`,
      title: pedalHeld ? `${now}\n${pedalHeld.title}` : [now, does].filter(Boolean).join(" ") },
  };
}

// A unit dragged by its ears (the owner, 2 Dec 2026): where it would land.
// `from`, its place; `dy`, how far the pointer has gone down (negative up)
// since the press, in pixels, the frame's own scroll counted in; `pitch`,
// one unit and the gap under it; `count`, the plugins on the chain (never a
// blank plate: a drop below the last plugin puts it last). The place it is
// nearest, from the first to the last.
export function deskDropIndex(from, dy, pitch, count) {
  if (!(count > 0) || !(pitch > 0)) return from;
  const places = (isNumber(dy) ? dy : 0) / pitch;
  // Half a place or more is a place, up as down.
  const to = from + Math.sign(places) * Math.round(Math.abs(places));
  return Math.min(count - 1, Math.max(0, to));
}

// Where each other unit sits while one is dragged from `from` towards `to`:
// shifted by a place (`pitch`, up negative) to make room, or not at all.
export function deskMakeRoom(i, from, to, pitch) {
  if (i === from || from === to) return 0;
  if (from < to && i > from && i <= to) return -pitch;
  if (to < from && i >= to && i < from) return pitch;
  return 0;
}

// The steps a drop sends: the old rack's own move, one place at a time
// (POST /live/move has no "to"), `count` of them `direction`. The agent
// keeps a run of moves of one plugin as one Undo step (history.py).
export function deskMoveSteps(from, to) {
  if (!Number.isInteger(from) || !Number.isInteger(to) || from === to) return { direction: null, count: 0 };
  return { direction: to < from ? "up" : "down", count: Math.abs(to - from) };
}

// The chain's plugins, in order, once the one at `from` is dropped at `to`:
// what the rack shows when the drop's moves have landed.
export function chainAfterDrop(order, from, to) {
  const out = Array.isArray(order) ? [...order] : [];
  if (!Number.isInteger(from) || !Number.isInteger(to) || from < 0 || from >= out.length) return out;
  const [moved] = out.splice(from, 1);
  out.splice(Math.min(out.length, Math.max(0, to)), 0, moved);
  return out;
}

// While a unit is dragged past eight, how far the frame scrolls each frame:
// the pointer within `edge` px of the frame's top (`top`) or bottom
// (`bottom`), or past it, scrolls that way, faster the nearer the edge, up
// to `most` px; elsewhere, not at all.
export const DESK_SCROLL_EDGE = 40;
export const DESK_SCROLL_MOST = 12;
export function deskDragScroll(y, top, bottom, edge = DESK_SCROLL_EDGE, most = DESK_SCROLL_MOST) {
  if (!isNumber(y) || !isNumber(top) || !isNumber(bottom)) return 0;
  const near = (into) => Math.ceil(most * Math.min(1, Math.max(0, (edge - into) / edge)));
  if (y < top + edge) return -near(y - top);
  if (y > bottom - edge) return near(bottom - y);
  return 0;
}

// How many plugins the open chain has past the eight that show (the owner,
// 2 Dec 2026): `{label, title}` for a place of its own in the rack's tab
// row, kept whether it says anything or not. "+1 more" past eight, and the
// title how many in all and that the rack scrolls; empty at eight or fewer.
export function deskRackCount(units, shown = DESK_UNITS) {
  const all = Array.isArray(units) ? units.length : 0;
  const past = Math.max(0, all - shown);
  if (!past) return { label: "", title: "" };
  return { label: `+${past} more`, title: `${all} plugins on this chain, ${shown} in sight: the rack scrolls to show the rest.` };
}

// Whether processor `name` is on the rig as `live` (GET /live) last read it,
// on any chain. Not read yet is not gone: true.
export function processorOnRig(live, name) {
  if (!live || !live.tracks || typeof live.tracks !== "object") return true;
  return Object.values(live.tracks).some((names) => Array.isArray(names) && names.includes(name));
}

// The rack with a dial held (HELDSLOT; the owner's choice A, 5 Dec 2026:
// "nothing moves" is the desk's first rule, and a hold lasts seconds).
// `held` is the plugin whose dial has the hand now (null: none), `was` the
// one held when the rack was last drawn, `live` the rig as last read.
// Held, the places stay as they were drawn (`hold`), whatever was added,
// moved or removed elsewhere: nothing is drawn again under the hand, so
// nothing is drawn twice or dropped (the rack drawn again around a place
// kept for the hand did both). Let go, the chain as it is now; and where
// the held plugin was removed meanwhile, `gone` says so on the line, in
// two words, the detail in its title. A turn goes to its plugin by its
// name, the agent's id for it, never by its place, and to nothing once it
// has gone (`processorOnRig`).
export function deskRackHold(held, was, live) {
  if (held) return { hold: true, was: held, gone: null };
  const gone = was && !processorOnRig(live, was)
    ? { text: "Removed elsewhere",
      title: `${was} was removed elsewhere while its dial was held: nothing was sent to it after. The rack shows the chain as it is now.` }
    : null;
  return { hold: false, was: null, gone };
}

// ---------------------------------------------------------------- the desk's panel (#desk)
// The panel (the UI plan of 2 Dec 2026, its pull request 7; #280.3): one
// panel that opens over the rack. Its first use is all of one plugin's
// controls, on or off, opened by the unit's More key. Later pull requests
// give it tabs of its own (rigs, setlists, plugins, pedals, takes, help).
// app.js draws; these decide.

// A unit's More key: `held` (`playHeld`'s, "panel": a plugin's other
// controls open in Edit, #280.3) or null; `open`, whether the panel shows
// this plugin now (never while held). `label` the key's one word, `aria`
// for a screen reader, `title` the detail.
export const DESK_MORE_WORDS = "More";
export function deskMoreKey(name, { locked = false, open = false } = {}) {
  const held = playHeld(locked, "panel");
  const shown = !held && !!open;
  return {
    label: DESK_MORE_WORDS, held, open: shown,
    aria: `All of ${name}'s controls`,
    title: held ? `All of ${name}'s controls.\n${held.title}`
      : shown ? `${name}'s controls are open. Press to close them.`
        : `All of ${name}'s controls and its pedal, on or off.`,
  };
}

// Whether the panel stays open on the plugin it shows. It is kept by the
// plugin's name, never by its place, so a plugin moved keeps it. `open`:
// `{name, tab, run}`, what was opened, on which of the rack's tabs, in which
// run of the rig (`runKey`), or null. `now`: `locked` (Play), `run` (null
// while /health does not answer, which says nothing of the rig), `tab` (the
// rack's open tab) and `names` (the plugins on that tab's chain, as drawn).
// The panel closes (null) in Play, on another run (a switch, a restart),
// on another tab, and when its plugin is gone from the chain (removed, here
// or elsewhere); else it stays (`open`).
//
// What it shows is its `kind` too (the plan's pull request 9): "plugin"
// (or none, as before it had one) or "channel", a channel's input, order,
// load and remove, opened by the Mix plate's More. A plugin and a channel
// may share a name, so the kind is part of what it is kept by. A channel's
// is kept by its name among the running rig's channels (`now.channels`),
// whichever of the rack's tabs is open, and closes as a plugin's does in
// Play, on another run, and when its channel is gone.
//
// And "library" (the plan's pull request 10): its `name` is the tab shown,
// one of DESK_LIBRARY_TABS, and `from` the key that opened it. Rigs and
// Setlists are for Play as much as Edit (a song picked, a rig started), and
// a switch made from them is what they are for, so the library is kept in
// Play, across runs and whichever of the rack's tabs is open: only Close,
// Escape, its opener again, another use of the panel or another screen
// closes it.
//
// And "amp" (the plan's pull request 12): the amp's model and levels,
// opened by the amp's pinned unit (`DESK_AMP`, its only name). Kept as a
// plugin's is, but by whether the amp's unit is on the open tab
// (`now.amp`) rather than by the chain's names: it closes in Play, on
// another run, and on another tab.
export const DESK_PANEL_KINDS = ["plugin", "channel", "library", "amp"];
export function deskPanelKind(open) {
  return open && (open.kind === "channel" || open.kind === "library" || open.kind === "amp") ? open.kind : "plugin";
}
export function deskPanelShows(open, kind, name) {
  return !!open && deskPanelKind(open) === kind && open.name === name;
}
export function deskPanelKept(open, now = {}) {
  if (!open || typeof open.name !== "string") return null;
  if (open.kind !== undefined && !DESK_PANEL_KINDS.includes(open.kind)) return null;
  if (deskPanelKind(open) === "library") return DESK_LIBRARY_TABS.some((t) => t.id === open.name) ? open : null;
  if (now.locked) return null;
  if (now.run !== null && now.run !== undefined && now.run !== open.run) return null;
  if (deskPanelKind(open) === "channel") return (Array.isArray(now.channels) ? now.channels : []).includes(open.name) ? open : null;
  if (now.tab !== open.tab) return null;
  if (deskPanelKind(open) === "amp") return open.name === DESK_AMP && now.amp === true ? open : null;
  const names = Array.isArray(now.names) ? now.names : [];
  return names.includes(open.name) ? open : null;
}

// ---------------------------------------------------------------- the desk's amp and limiter (#desk)
// The plan's pull request 12, its first part (the rack side): two things
// the mock-ups never showed, given a home on the rack. The amp, where the
// running rig has one, is a unit pinned at the head of the chain it plays
// in front of (the old rack's own choice of tab, `ampTab`); the master's
// limiter (#137) a unit pinned at the foot of the Master tab. Each looks as
// a plugin's unit does (one fixed height, its name cut with all of it in
// its title, its light at the far right, at the same place) and each takes
// one of the eight places, so the frame never grows: the chain beside it
// has seven in sight, and scrolls past them. Neither has ears that move it
// or a Remove, since what puts them there is the rig, not the player. The
// amp's More opens its panel: the old amp card's model, notes, levels,
// Quality and model picker. The limiter has nothing to set, as on the old
// Master tab. Every call is the old card's (`ampParameterCall`,
// `ampModelCall`, `addAmpCall`, the restart with the amp); app.js draws,
// these decide.

// The amp's name as the panel keeps it (`deskPanelKept`'s `{kind: "amp"}`).
export const DESK_AMP = "amp";

// Whether the running rig has an amp: /health's rig names the model it was
// started with, or a Carla among its children (as the Status plate's Amp
// lamp asks). It changes only with the run: a rig gains or loses its amp by
// a restart.
export function deskHasAmp(health) {
  const rig = health && health.ok ? health.body.rig || {} : {};
  return !!rig.running && !!(rig.amp_model || (rig.children || {}).amp);
}

// The channels of the running rig with an amp of their own (#128,
// ADR-0003): /health's children `amp-<channel>`, the supervisor's name for
// each one's Carla (`amp.amp_child`), in its order. A channel gains or
// loses one by a restart, as the shared amp's Carla comes and goes.
export function deskChannelAmps(health) {
  const rig = health && health.ok ? health.body.rig || {} : {};
  if (!rig.running) return [];
  return Object.keys(rig.children || {}).filter((k) => k.startsWith("amp-") && k.length > 4).map((k) => k.slice(4));
}

// Whose amp the pinned unit on `tab` is: the channel's own (`own`,
// `deskChannelAmps`) for a channel that has one, else null, the shared
// amp's (`deskRackPins` pins it on its own tab only).
export function deskAmpWhose(tab, own = []) {
  return !!tab && !tab.master && Array.isArray(own) && own.includes(tab.id) ? tab.id : null;
}

// The amp's unit on its own (AMPALONE; the old rack's card on its own,
// #135): while no chain of this run has been read there are no tabs, and
// with none the amp would be nowhere, so Carla's levels could not be
// turned. It stands at the head of the frame where the rig has an amp
// (`has`, /health's word), no chain of this run is kept (`kept`), and
// Sushi was asked for the chains and did not answer (`failed`: the rig up,
// the agent not busy, GET /live failing), from the first poll or a new
// run's first polls. A restart's own while (the agent busy) is held blank,
// as it was. Once alone (`was`) it stays so while the agent does not
// answer (`known` false: /health failing, nothing known of the rig) and
// while the agent is busy (`busy`) on the run it went alone on (`sameRun`),
// as the chains are kept through both (`deskKeep`): only another run, or
// the rig going down or without an amp, takes it away. And once a chain is
// read, it stays so while that chain is held back for its first draw
// (`held`) or a hand is on its dial (`pressed`): it never goes and comes
// back, nor goes from under a press. Then it is in its own tab, as the rack
// decides (`placeAmp`): where that is the tab open, in the same place.
export function deskAmpAlone({ known = true, has = false, kept = false, failed = false, busy = false, sameRun = false,
  held = false, pressed = false, was = false } = {}) {
  if (kept) return false;
  if (!known) return !!was;
  if (!has) return false;
  if (failed) return true;
  return !!was && ((!!busy && !!sameRun) || !!held || !!pressed);
}

// What the rack's open `tab` (`rackTabs`') pins: the amp at its head where
// it is the amp's tab (`ampOn`, the old rack's `placeAmp`) and the rig has
// an amp (`amp`), the limiter at the foot of Master. `places`: the chain's
// places in sight beside them, each pinned unit taking one of the eight.
// `alone`: the amp on its own (`deskAmpAlone`), before any tab: the amp
// and seven blank places.
export function deskRackPins(tab, { ampOn = null, amp = false, alone = false, own = [] } = {}) {
  if (alone) return { amp: true, limiter: false, places: DESK_UNITS - 1 };
  // A channel's own amp (ADR-0003) pinned at the head of its own chain, as
  // the shared amp is at the head of the chain it plays in front of.
  const pinAmp = !!deskAmpWhose(tab, own) || (!!tab && !tab.master && !!amp && tab.id === ampOn);
  const limiter = !!tab && !!tab.master;
  return { amp: pinAmp, limiter, places: DESK_UNITS - (pinAmp ? 1 : 0) - (limiter ? 1 : 0) };
}

// A desk dial's value, as its unit shows it and in full (the review of
// pull request 12): `short` the number alone, its unit dropped ("−3.0" for
// "−3.0 dB", "23" for "23 %"), so the value fits the room a unit's dial has
// beside it; `full` all of it, for the pair's title and the dial's
// `aria-valuetext`. Words ("on", "not sent", a choice's label) are shown as
// they are. `text` is what the control's own formatting says
// (`formatValue`, `ampText`). The panel's typed fields show `full`.
export function deskDialText(text) {
  const full = typeof text === "string" ? text : String(text ?? "");
  const m = /^([−-]?(?:\d+(?:\.\d+)?|∞)) (\S+)$/.exec(full);
  return { short: m ? m[1] : full, full };
}

// An amp level's name on its unit: the word before "Lvl" or "Level"
// ("Input", "Output"), all of it in the pair's title and the panel.
export function deskAmpLevelName(label) {
  const name = typeof label === "string" ? label : "";
  return name.replace(/\s+(?:Lvl|Level)$/i, "") || name;
}

// The amp's unit, from the old card's view (`card`, `ampCard`'s): `{state,
// kind, name, title, dials, light}`. `name` is the model's, as the old card
// and the stage name it (by its file), cut on the unit, all of it in
// `title` with what the file calls itself. `dials` are the levels the old
// card puts on faders, up to three, in its order. The light only shows: lit
// while the amp plays its model (Carla running, its links made, the model
// read), dark otherwise, the why in its title; the amp has no switch of its
// own here, and nothing is invented for one. Null while the card is hidden
// (no rig, the agent busy): the unit keeps what it last showed.
// A channel's own amp (`card.channel`, ADR-0003) is said as that
// channel's ("board's amp: Clean Room"), on the unit, its light and `aria`.
export function deskAmpUnit(card) {
  if (!card || card.state === "hidden") return null;
  const ch = card.channel || null;
  const who = ch ? `${ch}'s amp` : "Amp";
  const the = ch ? `${ch}'s amp` : "the amp";
  const dark = (label, title) => ({ on: false, label, title });
  if (card.state === "failed") {
    const why = `${ch ? `${ch}'s amp` : "The amp"} could not be read: ${card.why}`;
    return { state: "failed", kind: "Amp", name: "Not read", title: why, dials: [], light: dark(`${who}: not known`, why),
      aria: `${who}: not read`, channel: ch };
  }
  if (card.state !== "up") {
    const why = card.why || "This rig has no amp.";
    return { state: card.state, kind: "Amp", name: "No amp", title: why, dials: [], light: dark(`${who}: none`, why),
      aria: `${who}: none`, channel: ch };
  }
  const m = card.model;
  const name = m ? m.name : "No model";
  const title = m ? [`${who}: ${m.name}`, m.stored, m.declared ? `It calls itself ${m.declared}` : null].filter(Boolean).join("\n")
    : `${who}: no model named.`;
  const fault = card.down ? `${ch ? `${ch}'s Carla` : "Carla"} is not running: restart the rig to bring ${the} back.`
    : card.unwired ? card.unwired.title : m && m.problem ? m.problem : !m ? `${ch ? `${ch}'s amp` : "The amp"} names no model.` : null;
  return {
    state: "up", kind: "Amp", name, title, aria: `${who}: ${name}`, channel: ch,
    dials: card.faders.slice(0, DESK_DIALS).map((f) => ({ ...f, short: deskAmpLevelName(f.label) })),
    light: fault ? dark(`${who}: not playing`, `${who}: ${fault}`)
      : { on: true, label: `${who}: playing`, title: `${who}: playing ${name}.\nIts light only shows: ${the} is not switched off from here.` },
  };
}

// The amp's More: as a plugin's (`deskMoreKey`), held in Play by the same
// row ("panel": the panel opens in Edit), in the amp's own words. Off while
// the amp is on its own (`alone`, `deskAmpAlone`): its panel is a run's,
// and no chain of this run is read, so it would close as it opened; Play's
// reason comes first, as on every key. Its word stays More; a press says
// "Not yet" on the line, why in its title.
// `channel`: a channel's own amp's More, in that channel's words.
export function deskAmpMore({ locked = false, open = false, alone = false, channel = null } = {}) {
  const the = channel ? `${channel}'s amp` : "the amp";
  const The = channel ? `${channel}'s amp` : "The amp";
  const held = playHeld(locked, "panel") ? { text: PLAY_HELD_WORDS,
    title: `Held in Play: ${the}'s model is changed in Edit; its levels are on its unit. Edit to change it.` } : null;
  const off = !held && alone ? { text: "Not yet",
    title: `Sushi is not answering: ${the}'s panel opens once its chain is read. Its levels are on its unit.` } : null;
  const shown = !held && !off && !!open;
  const stop = held || off;
  return {
    label: DESK_MORE_WORDS, held, off, open: shown, aria: `${The}'s model and levels`,
    title: stop ? `${The}'s model and levels.\n${stop.title}`
      : shown ? `${The}'s model and levels are open. Press to close them.`
        : `${The}'s model, its levels and the model picker.`,
  };
}

// The amp's panel, from the old card's view (`card`, `ampCard`'s, read
// with no lock: Play is the rule's, here): `{model, notes, faders, shown,
// picker, load}`, or null where there is no amp up. `model` and each of
// `notes` are `{text, title}`, the text a word or a few (cut on the page),
// all of it in the title (the review's observation 29). `picker`: the old
// picker's models, the one chosen (`value`), and why it cannot be used.
// `load`, the key that loads the model chosen: `{label, held, off, busy,
// armed, armKey, title, aria, tell}` as a channel's keys are. Held in Play
// ("amp_model", as the lock refused it); off with nothing chosen, or where
// the old picker was off (the retired panel, Carla down, a run this agent
// did not start, the models unreadable); busy while a change is in
// flight (`pending`). A model change restarts the amp and cuts its sound,
// so it asks on its own key, as the old card asked "Restart amp?": a first
// press arms it ("Restart?", `arm`, the desk's armed key), a second loads.
// `opts`: `locked`, `choice` (the model chosen), `pending`, `arm`.
//
// A channel's own amp (`card.channel`, ADR-0003): the same panel, on its
// own Load (its arm key is the channel's), and saying that its Carla alone
// restarts, that channel going quiet meanwhile and the others playing on.
export function deskAmpPanel(card, opts = {}) {
  const { locked = false, choice = null, pending = null, arm = null } = opts;
  if (!card || card.state !== "up") return null;
  const ch = card.channel || null;
  const who = ch ? `${ch}'s amp` : "Amp";
  const restarts = ch ? `${ch}'s amp restarts, and the other channels keep playing` : "the amp restarts";
  const m = card.model;
  const model = m
    ? { text: m.name, title: [`${who}: ${m.name}`, m.stored, m.declared ? `It calls itself ${m.declared}` : null].filter(Boolean).join("\n") }
    : { text: "No model", title: `${ch ? `${ch}'s amp` : "The amp"} names no model.` };
  const notes = [];
  const note = (title, bad, text = shortSaid(title)) => notes.push({ text, title, bad });
  if (card.panel) note(card.note || "The rig was started with the retired panel.", false, "Started with the panel");
  if (card.down) note("Carla is not running: restart the rig to bring the amp back.", true, "Carla down");
  if (card.unwired) note(card.unwired.title, true, card.unwired.text);
  if (m && m.problem) note(m.problem, true);
  if (m && m.warning) note(m.warning, false);
  const options = card.picker.options;
  const chosen = choice ? options.find((o) => o.model === choice && o.usable) || null : null;
  const armKey = deskArmKey("model", ch ? `${DESK_AMP}:${ch}` : DESK_AMP);
  const held = playHeld(locked, "amp_model");
  const busy = !held && !!pending;
  const why = card.picker.why;
  const off = held || busy ? null
    : why ? { text: "Can't change", title: why }
      : !chosen ? { text: "Choose first", title: "Choose a model to load first." } : null;
  // Asked over the model playing then (`arm.over`): a model loaded
  // underneath it, from another tab say, lets it go, since the question
  // was asked of another amp.
  const playing = m ? m.stored : null;
  const armed = !held && !busy && !off && !!arm && arm.key === armKey && (arm.over === undefined || arm.over === playing);
  const base = chosen ? `Load ${chosen.label}` : "Load a model";
  const tell = armed ? `Press Load again to load ${chosen.label}: ${restarts}` : null;
  const load = {
    label: armed ? DESK_ARM_WORDS.restart : "Load", held, off, busy, armed, armKey, aria: base, tell, playing,
    title: held ? `${base}.\n${held.title}`
      : busy ? `Loading ${modelName(pending)}…`
        : off ? `${base}.\n${off.title}`
          : armed ? `${tell}.\nLeft alone, it is not done.`
            : ch ? `${base}: ${ch}'s amp restarts on it, and ${ch}'s sound cuts out meanwhile; the other channels keep playing. Press twice: a first press asks. Undo puts the model back.`
              : `${base}: the amp restarts on it, and its sound cuts out meanwhile. Press twice: a first press asks. Undo puts the model back.`,
  };
  return {
    model, notes, faders: card.faders, shown: card.shown,
    picker: { options, value: chosen ? chosen.model : "", disabled: !!held || !!why, title: held ? held.title : why || null },
    load,
  };
}

// The channel the amp plays in front of, by the running rig's file
// (`filed`, its channels): the first fed from the guitar's input, else the
// first. Where a rig with no amp is offered one (`deskAmpOffer`), it is
// offered in that channel's panel. Null with no file read.
export function deskAmpChannel(filed, place = ampPlace(null)) {
  const all = Array.isArray(filed) ? filed : [];
  // On the amp's role (`ampPlace`), and not `amp: none` there (#128's review, M3).
  const c = all.find((x) => x && x.input === place.role && x.amp !== "none" && !place.dry.includes(x.name))
    || all[0] || null;
  return c ? c.name : null;
}

// What the old card offered a rig with no amp (`card`, `ampCard`'s
// "none"), in the panel of the channel the amp would play in front of
// (`deskAmpChannel`, `channel`): **Amp on**, for a run started with no amp
// whose file has one (the rig restarted with it), or **Add amp**, for a
// file with none (a model of amp/models written into it, and the rig
// restarted with it). Each restarts the rig, so each asks on its own key,
// as With amp does: a first press arms it ("Restart?"), a second acts. A
// refusal over unsaved changes arms it again (`arm.what` "discard",
// "Drop?"), and a press then drops them, as the old card's "Restart anyway"
// and "Add anyway" did. Held in Play ("amp_on", "add_amp"). Null where
// neither is offered. `{which, rig, options, value, words, key}`; `key` as
// a channel's keys. `opts`: `locked`, `choice` (the model chosen to add),
// `arm`, `busy` (an add or a start, stop or restart in flight).
export function deskAmpOffer(card, opts = {}) {
  const { locked = false, choice = null, arm = null, busy: running = false, channel = "" } = opts;
  if (!card || card.state !== "none" || (!card.ampOn && !card.addAmp)) return null;
  const add = !!card.addAmp;
  const rig = add ? card.addAmp.rig : card.ampOn.rig;
  const which = add ? "ampadd" : "ampon";
  const word = add ? "Add amp" : "Amp on";
  const armKey = deskArmKey(which, channel);
  const held = playHeld(locked, add ? "add_amp" : "amp_on");
  const options = add ? card.addAmp.options : [];
  const chosen = add && choice ? options.find((o) => o.model === choice && o.usable) || null : null;
  const why = add ? card.addAmp.why : card.ampOn.why;
  const busy = !held && !!running;
  const off = held || busy ? null
    : why ? { text: "Can't now", title: why }
      : add && !chosen ? { text: "Choose first", title: `Choose a model to add to ${rig} first.` } : null;
  const asked = !held && !busy && !off && !!arm && arm.key === armKey ? arm.what || "restart" : null;
  const base = add ? (chosen ? `Add ${chosen.label} to ${rig}` : `Add an amp to ${rig}`) : `Restart ${rig} with its amp`;
  const tell = !asked ? null
    : asked === "discard" ? `Unsaved changes: press ${word} again to drop them and restart ${rig}`
      : add ? `${rig} gains ${chosen.label} and restarts: press Add amp again` : `${rig} restarts with its amp: press Amp on again`;
  return {
    which, rig, options, value: chosen ? chosen.model : "",
    words: { text: "No amp", title: card.why || `${rig} has no amp.` },
    key: {
      label: asked ? DESK_ARM_WORDS[asked] : word, held, off, busy, armed: !!asked, armKey, aria: base, tell,
      title: held ? `${base}.\n${held.title}`
        : busy ? "Waiting for the rig…"
          : off ? `${base}.\n${off.title}`
            : asked ? `${tell}.\nLeft alone, it is not done.`
              : add ? `${base}: its file gains the amp, and the rig restarts with it, the sound cut meanwhile. Press twice: a first press asks.`
                : `${base}: the sound cuts out while it restarts. Press twice: a first press asks.`,
    },
  };
}

// ---------------------------------------------------------------- a channel's amp on its strip (ADR-0003)
// ADR-0003's "What the desk needs": on a channel's strip, whether it plays
// through an amp; in its panel, Add amp or Remove amp. What plays is the
// run's (/health's children for a channel's own amp, GET /amp's place for
// the shared one); what Add and Remove change is the rig's file, through
// the set-up screen's own save of it (POST /rigs/{rig}/layout,
// `setupWithChannelAmp`, `setupLayoutBody`), which Reload then plays.

// A strip's amp tag: `{kind, text, title}`, kind "own", "shared" or
// "none", or null on a rig with no amp at all (every strip would say it).
// `own`, the channels with their own amps (`deskChannelAmps`); `shared`,
// whether the rig runs the shared amp (`deskHasAmp`), which plays in front
// of each channel on its role but those set to no amp (`place`,
// `ampPlace`); `filed`, the running rig's file's channels, for each one's
// input (null while not read: no tag for the shared amp's channels then).
export function deskStripAmp(name, { own = [], shared = false, place = ampPlace(null), filed = null } = {}) {
  if (Array.isArray(own) && own.includes(name)) {
    return { kind: "own", text: "Amp", title: `${name} plays through an amp of its own. Its model and levels are on its chain's amp unit.` };
  }
  if (shared) {
    const c = Array.isArray(filed) ? filed.find((x) => x && x.name === name) || null : undefined;
    if (c === undefined) return null;
    if (c && c.input === place.role && !place.dry.includes(name)) {
      return { kind: "shared", text: "Amp", title: `${name} plays through the shared amp, on ${place.role}.` };
    }
  } else if (!(Array.isArray(own) && own.length)) return null;
  return { kind: "none", text: "Dry", title: `${name} has no amp: it plays dry.` };
}

// The channel panel's amp: what `name` has in the rig's file and the key
// that adds or removes it there (`raw`, GET /rigs/{rig}/layout's, read as
// the panel opens and after each write). Null on a rig of no amp form
// (`setupAmpForm` "none"), where the panel's offer is the old card's
// (`deskAmpOffer`: Add amp writes the shared amp, Amp on restarts with it),
// and while the file is not read. In the rig's own form, as the set-up
// screen gives it (Sonny, 24 Dec): with one shared amp, a channel on its
// input is behind it (Remove amp writes `amp: none`, and it plays dry) or
// set to no amp (Add amp takes that away); one on another input cannot be
// put behind it (an amp per channel, in Set up, amps a second input). With
// an amp per channel, a channel has its own amp (Remove amp takes it out)
// or none (Add amp gives it one of the models chosen, `choice`, from
// amp/models, `models`). Each acts at once on the file, as Apply does
// (Undo takes it back), held in Play ("channel_amp"); nothing plays it
// until Reload. `plays`: what the run has for the channel ("own",
// "shared", "none" or null), said beside the file's where they differ.
// `{which, rig, now, value, model, picker, options, words, key}`; `key` as
// a channel's keys, `value` and `model` what `setupWithChannelAmp` takes.
export function deskChannelAmpKey(name, opts = {}) {
  const { raw = null, rig = null, locked = false, writing = false, choice = null, models = null, plays = null } = opts;
  if (!rig || !raw || typeof raw !== "object") return null;
  const form = setupAmpForm(raw);
  // An empty or blank `amp:` is the shared amp's form but no amp (#478,
  // `rigedit.has_amp`): it holds nothing, so where no channel has an amp of
  // its own the old card's Add amp, which writes a real shared amp in its
  // place, is the offer.
  if (form === "none" || !setupHasAmp(raw)) return null;
  const c = (Array.isArray(raw.channels) ? raw.channels : []).find((x) => x && x.name === name) || null;
  const words = (text, title) => ({ text, title });
  const key = (label, base, { off = null, busy = false, title = base } = {}) => {
    const held = playHeld(locked, "channel_amp");
    const stop = held ? null : off;
    const going = !held && !stop && busy;
    return { label, held, off: stop, busy: going, armed: false, armKey: deskArmKey("chanamp", name), aria: base, tell: null,
      title: held ? `${base}.\n${held.title}` : stop ? `${base}.\n${stop.title}` : going ? "Waiting for the file to be written…" : title };
  };
  // Beside a channel's own amp, an empty or blank rig-level `amp:` (#473's
  // fourth review, L1): a file the compiler refuses, of neither form, so
  // neither form's key is offered (Remove amp read it as the shared amp's,
  // and wrote over the channel's own amp). Set up's Amps, or the shared
  // amp's model there, mends it; the desk writes nothing.
  if (setupEmptyAmp(raw)) {
    const why = `${rig}'s file has an empty rig-level amp: (${raw.amp === null ? "blank" : "{}"}), which the compiler refuses: `
      + "name a model for the shared amp, or leave amp: out. Set up's Amps, or the shared amp's model there, mends it.";
    const off = { text: "Not offered", title: why };
    return { which: "chanamp", rig, now: null, value: null, model: null, picker: false, options: [],
      words: words("Empty amp: in file", why), key: key("Amp", `Change ${name}'s amp`, { off }) };
  }
  if (!c) {
    return { which: "chanamp", rig, now: null, value: null, model: null, picker: false, options: [],
      words: words("Not in file", `${name} is not in ${rig}'s file: it plays from an earlier one.`),
      key: key("Add amp", `Give ${name} an amp`, { off: { text: "Not in file", title: `${name} is not in ${rig}'s file.` } }) };
  }
  const now = setupChannelAmp(raw, c);
  const add = now === "none";
  const role = setupSharedInput(raw);
  // A synth channel (#286) has no audio in for a NAM: the compiler refuses
  // an amp on one in either form, so neither is offered (#473's review, L1).
  const synth = c.input === "midi";
  const noAudio = { text: "Not offered", title: `${name} is a synth channel (input: midi), with no audio input for an amp: an amp goes only on an audio channel.` };
  const value = form === "shared" ? (add ? "shared" : "none") : (add ? "own" : "none");
  const listed = models && models.ok ? models.body.models || [] : [];
  const options = form === "channel" && add && !synth ? listed.map((m) => ({
    model: `${SETUP_MODELS_DIR}${m.model}`, usable: !!m.usable, why: m.why || null, declared: m.declared || null,
    label: modelName(m.model) + (!m.usable ? " (cannot be played here)" : ""),
  })) : [];
  const chosen = choice ? options.find((o) => o.model === choice && o.usable) || null : null;
  const fileWords = now === "own" ? `Own amp · ${modelName(c.amp.model)}` : now === "shared" ? "Shared amp" : "No amp";
  const fileTitle = now === "own" ? `${name} has an amp of its own in ${rig}'s file: ${modelName(c.amp.model)}.`
    : now === "shared" ? `${name} is behind the shared amp in ${rig}'s file, on ${role}.`
      : synth ? `${name} is a synth channel in ${rig}'s file: it has no audio input for an amp.`
        : `${name} has no amp in ${rig}'s file: it plays dry.`;
  const differs = plays !== null && plays !== undefined && plays !== now;
  const said = words(differs ? `${fileWords} · Reload` : fileWords,
    differs ? `${fileTitle}\nIt plays ${plays === "own" ? "an amp of its own" : plays === "shared" ? "behind the shared amp" : "dry"} until Reload plays the file.` : fileTitle);
  let label, base, title, off = null;
  if (form === "shared" && add) {
    label = "Add amp";
    base = `Put ${name} behind the shared amp`;
    if (synth) off = noAudio;
    else if (c.input !== role) {
      off = { text: "Not offered", title: `The shared amp is on ${role}, and ${name} is on ${c.input}: the shared amp serves one input. An amp per channel, in Set up, amps a second input.` };
    }
    title = `${base} again, in ${rig}'s file. Reload plays it.`;
  } else if (form === "shared") {
    label = "Remove amp";
    base = `Take ${name} out from behind the shared amp`;
    title = `${base}, in ${rig}'s file (amp: none): it plays dry, the other channels on ${role} still behind it. Reload plays it.`;
  } else if (add) {
    label = "Add amp";
    base = chosen ? `Give ${name} its own amp, ${chosen.label}` : `Give ${name} an amp of its own`;
    if (synth) off = noAudio;
    else if (!models) off = { text: "Reading", title: "Reading amp/models…" };
    else if (!models.ok) off = { text: "Can't now", title: `amp/models could not be listed: ${models.reason}` };
    else if (!chosen) off = { text: "Choose first", title: `Choose a model for ${name}'s amp first.` };
    title = `${base}, in ${rig}'s file: a NAM in a Carla of its own, whose CPU on the rig is not measured yet. Reload plays it.`;
  } else {
    label = "Remove amp";
    base = `Take ${name}'s own amp out`;
    title = `${base} of ${rig}'s file: ${name} plays dry. Reload plays it.`;
  }
  return { which: "chanamp", rig, now, value, model: chosen ? chosen.model : null, picker: form === "channel" && add && !synth,
    options, choice: chosen ? chosen.model : "", words: said, key: key(label, base, { off, busy: writing, title }) };
}

// The limiter's unit on the Master tab (#137): the old Master tab's
// read-only line (`limiterLine`), as a unit pinned at its foot. `{name,
// line, title, on, warn}`: `line` is short and cut on the page, `title`
// the old line whole (the review's observation 29). Its light only shows:
// lit while the limiter is in and not bypassed. Null off the master.
export function deskLimiter(track, live) {
  const said = limiterLine(track, live);
  if (!said) return null;
  if (!said.present) {
    return { name: "Limiter", line: "None · restart to put it in", title: said.text, on: false, warn: true,
      label: "Limiter: none" };
  }
  if (said.bypassed) {
    return { name: "Limiter", line: "Bypassed · restart the rig", title: said.text, on: false, warn: true,
      label: "Limiter: bypassed" };
  }
  // Its threshold not read from Sushi: the ceiling is not stated as fact
  // (the old line's fallback says the rig's own −1 as if read).
  if (!said.read) {
    return { name: "Limiter", line: "Ceiling not read · not set from here", on: true, warn: false, label: "Limiter: in",
      title: `Limiter: mda Limiter, last on the master. Its ceiling was not read from Sushi; the rig sets it at ${minus(LIMITER_CEILING_DBFS.toFixed(1))} dBFS. A safety net the rig always has, not set from here.` };
  }
  return { name: "Limiter", line: `${said.ceiling} ceiling · not set from here`, title: said.text, on: true, warn: false,
    label: "Limiter: in" };
}

// ---------------------------------------------------------------- the desk's left column (#desk)
// Tuner, Song and Record (the plan's pull request 8; the review's
// observations 31, 33, 34 and 35). Three plates of fixed size whose parts
// never move: only words, lights, the tuner's needle and the meters change.
// Each reads what the stage already reads (GET /tuner, /health's setlist,
// GET /record and its levels) through the stage's own decisions
// (`tunerView`, `songBand`, `recordBar`, `spaceView`), and its keys make the
// stage's calls. Nothing here is new to the agent.

// The Tuner plate: `{note, octave, cents, word, tone, needle, has, title}`.
// `tunerView`'s reading, always shown: a rig with no tuner says "No tuner",
// one hearing nothing "No note", both greyed with the needle at the centre,
// so the plate is the same whatever it hears. `needle` is 0 to 100 along
// the scale, −50 cents at 0. `tone` "in", "off" or "none".
export function deskTuner(answer) {
  const body = answer && answer.ok ? answer.body : null;
  const said = body && typeof body.state === "string" ? body.state : null;
  if (said && TUNER_ABSENT.includes(said)) {
    const why = body.reason ? ` ${body.reason[0].toUpperCase()}${body.reason.slice(1)}.` : "";
    return { note: "—", octave: "", cents: "—", word: "No tuner", tone: "none", needle: 50, has: false,
      title: `Tuner: none.${why} ${TUNER_WHERE}` };
  }
  const view = tunerView(answer, true);
  return { note: view.note, octave: view.octave, cents: view.centsText, word: view.verdict, tone: view.tone,
    needle: view.has ? view.needle : 50, has: view.has, title: view.title };
}

// The Song plate: `{count, now, next, title, key, back}`, the stage's song band
// (`songBand`) laid out one way
// at every width (the review's observation 31). Its key is Next: what pedal
// C does with a setlist playing, `POST /rig/setlist/next`, one press in
// Play or Edit, as C (`PLAY_RULE`'s "next"). `key`: `{label, held, busy,
// title}`; `held` (`{text, title}`, for the message line) where there is
// no next song to go to or while the agent is busy (another page's switch,
// pedal C's), `busy` while a song change from this page runs.
// With no setlist the plate keeps its size and says so ("No setlist"),
// or, with no rig up, the setlist Start plays on in (`start` is the rig
// Start starts; `deskStartResume`), unlit: "Setlist test · song 3 at Start",
// and Next is held, why in its title. `control` is `nextControl`'s ("C").
// `back` is the key under Next (the owner's layout (a), 6 Dec 2026), the
// same shape, by `deskBack`.
// While a setlist plays (the owner, 8 Dec 2026: "it was hard to tell that
// I was in a setlist"), `playing` is true, which lights the well, and the
// plate's legend says `legend`, "Setlist" ("Song" with none); `leave` is
// how to leave it, for the well's title (the well opens the Setlists tab,
// whose Leave is live in Play). Only words and lights: nothing moves.
export const DESK_NEXT_WORDS = "Next";
export const DESK_SONG_LEGENDS = { playing: "Setlist", none: "Song" };
export function deskSong(health, { control = null, pending = false, locked = false, start = null } = {}) {
  const pedal = control ? ` Pedal ${control} does the same.` : "";
  const band = songBand(health, { control, pending });
  const play = playHeld(locked, "next");
  const key = (title, held = null, busy = false) => ({ label: DESK_NEXT_WORDS, held: play || held, busy,
    title: [`Next song.${pedal}`, title, play ? play.title : null].filter(Boolean).join("\n") });
  const back = deskBack(health, { pending, locked });
  if (!band) {
    const rig = health && health.ok ? health.body.rig || {} : {};
    // With no rig up, the setlist the agent kept for the rig Start starts
    // (`start`, `deskStartResume`): said, not lit, since nothing plays (the
    // record's review: "No setlist" while Start would play on in one).
    const resume = !rig.running ? deskStartResume(health, start) : null;
    if (resume && !resume.refusal) {
      const kept = `No rig is up. Start plays on in the setlist ${resume.setlist} at song ${resume.song + 1}`
        + `${resume.title ? ` (${resume.title})` : ""}, where ${start} was when it stopped.`;
      return { count: `Setlist ${resume.setlist} · song ${resume.song + 1} at Start`, now: "—", next: "Next · —",
        title: kept, key: key(kept, { text: "Rig down", title: kept }), back, playing: false,
        legend: DESK_SONG_LEGENDS.none, leave: "" };
    }
    const why = !health || !health.ok ? "The agent is not answering, so no setlist is known."
      : !rig.running ? "No rig is up: start one, then play a setlist."
        + (resume ? ` Start won't play on in the setlist ${resume.setlist}: ${fullStop(resume.refusal)}` : "")
        : "No setlist is playing: play one, and Next steps through its songs.";
    return { count: "No setlist", now: "—", next: "Next · —", title: why, key: key(why, { text: "No setlist", title: why }), back,
      playing: false, legend: DESK_SONG_LEGENDS.none, leave: "" };
  }
  const shown = deskSongShown(band, health);
  const count = `${band.countText} · ${band.name}`;
  if (band.problem) {
    return { count, now: "Unreadable", next: "Next · —", title: band.hereTitle,
      key: key(band.next.title, { text: "Unreadable", title: band.next.title }), back, ...shown };
  }
  const next = `Next · ${band.next.value}`;
  if (pending) return { count, now: band.title, next, title: band.hereTitle, key: key("Wait: a song change is under way.", null, true), back, ...shown };
  // Another page, or pedal C, mid-switch: the agent would refuse (409), so
  // Next waits, held, as Record does.
  const busy = (health.body.agent || {}).busy;
  if (busy) {
    const why = `${busy} is running: Next waits for it.`;
    return { count, now: band.title, next, title: band.hereTitle, key: key(why, { text: "Waiting", title: why }), back, ...shown };
  }
  if (band.next.song === null) {
    return { count, now: band.title, next, title: band.hereTitle, key: key(band.next.title, { text: "No next song", title: band.next.title }), back, ...shown };
  }
  return { count, now: band.title, next, title: band.hereTitle, key: key(`${band.next.title} Not an Undo step.`), back, ...shown };
}

// What a setlist playing adds to the Song plate (`deskSong`): its light, its
// legend, and how to leave it.
function deskSongShown(band, health) {
  const rig = health && health.ok ? health.body.rig || {} : {};
  return { playing: true, legend: DESK_SONG_LEGENDS.playing,
    leave: `Playing the setlist ${band.name}. To leave it, press here, then Leave: ${rig.config_name || "the rig up"} `
      + "stays up, and C goes back to stepping through every rig." };
}

// The Song plate's Back (the owner, 6 Dec 2026; the old stage's, #224's
// part 4): the song before in the setlist playing, missing songs skipped,
// one press in Play or Edit as Next (`PLAY_RULE`'s "back"), by the agent's
// back route with no body (`DESK_BACK_CALL`), which stops at the first
// song (409 `first`) rather than going round as the stage's did: at the
// first song whose rig is there, the key is off. Next's guards: held with
// no setlist, an unreadable one, the agent busy (another page's switch,
// pedal C's), or in Play where Play holds it; busy while a song change
// from this page runs. `{label, held, busy, title}`, as Next's `key`; the
// detail in the title, the word always "Back". Where it goes is the
// agent's (`/health`'s `rig.setlist.back`, worked out round, as the
// stage's Back went): one at or after the song playing is round, so off.
export const DESK_BACK_WORDS = "Back";
export const DESK_BACK_CALL = ["/rig/setlist/back", {}];
export function deskBack(health, { pending = false, locked = false } = {}) {
  const play = playHeld(locked, "back");
  const key = (title, held = null, busy = false) => ({ label: DESK_BACK_WORDS, held: play || held, busy,
    title: ["Back a song.", title, play ? play.title : null].filter(Boolean).join("\n") });
  const band = songBand(health, { pending });
  if (!band) {
    const rig = health && health.ok ? health.body.rig || {} : {};
    const why = !health || !health.ok ? "The agent is not answering, so no setlist is known."
      : !rig.running ? "No rig is up: start one, then play a setlist."
        : "No setlist is playing: play one, and Back steps back through its songs.";
    return key(why, { text: "No setlist", title: why });
  }
  if (band.problem) return key(band.back.title, { text: "Unreadable", title: band.back.title });
  if (pending) return key("Wait: a song change is under way.", null, true);
  const busy = (health.body.agent || {}).busy;
  if (busy) {
    const why = `${busy} is running: Back waits for it.`;
    return key(why, { text: "Waiting", title: why });
  }
  const raw = setlistPlaying(health).back;
  if (!raw || !Number.isInteger(raw.song)) return key(band.back.title, { text: "No song before", title: band.back.title });
  // The agent's `back` goes round; from past the end (the file shortened)
  // one back is the last song, not round.
  // Past the first song, every song before it is missing; where the song
  // playing is missing too, it is not "the first whose rig is there".
  if (raw.song >= Math.min(band.song, band.count)) {
    const first = Math.min(band.song, band.count - 1) === 0;
    const where = first ? `${band.title} is the first song of ${band.name}`
      : band.missing ? `No song before ${band.title} in ${band.name} has its rig there`
        : `${band.title} is the first song of ${band.name} whose rig is there`;
    const why = `${where}: Back stops here, and does not go round.`;
    return key(why, { text: "First song", title: why });
  }
  return key(band.back.title);
}

// A take's short name for the Record plate: "take 02" for the agent's own
// names (`<rig>-<date>-take-<nn>`), else the name as it is.
export function takeShort(name) {
  if (typeof name !== "string" || !name) return null;
  const m = /-take-(\d+)$/.exec(name);
  return m ? `take ${m[1]}` : name;
}

// The Record plate: `{state, word, tone, title, recording, foot, footTone,
// footTitle, key}`, the stage's record bar (`recordBar`) in a key and a
// well. The key is Record, or Stop while a take runs (the review's
// observation 33: the rig's Stop is the Rig plate's, never here), in the
// page's sans (34), red while recording. The well says the state once, in
// a word or two with the take ("Ready · take 02", "Recording · take 02",
// "No recorder"), and why it cannot record is in the titles, never said
// twice (35). Where nothing can be recorded the key stays, unlit and held,
// its title the reason. Record and Stop work in Play, as on the stage
// (`PLAY_RULE`'s "record"). `key`: `{label, op ("start", "stop" or null),
// lit, held, busy, title}`; its label is one word, Record or Stop, in
// the key's 84 px, even while a start or stop runs (busy: the well says
// "Starting…", the title the rest). `foot`: the stems a take records and how long
// one fits ("5 stems · 11 h left").
export function deskRecord(health, answer, { pending = null, locked = false } = {}) {
  const bar = recordBar(health, answer, "", pending);
  const body = answer && answer.ok ? answer.body : null;
  const agentUp = !!(health && health.ok);
  const rig = agentUp ? health.body.rig || {} : {};
  const play = playHeld(locked, "record");
  const stems = body && Array.isArray(body.stems) ? body.stems.length : 0;
  const space = bar.state === "idle" || bar.state === "recording" ? spaceView(body.space) : null;
  const foot = bar.state === "idle" || bar.state === "recording"
    ? [stems ? `${stems} stem${stems === 1 ? "" : "s"}` : null, space ? space.text : null].filter(Boolean).join(" · ") : "";
  const footTitle = [bar.stems || null, space ? space.title : null].filter(Boolean).join("\n");
  const out = (state, word, tone, title, key) => ({ state, word, tone, title, recording: state === "recording",
    foot, footTone: space && space.tone ? space.tone : "", footTitle,
    cover: state === "idle" ? takeCover(body) : null,
    key: { held: null, busy: false, lit: false, op: null, ...key, held: play || key.held || null,
      title: play ? `${key.title}\n${play.title}` : key.title } });
  if (bar.state === "recording") {
    const stopping = bar.stop.disabled;
    const take = takeShort(bar.name);
    // A take that stopped writing or is losing audio says so in the well,
    // red, in place of "Recording" (#344's page half); the key stays Stop.
    const trouble = !stopping ? bar.trouble : null;
    return out("recording", stopping ? "Stopping…" : `${trouble ? trouble.word : "Recording"}${take ? ` · ${take}` : ""}`,
      trouble ? "bad" : "rec",
      `Recording ${bar.name}${bar.stems ? `: ${bar.stems}` : ""}${trouble ? `\n${trouble.title}` : ""}`,
      { label: "Stop", op: "stop", lit: true, busy: stopping,
        title: stopping ? `Stopping the take, ${bar.name}…` : `Stop the take, ${bar.name}. Nothing is lost.` });
  }
  if (bar.state === "idle") {
    const starting = bar.record.disabled;
    const take = takeShort(bar.default);
    return out("idle", starting ? "Starting…" : `Ready${take ? ` · ${take}` : ""}`, "",
      bar.default ? `The next take is ${bar.default}.` : "A take can be recorded.",
      { label: "Record", op: "start", busy: starting,
        title: starting ? "Starting the take…" : `Record a take${bar.default ? `, ${bar.default}` : ""}.` });
  }
  // Nothing can be recorded now: one word in the well, the reason in the
  // titles, and the key held in its place.
  let word;
  if (!agentUp) word = "Off";
  else if (!rig.running) word = "No rig";
  else if (bar.state === "busy") word = "Waiting";
  else if (bar.state === "unknown") word = "Asking";
  else if (answer && !answer.ok) word = "Not answering";
  else word = { no_rig: "No rig", no_recorder: "No recorder", recorder_timeout: "Not answering", v1: "Old run",
    panel: "Old run", live: "Live mode" }[body.code] || "Can't record";
  // Live mode's in the desk's words, with what the agent has to say of it
  // (its state file not read or written: `live_mode.problem`).
  const liveProblem = body && body.code === "live" ? liveModeView(health).problem : null;
  const reason = body && body.code === "live" ? `${LIVE_MODE_WORDS}.${liveProblem ? ` ${liveProblem}` : ""}`
    : bar.reason || "Nothing can be recorded now.";
  const bad = agentUp && rig.running && bar.state === "unavailable" && (!(body && RECORD_OFF[body.code]) || !!liveProblem);
  return out(bar.state, word, bad ? "bad" : "", reason,
    { label: "Record", held: { text: word, title: reason }, title: `Record: ${reason}` });
}

// ---------------------------------------------------------------- the desk's mix (#desk)
// The Mix plate (the UI plan of 2 Dec 2026, its pull request 9; the
// review's observations 15, 16, 18 and 50): a strip per channel, two in
// sight, each its name, a fader, its level in a well and a More key. The
// fader is the old strip's volume (`channelVolume`): the same scale, keys,
// wheel and call, held in Play (`PLAY_RULE`'s "channel_volume"). More opens
// the panel over the rack with the channel's input, order, load and remove,
// the old strip's own calls. app.js draws; these decide.

// Strips in sight. A strip's width is fixed whatever the count: past two the
// plate's frame scrolls sideways inside itself, a strip at a time, and
// fewer leave a blank strip, so nothing on the plate is ever narrowed,
// widened or moved by a channel coming or going.
export const DESK_STRIPS = 2;

// The running rig's channels, in its order: each track with a send (the
// master has none). `{name, send}`, `send` the processor whose gain is the
// channel's volume.
export function deskMixChannels(model) {
  const tracks = model && Array.isArray(model.tracks) ? model.tracks : [];
  return tracks.filter((t) => t && t.send && !t.isMaster).map((t) => ({ name: t.name, send: t.send.name }));
}

// A channel's strip and the rack's tabs (STRIPTAB, the old strip's opener,
// #135): a press on the strip, off its fader, cuffs, level and More, opens
// its chain's tab; the strip of the open tab is marked, as the tab is. The
// master has no strip on the desk (it is the Master plate). Its title is
// its name, all of it, then what a press does.
export function deskStripTab(name, tabs, open) {
  const tab = (Array.isArray(tabs) ? tabs : []).find((t) => t && t.id === name && !t.master) || null;
  const current = !!tab && tab.id === open;
  const said = !tab ? "" : current ? "Its chain is open in the rack." : "Press to open its chain in the rack.";
  return { tab: tab ? tab.id : null, current, title: said ? `${name}\n${said}` : String(name) };
}

// A strip's own parts (STRIPTAB): a press on one of them is its own (the
// fader, its blend's cuffs, its level, More), not the strip's tab.
export const DESK_STRIP_OWN = [".desk-fader", ".desk-fader-cuffs", ".desk-strip-db", ".desk-strip-more"];

// Whether a press on a strip opens its tab: pressed and let go off its own
// parts (`down`, `up`: whether each was on one), so a drag of its fader let
// go over the strip does not, nor does a press on a part let go beside it.
export function deskStripPressOpens(down, up) {
  return down === false && up === false;
}

// The plate's places: the channels in order, then a blank strip (null) for
// each place left of the two in sight.
export function deskMixSlots(channels, shown = DESK_STRIPS) {
  const list = Array.isArray(channels) ? channels : [];
  return Array.from({ length: Math.max(shown, list.length) }, (_, i) => list[i] ?? null);
}

// Past two channels, how many more, in a place of its own at the legend's
// right, kept whether it says anything or not (as the rack's count).
export function deskMixCount(channels, shown = DESK_STRIPS) {
  const all = Array.isArray(channels) ? channels.length : 0;
  const past = Math.max(0, all - shown);
  if (!past) return { label: "", title: "" };
  return { label: `+${past} more`, title: `${all} channels, ${shown} in sight: the mix scrolls sideways to show the rest.` };
}

// The fader's travel for a level: 0 at the -∞ notch, 1 at the top. The old
// strip's slider position (`volumeSlider`, -61 to +6) over its range, so the
// two scales are one: linear in dB from -60 to the top, and one notch below.
export function deskFaderAt(db, max = VOLUME_MAX_DB) {
  return (volumeSlider(db, max) - VOLUME_OFF_SLIDER) / (max - VOLUME_OFF_SLIDER);
}

// And back: the level a drag to travel `p` sets, as the old strip's slider
// holds it (`step` 0.1 from its -61) and its `input` handler takes it
// (`volumeOfSlider`, then `volumeSticky`, whole dB sticky): `{db, held}`.
export const DESK_FADER_STEP = 0.1;
export function deskFaderDb(p, max = VOLUME_MAX_DB, held = null) {
  const at = clamp01(isNumber(p) ? p : 0);
  const steps = Math.round((at * (max - VOLUME_OFF_SLIDER)) / DESK_FADER_STEP);
  const x = Number((VOLUME_OFF_SLIDER + steps * DESK_FADER_STEP).toFixed(1));
  return volumeSticky(volumeOfSlider(x, max), held);
}

// A level in the strip's well: signed, one decimal, no unit ("+0.0",
// "−6.0", "−∞"); "—" while it is not known.
export function deskDbText(db) {
  if (db === null || db === undefined || Number.isNaN(db)) return "—";
  if (db === -Infinity) return "−∞";
  let text = db.toFixed(1);
  if (/^-0(\.0+)?$/.test(text)) text = text.slice(1);
  return text.startsWith("-") ? minus(text) : `+${text}`;
}

// Whether a drag to `db` changes the level from `now` as the well shows it
// (a tenth of a dB), as the old slider's `input` fires only where its value
// changes. Never `===`: the level now is worked back from Sushi's gain, and
// most tenths do not come back exactly (-58.4 is -58.39999999999999), so a
// pointer moved across at one height would send the same level again.
export function deskFaderMoved(db, now) {
  return deskDbText(db) !== deskDbText(now);
}

// A strip's fader: `{held, off, at, text, valuetext, title, aria}`. Held in
// Play by the one rule (`held`, `playHeld`'s "channel_volume": the stage
// held them, the rack did not, DESIGN-REVIEW.md 4.1); `off` where it cannot
// be set in either mode: no rig up, or a pedal drives it (`driven`), whose
// press says so on the message line in two words (`text`) with the why
// (`title`), as a held press does. `at` is the travel (`deskFaderAt`),
// `text` the well's, `valuetext` the old fader's words for a screen reader.
// `driven` is `deskDriver`'s `{control, binding, controller}`, or
// `blendedBy`'s control alone, a blend's.
export function deskFader(name, { locked = false, live = true, driven = null, db = null, max = VOLUME_MAX_DB } = {}) {
  const held = playHeld(locked, "channel_volume");
  const said = live ? volumeText(db) : "—";
  let off = null;
  if (!live) off = { text: "No rig", title: "No rig is up to set it on." };
  else if (driven) off = { text: "Pedal sets it", title: drivenTitle(name, driven) };
  const over = live && !driven ? overTopNote(db, max) : null;
  const how = `-∞, then -60 to +${max} dB: drag, scroll, or the arrow keys, PageUp and PageDown, Home and End. Saved as its level.`;
  const why = held ? held.title : off ? off.title : over ? `${over[0].toUpperCase()}${over.slice(1)}.` : how;
  return { held, off, at: deskFaderAt(live ? db : null, max), text: live ? deskDbText(db) : "—", valuetext: said,
    title: `${name} volume: ${said}\n${why}`, aria: `${name} volume` };
}

// A level typed into a strip's value (TYPEDVOL), the old strip's typed
// field on the desk: what leaving it, or Enter, does with `text`, given the
// fader as drawn (`deskFader`'s view). Held in Play, or off (no rig, a
// pedal drives it): refused, `refused` the hold to say on the line, nothing
// sent. Else the level read as the old field reads it (`parseVolume`):
// `{ok: true, db}`, or `{ok: false, why}` where it is not a level.
export function deskVolumeTyped(text, view, max = VOLUME_MAX_DB) {
  const no = view ? view.held || view.off : null;
  if (no) return { ok: false, why: no.title, refused: no };
  const said = parseVolume(text, max);
  return said.ok ? { ok: true, db: said.db } : { ok: false, why: said.why };
}

// A level half typed into a strip's field, when the fader is pressed, its
// keys used or its wheel turned (the review of #316): each takes the value
// from the field, and what was typed is committed first, as leaving the
// field would commit it, so the gesture moves on from it and a later blur
// sends nothing over it. The same for all three, as the old fader's.
export const DESK_TYPED_ON_GESTURE = { press: "commit", key: "commit", wheel: "commit" };

// A strip's typed level across a change of run (`runKey`: a switch, a
// restart, the rig down): the strips are kept by channel and send, so a
// field could outlive the rig it was typed for; what was typed is kept
// only on the run it was typed on.
export function deskTypedKept(typedOn, now) {
  return typedOn === now;
}

// The run a strip's typed level is kept on, heard from /health (`runKey`'s
// `[rig up or null, started_at]`), or `was` when /health did not answer
// ok: one failed poll is the agent not heard, not a new run, so it drops
// nothing typed (the re-review of #316). Runs are compared only between
// two answers that were heard.
export function deskRunHeard(health, was) {
  if (!health || !health.ok) return was;
  const rig = health.body.rig || {};
  return JSON.stringify([rig.running ? rig.config_name : null, rig.started_at ?? null]);
}

// The level half typed into a strip taken out (its send another), held to
// give to its channel's new strip (`give`: {channel, run, until}): "give"
// to the strip there now, "wait" for it (the channel can be missing from a
// read in between), or "drop". Dropped after its moment (`until`), on
// another run than it was typed on, or once the focus has gone anywhere
// but nowhere (`idle`) or the new strip's field (`onField`).
export const DESK_GIVE_BACK_MS = 5000;
export function deskGiveBack(give, { now, run, idle, onField, has }) {
  if (!give) return "drop";
  if (!(now <= give.until) || !deskTypedKept(give.run, run) || !(idle || onField)) return "drop";
  return has ? "give" : "wait";
}

// Which pedal drives a channel's volume, and how (the review's "the title
// explains which pedal"): a pedal on its volume (`binding` "volume") or a
// blend; `controller` the device. Not set from here: a fader moved would be
// undone by the pedal's next move, and a save does not write a driven
// channel's gain (`blendedBy`). Whether its own mapping waits for a restart
// is not said here: GET /midi's `behind` is the whole file's (any mapping
// new, ranges moved, a blend's curve) and does not say which control's, so
// the line's "Not playing yet" (`deskPedalBehind`) says it, for the file.
function drivenTitle(name, driven) {
  const blend = typeof driven === "string";
  const d = blend ? { control: driven, binding: "blend" } : driven;
  const by = blend ? driven : `${d.controller ? `${d.controller}'s ` : ""}${pedalName(d.control)}`;
  const how = d.binding === "volume" ? `, the pedal on ${name}'s volume`
    : d.binding === "blend" ? ", a MIDI blend" : "";
  return `Driven by ${by}${how}: it follows the pedal, so it is not set from here (and a save does not write it).`;
}

// What drives channel `name`'s volume, for its fader (`deskFader`):
// `blendedBy`'s control (the running rig's file, which the agent reads),
// with how and on which device from GET /midi's map (`board`, `volumeDriver`)
// where that names the same control; null where nothing drives it.
export function deskDriver(name, control, board = null) {
  if (!control) return null;
  const ok = !!(board && board.ok);
  const found = ok ? volumeDriver(board, name) : null;
  const same = found && found.control === control ? found : null;
  return { control, binding: same ? same.binding : null, controller: ok ? board.controller || null : null };
}

// A strip's More (the design's title): `held` in Play (`channel_panel`), or
// null; `open`, whether the panel shows this channel now (never while held).
export const DESK_CHANNEL_MORE = "Input, order, load, remove";
export function deskChannelMore(name, { locked = false, open = false } = {}) {
  const held = playHeld(locked, "channel_panel");
  const shown = !held && !!open;
  return {
    label: DESK_MORE_WORDS, held, open: shown, aria: `${name}: input, order, load, remove`,
    title: held ? `${DESK_CHANNEL_MORE}\n${held.title}` : shown ? `${DESK_CHANNEL_MORE}\nOpen: press to close.` : DESK_CHANNEL_MORE,
  };
}

// One rule for "are you sure?" on the desk (DESIGN-REVIEW.md 4.2, the
// owner's "fewer questions"): what Undo can take back is done at once;
// what it cannot, the key itself asks. A first press arms the key in
// place (red, its word a question), a second press of the same key acts,
// and a press of any other key arms that one instead. Left alone it is let
// go (app.js: CONFIRM_MS, the old Stop's and the desk Undo's), as it is on
// Escape or when the focus leaves it. The rule is Edit's first press
// (`modePress`'s "arm" then "unlock") and the desk Undo's ask (`deskUndo`),
// made one for any key: `arm` is the armed key (`{key}`) or null; "arm" or
// "act".
export function deskArmPress(arm, key) {
  return arm && arm.key === key ? "act" : "arm";
}

// The words a key armed for a question says, by what it asks: a first press
// ("sure"), a restart the agent asks for ("restart"), and dropping what the
// agent refused over, unsaved changes ("discard") or MIDI controls ("midi").
export const DESK_ARM_WORDS = { sure: "Sure?", restart: "Restart?", discard: "Drop?", midi: "Drop?", switch: "Switch?" };
// What a refusal's second press asks (`removeOutcome`'s and `loadOutcome`'s
// `ask` and `offer`), or null.
export function deskAskOf(result) {
  if (!result || result.ok) return null;
  if (result.ask === "restart") return "restart";
  if (result.offer && result.offer.dropMidi) return "midi";
  if (result.offer && result.offer.discard) return "discard";
  return null;
}

// A channel's keys in the panel (the plan's pull request 9): Apply (its
// input and width, as Change input's Apply), Left and Right (the old strip's
// move up and down in the file: the mix's strips run left to right), Load
// and With amp (the old Load…'s), and Remove. Each the old strip's own call;
// these decide how each reads. Each: `{label, held, off, busy, armed,
// title, aria, tell}`. `held` in Play (`playHeld`); `off` (`{text, title}`)
// where a press can do nothing now, said on the message line as a held
// press is; `busy` while its own call is in flight; `armed` while it asks
// (`deskArmPress`), its `label` the question and `tell` what the line says.
//
// `change` is what Apply sends (`inputCall`'s): the input and the width
// where the draft differs from the file.
//
// `opts`: `locked`; `rig` (the running rig's name) or `blocked` (why no
// file can be edited, `wiringView`'s); `filed`, the file's channels
// (`{name, input, width, plugins}`), or null while not read; `draft`, the
// input and width chosen (`{input, width}`); `widths`, `widthOptions` for
// the draft's input; `writing` (a file write in flight), `loading` and
// `removing` (the channel a load or removal is in flight for, or null);
// `choice`, the channel chosen to load (`{rig, channel}`); `withAmp`
// (`loadWithAmp`'s); `arm` (the desk's armed key, `{key, what}`), and the
// channel's last `loadResult` and `removeResult` (`loadOutcome`'s,
// `removeOutcome`'s); `midi`, the map's controls (`channelGoes`).
export const DESK_KEY_IDS = ["apply", "left", "right", "load", "amp", "remove"];
export function deskArmKey(which, name) {
  return `${which}\u0000${name}`;
}
export function deskChannelKeys(name, opts = {}) {
  const { locked = false, rig = null, blocked = null, filed = null, draft = null, widths = [], writing = false,
    loading = null, removing = null, choice = null, withAmp = false, arm = null, loadResult = null,
    removeResult = null, midi = null, lifecycle = null } = opts;
  const c = Array.isArray(filed) ? filed.find((x) => x.name === name) || null : undefined;
  const all = Array.isArray(filed) ? filed : [];
  // Why none of them can act now, in the line's two words and the title's
  // why: no file to edit, the file not read, the channel not in it.
  const none = blocked ? { text: "No file", title: blocked }
    : !rig ? { text: "No rig", title: "No rig is up." }
      : c === undefined ? { text: "Reading", title: `Reading ${rig}'s file…` }
        : c === null ? { text: "Not in file", title: `${name} is not in ${rig}'s file: it plays from an earlier one.` } : null;
  const armedAs = (which) => (arm && arm.key === deskArmKey(which, name) ? arm.what || "sure" : null);
  const key = (which, action, label, base, more = {}) => {
    const held = playHeld(locked, action);
    const off = held ? null : none || more.off || null;
    const busy = !held && !off && !!more.busy;
    const asked = !held && !off && !busy ? armedAs(which) : null;
    const title = held ? `${base}\n${held.title}` : off ? `${base}\n${off.title}` : busy ? more.busyTitle || `${base}…`
      : asked ? `${more.tells ? more.tells(asked) : base}.\nLeft alone, it is not done.` : more.title || base;
    return { label: asked ? DESK_ARM_WORDS[asked] : label, held, off, busy, armed: !!asked, title,
      aria: more.aria || base, tell: asked && more.tells ? more.tells(asked) : null };
  };
  const filedBusy = writing || !!loading || !!removing;
  const busyTitle = writing ? "Waiting for the file to be written…" : loading ? `Loading onto ${loading}…`
    : removing ? `Removing ${removing}…` : null;
  // Load, With amp and Remove are held too while this page starts, stops,
  // switches or restarts a rig (`lifecycle`, app.js's `state.pending`), as
  // the old strip's Load… and Remove are; Apply, Left and Right are not, as
  // the old strip's are not.
  const rigBusy = filedBusy || !!lifecycle;
  const rigBusyTitle = busyTitle || (lifecycle ? `${VERBS[lifecycle.op] || "Busy with"} ${lifecycle.name || "the rig"}…` : null);

  // Apply: the input and width chosen, where either differs from the file's.
  const change = {};
  if (c && draft) {
    if (draft.input && draft.input !== c.input) change.input = draft.input;
    if (draft.width && draft.width !== c.width) change.width = draft.width;
  }
  const widthOk = !change.width || widths.some((w) => w.width === change.width && w.ok);
  const applyOff = !Object.keys(change).length ? { text: "No change", title: `Choose another input or width for ${name} first.` }
    : !widthOk ? { text: "Not offered", title: (widths.find((w) => w.width === change.width) || {}).why || "That width is not offered." } : null;
  const apply = key("apply", "input", "Apply", `Change ${name}'s input in ${rig || "the rig"}'s file`, {
    off: applyOff, busy: filedBusy, busyTitle,
    title: c ? `Change ${name}'s input to ${change.input || c.input} · ${change.width || c.width} in ${rig}'s file. Reload plays it.` : null });

  // Left and Right: a place earlier or later in the file.
  const move = (which, direction, word) => {
    const can = canMoveChannel(all, name, direction);
    return key(which, "move_channel", word, `Move ${name} ${which}`, {
      off: can ? null : { text: direction === "up" ? "First" : "Last",
        title: `${name} is ${direction === "up" ? "first" : "last"} in ${rig}'s file: it cannot go ${which}.` },
      busy: filedBusy, busyTitle,
      title: `Move ${name} one place ${which} in ${rig}'s file (${direction === "up" ? "earlier" : "later"}). Reload plays it.` });
  };
  const left = move("left", "up", "Left");
  const right = move("right", "down", "Right");

  // Load and With amp: the channel chosen loaded onto this one, played live
  // where it can be; With amp's restart is asked on its own key.
  const from = choice ? `${choice.rig} / ${choice.channel}` : null;
  const loadAsk = loadResult && loadResult.channel === name ? deskAskOf(loadResult) : null;
  const load = key("load", "load_channel", "Load", from ? `Load ${from} onto ${name}` : `Load a channel onto ${name}`, {
    off: !choice ? { text: "Choose first", title: `Choose a channel to load onto ${name} first.` } : null,
    busy: rigBusy, busyTitle: rigBusyTitle,
    tells: (asked) => (asked === "midi" ? `MIDI names what the load replaces: press Load again to drop it and load ${from}`
      : asked === "discard" ? `Unsaved changes: press Load again to drop them and load ${from}` : `Press Load again to load ${from}`),
    title: from ? `Load ${from} onto ${name}: its chain replaces ${name}'s, played live where it can be. Undo puts it back.` : null });
  // Only a refusal's second press arms Load: a first press loads (Undo takes it back).
  if (load.armed && !loadAsk) Object.assign(load, { label: "Load", armed: false, tell: null, title: `${load.aria}: its chain replaces ${name}'s. Undo puts it back.` });
  const amp = key("amp", "load_channel", "With amp", from ? `Load ${from} onto ${name} with ${choice.rig}'s amp` : `Load with amp onto ${name}`, {
    off: !choice ? { text: "Choose first", title: `Choose a channel to load onto ${name} first.` }
      : !withAmp ? { text: "No amp", title: `${choice.rig} has no amp to bring, or ${rig} has one already.` } : null,
    busy: rigBusy, busyTitle: rigBusyTitle,
    tells: (asked) => (asked === "midi" ? `MIDI names what the load replaces: press With amp again to drop it and load ${from}`
      : asked === "discard" ? `Unsaved changes: press With amp again to drop them and load ${from}`
        : `${rig} gains ${choice.rig}'s amp and restarts: press With amp again to load`),
    title: withAmp ? `Load ${from} onto ${name} with ${choice.rig}'s amp: ${rig} gains that amp, and restarts with it.` : null });

  // Remove: Undo cannot take a channel back without a restart, so it asks
  // on its own key, and again where the agent asks or refuses.
  const goes = c ? channelGoes(c, midi) : null;
  const removeAsk = removeResult && removeResult.channel === name ? deskAskOf(removeResult) : null;
  const remove = key("remove", "remove_channel", "Remove", `Remove ${name}`, {
    off: all.length === 1 && c ? { text: "Last channel", title: "A rig needs one channel: add another first, or delete the rig." } : null,
    busy: rigBusy, busyTitle: rigBusyTitle,
    tells: (asked) => (asked === "restart" ? `Removing ${name} restarts the rig: press Remove again`
      : asked === "midi" ? `MIDI ${removeResult.midi ? `${removeResult.midi} ` : ""}names ${name}: press Remove again to drop it and remove`
        : asked === "discard" ? `Unsaved changes: press Remove again to drop them and remove ${name}`
          : `Press Remove again to remove ${name} and its chain`),
    title: goes ? `${goes.title} Press twice: a first press asks.` : null });
  return { apply, left, right, load, amp, remove, goes, change, ask: { load: loadAsk, remove: removeAsk } };
}

// The arm kept while its key can still act on it: null where the armed key
// (of channel `name`, `keys` its `deskChannelKeys`) now draws unarmed, held,
// off or busy (the other channel gone, so Remove is "Last channel"; a
// restart under way), so the line stops asking for a press that would do
// nothing. An arm of another channel's key is not this one's to keep, nor
// one another part of the desk set (its `panel`: the Rig plate's Stop, the
// library's), whose key may end in the same name (a rig called as one of
// its channels: Stop's key is "stop\0guitar", Remove's on channel guitar
// "remove\0guitar").
export function deskArmKept(arm, keys, name) {
  if (!arm || typeof arm.key !== "string") return null;
  if (arm.panel) return arm;
  const [which, of] = arm.key.split("\u0000");
  if (of !== name) return arm;
  const k = keys ? keys[which] : null;
  return k && k.armed ? arm : null;
}

// The Input picker's draft: what is chosen, and the file's input it was
// chosen over (`base`). Kept while the file's input is still `base`, so a
// choice part made survives a redraw; started again from the file's
// wherever the file's changes under it (an Undo, another page, the agent),
// so Apply never offers to put back what was just undone. `file` is the
// channel as the file has it, `{input, width}`, or null while the file is
// not read (being read again, say), which keeps what there was.
export function deskInputDraft(was, file) {
  if (!file) return { draft: was ? was.draft || null : null, base: was ? was.base || null : null };
  const base = { input: file.input, width: file.width };
  if (was && was.draft && was.base && was.base.input === base.input && was.base.width === base.width) {
    return { draft: was.draft, base: was.base };
  }
  return { draft: { ...base }, base };
}

// ---------------------------------------------------------------- the desk's library (#desk)
// Rigs, setlists and plugins in the panel (the plan's pull request 10; the
// review's observations 14, 38 to 42, 43 and 45). Three tabs of the one
// panel over the rack, each doing what the old page's rig column, setlist
// side and Library drawer do, through the same calls; these decide how each
// key reads. A key: `{label, held, off, busy, armed, asks, armKey, title,
// aria, tell}`, as a channel's (`deskChannelKeys`): `held` in Play
// (`playHeld`), `off` (`{text, title}`) where a press can do nothing now,
// `busy` while a call runs, `asks` what a first press arms it with (null:
// it acts at once), `armed` while it waits for its second press.
//
// The one rule for "are you sure?" (DESIGN-REVIEW.md 4.2), against what the
// agent's Undo really holds (history.py): a rig deleted is a `bin` entry
// and a revert a `file` entry, both put back by Undo, so both act at once;
// a revert the agent refuses over unsaved work or a restart arms its key
// with that question, as a channel's Remove does. A switch is no Undo step
// at all, and it ends the run's live steps (`drop_live`) and drops what was
// not saved: Switch asks on its key. A song picked from a setlist (Go) is
// no Undo step either, and switches rig where its rig is not the one up,
// but it never asks, in Play or in Edit, from the setlist playing or
// another (the owner, 3 Dec 2026): it is played, as pedal C's step is, and
// its title says what it switches. A Start replaces nothing, and is one
// press. A Save as is recorded as a step Undo cannot take back (`none`),
// but it changes no sound and loses nothing (the rig's own file stays as
// it was, and the new one can be deleted, which Undo takes back): it acts
// at once. Setlist edits, a new setlist and its delete are `setlist`
// entries; a plugin added is a live one; a new rig a `file` one: all at once.

export const DESK_LIBRARY_TABS = [
  { id: "rigs", label: "Rigs", title: "The rigs of config/rigs/: start, switch, save as, revert, a new rig, delete" },
  { id: "setlists", label: "Setlists", title: "The setlists of config/setlists/: pick one, play a song, its order" },
  { id: "plugins", label: "Plugins", title: "The plugin library: add one to the open chain" },
  // What the old page shows and the mock-ups did not (the plan's pull
  // request 12, its second part): the takes, the pedals list, earlier
  // messages and the problems to dismiss, and the user guide. Tabs of the
  // same panel and the same row: seven of 80 px fit it beside Close.
  { id: "takes", label: "Takes", title: "The takes: the folder they go in, and each take's stems to play or save" },
  { id: "pedals", label: "Pedals", title: "The pedals: each control and what it does on this rig" },
  { id: "messages", label: "Messages", title: "Earlier messages, each whole, and the rig's problems to dismiss" },
  { id: "help", label: "Help", title: "The user guide, a page at a time, and the visualiser's settings" },
];

// What opens the library, and on which tab (the plan left it open; these
// are the desk's): the Rig plate's name opens Rigs, the Song plate's well
// Setlists, and the rack's Add key Plugins. `{tab, held, open, aria,
// title}`; the Rig plate and the Song plate are never held (looking changes
// nothing; Play's "library" row), Add is (Play's "add" row), as every key
// that adds a plugin is.
//
// The second part of the plan's twelfth step adds three, each over a part
// already drawn, so nothing is added that moves (`deskFrame`'s hit keys):
// the message line opens Messages, the Record plate's well Takes, and the
// Status plate's Pedals lamp the pedals list. None is held: each only
// shows, as the old page shows them locked. Help has no opener of its own:
// it is the panel's last tab, a press along the row from any of them.
//
// The third part gives Help one: the Load plate, whose XRUNS are what the
// visualiser stops itself on and whose load is what it costs, opens Help,
// where the visualiser's settings are (`deskVisualiser`). Not held either.
export const DESK_OPENERS = { rig: "rigs", song: "setlists", add: "plugins", msg: "messages", takes: "takes", pedals: "pedals",
  load: "help" };
export function deskOpener(from, { locked = false, open = null } = {}) {
  const tab = DESK_OPENERS[from] || null;
  // Closing wins: an opener on its tab shown closes it, in Play too (Add's
  // Plugins, opened in Edit, stays open as Play comes on, its Adds held).
  const shown = !!open && deskPanelKind(open) === "library" && open.name === tab;
  const held = shown ? null : playHeld(locked, from === "add" ? "add" : "library");
  const what = { rigs: "The rigs: start, switch, save as, revert, new rig, delete",
    setlists: "The setlists: pick one, play a song, edit its songs", plugins: "Add a plugin to the open chain",
    messages: "Earlier messages: each whole, and the rig's problems to dismiss",
    takes: "Takes: the takes folder, and each take's stems to play or save",
    pedals: "The pedals list: each control and what it does on this rig",
    help: "Help: the user guide, and the visualiser's settings" }[tab] || "";
  return { tab, held, open: shown, aria: what.split(":")[0],
    title: held ? `${what}.\n${held.title}` : shown ? `${what}.\nOpen: press to close.` : `${what}.` };
}

// A key's view, built the one way for every key of the library: its words
// by what holds, stops or arms it.
function libKey(label, base, { action = null, locked = false, off = null, busy = null, asks = null,
  armKey = null, arm = null, tells = null, title = null, aria = null } = {}) {
  const held = action ? playHeld(locked, action) : null;
  const stop = held ? null : off || null;
  const working = !held && !stop && !!busy;
  const armed = !held && !stop && !working && !!arm && !!armKey && arm.key === armKey;
  const what = armed ? arm.what || asks || "sure" : null;
  const tell = armed && tells ? tells(what) : null;
  return {
    label: armed ? DESK_ARM_WORDS[what] || label : label, held, off: stop, busy: working, armed, asks, armKey,
    aria: aria || base, tell,
    title: held ? `${base}\n${held.title}` : stop ? `${base}\n${stop.title}` : working ? `${base}\n${busy}`
      : armed ? `${tell}.\nLeft alone, it is not done.` : title || base,
  };
}

// The Rigs tab's list: every rig of config/rigs/ (GET /rigs) with its
// channels in a word, and its two keys. Start where no rig is up, Switch
// where another is (asking on its key), the running rig's held off ("Up
// now"); Delete (into config/rigs/.deleted/, Undo puts it back; never the
// running rig's, which the agent refuses). `byRig` is every rig's GET
// /rigs/<rig>/channels, for the words; `pending` this page's lifecycle
// command, `deleting` a delete in flight.
export function deskRigRows(health, rigsAnswer, { byRig = null, locked = false, pending = null, arm = null, deleting = false } = {}) {
  const view = rigPicker(health, rigsAnswer, null, pending);
  const agentUp = !!(health && health.ok);
  const rig = agentUp ? health.body.rig || {} : {};
  const running = rig.running ? rig.config_name || null : null;
  const listed = runningListed(rigsAnswer);
  const shelf = rigShelf(rigsAnswer, byRig, []);
  const rows = view.rows.map((r) => {
    const name = r.name;
    const words = shelf.find((x) => x.name === name) || { count: "", title: name };
    const op = rig.running ? "switch" : "start";
    const base = op === "start" ? `Start ${name}` : `Switch to ${name}`;
    const go = libKey(op === "start" ? "Start" : "Switch", base, {
      action: op, locked, arm, armKey: deskArmKey("switch", name), asks: op === "switch" ? "switch" : null,
      off: !agentUp ? { text: "No agent", title: view.problem } : r.up ? { text: "Up now", title: `${name} is the rig up now.` } : null,
      busy: view.busy ? `${view.busy}: wait for it to finish.` : null,
      tells: () => `Press Switch again to switch to ${name}`,
      title: op === "start" ? `Start ${name}.${resumeWords(deskStartResume(health, name))}`
        : `Switch to ${name}: ${running} stops, live where it can. Undo cannot switch back, `
        + `and what ${running} has unsaved goes. Press twice: a first press asks.` });
    const del = deleteAction(name, listed, deleting);
    const remove = libKey("Delete", `Delete ${name}`, {
      action: "rig_file", locked, off: del.disabled && !deleting ? { text: "Up now", title: del.why } : null,
      busy: deleting ? "Deleting…" : null,
      title: `Delete ${name}: config/rigs/${name}.yaml goes to the bin, and Undo puts it back.` });
    return { name, op, up: r.up, word: r.up ? "Up now" : words.count, title: words.title, go, del: remove };
  });
  return { rows, problem: view.problem, busy: view.busy, running,
    none: !!rigsAnswer && rigsAnswer.ok && !rows.length ? "No rigs in config/rigs/ yet: make one with New rig." : null };
}

// The running rig's own keys in the Rigs tab: Save as (a new rig of what
// plays, named in the field beside it), Revert (each point of its saves, a
// key a point) and New rig. `save` is `saveView`'s; `name` what is typed.
export function deskRigFile(save, { locked = false, name = "", newOpen = false } = {}) {
  const running = save.running;
  const problem = checkRigName(name, running);
  const busy = save.note && !save.blocked && save.saveAs.disabled ? save.note : null;
  const blocked = save.blocked ? { text: running ? "No file" : "No rig", title: save.blocked } : null;
  const saveAs = libKey("Save as", name && !problem ? `Save ${running} as ${name}` : `Save ${running || "the rig"} as a new rig`, {
    action: "rig_file", locked, busy,
    off: blocked || (problem ? { text: name ? "Check name" : "Name first", title: problem } : null),
    title: `Save ${running} as ${name}: a new rig of what plays, which is then the rig up. ${running}'s own file is left as it is.` });
  const newRig = { ...libKey(newOpen ? "Close form" : "New rig", newOpen ? "Close the new rig's form" : "Make a new rig", {
    action: "rig_file", locked,
    title: newOpen ? "Close the new rig's form: what is typed in it is kept." : "Make a new rig: a name and its channels." }),
  expanded: !!newOpen };
  return { running, saveAs, newRig, problem, revertOff: blocked };
}

// The Rigs tab's row of three (RIGBOX, #257, the old rig box's, "together
// at the top of the rigs section in a smaller box"): New rig, Save as…
// and Revert…, one row above the list of rigs, each opening its part under
// the row (New rig's form, Save as's name and key, the running rig's saves
// with their Reverts) and closing it again, one part open at a time.
// `open` is the part open: "new", "saveas", "revert" or null. Opening a
// part is looking, so Save as… and Revert… are live in Play, where what is
// in their parts is held as it was; New rig is held there, as it was.
export const DESK_RIG_PARTS = ["new", "saveas", "revert"];

// The part open once `press`'s key is pressed with `open` open.
export function deskRigOpen(open, press) {
  if (!DESK_RIG_PARTS.includes(press)) return DESK_RIG_PARTS.includes(open) ? open : null;
  return open === press ? null : press;
}

// Save as… and Revert…'s keys for `running` (the rig up, or null), with
// `open` open: each says what it opens, and that it is open.
export function deskRigOpeners(open, { running = null } = {}) {
  const rig = running || "the rig";
  const key = (part, label, aria, what) => {
    const shown = open === part;
    return { ...libKey(label, aria, { title: shown ? `${what}\nOpen: press to close.` : what }), expanded: shown };
  };
  return {
    saveAs: key("saveas", "Save as…", "Save as a new rig", `Save ${rig} as a new rig: its name and Save as, under these keys.`),
    revert: key("revert", "Revert…", "Revert to a save", `${running || "The rig"}'s saves, each with its Revert, under these keys.`),
  };
}

// What a revert's refusal arms its key with (`revertOutcome`'s `code`), or null.
export function deskRevertAsk(said) {
  if (!said || said.ok) return null;
  return said.code === "unsaved" ? "discard" : said.code === "restarts" ? "restart" : null;
}

// A point of the running rig's saves (`revertRows`'s row): its Revert, at
// once (Undo puts the file back), armed only by the agent's question.
export function deskRevertKey(row, { rig, locked = false, arm = null, pending = false, off = null } = {}) {
  const armKey = deskArmKey("revert", `${rig}\u0000${row.id}`);
  return libKey("Revert", `Revert ${rig} to ${row.title}`, {
    action: "revert", locked, arm, armKey, off, busy: pending ? "Reverting…" : null,
    tells: (what) => (what === "discard" ? `Unsaved changes: press Revert again to drop them and revert ${rig} to ${row.title}`
      : `Reverting ${rig} to ${row.title} restarts Sushi: press Revert again`),
    title: `Revert ${rig} to ${row.title}${row.sub ? ` (${row.sub})` : ""}: its file as it was then. Undo puts it back.` });
}

// The setlists' select on the desk: each by its name alone, in the sans, its
// state in its title (the review's observation 40).
export function deskSetlistChoices(listAnswer, playing = null) {
  return setlistChoices(listAnswer, playing).map((c) => {
    const marks = c.label.slice(c.value.length + 3);
    return { value: c.value, label: c.value, title: marks ? `${c.title} ${marks[0].toUpperCase()}${marks.slice(1)}.` : c.title };
  });
}

// The rigs a song can be added from, each said with where it is already in
// the setlist, in words (the review's observation 42: "in ×2" with no
// heading): "clean · songs 2, 10".
export function deskSongChoices(rigsAnswer, songs) {
  return rigShelf(rigsAnswer, null, songs).map((r) => ({ value: r.name,
    label: r.uses.length ? `${r.name} · song${r.uses.length > 1 ? "s" : ""} ${r.uses.map((i) => i + 1).join(", ")}` : r.name,
    title: r.uses.length ? r.noteTitle : `${r.name} is not in the setlist yet` }));
}

// One song's keys: Go (play the setlist from this song: one press, in Play
// and in Edit, whatever it switches; the owner's, 3 Dec 2026), Up, Down
// and Remove (edits, held in Play). `row` is `setlistRows`'s; `running` the
// rig up; `playing` the setlist playing (`{name, song}`) or null;
// `pending` a song change in flight, `editing` an edit.
// The Setlists tab's list shown but being read again (SONGGUARD): its
// rows stay where they are, each key held until what comes back is drawn.
export const DESK_SETLIST_READING = "Reading the setlist again: it may have changed since it was shown.";

// Why a setlist's keys wait while this page's Undo is in flight (#393):
// the agent has put the file back before it answers, and an edit or a song
// change sent before its answer is refused busy. Held until the answer
// comes, as an edit in flight holds them.
const DESK_UNDO_WAIT = "Wait: the Undo is still under way.";

export function deskSongKeys(row, { setlist, count, locked = false, running = null, playing = null,
  pending = false, editing = false, reading = false, undoing = false } = {}) {
  const here = !!playing && playing.name === setlist;
  const switches = !!running && row.rig !== running;
  // Go never asks (the owner, 3 Dec 2026): its title says what happens,
  // the rig it switches to and, another setlist playing, that this one
  // plays instead.
  const other = !!playing && !here ? ` ${playing.name} is playing: this plays ${setlist} instead.` : "";
  const now = here && playing.song === row.index;
  const verb = here ? `Go to song ${row.n}, ${row.title}` : `Play ${setlist} from song ${row.n}, ${row.title}`;
  const go = libKey("Go", verb, {
    action: "song", locked,
    off: reading ? { text: "Reading…", title: DESK_SETLIST_READING }
      : !running ? { text: "No rig", title: "Start a rig first: a song switches from the rig that is up." }
      : row.missing ? { text: "Missing", title: row.why } : now ? { text: "Playing", title: `Song ${row.n} is playing now.` } : null,
    busy: pending ? "Wait: a song change is under way." : undoing ? DESK_UNDO_WAIT : null,
    title: `${verb}, on ${row.rig}${switches ? `: switches rig from ${running}.` : ", the rig up now: nothing switches."}${other}`
      + " Not an Undo step." });
  const read = reading ? { text: "Reading…", title: DESK_SETLIST_READING } : null;
  const edit = (label, base, off) => libKey(label, base, { action: "setlist", locked, off: read || off,
    busy: editing ? "One setlist change at a time: the last is still being written." : undoing ? DESK_UNDO_WAIT : null,
    title: `${base}. Undo puts it back.` });
  const up = edit("Up", `Move song ${row.n}, ${row.title}, up`, row.index === 0 ? { text: "First", title: `Song ${row.n} is first.` } : null);
  const down = edit("Down", `Move song ${row.n}, ${row.title}, down`,
    row.index === count - 1 ? { text: "Last", title: `Song ${row.n} is last.` } : null);
  const remove = edit("Remove", `Remove song ${row.n}, ${row.title}, from ${setlist}`, null);
  return { go, up, down, remove, tag: now ? "Now" : row.missing ? "Missing" : "",
    tagTitle: now ? "The song playing" : row.missing ? row.why : "" };
}

// What a song's Go sends (SONGGUARD): Play, with what its list showed, the
// songs as read and the setlist its key was drawn with playing (`playing`,
// as `deskSongKeys` had it; none: null). The agent refuses it `changed`
// where the songs have changed since (the number would name another song)
// or another setlist plays than the one shown, or none (a Leave or a Play
// elsewhere). Never which song plays: a press of C the page has not heard
// of yet changes nothing the key names, and Go acts on one press (the
// owner, 3 Dec 2026; the review of #314). Where nothing changed, it plays.
export function deskGoCall({ setlist, songs, playing = null }, index) {
  return { path: "/rig/setlist/play",
    json: { setlist, song: index, base: { songs: songsBody(songs), playing: playing ? playing.name : null } } };
}

// A rig dragged into a setlist (SETLISTDRAG, the old drawer's drag into
// the song list, #224), by the Setlists tab's Add, the rig chosen: the gap
// it would land in. `y`, the pointer; `top`, the first song's top; `pitch`,
// one song and the space under it; `row`, a song's height; `count`, the
// songs. Before a song while the pointer is above its middle, after it
// below; 0 where there are none.
export function deskSongGap(y, top, pitch, row, count) {
  const n = Number.isInteger(count) && count > 0 ? count : 0;
  if (!n || !(pitch > 0) || !isNumber(y) || !isNumber(top)) return 0;
  const half = isNumber(row) && row > 0 ? row / 2 : pitch / 2;
  return Math.min(n, Math.max(0, Math.ceil((y - top - half) / pitch)));
}

// Whether a press on Add may carry its rig (SETLISTDRAG): only where Add
// would act now (`view`, its key's: not held in Play, not off, not busy),
// with a setlist open and a rig chosen. `{ok}`, or `{ok: false, say}`,
// `say` the key's own refusal to say for a hold on a phone (null where
// there is nothing to say: a rig or setlist missing says it on the key).
export function deskSongDragGate(view, { open = null, rig = null } = {}) {
  if (!view) return { ok: false, say: null };
  const no = view.held || view.off || null;
  if (no) return { ok: false, say: no };
  if (view.busy || !open || !rig) return { ok: false, say: null };
  return { ok: true };
}

// Whether the click after a drag (or after Escape let go over Add) is
// eaten (`ate`, set as the drag ends): only a pointer's click, whose
// `detail` counts its presses; a key's click on Add (Enter, Space: `detail`
// 0) is always Add (the re-review of #316). The keys whose press clears
// what is to be eaten, as a pointer's press does: those that click a key.
export function deskSongDragEats(ate, detail) {
  return !!ate && detail !== 0;
}
export const DESK_SONG_DRAG_KEYS = ["Enter", " "];

// Whether a carried rig is over the songs, where a release adds it: the
// Songs section's box (`box`, {left, right, top, bottom}) and the space
// under its last song (`pitch` less `row`).
export function deskSongOver(x, y, box, pitch, row) {
  if (!box || !isNumber(x) || !isNumber(y)) return false;
  const under = isNumber(pitch) && isNumber(row) && pitch > row ? pitch - row : 0;
  return x >= box.left && x <= box.right && y >= box.top && y <= box.bottom + under;
}

// What the gap says while a rig is held over it: the song it would be, and
// the rig, as the old gap did ("2 fuzz-lead"); all of it in its title.
export function deskSongGapSays(gap, rig, setlist) {
  const n = (Number.isInteger(gap) && gap >= 0 ? gap : 0) + 1;
  return { label: `${n} ${rig}`, title: `Let go to add ${rig} to ${setlist} as song ${n}. Undo takes it out.` };
}

// The setlist's own keys: Leave (live: the rig stays up), Add (a song, the
// rig chosen at the place chosen), New setlist (named in its field),
// Delete. `open` is the setlist shown, or null; `rig` the rig chosen to add.
// `kept`, with no rig up, is the setlist the agent kept for the rig that
// stopped (`deskStartResume`'s): Leave is live for it, and drops it.
// `undoing`: this page's Undo is in flight (`DESK_UNDO_WAIT`).
export function deskSetlistKeys({ open = null, locked = false, playing = null, pending = false, editing = false,
  rig = null, name = "", taken = [], kept = null, undoing = false } = {}) {
  const here = !!open && !!playing && playing.name === open;
  const busyEdit = editing ? "One setlist change at a time: the last is still being written."
    : undoing ? DESK_UNDO_WAIT : null;
  const noList = !open ? { text: "No setlist", title: "Pick a setlist first, or make one." } : null;
  const held = !playing && kept && typeof kept === "object" && kept.name ? kept : null;
  const leave = libKey("Leave", playing ? `Leave ${playing.name}` : held ? `Leave ${held.name}` : "Leave the setlist", {
    action: "leave", locked, busy: pending ? "Wait: a song change is under way." : undoing ? DESK_UNDO_WAIT : null,
    off: !playing && !held ? { text: "Not playing", title: "No setlist is playing." } : null,
    title: playing ? `Leave ${playing.name}: the rig up stays up, and C steps through every rig again.`
      : held ? `Leave ${held.name}: ${held.rig} was playing it at song ${held.song + 1} when it stopped, and its next `
        + (typeof held.refusal === "string" && held.refusal
          ? `Start follows no setlist. It won't play on in it anyway: ${fullStop(held.refusal)}`
          : "Start follows no setlist.") : null });
  const add = libKey("Add", rig && open ? `Add ${rig} to ${open}` : "Add a song", {
    action: "setlist", locked, busy: busyEdit,
    off: noList || (!rig ? { text: "Choose first", title: "Choose a rig to add as a song first." } : null),
    title: rig && open ? `Add ${rig} to ${open} at the place chosen, or drag it into a gap among the songs. Undo takes it out.` : null });
  const check = checkSetlistName(name, taken);
  const create = libKey("New setlist", name && !check ? `Make the setlist ${name}` : "Make a new setlist", {
    action: "setlist", locked, busy: busyEdit,
    off: check ? { text: name ? "Check name" : "Name first", title: check } : null,
    title: `Make config/setlists/${name}.yaml, with no songs. Undo removes it.` });
  const del = libKey("Delete", open ? `Delete ${open}` : "Delete the setlist", {
    action: "setlist", locked, busy: busyEdit,
    off: noList || (here ? { text: "Playing", title: `${open} is playing: Leave it first.` } : null),
    title: open ? `Delete ${open}: config/setlists/${open}.yaml goes to the bin, and Undo puts it back.` : null });
  return { leave, add, create, del };
}

// The Plugins tab's places on the open chain (`addSlots`), the start and
// after each plugin, as a select's choices, the one chosen kept by the
// plugin it follows; at the end when none is chosen. One chosen that has
// gone (PLACEGONE: its plugin removed, here or from another device) is
// kept, as the old drawer kept the place it was opened for, and refused:
// it stays the select's value, a choice of its own after the rest that
// cannot be chosen again, with no slot, so nothing is added, and `gone`
// says why in two words, the sentence in its title, until another place
// is chosen (or the plugin comes back). With none chosen the end stays
// the place, whatever is removed.
export function deskAddPlaces(track, chosen = null) {
  const slots = addSlots(track);
  const choices = slots.map((s) => ({ value: s.key, label: s.first ? "At the start" : `After ${s.after}` }));
  if (track && chosen !== null && chosen !== undefined && !choices.some((c) => c.value === chosen)) {
    const chain = track.isMaster ? "Master" : track.name;
    return {
      choices: [...choices, { value: chosen, label: `After ${chosen}`, gone: true }], value: chosen, slot: null,
      gone: { text: "Place gone", title: `${chosen} is no longer on ${chain}: choose another place.` },
    };
  }
  const value = choices.length ? choices[choices.length - 1].value : null;
  const kept = choices.some((c) => c.value === chosen) ? chosen : value;
  return { choices, value: kept, slot: slots.find((s) => s.key === kept) || null, gone: null };
}

// The place chosen in Plugins, kept as `{key, chain, run}`: its key where
// it was chosen on this chain (`chain`, the rack's open tab's) for the run
// the tab adds to (`run`, RUNGUARD's), else none, so a place chosen on one
// chain is never taken as gone from another, nor from another run's.
export function deskAddChosen(kept, chain, run) {
  if (!kept || typeof kept !== "object" || kept.key === undefined) return null;
  return kept.chain === chain && kept.run === run ? kept.key : null;
}

// A plugin of the library's Add, at the place chosen: held in Play, off
// where nothing can be added now (`addBlocked`'s reason) or the library
// says it cannot be, busy while an add from this place is in flight.
// `gone`: the place chosen has gone (`deskAddPlaces`), said as it says it.
export function deskPluginKey(entry, { locked = false, blocked = null, adding = null, chain = null, place = null,
  changed = null, gone = null } = {}) {
  const view = libraryEntry(entry);
  const where = place ? ` ${place.toLowerCase()}` : "";
  return libKey("Add", `Add ${view.name}${chain ? ` to ${chain}` : ""}${where}`, {
    action: "add", locked, busy: adding ? `Adding ${adding}…` : null,
    off: changed ? { text: "Rig changed", title: changed }
      : blocked ? { text: "Can't add", title: blocked } : gone ? { text: gone.text, title: gone.title }
        : !view.addable ? { text: "Can't add", title: `Cannot be added: ${view.why}` } : null,
    aria: `Add ${view.name}` });
}

// The run the Plugins tab adds to (RUNGUARD), as the old drawer kept it:
// `opened`, the run it was opened on (the page's `shownRun()` then, the
// JSON of `rigIdentity`: [config_name, rig, started_at, switches]), or,
// opened while none was known, the first seen since. `now` another (a
// switch, a restart) and its adds are off until it is opened again:
// `changed` says why, naming the rig up now (`rig`), or, where the same
// rig was started again and nothing switched, that it restarted. While no
// run is known (`now` null: no rig up, or the agent not answering) nothing
// is said here: the add itself is refused for that.
export function deskPluginsRun(opened, now, rig = null) {
  const run = opened ?? now ?? null;
  if (run === null || now === null || now === run) return { run, changed: null };
  const parse = (x) => { try { const v = JSON.parse(x); return Array.isArray(v) ? v : null; } catch { return null; } };
  const [was, is] = [parse(run), parse(now)];
  const restarted = !!was && !!is && was[0] !== null && was[0] === is[0] && was[3] === is[3] && was[2] !== is[2];
  const changed = restarted ? "The rig restarted since Plugins was opened: close it and open it again to add to this run."
    : `The rig changed since Plugins was opened (it is now ${rig || "another"}): close it and open it again to add to this one.`;
  return { run, changed };
}

// What an add says when the rig changed between the Plugins tab's last
// drawing and the press (`addPlugin`'s refusal, RUNGUARD), in the desk's
// words: the key's own, and what to do in its title.
export const DESK_ADD_RIG_CHANGED = { text: "Rig changed", title: "Open Plugins again" };

// ---------------------------------------------------------------- the desk's Rig plate
// The Rig plate's two keys (the plan's pull request 11; #280's point 7, the
// review's observations 25, 32 and 44): Start or Stop, and Save, in the
// places the frame kept for them either side of the rig's name. Each makes
// the old page's own call (`lifecycle`, `save`); these decide how each
// reads. Built once, drawn in place, held in place (aria-disabled, never
// `disabled`) while it cannot act.

// The last rig up in this browser: the agent does not remember it, so the
// page does, per browser, as it does the lock. `deskLastRigRead` is what a
// kept value may be (a rig's plain name, nothing else: one the agent's
// POST /rig/up would take, its `CONFIG_NAME` and no ".."); `deskLastRig`
// what to keep now, the rig up if one is, else what was kept.
export const DESK_LAST_RIG_KEY = "sushi-rig.last-rig";
export function deskLastRigRead(raw) {
  return typeof raw === "string" && raw.length <= 128 && /^[A-Za-z0-9][A-Za-z0-9_.-]*$/.test(raw) && !raw.includes("..")
    ? raw : null;
}
// The rig the desk's Start starts while none is up: `{name, kept}`. The
// rig the agent kept a setlist for when it stopped (/health's
// `rig.kept_setlist`), where config/rigs/ still lists it (or GET /rigs is
// not read yet), `kept` true; else the last rig up in this browser
// (`last`). The record is only kept while no rig has come up since, through
// any device, so its rig is the last one up anywhere: a phone whose own last
// rig was another starts it and plays on, rather than start its own and
// drop the setlist without a word (the review of #318: "from any device").
// A record the agent will not play on in (`refusal`: too old, the setlist
// changed, the rig renamed) gives Start no reason to prefer its rig: this
// browser's own last rig, where there is one. After `sushi-rig up --direct`
// and its `down`, which leave an older record in place, Start still
// prefers the record's rig.
export function deskStartRig(health, last, rigs = null) {
  const rig = health && health.ok ? health.body.rig || {} : {};
  const listed = rigs && rigs.ok && rigs.body && Array.isArray(rigs.body.rigs) ? rigs.body.rigs : null;
  const record = !rig.running && rig.kept_setlist && typeof rig.kept_setlist === "object" ? rig.kept_setlist : null;
  const k = record ? deskLastRigRead(record.rig) : null;
  const own = deskLastRigRead(last);
  const refused = !!record && typeof record.refusal === "string" && !!record.refusal;
  if (k && (!listed || listed.includes(k)) && !(refused && own)) return { name: k, kept: true };
  return { name: own, kept: false };
}
export function deskLastRig(prev, health) {
  const rig = health && health.ok ? health.body.rig || {} : {};
  return (rig.running ? deskLastRigRead(rig.config_name) : null) || deskLastRigRead(prev);
}

// What a Start of rig `name` plays on in: `{setlist, song, title, refusal}`
// where the agent kept the setlist that rig was playing when it stopped
// (/health's `rig.kept_setlist`, while no rig is up), else null. The agent
// plays on in it whoever sends the start (the owner's evening of 8 Dec 2026:
// a Stop and a Start came up following no setlist, and C stepped through
// every rig); this is only what Start says. `refusal` is the agent's why it
// will not (the setlist changed since, or the record too old), else null:
// then the start follows none, and Start says so rather than promise it
// (the record's review).
export function deskStartResume(health, name) {
  const rig = health && health.ok ? health.body.rig || {} : {};
  const k = !rig.running ? rig.kept_setlist : null;
  return k && typeof k === "object" && name && k.rig === name && typeof k.name === "string" && Number.isInteger(k.song)
    ? { setlist: k.name, song: k.song, title: k.title || null,
      refusal: typeof k.refusal === "string" && k.refusal ? k.refusal : null } : null;
}

// Start's words for what it plays on in, or why it will not, or "".
function resumeWords(resume) {
  if (!resume) return "";
  if (resume.refusal) {
    return ` It won't play on in the setlist ${resume.setlist}, where it was at song ${resume.song + 1} when it `
      + `stopped: ${fullStop(resume.refusal)} It starts following none.`;
  }
  return ` It plays on in the setlist ${resume.setlist}, at song ${resume.song + 1}, where it was when the rig `
    + "stopped: Leave, on the Setlists tab, starts it following none.";
}

// Start or Stop: `{op, name, label, held, off, busy, armed, armKey, asks,
// tell, title, aria, tone}`, as the library's keys are (`libKey`). `op`:
//  - "stop" with a rig up: "Stop", the rig's name in its title and never
//    its label (observation 32). It asks on its own key (#280.7: the one
//    rule, `deskArmPress`): a first press arms it, "Sure?", a second stops.
//    Undo cannot take a stop back, and it cuts the sound.
//  - "start" with none up and a rig kept in this browser that config/rigs/
//    still lists (or GET /rigs not read yet): "Start", lit green, one press
//    starts it.
//  - "pick" with none kept, or one config/rigs/ no longer lists: "Start"
//    still, never a disabled "Choose a rig to start" (observation 44): a
//    press opens the Rigs tab to choose one.
//  - null while the agent is asked or does not answer: off, the reason in
//    its title.
// Busy while this page or another starts, stops or switches a rig
// (`pending`, the agent's `busy`). Start and Stop are live in Play
// (`PLAY_RULE`), Stop asking there as in Edit. `tone`: "go" (green) for a
// Start that starts at once, "stop" while Stop is armed, else null.
export function deskPowerKey(health, { last = null, rigs = null, pending = null, arm = null, locked = false } = {}) {
  if (!health) {
    return { ...libKey("Start", "Start", { off: { text: "Asking", title: "Asking the agent whether a rig is up." } }),
      op: null, name: null, tone: null };
  }
  if (!health.ok) {
    return { ...libKey("Start", "Start", { off: { text: "No agent",
      title: `The agent is not answering, so no rig can be started or stopped: ${health.reason || "no reason given"}` } }),
    op: null, name: null, tone: null };
  }
  const rig = health.body.rig || {};
  const agentBusy = (health.body.agent || {}).busy || null;
  const busy = pending ? `${VERBS[pending.op] || "Busy with"} ${pending.name || "the rig"}…`
    : agentBusy ? `${busyWord(agentBusy)}: wait for it to finish.` : null;
  if (rig.running) {
    const name = rig.config_name || null;
    const called = name || "the rig";
    const k = libKey("Stop", `Stop ${called}`, {
      action: "stop", locked, busy, asks: "sure", armKey: deskArmKey("stop", called), arm,
      tells: () => `Press Stop again to stop ${called}: the sound stops`,
      title: `Stop ${called}: the sound stops, and Undo cannot start it again. Press twice: a first press asks.` });
    return { ...k, op: "stop", name, tone: k.armed ? "stop" : null };
  }
  const listed = rigs && rigs.ok && rigs.body && Array.isArray(rigs.body.rigs) ? rigs.body.rigs : null;
  const start = deskStartRig(health, last, rigs);
  const kept = start.name;
  if (kept && (!listed || listed.includes(kept))) {
    // The setlist the agent kept for this rig (`deskStartResume`).
    const resume = deskStartResume(health, kept);
    const which = start.kept ? `the last rig up, which stopped in the setlist ${resume ? resume.setlist : ""}`.trimEnd()
      : "the last rig up in this browser";
    const k = libKey("Start", `Start ${kept}`, { action: "start", locked, busy,
      title: `Start ${kept}, ${which}.${resumeWords(resume)} For another, press the rig's name.` });
    return { ...k, op: "start", name: kept, tone: k.busy ? null : "go", resume };
  }
  const why = kept ? `${kept}, the last rig up in this browser, is no longer in config/rigs/`
    : "No rig has been up in this browser yet";
  const k = libKey("Start", "Choose a rig to start", { action: "library", locked,
    title: `${why}: Start opens the rigs, to choose one.` });
  return { ...k, op: "pick", name: null, tone: null };
}

// Stop's second press, asked afresh which rig is up (`answer`, GET /rig's,
// the agent's `describe_rig` as /health's `rig` is): null while it is
// still `armed`, the rig the first press armed it for, so it may be
// stopped; else `{text, title}`, why it was not, for the message line. A
// pedal or another page may have switched rig, or stopped it, since the
// page's last poll.
export function deskStopRecheck(armed, answer) {
  const called = armed || "the rig";
  if (!answer || !answer.ok) {
    return { text: "No agent · try again",
      title: `Not stopped: ${called}. The agent did not answer when asked which rig is up: ${(answer && answer.reason) || "no reason given"}` };
  }
  const rig = answer.body || {};
  if (rig.running && (rig.config_name ?? null) === (armed ?? null)) return null;
  if (!rig.running) {
    return { text: "Already stopped", title: `Not stopped: ${called} is no longer up. It was stopped from elsewhere (a pedal, another page, the CLI).` };
  }
  const now = rig.config_name || "another rig";
  return { text: "Rig changed · not stopped",
    title: `Not stopped: ${now} is up now, not ${called}, which Stop was armed for. It was switched from elsewhere (a pedal, `
      + `another page, the CLI). To stop ${now}, press Stop twice.` };
}

// Save: the old page's (`save`, POST /rig/save), lit while the agent has
// seen changes no save has written (`saveView`'s count), and pressable
// unlit too, as the old Save is always offered (the count is only what the
// agent saw). Off, the reason in its title, with no rig or no rig file to
// save into; busy while a save, start, stop or switch runs: the agent's
// (`saveView`), or this page's own (`pending`, as Start and Stop take it),
// which the agent's /health has not said yet. Live in Play.
// `{label, held, off, busy, lit, count, title, aria}`.
export function deskSaveKey(health, { unsaved = null, saving = null, log = null, locked = false, pending = null,
  fmt = (iso) => iso } = {}) {
  const view = saveView(health, unsaved, saving, log, fmt);
  const count = view.dot.count;
  const off = view.blocked ? { text: view.running ? "No file" : "No rig", title: view.blocked } : null;
  const busy = off ? null : view.save.disabled ? view.note
    : pending ? `${VERBS[pending.op] || "Busy with"} ${pending.name || "the rig"}…` : null;
  const base = view.running ? `Save to ${view.running}` : "Save";
  const first = count ? `Save ${count} unsaved change${count === 1 ? "" : "s"} into ${view.file}.`
    : `Nothing unsaved seen: Save writes ${view.file} anyway.`;
  const k = libKey("Save", base, { action: "save", locked, off, busy,
    title: `${first}\n${view.dot.title}\nIt is not committed: that is yours to do.` });
  return { ...k, lit: !k.held && !k.off && !k.busy && count > 0, count, aria: `${base}${view.dot.spoken}` };
}

// What a start, stop, switch or restart the agent refused says on the
// desk's message line: `{cause, text, title}`, `text` a few words, what is
// wrong and what to do ("Interface not connected · plug it in"), `title`
// all of it with the agent's own words whole. `answer` is the page's
// (`request`'s `{ok, status, code, reason}`), or `{reason}` alone for the
// agent's record of it (/health's `last_error`). Null for an answer that
// is not a refusal.
//
// A refused start carries no code (agent.py `lifecycle`: 409, `reason` the
// supervisor's `Outcome.reason`, which is `str(RigError)` after any
// warnings, "warning: …" a line each). The causes are read from its words,
// those `rig.py`, `patchbay.py`, `plugins.py`, `amp.py` and
// `supervisor.py` write; the switch's own refusals add a `code`. The one
// the owner met on 2 Dec 2026: the interface not seen by PipeWire, which
// `prepare_rig` refuses as "<rig>.yaml cannot be wired on this machine:"
// and a line a port, "role 'guitar-in': no live port with alias 'Audient
// iD14:capture_AUX0' — is the interface connected, and is this its
// current name?" (`resolve_port`). Where none is known, `cause` is
// "agent" and the line says the agent's own first words.
const REFUSED_HEADS = { start: "Not started", stop: "Not stopped", switch: "Not switched", restart: "Not restarted" };
const REFUSAL_CAUSES = [
  { key: "interface", test: (s) => /no live port with alias ['"]/.test(s), text: "Interface not connected · plug it in",
    why: (s, again) => {
      // The alias as Python's repr writes it: in '…', or in "…" where it
      // holds a "'" ("Kate's iD14:capture_AUX0").
      const devices = [...new Set([...s.matchAll(/no live port with alias (?:'([^']+)'|"([^"]+)")/g)]
        .map((m) => (m[1] || m[2]).split(":")[0]))];
      return `The audio interface${devices.length ? ` (${devices.join(", ")})` : ""} is not connected, or PipeWire does not `
        + `see it: plug it in, or unplug it and plug it in again, then ${again}. \`sushi-rig doctor\` names what it cannot find.`;
    } },
  { key: "pipewire", test: (s) => /cannot read the PipeWire graph/.test(s), text: "PipeWire not read · run doctor",
    why: () => "The agent could not read PipeWire's graph to wire the rig: is PipeWire running? `sushi-rig doctor` checks it." },
  { key: "wiring", test: (s) => /cannot be wired on this machine/.test(s), text: "Can't be wired · run doctor",
    why: () => "The rig's channels do not fit the machine file and what PipeWire shows: `sushi-rig doctor` says where." },
  { key: "running", test: (s) => /^a rig is already running/.test(s), text: "A rig is up already",
    why: () => "A rig is up already, started from elsewhere: this page shows it as soon as it reads it." },
  { key: "orphaned", test: (s) => /process group still has members/.test(s), text: "Old rig left · run sushi-rig down",
    why: () => "A rig that crashed left processes behind: `sushi-rig down` stops them, then Start again." },
  { key: "state", test: (s) => /does not describe a rig this tool started/.test(s), text: "State file unclear · check it",
    why: () => "The rig's state file is not one sushi-rig wrote: look at it as the agent says below." },
  { key: "sushi", test: (s) => /a Sushi is running that this supervisor did not start/.test(s), text: "Another Sushi up · stop it",
    why: () => "A Sushi this agent did not start holds its port: stop it as the agent says below, then Start again." },
  { key: "gone", test: (s) => /^no such rig: /.test(s), text: "Rig file gone · choose another",
    why: () => "Its file is no longer in config/rigs/: choose another rig with the rig's name." },
  { key: "plugins", test: (s, code) => code === "plugins_missing" || /plugin\(s\) it loads/.test(s), text: "Plugins missing · add them",
    why: () => "Plugins the rig loads are not in plugins/, so Sushi would quit: the agent's words below say which, and how to add them." },
  { key: "amp", test: (s) => /^amp model not found|not a NAM model|is not valid JSON, so it is not a \.nam model/.test(s),
    text: "Amp model missing · fix the rig", why: () => "The rig's amp model cannot be loaded: point its amp at one amp/models/ holds." },
  { key: "engine", test: (s) => /Sushi exited during startup|Sushi's gRPC never came up/.test(s), text: "Sushi did not start · see its log",
    why: () => "Sushi itself did not come up: its log, named below, says why." },
  { key: "machine", test: (s) => /needs the machine file to wire its inputs/.test(s), text: "Machine file unread · fix it",
    why: () => "The machine file could not be read: the agent's words below say why." },
  { key: "file", test: (s) => /^[^\s:/]+\.yaml:\n/.test(s), text: "Rig file has errors · fix it",
    why: () => "The rig's file is not a rig the compiler accepts: the agent's words below say what to fix." },
  { key: "timeout", test: (s, code, status) => status === 504 || /did not finish within/.test(s), text: "Took too long · try again",
    why: () => "The agent stopped waiting for it, and stopped what it had started." },
];
// A refused start, or a restart that left no rig up (`down`), says what to
// press once it is put right: Start, the Rig plate's or the rig's own in
// Rigs, where its cause's words have not said so already. Not for a rig
// up already, or a rig file gone, whose words say what to do instead.
const START_NOT_AGAIN = new Set(["running", "gone"]);
export function deskRefusalWords(op, name, answer, { down = false } = {}) {
  if (!answer || answer.ok) return null;
  const head = `${REFUSED_HEADS[op] || "Not done"}${name ? `: ${name}` : ""}`;
  const startAgain = op === "start" || (op === "restart" && down);
  const again = startAgain ? "press Start again" : { switch: "switch again", restart: "restart again" }[op] || "try again";
  const reason = typeof answer.reason === "string" ? answer.reason : "";
  const whole = reason || "the agent gave no reason";
  // `up`'s warnings come first, a line each (`_with_warnings`); the CLI's
  // runner starts its refusal "error: ".
  const said = reason.split("\n").filter((l) => !/^warning: /.test(l)).join("\n").trim().replace(/^error: /, "");
  const title = (why, cause = null) => {
    const then = startAgain && !START_NOT_AGAIN.has(cause) && !/press Start|\bStart again\b/.test(why || "")
      ? `${why ? "Then press" : "Press"} Start to try again.` : null;
    const told = [why, then].filter(Boolean).join("\n");
    return `${head}.\n${told ? `${told}\n` : ""}\nThe agent said:\n${whole}`;
  };
  if (answer.status === 0) {
    return { cause: "no_agent", text: "No agent · try again", title: title("The page could not reach the agent, so nothing was done.") };
  }
  if (answer.code === "busy") {
    return { cause: "busy", text: "Busy · try when it is done",
      title: title(`Another start, stop or switch was running (this page's, another's or a pedal's): wait for it, then ${again}.`) };
  }
  if (answer.code === "gone") {
    return { cause: "setlist", text: "Setlist gone · choose another", title: title("The setlist asked for is no longer in config/setlists/.") };
  }
  const found = REFUSAL_CAUSES.find((c) => c.test(said, answer.code, answer.status));
  if (found) return { cause: found.key, text: found.text, title: title(found.why(said, again), found.key) };
  return { cause: "agent", text: `${REFUSED_HEADS[op] || "Not done"} · ${shortSaid(said) || "no reason given"}`,
    title: title(null, "agent") };
}

// What the desk's line says for a lifecycle refusal of this page's
// (`lifecycle`): the words above where a cause is known, and for a start
// or a stop where none is, the agent's own first words; null for a switch
// or restart whose cause is not known, which the line says as before.
// `down`: a restart refused that is seen to have left no rig up, said as the
// agent's record of it is (`deskLastErrorWords`): Start, whatever the cause.
export function deskLifecycleWords(op, name, answer, { down = false } = {}) {
  const words = deskRefusalWords(op, name, answer, { down });
  if (!words) return null;
  return words.cause !== "agent" || op === "start" || op === "stop" || (op === "restart" && down) ? words : null;
}

// The same words for the agent's own record of a refused start, stop,
// switch or restart (/health's `last_error`, kind "lifecycle"), which
// lights the Agent lamp: the line says it in the same words as the page's
// own refusal (`deskLifecycleWords`), whichever the line shows newest (a
// pedal's switch, another page's start). Null where those are, and, with
// a rig up, for all but a stop: a start, switch or restart refused before
// is over once a rig is up (started from the CLI, say), and its advice
// ("plug it in") is no longer what to do; the lamp says its own words. A
// refused stop's rig is still up, and so is its advice. Its `also` is
// kept in the words' title, as the lamp's own title keeps it.
const LIFECYCLE_OPS = { up: "start", down: "stop", switch: "switch", restart: "restart" };
export function deskLastErrorWords(e, rig = null) {
  if (!e || e.kind !== "lifecycle") return null;
  const command = Array.isArray(e.command) ? e.command : [];
  const op = LIFECYCLE_OPS[command[0]] || null;
  if (!op) return null;
  if (rig && rig.running && op !== "stop") return null;
  const name = (op === "start" || op === "switch") && typeof command[1] === "string" ? command[1]
    : (rig && rig.config_name) || null;
  const reason = [e.message, ...(Array.isArray(e.also) ? e.also : [])].filter(Boolean).join("\n");
  // A restart that failed leaves no rig up (the old page's "Restart failed"):
  // what to do is Start, whatever the cause, said as a start's is.
  if (op === "restart") return deskRefusalWords(op, name, { ok: false, reason }, { down: true });
  return deskLifecycleWords(op, name, { ok: false, reason });
}

// ---------------------------------------------------------------- the panel's Takes, Pedals, Messages and Help (#desk)
// The plan's pull request 12, its second part: what the old page does and
// the desk could not, each a tab of the panel over the rack. Takes, the
// old rack's takes folder and the old page's player; Pedals, the old
// rack's PEDALS; Messages, what the old activity zone keeps (the results
// standing and its "+n" past) and the old status zone's problems with
// their dismissal (#261); Help, the old page's links into the guide.
// Each makes the old page's calls through the old functions; these decide
// how each key and row reads. A key is `{label, held, off, busy, title,
// aria}`, as the library's (`libKey`): `held` in Play, `off` where it can do
// nothing now (said on the line as a held press is), `busy` while its call
// runs. None of them asks: what each does Undo takes back (Drop), or it
// changes nothing on the rig (Dismiss, Open folder, a take played).

// Takes: the folder (`takesFolder`, the old rack's line) and Open folder,
// which only this machine can do: elsewhere the key stays in its place,
// off, and says why. The player's takes (`takeChoices`) and Read again.
// `open` is the old Open folder's state (`{pending, result}`), `player` the
// old player's (`{answer, chosen, pending, failed}`), `recording` the name
// of the take running, if one is.
export function deskTakes(health, open = {}, player = {}, { recording = null, locked = false } = {}) {
  const folder = takesFolder(health, open);
  const here = !!folder.button;
  const base = folder.dir ? `Open ${folder.dir} in this machine's file manager` : "Open the takes folder";
  const openKey = libKey("Open folder", base, {
    action: "takes", locked,
    off: !folder.dir ? { text: "No folder", title: "The agent has not said where the takes go." }
      : !here ? { text: "Not here", title: "Open folder works on the rig's own machine only: this page is not on it. The path is above." } : null,
    busy: open.pending ? "Opening…" : null,
  });
  const takes = takeChoices(player.answer || null, recording);
  const chosen = takes.find((t) => t.name === player.chosen) || null;
  const read = libKey("Read again", "Read the takes again", { action: "takes", locked, busy: player.pending ? "Reading the takes…" : null });
  const said = player.pending && !player.answer ? "Reading…"
    : player.failed && !player.answer ? "Not read"
      : !takes.length ? "No takes" : null;
  return {
    dir: folder.dir || "—",
    dirTitle: folder.dir ? `Takes go in ${folder.dir}` : "The agent has not said where the takes go.",
    open: openKey, read, takes, chosen, said,
    saidTitle: player.failed && !player.answer ? player.failed.reason || ""
      : player.answer && !takes.length ? `No take has been recorded${folder.dir ? ` in ${folder.dir}` : ""} yet.` : "",
  };
}

// Pedals: a stale line's Drop (`pedalSummary`'s `stale.drop`), held in Play
// as every pedal edit is (the lock's "pedal"); busy while an assignment or
// a drop runs. Undo puts the line back, so it acts at once.
export function deskDropKey(stale, { locked = false, pending = false } = {}) {
  return libKey(stale.drop.label, stale.drop.title, { action: "pedal", locked, busy: pending ? "Writing the rig's file…" : null,
    aria: `Drop ${stale.drop.what}` });
}

// The rig file's pedal settings that wait for a restart to play (#210, GET
// /midi's `behind`), said on the message line and so in Messages, for as
// long as they wait: the old Pedals section's words (`pedalBehind`), "Not
// playing yet", "Ranges changed" or "New blend curve", and in the title
// why, then "Restart to play it". The line itself has no key (the owner,
// 5 Dec 2026: no keys inside a message), and nothing comes onto the desk
// for it; its row in Messages, opened by pressing the line, has Restart
// in the place its key goes (`deskMessageRows`, the owner, 8 Dec 2026: so a
// change that needs a restart is played without a Stop and a Start).
// `restart` is the rig it restarts.
// `{id, ok, tone, title, detail, restart}` as the line takes results, its tone
// "info" (plain: not the accent of a key waiting for its second press, and
// never over a failure, `deskMessage`), its id the
// rig and the words, so it keeps its place while it waits; null when
// nothing waits. `current`: whether the answer is for the run up now (an
// answer read before a restart says what the restart has since played).
export function deskPedalBehind(board, { current = true } = {}) {
  const behind = current ? pedalBehind(board) : null;
  if (!behind) return null;
  return { id: `pedals:behind:${board.rig}:${behind.text}`, ok: true, tone: "info", title: behind.text,
    detail: `${behind.title}\n${deskRestartNowSays(board.rig)}`, restart: board.rig };
}
// What a message waiting for a restart says to press.
export function deskRestartNowSays(rig) {
  return `Restart to play it: Restart, beside this in Messages (press the line), restarts ${rig} from its file, `
    + "keeping its setlist and Mute all. It asks: press it again.";
}

// A press said "Not confirmed" that the agent's own state answers (#345's
// review: Mute all, past its limit or a 502 `not_held`): the Mute key shows
// what /health says, so once a poll begun after the press (`seq`, past the
// poll it was made at, `settleAfter`) has /health answered, the line need
// not say it is unknown any more; Messages keeps it, past. A poll already
// on its way when the press failed may have read the agent before it.
export function unconfirmedOver(refusal, health, seq) {
  if (!refusal || !Number.isInteger(refusal.settleAfter) || !Number.isInteger(seq)) return false;
  return !!health && !!health.ok && seq > refusal.settleAfter;
}

// The page's own refused start, or restart, standing on the line: over
// once a rig has come up since the page saw none up after it (`down`, kept
// on the refusal), as the old Broken band went once something started. A
// refusal made while a rig was up (a rig up already, unsaved work) is
// kept: no rig came up since. Returns "down" (none up: note it), "over"
// (drop it: Messages keeps it, past), or null (as it is).
export function deskRefusalOver(refusal, health) {
  if (!refusal || (refusal.op !== "start" && refusal.op !== "restart")) return null;
  if (!health || !health.ok) return null;
  if ((health.body.agent || {}).busy) return null;
  if (!(health.body.rig || {}).running) return "down";
  return refusal.down ? "over" : null;
}

// What the Pedals tab says where it has no list: no device, the agent's
// GET /midi not read or refused.
export function deskPedalsNone(board, midi) {
  if (!midi) return { text: "Reading…", title: "Reading the pedals (GET /midi)…" };
  if (!board.ok) return { text: "Not read", title: board.problem || "GET /midi was refused." };
  return { text: "No pedals", title: board.problem || "This machine's file describes no pedal device with controls." };
}

// Messages: every result the line has said that the page still keeps, the
// standing ones (`items`, as the line takes them, numbered and timed by
// `activitySeen`) and the past (`history`, `activityRemember`'s, the old
// zone's "+n"), newest first, one row an id. Each row has its time, its
// own few words (`title`) and the whole of what it said (`text`: what is
// wrong, what the agent said, what was written), so nothing is read only
// by hovering (the review's observation 26: a phone cannot). A standing
// row its region can take back (`dismiss`, the old zone's ×) has `clear`;
// one that waits for a restart (`restart`, the rig: `deskPedalBehind`) has
// `restart`, Restart, in the same place (80 px, as Dismiss): `/rig/restart`, asking first,
// live in Play as Stop is. `locked`, `arm` and `busy` (a lifecycle command
// running: this page's or the agent's) are its key's.
export function deskMessageRows(items = [], history = [], { locked = false, arm = null, busy = null } = {}) {
  const seen = new Set();
  const rows = [];
  const all = [...items.map((i) => ({ ...i, standing: true })), ...history.map((h) => ({ ...h, standing: false }))]
    .sort(newestFirst);
  for (const r of all) {
    if (!r || seen.has(r.id)) continue;
    seen.add(r.id);
    // Each line said once: not one that only says the title again (its full
    // stop added), nor one a later line begins with (the few words, then
    // the whole: "nothing here opens a folder", then "nothing here opens a
    // folder: neither …").
    const bare = (x) => x.trim().replace(/\.$/, "");
    const said = [r.said, r.detail].filter((x) => typeof x === "string").flatMap((x) => x.split("\n")).filter((x) => bare(x));
    const lines = said.filter((x, i) => bare(x) !== bare(r.title || "") && said.indexOf(x) === i
      && !said.some((y) => y !== x && y.length > x.length && y.startsWith(bare(x))));
    rows.push({
      id: r.id, at: r.at ?? null, ok: r.ok !== false, tone: r.tone || (r.ok === false ? "bad" : "ok"),
      title: r.title || "", text: lines.join("\n"), standing: r.standing, elsewhere: !!r.elsewhere,
      clear: r.standing && !!r.dismiss ? libKey("Dismiss", "Take this off the message line: it stays here, with the earlier ones.",
        { action: "dismiss", aria: `Dismiss ${r.title}` }) : null,
      restart: r.standing && !r.dismiss && typeof r.restart === "string" && r.restart ? restartNowKey(r.restart, { locked, arm, busy })
        : null,
    });
  }
  return rows;
}

// Restart (`deskMessageRows`): the agent's restart of `rig`, from its
// file, as it is run (its setlist and Mute all with it). A first press asks
// ("Restart?"); a refusal over unsaved work asks again ("Drop?", app.js).
function restartNowKey(rig, { locked = false, arm = null, busy = null } = {}) {
  return libKey("Restart", `Restart ${rig} now`, {
    action: "restart", locked, arm, armKey: deskArmKey("restart", rig), asks: "restart",
    busy: busy ? `${busy}: wait for it to finish.` : null,
    tells: (what) => what === "discard" ? `Press Drop? to restart ${rig} and drop what no save has written`
      : `Press Restart? again to restart ${rig}`,
    title: `Restart ${rig} now, from its file, so what waits for a restart plays: it keeps its setlist and Mute all. `
      + "The sound stops while it restarts. It asks first: press it again." });
}

// The rig's problems (the old status zone's boxes, `problems` in app.js),
// each with Dismiss, which hides it in this browser until it happens again,
// through the old ×'s own rule (`dismiss`, DISMISSED_KEY, `keepDismissed`
// forgetting it once it clears): the old rack hides it too, and it hides it
// here. The Status plate's lamps are not changed by it (#261 hides what is
// said, never that it is so). `hidden`: the problems now dismissed, brought
// back by Show hidden (`undismiss`); off, in its place, while there are none.
export function deskProblemRows(all = [], dismissed = null) {
  const rows = [];
  const hidden = [];
  for (const p of all) {
    const key = problemKey(p);
    if (keyDismissed(dismissed, key)) { if (!hidden.some((x) => x.key === key)) hidden.push({ key, title: p.title }); continue; }
    if (rows.some((r) => r.key === key)) continue;
    rows.push({ key, from: p.from || "agent", title: p.title || "", text: p.reason || "", at: p.at || null,
      dismiss: libKey("Dismiss", "Hide this until it happens again", { action: "dismiss", aria: `Dismiss ${p.title}` }) });
  }
  const show = libKey("Show hidden", "Show the problems hidden here again", { action: "dismiss",
    off: hidden.length ? null : { text: "None hidden", title: "No problem is hidden in this browser." },
    title: hidden.length ? `${hidden.length} hidden: ${hidden.map((x) => x.title).join("; ")}. Show them again.` : null,
  });
  return { rows, hidden: hidden.map((x) => x.key), count: hidden.length, show,
    word: hidden.length ? `${hidden.length} hidden` : "" };
}

// Help: the old page's links into the guide (`HELP`), opened from the desk
// so the guide's "Back to the rig" comes back to it, each named in a word
// or two of its own (the old page's "About switching rigs" is three).
// Setlists last (step 15's guide, which no key led to before): the twelfth,
// it fills the fourth row of three, so nothing else moves.
export const DESK_HELP = [
  ["guide", "User guide"], ["stage", "Playing live"], ["pedals", "Pedals"], ["record", "Recording"],
  ["takes", "Takes"], ["save", "Saving"], ["rigs", "Rigs"], ["stageRigs", "Switching rigs"],
  ["newRig", "New rig"], ["loadChannel", "Load channel"], ["amp", "The amp"], ["setlists", "Setlists"],
];
export function deskHelpLinks() {
  return DESK_HELP.map(([which, label]) => {
    const link = helpLink(which, "desk");
    return { which, label, href: link.href, title: `${link.aria}. Its Back comes here.` };
  });
}

// ---------------------------------------------------------------- the desk: the rest of step 12
// The plan's pull request 12, its third part: the blend's cuffs on the mix
// faders, the visualiser's settings in the panel's Help, Reload in a
// channel's panel, and the amp's model chosen in the model's own bar.

// A blended channel's cuffs on its desk strip (#222, `blendCuffs`), in the
// lane PR 9 kept beside its fader: the lane is the pedal's travel, heel at
// its foot and toe at its top, as the fader's own scale runs. The same
// cuffs, limits, keys and call as the old strip's (`cuffMoved`, `cuffKey`,
// `cuffCall`), drawn upright. Held in Play by the "blend" row, as the old
// lock held them ("pedal"): in place, `aria-disabled`, the
// why in their titles. Null where the channel is in no blend or no rig is
// up, and then the lane stays empty, its room kept. `fade` is a cuff being
// moved, shown in place of the file's. `{held, heel, span, pedal, title,
// handles: [{which, at, label, text, title}]}`.
export function deskCuffs(cuffs, { locked = false, live = true, fade = null } = {}) {
  if (!cuffs || !live) return null;
  const held = playHeld(locked, "blend");
  const at = fade || cuffs.fade;
  const handles = [0, 1].map((which) => {
    const said = cuffSaid(cuffs, which, at);
    const title = held ? `${said.title.replace(/ Drag, or the arrow keys\.$/, "")}\n${held.title}` : said.title;
    return { which, at: at[which], label: said.label, text: said.text, title };
  });
  const title = cuffs.title.replace("heel at the left", "heel at the foot");
  return { held, heel: !!cuffs.heelHere, span: [at[0], at[1]], pedal: cuffs.pedal, handles,
    title: held ? `${title}\n${held.title}` : title };
}

// Where a pointer at `clientY` is on an upright lane whose box is `rect`, in
// percent of the travel from its foot: not rounded or clamped (`cuffMoved`
// does both).
export function deskCuffPercent(clientY, rect) {
  return rect && rect.height > 0 ? ((rect.bottom - clientY) / rect.height) * 100 : null;
}

// Which cuff a press drags on the upright lane, once it has moved `dy`
// pixels (down positive, as the screen's) on a lane `height` tall: the old
// lane's rule (`cuffPick`), the start downwards and the end upwards. On a
// phone a cuff is a thumb (`DESK_THUMB`) along the lane, so two cuffs closer
// than that overlap, and `grab` is that.
export function deskCuffPick(fade, pressed, dy, height, grab = CUFF_GRAB_PX) {
  return cuffPick(fade, pressed, dy ? -dy : 0, height, grab);
}

// Reload in a channel's panel (#142's Reload, the old activity zone's, in
// the panel where the edits it plays are made: Input and Order). The key
// and the well beside it, from GET /rig/reload (`look`, `fileChanged`) for
// the running rig `rig`. It makes the old call (`reload`, POST /rig/reload)
// and asks on its own key, by the desk's one rule, before it restarts the
// rig (the file's diff says so: "Restart?") or drops what is unsaved (the
// agent counts it: "Drop?"); a live reload with nothing to drop acts at
// once, Undo taking it back. Where the agent asks after a press (a restart,
// unsaved work), the key arms again with that question (app.js). Held in
// Play ("reload", as the old lock refuses it). `{label, held, off, busy,
// armed, armKey, needs, over, aria, title, tell, well}`: `needs` what a
// first press asks, `over` what the file's state was when asked, so an arm
// made over another state lets go (`arm.over`), `well` the words beside it.
export function deskReloadKey(name, { locked = false, rig = null, look = null, pending = false, busy = null, arm = null } = {}) {
  const armKey = deskArmKey("reload", name);
  const held = playHeld(locked, "reload");
  const body = look && look.ok ? look.body : null;
  const fresh = !!body && !!rig && body.rig === rig;
  const changed = fresh ? fileChanged(look) : null;
  const file = fresh && body.file ? body.file : `${rig}'s file`;
  let off = null;
  if (!rig) off = { text: "No rig", title: "No rig is up." };
  else if (!fresh) off = { text: "Reading", title: `Reading whether ${rig}'s file is what plays…` };
  else if (changed && changed.problem) off = { text: "Won't load", title: changed.detail };
  else if (!changed) off = { text: "No change", title: `${file} is what ${rig} plays: nothing to reload.` };
  const unsaved = fresh && Number.isInteger(body.unsaved) && body.unsaved > 0 ? body.unsaved : 0;
  const how = changed && !changed.problem ? changed.how : null;
  const needs = how === "restart" ? "restart" : how && unsaved ? "discard" : null;
  const over = how ? `${how}:${unsaved}` : null;
  const stopped = held || off;
  const working = !stopped && (pending ? `Reloading ${rig}…` : busy ? `${busy}: wait for it to finish.` : null);
  const armed = !stopped && !working && !!arm && arm.key === armKey && (arm.over === undefined || arm.over === over);
  const what = armed ? arm.what || needs || "sure" : null;
  const why = changed && changed.why.length ? ` (${changed.why.map((r) => r.detail).join("; ")})` : "";
  const drops = unsaved ? ` ${unsaved} unsaved change${unsaved === 1 ? "" : "s"} on ${rig} go.` : "";
  const tell = !armed ? null
    : what === "restart" ? `Reloading ${rig} restarts it${why}: press Reload again`
      : what === "discard" ? `${unsaved || "Its"} unsaved change${unsaved === 1 ? "" : "s"} on ${rig} go: press Reload again to drop ${unsaved === 1 ? "it" : "them"} and reload`
        : `Press Reload again to reload ${rig}`;
  const base = `Reload ${rig || "the rig"}: play its file as it is now`;
  const does = how === "live" ? `Live, with no restart.${drops}${unsaved ? " Press twice: a first press asks." : ""}`
    : how === "restart" ? `It restarts${why}, and the sound cuts out meanwhile.${drops} Press twice: a first press asks.` : "";
  const title = held ? `${base}.\n${held.title}` : off ? `${base}.\n${off.title}` : working ? `${base}.\n${working}`
    : armed ? `${tell}.\nLeft alone, it is not done.` : `${base}. ${does} Undo puts the file back as it played, where the agent has that recorded.`;
  const well = off ? { text: off.text, title: off.title }
    : { text: how === "live" ? "Live" : "Restarts", title: changed.detail };
  return { label: armed ? DESK_ARM_WORDS[what] || "Reload" : "Reload", held, off: held ? null : off, busy: !!working, armed,
    armKey, needs, over, aria: base, title, tell, well };
}

// The agent's "it restarts" to a desk Reload whose panel has gone by the
// time it answers (closed, or another channel's shown): nothing was
// reloaded, and the question is not kept to be asked somewhere unseen.
// A result in `reloadOutcome`'s shape, with no offer: the next press of
// Reload asks again. `ask` is `state.reloadUi.ask`.
export function deskReloadUnasked(ask, channel) {
  const why = (ask.why || []).map((r) => r.detail).filter(Boolean).join("; ");
  return { ok: false, title: "Not reloaded", said: null, text: null, rig: ask.rig, channel, notes: [], offer: null, ask: null,
    reason: `${ask.rig} was not reloaded: it restarts${why ? ` (${why})` : ""}, and its panel closed before it could ask. `
      + "Press Reload again to be asked." };
}

// The amp's model in its own bar (the owner's, 3 Dec 2026, from using the
// desk on the rig): the bar the model's name was in is the picker, showing
// the model playing until another is chosen, with Load at its end. Its
// options are the old picker's (`ampCard`'s), the model playing named
// plainly and choosable, where choosing it is choosing none (Load then has
// nothing to load); one not in amp/models is put first, so the bar still
// says what plays. `{options, value, playing, chosen, text, title,
// disabled}`, `playing` the value of the model playing's option.
// `view` is `deskAmpPanel`'s, `card` the card it was drawn from.
export function deskAmpBar(view, card) {
  if (!view || !card || card.state !== "up") return null;
  const m = card.model;
  // amp/models marks the one playing (its `playing`); where it lists none,
  // the model the card names is put first, by its stored path.
  const listed = view.picker.options.find((o) => o.playing) || null;
  const playing = listed ? listed.model : m ? m.stored : "";
  const options = view.picker.options.map((o) => (o === listed ? { ...o, label: modelName(o.model), usable: true } : o));
  if (!listed) {
    options.unshift({ model: playing, label: m ? m.name : "No model", usable: true, playing: true, why: null,
      declared: m ? m.declared : null });
  }
  const chosen = view.picker.value ? options.find((o) => o.model === view.picker.value) || null : null;
  const stop = view.load.held ? view.load.held.title : view.picker.title;
  const now = m ? m.name : "no model";
  const title = chosen ? `Chosen: ${chosen.label}, not loaded yet. Playing: ${now}.\nLoad, pressed twice, plays it; choose ${now} to choose none.`
    : `${view.model.title}\n${stop || "Choose another model here, then Load."}`;
  return { options, value: chosen ? chosen.model : playing, playing, chosen: !!chosen, text: chosen ? chosen.label : view.model.text,
    title: chosen && stop ? `${title}\n${stop}` : title, disabled: view.picker.disabled };
}

// The visualiser's settings in the panel's Help (the plan's pull request
// 12; the review's observation 27, the old foot line's sentence split
// across its controls): the same settings, kept the same way
// (`sushi-rig.visualiser`, screensaver.js's), each control a word or two
// in sentence case with the detail in its `title`. `v` is what
// screensaver.js last said (`{settings, devices, note, phase}`), or null
// before it has. Live in Play ("visualiser"): it changes nothing on the
// rig, and the old line was never behind the lock.
export const DESK_VIS_CHANNELS = [["", "Both"], ["0", "Left"], ["1", "Right"]];
export function deskVisualiser(v) {
  const s = v && v.settings ? v.settings : visualiserSettings(null);
  const devices = v && Array.isArray(v.devices) ? v.devices.filter((d) => d && d.label) : [];
  const inputs = [["", "Automatic"], ...devices.map((d) => [d.deviceId, d.label])];
  if (s.input && !inputs.some(([id]) => id === s.input.deviceId)) inputs.push([s.input.deviceId, s.input.label || "Chosen before"]);
  const cap = (t) => t.charAt(0).toUpperCase() + t.slice(1);
  const note = v && v.note ? v.note : { text: "", title: "" };
  return {
    ready: !!v,
    on: { label: "Visualiser", checked: !!s.on,
      title: "On: after a spell with no touch, pointer or key, a visualisation fills the window and moves with the "
        + "guitar, while a rig is up. Any touch puts the page back. Kept in this browser." },
    idle: { label: "Idle time", value: String(s.idle), min: VISUALISER.idleMin, max: VISUALISER.idleMax,
      title: `Seconds with no touch, pointer or key before it shows: ${VISUALISER.idleMin} to ${VISUALISER.idleMax}.` },
    input: { label: "Input", options: inputs, value: s.input ? s.input.deviceId : "",
      title: "What it listens to. Automatic: the rig's output, where the agent offers it, else the guitar's "
        + "input, else this browser's default input. Inputs are named once it has listened." },
    channel: { label: "Channel", options: DESK_VIS_CHANNELS, value: s.channel == null ? "" : String(s.channel),
      disabled: !s.input, title: s.input ? "Which of the chosen input's channels it hears: both, the left or the right."
        : "Which channel it hears: chosen with an input chosen; automatic chooses its own." },
    look: { label: "Look", options: lookChoices().map((c) => [c.value, cap(c.text)]), value: s.look,
      title: "Random changes look every 30 to 60 s; a look chosen by name holds." },
    show: { label: "Show now", title: "Show it now rather than after the idle time, where it can start here." },
    note: { text: note.text || "", title: note.title || note.text || "" },
  };
}

// The visualiser's reason in a few words, for Help's note and the key's
// press. Stopped by a glitch, or unable to start here, has words of its
// own: cut as a refusal is (`shortSaid`), they would read "Stopped" and
// "Off", as if it had been switched off (#333's review).
export const VISUALISER_TRIPPED_SHORT = "Stopped by a glitch";
export const VISUALISER_BROKEN_SHORT = "Could not start here";
export const VISUALISER_LOST_SHORT = "Graphics lost";
export function visualiserShort(why, max = 40) {
  if (typeof why !== "string" || !why) return "";
  if (why.startsWith("Stopped: the rig glitched")) return VISUALISER_TRIPPED_SHORT;
  // It started, and the browser took its graphics away twice (screensaver.js's
  // `lostContext`): not "could not start".
  if (why.startsWith("Off: the browser took the visualiser's graphics away")) return VISUALISER_LOST_SHORT;
  if (why.startsWith("Off: ")) return VISUALISER_BROKEN_SHORT;
  return shortSaid(why, max);
}

// The Load plate's Visualiser key (the owner's choice of 8 Dec 2026: the
// Load plate wider, the key beside its well, Status and Master narrower).
// One press shows the visualiser now, as Help's Show now does. Drawn on the
// laptop always, in one place at one size: where the visualiser cannot
// start here it is faded, its title says why, and a press says it on the
// message line. The desk stacked has none (`stacked`: null): up to
// DESK_PHONE_MAX px wide, a phone held either way (sideways, 912 to 932
// px, wider than VISUALISER.minWidth) and a laptop window that narrow. A
// phone could never show it: it opens the agent over the network, not at
// localhost, so it is no secure context and cannot hear the rig. A laptop
// window 900 to 932 px wide is stacked, so it has no key, but still shows
// the visualiser after its idle time and from Help's Show now.
// `v` is what screensaver.js last said (`{settings, devices, note, phase,
// why}`), or null before it has: `why`, its gate's reason, or null.
const DESK_VIS_KEY_TITLE = "Show the visualiser now, rather than after the idle time. Its settings are in Help, which Load opens.";
export function deskVisualiserKey(v, stacked) {
  if (stacked) return null;
  let off = null;
  if (!v) off = { text: "Not ready", title: "The visualiser has not loaded yet." };
  else if (v.why === "Off.") off = { text: "Visualiser off", title: "The visualiser is off: turn it on in Help, which Load opens." };
  else if (v.why) off = { text: visualiserShort(v.why, 60).replace(/\.$/, ""), title: v.why };
  return { label: "Visualiser", aria: "Show the visualiser", off, title: off ? `${DESK_VIS_KEY_TITLE}\n${off.title}` : DESK_VIS_KEY_TITLE };
}

// The skin, chosen in Help (the plan's pull request 17): Rack or Glass, a
// key each, the one in use checked. Offered on the laptop's desk only: the
// desk stacked (`stacked`, a phone or a window as narrow) is always Rack
// (the owner: "a phone always gets Option 1, stacked"), so there it is
// null and Help has no Skin. `chosen` is skin.js's (`sushiSkin.chosen()`),
// and one not listed here is Rack, as skin.js reads it. A choice changes
// nothing on the rig, so Play holds neither key. DESK_SKINS is skin.js's
// list, in its order
// (test_ui_skins.py holds them the same).
export const DESK_SKINS = [
  ["rack", "Rack", "Rack: the desk in the page's own colours, plates on a dark rack. A phone always shows Rack."],
  ["glass", "Glass", "Glass: glass plates and gel keys over the sea, on a laptop-sized screen; a phone, or a window "
    + "as narrow, shows Rack."],
];
export function deskSkinChoice(chosen, stacked) {
  if (stacked) return null;
  const at = DESK_SKINS.some(([skin]) => skin === chosen) ? chosen : "rack";
  return DESK_SKINS.map(([skin, label, title]) => ({ skin, label, checked: skin === at, title: `${title} Kept in this browser.` }));
}

// ---------------------------------------------------------------- the desk on a phone (#desk)
// The desk stacked for a narrow screen (the UI plan of 2 Dec 2026, its pull
// request 13; the owner: "a phone always gets Option 1, stacked"; the
// review's observations 28, 36, 37, 46, 49 and 51). One column, the Rack
// skin only: the top row's plates wrapped, then Song, Tuner and Record, the
// rack, the mix; the message line held at the top of the screen. No page
// scrolls sideways, and every target is a thumb (44 px) each way. What is
// laid out by count is decided by how many there are and the screen's
// width alone, so it changes only when a rig loads, switches or restarts
// with other channels, or the phone is turned: never while playing.
// app.js draws; these decide.

// The widest screen laid out for a phone: every phone held either way (the
// largest, sideways, is 932 px). Wider, the desk is the laptop's, 1280 px
// across, as it always was.
export const DESK_PHONE_MAX = 932;
// A target's least size each way on the phone (DESIGN-REVIEW.md section 3).
export const DESK_THUMB = 44;
// The phone's narrowest tab: a channel's name of six or seven letters in the
// serif, or "Messages" in the sans, whole.
export const DESK_TAB_MIN = 72;
// The phone's narrowest strip: More and the fader a thumb across, and room
// for the level ("−12.0") in its well.
export const DESK_STRIP_MIN = 46;
// The gap between tabs, and between strips (style.css, --space-2).
export const DESK_GAP = 8;

// The media query that says whether the desk is stacked, which app.js
// reads: a viewport up to DESK_PHONE_MAX wide. Of the viewport's width, not
// `innerWidth`, which a phone's browser widens past it, zoomed out, to fit
// what overflows it.
export function deskPhoneQuery() {
  return `(max-width: ${DESK_PHONE_MAX}px)`;
}

// `count` tabs (or keys) in a row `width` px wide, each at least `min`
// across: `{cols, rows}`. As many rows as they need, wrapped, and the tabs
// shared out evenly over them (seven in rows of four and three, not six and
// one), so each is as wide as the row allows. At least one row, kept for
// none. A function of the count and the width alone: on the phone the rack's
// tabs change rows only when a rig loads with another number of channels.
export function deskTabGrid(count, width, min = DESK_TAB_MIN, gap = DESK_GAP) {
  const n = Number.isInteger(count) && count > 0 ? count : 0;
  const most = isNumber(width) && width > 0 ? Math.max(1, Math.floor((width + gap) / (min + gap))) : 1;
  const rows = Math.max(1, Math.ceil(n / most));
  const cols = Math.max(1, Math.ceil(n / rows));
  return { cols, rows };
}

// Where each row of `count` tabs laid out in `grid` (`deskTabGrid`) begins,
// as the indices of the tabs that begin one: the rows shared out evenly,
// the longer first (seven in three rows of three, two and two, not three,
// three and one). A grid fills its rows in order, so where that already
// shares them out evenly (seven in rows of four and three), these are where
// it begins them anyway.
export function deskTabRowStarts(count, grid) {
  const n = Number.isInteger(count) && count > 0 ? count : 0;
  const rows = Math.max(1, Math.min((grid && grid.rows) || 1, n || 1));
  const base = Math.floor(n / rows), extra = n % rows;
  const starts = [];
  for (let r = 0, i = 0; r < rows && i < n; r++) {
    starts.push(i);
    i += base + (r < extra ? 1 : 0);
  }
  return starts;
}

// The phone's Mix plate: how many strips are in sight across `width` px.
// Every channel, up to as many as fit at the narrowest strip; never fewer
// than the laptop's two, so one channel leaves a blank strip as it does
// there. Past what fits, the frame scrolls sideways inside itself, as it does
// on the laptop past two. Decided by the count and the width alone.
export function deskMixColumns(count, width, min = DESK_STRIP_MIN, gap = DESK_GAP) {
  const n = Number.isInteger(count) && count > 0 ? count : 0;
  const most = isNumber(width) && width > 0 ? Math.max(DESK_STRIPS, Math.floor((width + gap) / (min + gap))) : DESK_STRIPS;
  return Math.min(Math.max(n, DESK_STRIPS), most);
}

// How many strips a row of the phone's Mix is laid out to hold: what the
// narrowest common phone (360 px upright) holds across at the narrowest
// strip.
export const DESK_MIX_ROW = 6;

// The phone's Mix plate as a grid, `{cols, rows}`: one row of
// `deskMixColumns` where a row holds `DESK_MIX_ROW` strips or every
// channel (past what fits, the frame scrolls sideways, as before). On a
// phone narrower than that (320 px holds five) with more channels than a
// row holds, the strips wrap into as many rows as they need, shared out
// evenly (six in two rows of three), as the rack's tabs do, so none is out
// of sight and no strip is under a thumb; the plate grows a row for each.
// Decided by the count and the width alone.
export function deskMixGrid(count, width, min = DESK_STRIP_MIN, gap = DESK_GAP) {
  const n = Number.isInteger(count) && count > 0 ? count : 0;
  const one = { cols: deskMixColumns(count, width, min, gap), rows: 1 };
  if (!(isNumber(width) && width > 0)) return one;
  const most = Math.max(DESK_STRIPS, Math.floor((width + gap) / (min + gap)));
  if (most >= DESK_MIX_ROW || n <= most) return one;
  const rows = Math.ceil(n / most);
  return { cols: Math.ceil(n / rows), rows };
}

// What is laid out by count is kept while no rig is loaded: a rig going
// down (none, or a restart's moment between runs) and coming back moves
// nothing, and only a rig with channels decides afresh. `last` is what was
// decided before, or null; `decide` decides for `count`.
export function deskKeptGrid(count, last, decide) {
  const none = !(Number.isInteger(count) && count > 0);
  return none && last !== null && last !== undefined ? last : decide();
}

// The phone's rack is as tall as the rig loaded needs, not the laptop's
// eight: as many units as its busiest tab holds, pinned units (the amp, the
// limiter) counted, at least one and at most eight (`DESK_UNITS`). `totals`
// is that count for each of its tabs. Decided as a rig loads, switches or
// restarts (`loaded`); otherwise, and while none is loaded, `last` is kept,
// so nothing played, added or removed changes it: a unit added past it
// scrolls inside the frame until the next load.
export function deskRackUnits(totals, last = null, loaded = true) {
  if (!loaded && last !== null && last !== undefined) return last;
  const list = (Array.isArray(totals) ? totals : []).filter((n) => Number.isInteger(n) && n >= 0);
  return Math.min(DESK_UNITS, Math.max(1, ...list));
}

// The laptop's rack tab: 96 px across (style.css, `.desk-tab`).
export const DESK_TAB_WIDE = 96;

// How wide each of the laptop's `count` rack tabs is in a row `width` px
// across, on one line (the owner, 5 Dec 2026): `wide` while they all fit,
// as they always were; where they do not (six channels and Master need
// 720 px of the row's 509), as wide as shares the row out among them, in
// whole pixels, each name cut with all of it in its title; never under a
// thumb (`least`). Past what fits at a thumb (ten tabs in 509 px), a thumb
// each, and the row scrolls inside itself as it did; the page does not. A
// pure function of the count and the width alone. app.js calls it on every
// render that has tabs; its answer is steady because neither input changes
// while playing: the count changes only when a rig loads or switches with
// another number of channels, and the row is a fixed 509 px on the laptop.
export function deskTabWidth(count, width, wide = DESK_TAB_WIDE, least = DESK_THUMB, gap = DESK_GAP) {
  const n = Number.isInteger(count) && count > 0 ? count : 0;
  if (!n || !isNumber(width) || width <= 0) return wide;
  const share = Math.floor((width - (n - 1) * gap) / n);
  return Math.max(least, Math.min(wide, share));
}

// Touch on the phone: scrolling wins by default, and turning or dragging
// needs a clear intent. A finger must go this far (px) before its gesture is
// decided, and be held this long (ms) to take a lane it did not press on
// its grip.
export const DESK_TOUCH_SLOP = 8;
export const DESK_TOUCH_HOLD_MS = 250;

// A dial under a finger that has moved (`dx`, `dy`) since it touched: "turn"
// once it has gone `slop` across more than up or down, "scroll" once it has
// gone `slop` up or down (the page's, which the browser has by then), null
// while it is still to decide. A dial turns across on a phone: right is up.
export function deskTouchAcross(dx, dy, slop = DESK_TOUCH_SLOP) {
  const ax = Math.abs(isNumber(dx) ? dx : 0);
  const ay = Math.abs(isNumber(dy) ? dy : 0);
  if (ay >= slop && ay >= ax) return "scroll";
  if (ax >= slop) return "turn";
  return null;
}

// A lane (a fader, a unit's handle) under a finger that did not land on its
// grip: "scroll" once it has moved `slop` any way, "grab" once it has been
// held `ms` without, null meanwhile.
export function deskTouchHold(dx, dy, ms, slop = DESK_TOUCH_SLOP, hold = DESK_TOUCH_HOLD_MS) {
  if (Math.hypot(isNumber(dx) ? dx : 0, isNumber(dy) ? dy : 0) >= slop) return "scroll";
  return isNumber(ms) && ms >= hold ? "grab" : null;
}

// Which cuff a press drags on a phone, where a cuff is a thumb long and two
// closer than that overlap (`grab`): the one on the side of the midpoint
// between them that the press is on (`pct`, percent up the lane), so two
// close cuffs can be brought closer as well as apart; on the midpoint
// exactly, null, and the first move decides (`deskCuffPick`). Apart, the
// one pressed.
export function deskCuffPickAt(fade, pressed, pct, height, grab = CUFF_GRAB_PX) {
  const apart = isNumber(height) && height > 0 ? ((fade[1] - fade[0]) * height) / 100 : Infinity;
  if (apart >= grab) return pressed;
  if (!isNumber(pct)) return null;
  const mid = (fade[0] + fade[1]) / 2;
  if (pct > mid) return 1;
  if (pct < mid) return 0;
  return null;
}

// ---------------------------------------------------------------- the page's addresses (step 14)
// The desk is the page (the UI plan of 2 Dec 2026, its pull request 14): `/`
// opens it at every width, the laptop's above DESK_PHONE_MAX and stacked at
// it and below. The old screens' addresses still come: a bookmark, the
// guide's "Back to the rig" opened from New rig (`guide.BACK`'s `new-rig`;
// the rest go to `/`), and a phone that installed the page before this,
// whose home-screen icon opens `/#stage` until its browser reads the new
// manifest. Each opens the desk too, keeping what it meant where the
// desk has the same: `#new-rig`, the New rig screen, opens the Rigs tab with
// New rig's form (in Edit; Play holds the form, so there only the tab);
// `#stage` (the screen for playing) and `#rack` the desk as it is, in the
// mode this browser was last in. Any other address is the desk, left as it
// is (`#desk` among them).
export const OLD_ADDRESSES = { "#stage": null, "#rack": null, "#new-rig": "newrig" };

// What the page does with address `hash` (location.hash): null for one that
// is not an old screen's, else `{open}`, the desk's equivalent to open (null
// for none), with the address to be put back to the page's own, so that a
// reload, or Back, does not act on it again. Pure.
export function deskAddress(hash) {
  if (typeof hash !== "string" || !Object.hasOwn(OLD_ADDRESSES, hash)) return null;
  return { open: OLD_ADDRESSES[hash] };
}

// ---------------------------------------------------------------- the set-up screens (#408)
// Two screens over the desk's body (docs/design/io-setup.md): a rig's
// inputs, tracks and outputs, and this machine's devices. Each edits a
// draft: the rig file as data (GET /rigs/{name}/layout's `raw`) and an edit
// of the machine file (`{roles, controllers}`, as POST /machine takes it).
// What fits is never decided here: every change is sent to POST
// /layout/check, which compiles it as `up --rig` would, and the screen
// shows that answer (its refusals, its layout, its option lists). What is
// decided here is only how the draft changes when a dropdown is set, and
// what each dropdown offers from the answers. Every choice is a native
// select (Sonny, 24 Dec: dropdowns wherever possible); free text only for
// a port's label and a new group's name.

export const SETUP_VIEWS = [
  { id: "io", label: "Inputs, tracks and outputs" },
  { id: "devices", label: "This machine's devices" },
];
// The tuner always hears iD14 input 1 (Sonny, 24 Dec): the guitar's role.
export const SETUP_TUNER_ROLE = "guitar-in";
// The role the shared amp sits on when the rig's `amp:` names none (#128).
export const SETUP_SHARED_AMP_INPUT = "guitar-in";
export const SETUP_KIND_WORDS = { instrument: "Instrument", mic: "Mic", output: "Output" };
export const SETUP_AMP_WORDS = { none: "No amp", shared: "The shared amp", own: "Its own amp" };
export const SETUP_FORM_WORDS = { none: "No amp", shared: "One shared amp", channel: "An amp per channel" };
// Where a model the rig file names lives, from amp/models/ (GET /amp/models
// gives each by file name).
export const SETUP_MODELS_DIR = "amp/models/";

const setupClone = (x) => (x === undefined ? undefined : JSON.parse(JSON.stringify(x)));

// A machine file's role as the screen holds it: `{ports, mono_to_stereo,
// label, kind}`, from the short form (a list) or the long.
export function setupRole(entry) {
  if (Array.isArray(entry)) return { ports: [...entry], mono_to_stereo: false, label: null, kind: null };
  const e = entry && typeof entry === "object" ? entry : {};
  return { ports: Array.isArray(e.ports) ? [...e.ports] : [], mono_to_stereo: e.mono_to_stereo === true,
    label: typeof e.label === "string" ? e.label : null, kind: typeof e.kind === "string" ? e.kind : null };
}

// The machine file's roles with the screen's edit on them (a role set to
// null is taken away), each as `setupRole` holds it.
export function setupRoles(roles, edit) {
  const out = {};
  for (const [key, entry] of Object.entries(roles || {})) out[key] = setupRole(entry);
  for (const [key, entry] of Object.entries((edit && edit.roles) || {})) {
    if (entry === null) delete out[key];
    else out[key] = setupRole(entry);
  }
  return out;
}

// The controllers likewise: `{type, port, label}`, the edit's port and label on them.
export function setupControllers(controllers, edit) {
  const out = {};
  for (const [key, spec] of Object.entries(controllers || {})) {
    const s = spec && typeof spec === "object" ? spec : {};
    out[key] = { type: s.type || null, port: typeof s.port === "string" ? s.port : null,
      label: typeof s.label === "string" ? s.label : null };
  }
  for (const [key, change] of Object.entries((edit && edit.controllers) || {})) {
    if (!out[key]) continue;
    for (const field of ["port", "label"]) if (Object.hasOwn(change, field)) out[key][field] = change[field];
  }
  return out;
}

// What a role or a controller is called on the screens: its label, else its key.
export function setupLabel(entry, key) {
  return entry && typeof entry.label === "string" && entry.label.trim() ? entry.label : key;
}

// Which way a role goes, from its kind, else its ports' direction in the
// snapshot, else its name: "from" for one the rig reads, "to" for one it
// writes, as GET /devices says a port's direction.
export function setupRoleWay(key, role, directions = {}) {
  if (role.kind === "output") return "to";
  if (role.kind === "instrument" || role.kind === "mic") return "from";
  const seen = role.ports.map((p) => directions[p]).find((d) => d);
  if (seen) return seen;
  return /-out$/.test(key) ? "to" : "from";
}

// Each port's direction in GET /devices' snapshot, by its alias.
export function setupDirections(devices) {
  const out = {};
  for (const d of devices || []) for (const p of d.ports || []) out[p.alias] = p.direction;
  return out;
}

// The short name of a port: what follows its device's name.
export function setupPortShort(alias) {
  const i = String(alias).lastIndexOf(":");
  return i < 0 ? String(alias) : String(alias).slice(i + 1);
}

// A dropdown's options, by device: `[{label, options: [{value, label,
// disabled, title}]}]`. For a channel's input (`way` "from") or the master's
// output ("to"): every named role that goes that way, under the device its
// first port is on, and each of the device's ports not named yet, shown
// disabled ("not named": a port is named on This machine's devices first,
// so every rig on this machine can use it). A role whose ports are on no
// device in the snapshot (not plugged in, or no snapshot) is under "Not
// plugged in" (or "This machine's names" without a snapshot). Audio only:
// a synth channel's input is `midi`, its own.
export function setupRoleGroups(roles, devices, way) {
  const directions = setupDirections(devices);
  const groups = [];
  const placed = new Set();
  const named = new Map();
  for (const [key, role] of Object.entries(roles)) for (const port of role.ports) if (!named.has(port)) named.set(port, key);
  for (const d of devices || []) {
    const options = [];
    for (const p of d.ports || []) {
      if (p.direction !== way || p.media !== "audio" || p.monitor) continue;
      const key = named.get(p.alias);
      if (key) {
        const role = roles[key];
        if (role.ports[0] !== p.alias || placed.has(key) || setupRoleWay(key, role, directions) !== way) continue;
        placed.add(key);
        options.push({ value: key, label: setupOptionWords(key, role), disabled: false, title: role.ports.join(" + ") });
      } else {
        options.push({ value: "", label: `${setupPortShort(p.alias)} · not named`, disabled: true,
          title: `${p.alias} is not named yet: name it on This machine's devices first, so every rig on this machine can use it.` });
      }
    }
    if (options.length) groups.push({ label: d.name, options });
  }
  const rest = Object.entries(roles).filter(([key, role]) => !placed.has(key) && setupRoleWay(key, role, directions) === way);
  if (rest.length) {
    groups.push({ label: devices ? "Not plugged in" : "This machine's names",
      options: rest.map(([key, role]) => ({ value: key, label: setupOptionWords(key, role), disabled: false,
        title: role.ports.join(" + ") })) });
  }
  return groups;
}

function setupOptionWords(key, role) {
  const what = [role.kind ? SETUP_KIND_WORDS[role.kind] || role.kind : null, role.ports.length === 2 ? "stereo" : null]
    .filter(Boolean).join(", ");
  return `${setupLabel(role, key)}${what ? ` · ${what}` : ""}`;
}

// The rig's amp form, from its file: "shared" for a rig-level `amp:`,
// "channel" for a channel's own, else what the user picked and has not yet
// given an amp (`wanted`), else "none". As the agent's conversion reads it
// (`rigfile.amp_form_of`): a rig-level mapping is the shared amp, an empty
// one or a blank `amp:` too, which the compiler refuses (Sonny, 26 Dec:
// a rig with no amp leaves `amp:` out), but not a list; and a channel with
// any `amp:` but "none" is the other form, a blank `amp:` too (#474's review).
export function setupAmpForm(raw, wanted = null) {
  const mapping = (x) => !!x && typeof x === "object" && !Array.isArray(x);
  if (mapping(raw) && "amp" in raw && (raw.amp === null || mapping(raw.amp))) return "shared";
  const channels = mapping(raw) && Array.isArray(raw.channels) ? raw.channels : [];
  if (channels.some((c) => mapping(c) && "amp" in c && c.amp !== undefined && c.amp !== "none")) return "channel";
  return wanted === "channel" ? "channel" : "none";
}

// Whether a rig file has an amp at all, as the agent's Add amp reads it
// (`rigedit.has_amp`): a rig-level `amp:` with something in it, or a
// channel's own (any `amp:` but "none" or blank). An empty or blank
// rig-level `amp:` is none (#478, Sonny, 26 Dec): Add amp replaces it.
export function setupHasAmp(raw) {
  const mapping = (x) => !!x && typeof x === "object" && !Array.isArray(x);
  if (!mapping(raw)) return false;
  if (raw.amp !== undefined && raw.amp !== null && !setupEmptyAmp(raw)) return true;
  const channels = Array.isArray(raw.channels) ? raw.channels : [];
  return channels.some((c) => mapping(c) && c.amp !== undefined && c.amp !== null && c.amp !== "none");
}

// Whether a rig file has an empty or blank rig-level `amp:` (`amp: {}`, or
// `amp:` with nothing after it), as `rigfile.has_empty_amp` reads it: the
// compiler refuses it (#478, Sonny, 26 Dec).
export function setupEmptyAmp(raw) {
  const mapping = (x) => !!x && typeof x === "object" && !Array.isArray(x);
  return mapping(raw) && "amp" in raw && (raw.amp === null || (mapping(raw.amp) && !Object.keys(raw.amp).length));
}

// The role the shared amp sits on: its `input:`, else the guitar's.
export function setupSharedInput(raw) {
  const amp = raw && raw.amp;
  return amp && typeof amp.input === "string" ? amp.input : SETUP_SHARED_AMP_INPUT;
}

// What a channel's amp is, as its dropdown shows it: "none", "shared" or "own".
export function setupChannelAmp(raw, channel, wanted = null) {
  const form = setupAmpForm(raw, wanted);
  if (form === "shared") return channel.amp !== "none" && channel.input === setupSharedInput(raw) ? "shared" : "none";
  if (form === "channel") return channel.amp && typeof channel.amp === "object" ? "own" : "none";
  return "none";
}

// The amp dropdown's options for a channel: the API's (`channel_amps`, from
// POST /layout/check's options), each `{value, label, disabled, title}`, a
// disabled one with the API's reason. Before the rig has its first own amp
// (the form picked, the API's form still none) a channel may choose one.
export function setupAmpChoices(options, name, form) {
  const given = options && options.channel_amps ? options.channel_amps[name] : null;
  let list = given ? given.map((c) => ({ ...c })) : [{ value: "none", disabled: false, reason: null }];
  if (form === "channel" && !list.some((c) => c.value === "own")) list = [...list.filter((c) => c.value === "none"), { value: "own", disabled: false, reason: null }];
  if (form !== "shared") list = list.filter((c) => c.value !== "shared");
  return list.map((c) => ({ value: c.value, label: SETUP_AMP_WORDS[c.value] || c.value, disabled: !!c.disabled,
    title: c.reason || null }));
}

// A channel of the draft by name, and the draft with `change(channel)` made to a copy of it.
function setupWithChannel(raw, name, change) {
  const out = setupClone(raw);
  const channel = (out.channels || []).find((c) => c && c.name === name);
  if (channel) change(channel, out);
  return out;
}

// The draft with channel `name`'s amp set from its dropdown: "none" (in a
// shared rig, `amp: none` on the shared amp's role so it takes its socket
// dry; elsewhere no `amp:`), "shared" (no `amp:`), "own" (an amp of its
// own, the model it had, else `model`).
export function setupWithChannelAmp(raw, name, value, model = null) {
  return setupWithChannel(raw, name, (c, out) => {
    const shared = setupAmpForm(out) === "shared";
    if (value === "own") {
      const had = c.amp && typeof c.amp === "object" ? c.amp : null;
      c.amp = had || { model };
    } else if (value === "none" && shared && c.input === setupSharedInput(out)) c.amp = "none";
    else delete c.amp;
  });
}

// The draft with channel `name`'s own amp on model `model` (its levels kept
// only while the model stays, as the save keeps them).
export function setupWithChannelModel(raw, name, model) {
  return setupWithChannel(raw, name, (c) => { c.amp = { model }; });
}

// The draft with channel `name`'s input, or group (null: none), set.
export function setupWithChannelInput(raw, name, input) {
  return setupWithChannel(raw, name, (c) => { c.input = input; });
}
export function setupWithChannelGroup(raw, name, group) {
  return setupWithChannel(raw, name, (c) => { if (group) c.group = group; else delete c.group; });
}

// The body of POST /rigs/{rig}/amps for the Amps dropdown's `form`
// ("none", "shared" or "channel"): the draft, in the agent's name for the
// form, and the model a shared amp takes where the rig has none. The
// conversion is the agent's (`rigfile.with_amp_form`), not the page's, so
// it is the rig file's own: to an amp per channel each channel behind the
// shared amp keeps its plugin and knobs, and amps on two inputs are refused
// one shared amp (Sonny, 24 Dec), the refusal said on the Amps line.
export function setupFormBody(raw, form, model = null) {
  const body = { form: form === "channel" ? "per_channel" : form, rig: setupClone(raw) };
  if (model) body.model = model;
  return body;
}

// The draft with the shared amp's model, or the role it sits on, set. A
// channel on the new role that said `amp: none` for the old one is left
// as it is; one on the old role is no longer behind it either way.
export function setupWithShared(raw, { model = undefined, input = undefined } = {}) {
  const out = setupClone(raw);
  // A blank `amp:` is the shared amp's with nothing in it (#478): a model
  // chosen for it is its first key, as for `amp: {}`.
  if (out.amp === null) out.amp = {};
  if (!out.amp || typeof out.amp !== "object" || Array.isArray(out.amp)) return out;
  if (model !== undefined && model !== out.amp.model) {
    const plugin = out.amp.plugin;
    out.amp = { ...(plugin ? { plugin } : {}), model, ...(out.amp.input ? { input: out.amp.input } : {}) };
  }
  if (input !== undefined) {
    if (input === SETUP_SHARED_AMP_INPUT) delete out.amp.input;
    else out.amp.input = input;
  }
  return out;
}

// A channel's name not yet taken: ch1, ch2, ...
export function setupNewChannelName(channels) {
  const taken = new Set((channels || []).map((c) => c && c.name));
  for (let n = 1; ; n += 1) if (!taken.has(`ch${n}`)) return `ch${n}`;
}

// The draft with a channel added on `input`, mono and with an empty chain, as the save adds one.
export function setupWithChannelAdded(raw, input) {
  const out = setupClone(raw);
  out.channels = [...(out.channels || []), { name: setupNewChannelName(out.channels), input, width: "mono", chain: [] }];
  return out;
}

export function setupWithChannelRemoved(raw, name) {
  const out = setupClone(raw);
  out.channels = (out.channels || []).filter((c) => !(c && c.name === name));
  return out;
}

export function setupWithMaster(raw, output) {
  const out = setupClone(raw);
  out.master = { ...(out.master && typeof out.master === "object" ? out.master : {}), output };
  return out;
}

// The draft with recording group `name` added (`recording:` made for it).
export function setupWithGroup(raw, name) {
  const out = setupClone(raw);
  const recording = out.recording && typeof out.recording === "object" ? out.recording : {};
  const groups = Array.isArray(recording.groups) ? recording.groups : [];
  out.recording = { ...recording, groups: groups.includes(name) ? groups : [...groups, name] };
  return out;
}

// How the draft records (#400): "each", a stem per channel (no
// `recording:`); "groups", in its recording groups; "master", the master
// alone and no channel stems (`groups: []`, a different thing from none:
// offered by name, never reached by taking the last group away).
export function setupRecording(raw) {
  const groups = raw && raw.recording && typeof raw.recording === "object" ? raw.recording.groups : undefined;
  if (!Array.isArray(groups)) return "each";
  return groups.length ? "groups" : "master";
}

// Every channel's `group:` taken off where `drop(group)` says so.
function setupUngrouped(out, drop) {
  for (const c of out.channels || []) {
    if (c && typeof c === "object" && typeof c.group === "string" && drop(c.group)) delete c.group;
  }
  return out;
}

// The draft recorded as `mode` ("each" or "master", `setupRecording`'s):
// every group goes, and with them each channel's `group:`, which the
// compiler refuses for a group the rig no longer has.
export function setupWithRecording(raw, mode) {
  const out = setupUngrouped(setupClone(raw), () => true);
  if (mode === "master") out.recording = { groups: [] };
  else delete out.recording;
  return out;
}

// The draft with group `name` taken away: its channels' `group:` cleared
// in the same save, or the compiler refuses. The last group gone, the rig
// goes back to a stem per channel (no `recording:`), not to `groups: []`.
export function setupWithoutGroup(raw, name) {
  const out = setupUngrouped(setupClone(raw), (g) => g === name);
  const groups = (out.recording && Array.isArray(out.recording.groups) ? out.recording.groups : []).filter((g) => g !== name);
  if (groups.length) out.recording = { ...out.recording, groups };
  else delete out.recording;
  return out;
}

// The draft with group `from` named `to`, in its place among the groups
// and on every channel in it, in one save: `{draft}`, or `{refused}` for a
// name that is empty or another group's. Whether the name is one a group
// may have is the compiler's, said by the check.
export function setupRenamedGroup(raw, from, to) {
  const name = typeof to === "string" ? to.trim() : "";
  const groups = raw && raw.recording && Array.isArray(raw.recording.groups) ? raw.recording.groups : [];
  if (!name) return { refused: "A group needs a name: Remove takes one away." };
  if (name === from) return { draft: raw };
  if (groups.includes(name)) return { refused: `There is a group called ${name} already.` };
  const out = setupClone(raw);
  out.recording = { ...out.recording, groups: groups.map((g) => (g === from ? name : g)) };
  for (const c of out.channels || []) if (c && typeof c === "object" && c.group === from) c.group = name;
  return { draft: out };
}

// The tracks plate's rows for the groups (#400), from the draft: each
// group in output order with the channels in it, `empty` when none is
// (its stem would be silence), and its stem's outputs from the check's
// layout, whose tracks say their kind ("group") and group.
export function setupGroupRows(raw, layout) {
  const groups = raw && raw.recording && Array.isArray(raw.recording.groups) ? raw.recording.groups : [];
  const channels = (raw && raw.channels || []).filter((c) => c && typeof c === "object");
  const tracks = layout && Array.isArray(layout.tracks) ? layout.tracks : [];
  return groups.map((group) => {
    const members = channels.filter((c) => c.group === group).map((c) => c.name);
    const track = tracks.find((t) => t.kind === "group" && t.group === group);
    return { group, channels: members, empty: !members.length, outputs: track ? track.outputs : null };
  });
}

// What POST /rigs/{name}/layout takes for the draft: only what the screen
// edits (each channel's name, input, amp and group; the shared amp; the
// master's output; the groups). An own amp by its model: the save keeps its
// levels while the model stays.
export function setupLayoutBody(draft, raw = null) {
  const was = (name) => ((raw && raw.channels) || []).find((c) => c && c.name === name);
  const channels = (draft.channels || []).filter((c) => c && typeof c === "object").map((c) => ({
    name: c.name, input: c.input,
    amp: c.amp && typeof c.amp === "object" ? setupAmpBody(c.amp, (was(c.name) || {}).amp) : c.amp === "none" ? "none" : null,
    group: typeof c.group === "string" ? c.group : null,
  }));
  const amp = draft.amp && typeof draft.amp === "object"
    ? { ...setupAmpBody(draft.amp, raw && raw.amp), ...(draft.amp.input ? { input: draft.amp.input } : {}) } : null;
  const out = { channels, amp };
  if (draft.master && typeof draft.master.output === "string") out.master_output = draft.master.output;
  out.groups = draft.recording && Array.isArray(draft.recording.groups) ? [...draft.recording.groups] : null;
  return out;
}

// An amp of the draft as the layout save takes it: its model; and its
// plugin and knobs only for an amp that is not the file's as read at the
// same place (`was`: that channel's, or the rig's), which is one a
// conversion made (an amp per channel from the shared amp has the shared
// amp's knobs, which the file does not have on that channel). The file's
// own amp, unchanged on the screen, is sent as its model alone, so the save
// keeps the knobs the file has now, saved since the screen read it or not
// (#445's review, M2); so is a model changed on the screen, which has none.
function setupAmpBody(amp, was = null) {
  const out = { model: amp.model };
  const same = !!was && typeof was === "object" && setupSame(amp, was);
  if (same) return out;
  if (typeof amp.plugin === "string") out.plugin = amp.plugin;
  if (amp.parameters && typeof amp.parameters === "object" && Object.keys(amp.parameters).length) {
    out.parameters = { ...amp.parameters };
  }
  return out;
}

function setupSame(a, b) {
  return JSON.stringify(setupSorted(a)) === JSON.stringify(setupSorted(b));
}

function setupSorted(v) {
  if (Array.isArray(v)) return v.map(setupSorted);
  if (v && typeof v === "object") return Object.fromEntries(Object.keys(v).sort().map((k) => [k, setupSorted(v[k])]));
  return v;
}

// The machine edit as POST /machine and POST /layout/check take it, or null for none.
export function setupMachineBody(edit, original = null) {
  const roles = setupRolesChanged((edit && edit.roles) || {}, original);
  const controllers = (edit && edit.controllers) || {};
  if (!Object.keys(roles).length && !Object.keys(controllers).length) return null;
  return { ...(Object.keys(roles).length ? { roles } : {}), ...(Object.keys(controllers).length ? { controllers } : {}) };
}

// Each role of the edit as only what changes from `original`, the machine
// file's roles as read (`GET /machine`'s `roles`): the agent patches a role,
// and reads the graph only for a role whose ports or kind change, so a
// label's edit costs the rig no pw-dump. A role new to the file is sent
// whole, one taken away as null, and one the edit leaves as it was not at
// all. Without `original`, the edit as it stands.
export function setupRolesChanged(roles, original) {
  if (!original) return roles;
  const out = {};
  for (const [key, entry] of Object.entries(roles)) {
    if (entry === null || !Object.hasOwn(original, key)) { out[key] = entry; continue; }
    const was = setupRole(original[key]);
    const now = setupRole(entry);
    const change = {};
    if (JSON.stringify(now.ports) !== JSON.stringify(was.ports)) change.ports = now.ports;
    if (now.mono_to_stereo !== was.mono_to_stereo) change.mono_to_stereo = now.mono_to_stereo ? true : null;
    if (now.label !== was.label) change.label = now.label;
    if (now.kind !== was.kind) change.kind = now.kind;
    if (Object.keys(change).length) out[key] = change;
  }
  return out;
}

export function setupDirty(raw, draft) {
  return JSON.stringify(raw) !== JSON.stringify(draft);
}

// A new role's key for a port: lowercase words joined by "-", the device's
// first word and the port's short name ("audient-capture-aux2"), not one
// taken.
export function setupRoleKey(device, alias, taken) {
  const slug = (x) => String(x).toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
  const base = [slug(String(device).split(/\s+/)[0] || "port"), slug(setupPortShort(alias))].filter(Boolean).join("-") || "port";
  const used = new Set(taken || []);
  if (!used.has(base)) return base;
  for (let n = 2; ; n += 1) if (!used.has(`${base}-${n}`)) return `${base}-${n}`;
}

// The machine edit with role `key` set to `role` (a `setupRole`), or taken
// away (null). The edit holds each role whole, as POST /machine takes it.
export function setupWithRole(edit, key, role) {
  const out = { roles: { ...((edit && edit.roles) || {}) }, controllers: { ...((edit && edit.controllers) || {}) } };
  if (role === null) out.roles[key] = null;
  else {
    // The whole role, every key: the agent patches a role (a key left out
    // is kept), so one this role does not have is sent null, taken away.
    out.roles[key] = { ports: [...role.ports], mono_to_stereo: role.mono_to_stereo ? true : null,
      label: role.label || null, kind: role.kind || null };
  }
  return out;
}

// The machine edit with controller `key`'s port or label changed.
export function setupWithController(edit, key, change) {
  const out = { roles: { ...((edit && edit.roles) || {}) }, controllers: { ...((edit && edit.controllers) || {}) } };
  out.controllers[key] = { ...(out.controllers[key] || {}), ...change };
  return out;
}

// The Devices screen's rows for one device: each port with what names it,
// as the draft has it. `{alias, short, way, media, monitor, role, label,
// kind, kinds, pair, pairable, rightOf, controller, controllers}`: `kinds`,
// what the port can be named as (its kind dropdown, "Not used" first);
// `pair`, a role of two ports starting here (stereo); `pairable`, that the
// next port is the same way, unnamed and could make it stereo; `rightOf`,
// the role whose second port this is; for a MIDI port, `controller` the one
// naming it and `controllers` the file's to pick from.
export function setupPortRows(device, roles, controllers, showMonitors = false) {
  const first = new Map(), second = new Map();
  for (const [key, role] of Object.entries(roles)) {
    if (role.ports[0]) first.set(role.ports[0], key);
    if (role.ports[1]) second.set(role.ports[1], key);
  }
  const byPort = new Map(Object.entries(controllers).filter(([, c]) => c.port).map(([k, c]) => [c.port, k]));
  const ports = (device.ports || []).filter((p) => showMonitors || !p.monitor);
  return ports.map((p, i) => {
    const key = first.get(p.alias) || null;
    const role = key ? roles[key] : null;
    const next = ports[i + 1];
    const row = { alias: p.alias, short: setupPortShort(p.alias), way: p.direction, media: p.media, monitor: !!p.monitor,
      role: key, label: role ? setupLabel(role, key) : null, kind: role ? role.kind : null,
      kinds: p.media === "audio" ? (p.direction === "from" ? ["instrument", "mic"] : ["output"]) : [],
      pair: !!(role && role.ports.length === 2), rightOf: !key && second.has(p.alias) ? second.get(p.alias) : null,
      pairable: !!(role && role.ports.length === 1 && next && next.media === p.media && next.direction === p.direction
        && !first.has(next.alias) && !second.has(next.alias)),
      next: next ? next.alias : null, controller: byPort.get(p.alias) || null, controllers: [] };
    if (p.media === "midi") row.controllers = Object.entries(controllers).map(([k, c]) => ({ value: k, label: setupLabel(c, k) }));
    return row;
  });
}

// The three counts, against Sushi's limits, from the check's layout.
export function setupFits(layout) {
  if (!layout) return null;
  return ["inputs", "tracks", "outputs"].map((k) => ({ id: k, n: layout.counts[k], of: layout.limits[k],
    over: layout.counts[k] > layout.limits[k] }));
}

// What Save will do, said before it is pressed: `{words, title}`, or null
// with nothing to save. The rig's file is written in place and, for the
// running rig, plays as it was until it is reloaded, which the check says
// is live or a restart (and why); the machine file's change takes effect
// when a rig next starts.
export function setupSaveWords(check, { rig, rigDirty, machineDirty, running }) {
  if (!rigDirty && !machineDirty) return null;
  const parts = [];
  if (rigDirty) {
    if (running) {
      const why = check && Array.isArray(check.restart) ? check.restart : null;
      parts.push(why === null ? `Save writes ${rig}'s file; it plays as it was until it is reloaded.`
        : why.length ? `Save writes ${rig}'s file; it plays as it was until it is reloaded, and the reload restarts it (${why.map((r) => r.detail || r.code).join("; ")}).`
          : `Save writes ${rig}'s file; it plays as it was until it is reloaded, live, with no gap.`);
    } else parts.push(`Save writes ${rig}'s file; it plays as saved the next time it starts.`);
  }
  if (machineDirty) parts.push(running ? "The machine file's change is used from the rig's next start." : "Save writes this machine's file, keeping its comments.");
  return { words: parts.join(" "), title: parts.join("\n") };
}

// The Rigs tab's Set up… key (#408), under its row of three: opens the
// set-up screens over the desk's body, on the rig up (else the first rig).
// Looking is live in Play; only their Save is held there ("setup_save").
export function deskSetupOpener(open) {
  return libKey(open ? "Close set-up" : "Set up inputs and devices…",
    open ? "Close the set-up screens" : "Set up inputs, amps, recording groups and this machine's devices", {
      title: open ? "Close the set-up screens: what is not saved is kept until the page is reloaded."
        : "A rig's inputs, tracks and outputs, and this machine's devices: each change checked as it is made, written only on Save.",
    });
}

// The set-up screens' Save key: `{label, disabled, title, held}`. Held in
// Play (`setup_save`); off with nothing to save, while a change is being
// checked, while the check refuses (its reasons in the title), and while
// a save is under way.
export function setupSaveKey({ locked = false, dirty = false, checking = false, check = null, saving = false } = {}) {
  const held = playHeld(locked, "setup_save");
  const refused = check && check.ok === false ? check.refused || [] : [];
  const off = !dirty ? "Nothing to save." : saving ? "Saving…" : checking ? "Checking the change…"
    : refused.length ? `Refused: ${refused.join("; ")}` : !check ? "Not checked yet." : null;
  return { label: saving ? "Saving…" : "Save", held, disabled: !!off || !!held,
    title: held ? held.title : off || "Write what changed: the rig's file and, if it changed, this machine's file." };
}
