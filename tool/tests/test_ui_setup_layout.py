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
from test_ui_setup import SETUP, setup_served  # noqa: E402,F401

SIZES = [pytest.param((1280, 800), id="laptop"), pytest.param((390, 844), id="phone")]

# What is not right where a hand meets it, said one problem a line: a
# control whose centre is another element, a row whose top is above the
# bottom of the row before it, a row with something of its own past its box.
HITS = """(sel) => {
  const root = document.querySelector(sel);
  const shown = (e) => { const r = e.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && !e.closest('[hidden]') && getComputedStyle(e).visibility !== 'hidden'; };
  const said = (e) => e.dataset.setup || e.dataset.track || e.dataset.role || e.textContent.trim().slice(0, 30) || e.className;
  const out = [];
  for (const el of root.querySelectorAll('button, select, input, textarea')) {
    if (!shown(el)) continue;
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
  return out;
}"""

# Each focusable control in a list, focused as the keyboard would (its
# focus-visible ring drawn): where its ring is cut by a box that clips
# (a list's scroll box, the plate, the page), and on which side.
RINGS = """(sel) => {
  const shown = (e) => { const r = e.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && !e.closest('[hidden]') && getComputedStyle(e).visibility !== 'hidden'; };
  const out = [];
  for (const list of document.querySelectorAll(sel)) {
    if (!shown(list)) continue;
    for (const el of list.querySelectorAll('button, select, input, textarea')) {
      if (!shown(el) || el.disabled) continue;
      el.focus();
      if (document.activeElement !== el || !el.matches(':focus-visible')) { out.push(`${el.dataset.setup || el.className}: not focused as the keyboard focuses it`); continue; }
      const style = getComputedStyle(el);
      if (style.outlineStyle === 'none') continue;
      const reach = parseFloat(style.outlineWidth) + parseFloat(style.outlineOffset);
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
  return out;
}"""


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
    with each device's ports in turn: a name for each, once it is drawn."""
    yield "the rig's inputs, tracks and outputs"
    p.locator(f'{SETUP} [data-track="board"]').click()
    expect(p.locator(f'{SETUP} .setup-channel[data-channel="board"]')).to_be_visible()
    yield "the board channel open"
    p.locator(f'{SETUP} [data-setup="view:devices"]').click()
    devices = p.locator(f'{SETUP} .setup-dev')
    expect(devices.first).to_be_visible()
    names = [devices.nth(i).get_attribute("data-setup") for i in range(devices.count())]
    assert names, "no device listed"
    for name in names:
        p.locator(f'{SETUP} .setup-dev[data-setup="{name}"]').click()
        expect(p.locator(f'{SETUP} .setup-dev.open')).to_have_attribute("data-setup", name)
        yield f"this machine's devices, {name.split(':', 1)[-1]}'s ports"


@pytest.mark.parametrize("size", SIZES)
def test_every_control_on_the_set_up_screens_is_where_a_click_at_its_centre_lands(browser, setup_served, size):
    page, p = opened(browser, setup_served, size)
    found = {}
    for state in each_state(p):
        problems = p.evaluate(HITS, SETUP)
        if problems:
            found[state] = problems
    assert found == {}
    page.close()


@pytest.mark.parametrize("size", SIZES)
def test_a_focus_ring_in_a_set_up_list_is_not_cut_off(browser, setup_served, size):
    """Each control in a list (`.setup-rows`, a channel's `.setup-channel`),
    focused as the keyboard focuses it: its ring whole, inside every box
    that clips, the list's own scroll box first."""
    page, p = opened(browser, setup_served, size)
    found = {}
    for state in each_state(p):
        p.keyboard.press("Shift")  # the keyboard's focus, so :focus-visible draws the ring
        problems = p.evaluate(RINGS, f"{SETUP} .setup-rows, {SETUP} .setup-channel")
        p.locator(f"{SETUP} .setup-head").evaluate("(e) => document.activeElement && document.activeElement.blur()")
        if problems:
            found[state] = problems
    assert found == {}
    page.close()
