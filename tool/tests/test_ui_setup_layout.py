"""The set-up screens' layout (#408), as a hand meets it: every control is
what a click at its centre lands on, no row of a list runs into the next,
and a focus ring in a list is not cut off by the list's scroll box.

`select_option` and `fill` never hit-test, so the screens' other tests
passed while a port with two picks was drawn 44 px high in its 62, its
"Stereo with the next…" pick over the next port's row, a click on it
landing there (#362's review: `.setup-rows`, a flex column, shrank its rows
to their min-height). These ask the page at each control's centre
(`elementFromPoint`), at the laptop's 1280×800 and a phone's 390×844, on
both screens, with a channel open, and on each device's ports.

Over the agent and capture of test_ui_setup.py (`setup_served`).
"""

from __future__ import annotations

import pytest

pytest.importorskip("aiohttp")

from test_ui import browser, expect  # noqa: E402,F401
from test_ui_desk import desk_page  # noqa: E402
from test_ui_setup import ANOTHER_WRITERS, SAID, SETUP, checked, other_writer, rig_file, setup_served  # noqa: E402,F401

SIZES = [pytest.param((1280, 800), id="laptop"), pytest.param((390, 844), id="phone")]

# What is not right where a hand meets it, said one problem a line: a
# control whose centre is another element, a row whose top is above the
# bottom of the row before it, a row with something of its own past its box.
HITS = """(sel) => {
  const root = document.querySelector(sel);
  const shown = (e) => { const r = e.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && !e.closest('[hidden]') && getComputedStyle(e).visibility !== 'hidden'; };
  const said = (e) => e.dataset.setup || e.dataset.track || e.dataset.role || e.textContent.trim().slice(0, 30) || e.className;
  const out = [], controls = [];
  let rowsChecked = 0;
  for (const el of root.querySelectorAll('button, select, input, textarea')) {
    if (!shown(el)) continue;
    controls.push(said(el));
    el.scrollIntoView({ block: 'center', inline: 'center' });
    const r = el.getBoundingClientRect();
    const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    if (!hit || !(hit === el || el.contains(hit))) {
      const on = hit ? hit.closest('[data-setup], [data-role], [data-track], .setup-port, .setup-row') || hit : null;
      out.push(`${el.tagName.toLowerCase()} ${said(el)}: its centre is ${on ? on.tagName.toLowerCase() + '.' + [...on.classList].join('.') + ' ' + said(on) : 'nothing'}`);
    }
  }
  for (const list of root.querySelectorAll('.setup-rows, .setup-channel')) {
    if (!shown(list)) continue;
    const rows = [...list.children].filter(shown);
    rowsChecked += rows.length;
    rows.forEach((row, i) => {
      const r = row.getBoundingClientRect();
      if (i > 0) {
        const above = rows[i - 1].getBoundingClientRect();
        if (r.top < above.bottom - 0.5) out.push(`${said(row)}: its top is ${(above.bottom - r.top).toFixed(1)} px over the row above`);
      }
      for (const part of row.querySelectorAll('*')) {
        if (!shown(part)) continue;
        const q = part.getBoundingClientRect();
        if (q.bottom > r.bottom + 0.5 || q.top < r.top - 0.5) {
          out.push(`${said(row)}: its ${part.tagName.toLowerCase()} ${said(part)} runs ${Math.max(q.bottom - r.bottom, r.top - q.top).toFixed(1)} px past it`);
          break;
        }
      }
    });
  }
  return { problems: out, controls, rows: rowsChecked };
}"""

# Each focusable control in a list, focused as the keyboard would (its
# focus-visible ring drawn): where its ring is cut by a box that clips
# (a list's scroll box, the plate, the page), and on which side. The ring's
# reach is the outline's (width and offset) or, where focus adds shadows
# (Glass draws its ring as three bands of box-shadow, 6 px), the farthest
# of those, whichever is more.
RINGS = r"""(sel) => {
  const shown = (e) => { const r = e.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && !e.closest('[hidden]') && getComputedStyle(e).visibility !== 'hidden'; };
  // A computed box-shadow, one shadow a part (its colour's commas kept).
  const shadows = (v) => {
    if (!v || v === 'none') return [];
    const parts = []; let depth = 0, at = 0;
    for (let i = 0; i < v.length; i++) {
      if (v[i] === '(') depth++; else if (v[i] === ')') depth--;
      else if (v[i] === ',' && depth === 0) { parts.push(v.slice(at, i).trim()); at = i + 1; }
    }
    parts.push(v.slice(at).trim());
    return parts;
  };
  // How far past the box a shadow reaches: its offset, blur and spread.
  const outward = (part) => {
    if (/\binset\b/.test(part)) return 0;
    const [x = 0, y = 0, blur = 0, spread = 0] = (part.replace(/\([^)]*\)/g, '').match(/-?[\d.]+px/g) || []).map(parseFloat);
    return Math.max(Math.abs(x), Math.abs(y)) + blur + spread;
  };
  const out = [], focused = [];
  for (const list of document.querySelectorAll(sel)) {
    if (!shown(list)) continue;
    for (const el of list.querySelectorAll('button, select, input, textarea')) {
      if (!shown(el) || el.disabled) continue;
      const before = new Set(shadows(getComputedStyle(el).boxShadow));
      el.focus();
      if (document.activeElement !== el || !el.matches(':focus-visible')) { out.push(`${el.dataset.setup || el.className}: not focused as the keyboard focuses it`); continue; }
      focused.push(el.dataset.setup || el.dataset.track || el.className);
      const style = getComputedStyle(el);
      const ring = style.outlineStyle === 'none' ? 0 : parseFloat(style.outlineWidth) + parseFloat(style.outlineOffset);
      const added = shadows(style.boxShadow).filter((part) => !before.has(part));
      const reach = Math.max(ring, ...added.map(outward));
      if (reach <= 0) continue;
      const r = el.getBoundingClientRect();
      for (let box = el.parentElement; box; box = box.parentElement) {
        const s = getComputedStyle(box);
        if (s.overflowX === 'visible' && s.overflowY === 'visible') continue;
        const q = box.getBoundingClientRect();
        const left = q.left + box.clientLeft, top = q.top + box.clientTop;
        const cut = [];
        if (r.left - reach < left - 0.01) cut.push('left');
        if (r.top - reach < top - 0.01) cut.push('top');
        if (r.right + reach > left + box.clientWidth + 0.01) cut.push('right');
        if (r.bottom + reach > top + box.clientHeight + 0.01) cut.push('bottom');
        if (cut.length) out.push(`${el.dataset.setup || el.className}: its ring cut at the ${cut.join(' and ')} by ${box.id ? '#' + box.id : box.tagName.toLowerCase() + '.' + [...box.classList].join('.')}`);
      }
    }
  }
  return { problems: out, focused };
}"""

# Every element in a list, where it is drawn, each list scrolled to its top.
BOXES = """(sel) => {
  const lists = [...document.querySelectorAll(sel)];
  for (const list of lists) list.scrollTop = 0;
  const setup = document.querySelector('#desk-setup');
  if (setup) setup.scrollTop = 0;
  window.scrollTo(0, 0);
  return lists.flatMap((list, n) => [...list.querySelectorAll('*')].map((e, i) => {
    const r = e.getBoundingClientRect();
    return `${n}.${i} ${e.tagName.toLowerCase()}.${[...e.classList].join('.')} ${r.x.toFixed(1)},${r.y.toFixed(1)} ${r.width.toFixed(1)}x${r.height.toFixed(1)}`;
  }));
}"""

# The lists as they would be without their room for a ring (style.css:
# the padding, the margin that takes it back, and the scroll padding).
NO_ROOM = """.setup-rows, .setup-channel { padding: 0 !important; margin: 0 !important; scroll-padding: 0 !important; }
.desk-stacked .desk-setup { scroll-padding: 0 !important; }"""

LISTS = f"{SETUP} .setup-rows, {SETUP} .setup-channel"


def opened(browser, served, size):
    page = desk_page(browser, served, width=size[0], height=size[1], unlocked=True)
    p = page.page
    p.locator('[data-opener="rig"]').click()
    p.locator('#desk-panel [data-key="r:setup"]').click()
    expect(p.locator(SETUP)).to_be_visible()
    expect(p.locator(f'{SETUP} .setup-fit[data-fit="tracks"] b')).to_have_text("4 / 32", timeout=10000)
    return page, p


def each_state(p):
    """The rig's screen, it with a channel open, then this machine's devices
    with each device's ports in turn: a name for each, once it is drawn,
    with controls it must show, so a check that found nothing to look at
    cannot pass. The iD14's two pair picks are the ones #362's review
    found under the next row."""
    yield "the rig's inputs, tracks and outputs", {"rig", "amp-form", "in:0", "track:board", "track:vocal"}
    p.locator(f'{SETUP} [data-track="board"]').click()
    expect(p.locator(f'{SETUP} .setup-channel[data-channel="board"]')).to_be_visible()
    yield "the board channel open", {"ch-input:board", "ch-amp:board", "ch-group:board", "done", "in:0"}
    p.locator(f'{SETUP} [data-setup="view:devices"]').click()
    devices = p.locator(f'{SETUP} .setup-dev')
    expect(devices.first).to_be_visible()
    names = [devices.nth(i).get_attribute("data-setup") for i in range(devices.count())]
    assert names, "no device listed"
    for name in names:
        p.locator(f'{SETUP} .setup-dev[data-setup="{name}"]').click()
        expect(p.locator(f'{SETUP} .setup-dev.open')).to_have_attribute("data-setup", name)
        device = name.split(":", 1)[-1]
        must = {name, "refresh-devices"}
        if device == "Audient iD14":
            must |= {"pair:Audient iD14:playback_FL", "pair:Audient iD14:capture_AUX1", "kind:Audient iD14:capture_AUX1",
                     "label:Audient iD14:capture_AUX0"}
        yield f"this machine's devices, {device}'s ports", must


@pytest.mark.parametrize("size", SIZES)
def test_every_control_on_the_set_up_screens_is_where_a_click_at_its_centre_lands(browser, setup_served, size):
    page, p = opened(browser, setup_served, size)
    found, missed = {}, {}
    for state, must in each_state(p):
        got = p.evaluate(HITS, SETUP)
        if got["problems"]:
            found[state] = got["problems"]
        if not must <= set(got["controls"]) or got["rows"] < 3:
            missed[state] = (sorted(must - set(got["controls"])), len(got["controls"]), got["rows"])
    assert missed == {}, "checked too little"
    assert found == {}
    page.close()


@pytest.mark.usefixtures("desk_skin")
@pytest.mark.parametrize("size", SIZES)
def test_a_focus_ring_in_a_set_up_list_is_not_cut_off(browser, setup_served, size):
    """Each control in a list (`.setup-rows`, a channel's `.setup-channel`),
    focused as the keyboard focuses it: its ring whole, inside every box
    that clips, the list's own scroll box first. In each skin (`desk_skin`):
    Rack's outline reaches 4 px, Glass's three bands of shadow 6, which is
    the room the lists give it; at a phone's width Glass is drawn as Rack."""
    page, p = opened(browser, setup_served, size)
    found, missed = {}, {}
    for state, must in each_state(p):
        p.keyboard.press("Shift")  # the keyboard's focus, so :focus-visible draws the ring
        got = p.evaluate(RINGS, LISTS)
        p.locator(f"{SETUP} .setup-head").evaluate("(e) => document.activeElement && document.activeElement.blur()")
        if got["problems"]:
            found[state] = got["problems"]
        # The rows and picks of the lists that take the focus: Refresh, the
        # rig's head and its feet are in none, and the channel's group is
        # disabled while the rig has no group.
        listed = {m for m in must if m.split(":")[0] in ("in", "track", "ch-input", "ch-amp", "pair", "kind", "label", "device")}
        if not listed <= set(got["focused"]):
            missed[state] = (sorted(listed - set(got["focused"])), len(got["focused"]))
    assert missed == {}, "checked too little"
    assert found == {}
    page.close()


@pytest.mark.parametrize("size", SIZES)
def test_the_lists_room_for_a_ring_moves_nothing_in_them(browser, setup_served, size):
    """The room style.css gives a ring inside each list is padding that its
    margin takes back: every element in a list is drawn where it would be
    without the room, to the tenth of a pixel."""
    page, p = opened(browser, setup_served, size)
    moved, counts = {}, {}
    for state, _must in each_state(p):
        with_room = p.evaluate(BOXES, LISTS)
        style = p.add_style_tag(content=NO_ROOM)
        without = p.evaluate(BOXES, LISTS)
        style.evaluate("(s) => s.remove()")
        assert p.evaluate(BOXES, LISTS) == with_room, "the room is back as it was"
        counts[state] = len(with_room)
        if with_room != without:
            moved[state] = [f"{a} -> {b}" for a, b in zip(with_room, without) if a != b][:5]
    assert all(n >= 20 for n in counts.values()), counts
    assert moved == {}
    page.close()


# Each shown select whose chosen option's words do not fit its box, said
# "<its data-setup>: <the words> want W px, has H": the width a copy of it
# takes with that option alone and its width left to the words and the
# arrow (Chromium sizes such a select to them), against its own. A select's
# words cannot be read from a range, and its scrollWidth is its box's. Read
# once the page's fonts have loaded, so a copy is not measured in a stand-in.
SELECTS_CUT = """async (sel) => {
  await document.fonts.ready;
  const out = [], seen = [];
  for (const el of document.querySelectorAll(sel + ' select')) {
    const r = el.getBoundingClientRect();
    if (!r.width || el.closest('[hidden]')) continue;
    const words = el.selectedOptions[0] ? el.selectedOptions[0].text : '';
    const copy = el.cloneNode(false);
    copy.append(new Option(words));
    copy.style.cssText = 'position: absolute; visibility: hidden; width: auto; min-width: 0; max-width: none; flex: none;';
    el.parentElement.append(copy);
    const want = copy.getBoundingClientRect().width;
    copy.remove();
    seen.push(el.dataset.setup);
    if (want > r.width + 0.5) out.push(`${el.dataset.setup}: "${words}" wants ${want.toFixed(1)} px, has ${r.width.toFixed(1)}`);
  }
  return {cut: out, seen};
}"""


@pytest.mark.usefixtures("desk_skin")
@pytest.mark.parametrize("size", SIZES)
def test_no_pick_on_the_set_up_screens_cuts_its_words(browser, setup_served, size):
    """The iD14's pair pick said "Stereo, with the next p…" at 1280 (its
    column 180 px), and every port's picks were 48 px on a phone: each
    select's chosen words fit its box, on every screen and device, at the
    laptop's size and a phone's, in each skin."""
    page, p = opened(browser, setup_served, size)
    cut, seen = {}, set()
    for state, _must in each_state(p):
        got = p.evaluate(SELECTS_CUT, SETUP)
        seen |= set(got["seen"])
        if got["cut"]:
            cut[state] = got["cut"]
    assert {"pair:Audient iD14:playback_FL", "pair:Audient iD14:capture_AUX1"} <= seen, "the pair picks were not looked at"
    assert cut == {}
    page.close()


# Each shown control on the set-up screens under a hand's least target,
# said "<what it is>: H px tall": a button, select, input or textarea whose
# box is less than 24 px high.
SHORT = """(sel) => {
  const out = [], seen = [];
  const said = (e) => e.dataset.setup || e.dataset.track || e.dataset.role || e.textContent.trim().slice(0, 30) || e.className;
  for (const el of document.querySelectorAll(sel + ' button, ' + sel + ' select, ' + sel + ' input, ' + sel + ' textarea')) {
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height || el.closest('[hidden]') || getComputedStyle(el).visibility === 'hidden') continue;
    seen.push(said(el));
    if (r.height < 24 - 0.01) out.push(`${el.tagName.toLowerCase()} ${said(el)}: ${r.height.toFixed(1)} px tall`);
  }
  return {short: out, seen};
}"""


@pytest.mark.usefixtures("desk_skin")
@pytest.mark.parametrize("size", SIZES)
def test_every_control_on_the_set_up_screens_is_at_least_24_px_tall(browser, setup_served, size):
    """The "+ Group" key was 16 px tall beside its 32 px field, under a
    hand's least target (24 px), a group's "Remove" too, the box to show
    every device 13, a port's label 20 and a stale Save's "Read again" 16:
    every button, pick and field on the set-up screens is at least 24 px
    tall, on every screen and device, with a group added and with a Save
    refused as stale, at the laptop's size and a phone's, in each skin."""
    page, p = opened(browser, setup_served, size)
    short, missed, seen = {}, {}, set()
    for state, must in each_state(p):
        got = p.evaluate(SHORT, SETUP)
        seen |= set(got["seen"])
        if not must <= set(got["seen"]):
            missed[state] = sorted(must - set(got["seen"]))
        if got["short"]:
            short[state] = got["short"]
    # A group's own line, its name and "Remove", drawn once there is one.
    p.locator(f'{SETUP} [data-setup="view:io"]').click()
    p.locator(f'{SETUP} [data-setup="group-name"]').fill("drums")
    p.locator(f'{SETUP} [data-setup="add-group"]').click()
    expect(p.locator(f'{SETUP} [data-group-line="drums"]')).to_be_visible()
    got = p.evaluate(SHORT, SETUP)
    seen |= set(got["seen"])
    if got["short"]:
        short["the rig's screen with a group"] = got["short"]
    # A Save refused as stale, another writer's channel added since the
    # screen read the file: what was said, and its "Read again".
    checked(p)
    other_writer(rig_file(setup_served), ANOTHER_WRITERS["a-channel-added"])
    p.locator(f'{SETUP} [data-setup="save"]').click()
    expect(p.locator(SAID)).to_have_attribute("data-setup-said", "refused")
    expect(p.locator(f'{SETUP} [data-setup="reread"]')).to_be_visible()
    got = p.evaluate(SHORT, SETUP)
    seen |= set(got["seen"])
    if got["short"]:
        short["a Save refused as stale"] = got["short"]
    assert missed == {}, "checked too little"
    assert {"add-group", "group-name", "add-channel", "group:drums", "remove-group:drums", "show-all", "reread"} <= seen, \
        "the rig's feet, a group's line or Read again were not looked at"
    assert short == {}
    page.close()
