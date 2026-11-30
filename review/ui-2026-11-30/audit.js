() => {
  const W = window.innerWidth;
  const vis = (el) => { const r = el.getBoundingClientRect(); const cs = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && cs.display !== 'none'; };
  const desc = (el) => { let s = el.tagName.toLowerCase(); if (el.className && typeof el.className === 'string') s += '.' + el.className.trim().split(/\s+/).join('.');
    const t = (el.getAttribute('aria-label') || el.textContent || '').trim().replace(/\s+/g, ' ').slice(0, 40); return s + (t ? ` "${t}"` : ''); };
  const parse = (c) => { const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[ ,/]+/).filter(Boolean).map(Number); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; };
  const lum = ([r, g, b]) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
  const blend = (top, bot) => { const a = top[3]; return [top[0] * a + bot[0] * (1 - a), top[1] * a + bot[1] * (1 - a), top[2] * a + bot[2] * (1 - a), 1]; };
  const bgOf = (el) => { const stack = []; let e = el; while (e) { const c = parse(getComputedStyle(e).backgroundColor); if (c && c[3] > 0) { stack.push(c); if (c[3] >= 1) break; } e = e.parentElement; }
    let bg = [15, 16, 18, 1]; for (let i = stack.length - 1; i >= 0; i--) bg = blend(stack[i], bg); return bg; };
  const opac = (el) => { let o = 1, e = el; while (e) { o *= parseFloat(getComputedStyle(e).opacity); e = e.parentElement; } return o; };
  // overflow: elements sticking out past the viewport's right edge
  const over = [];
  for (const el of document.querySelectorAll('body *')) { if (!vis(el)) continue; const r = el.getBoundingClientRect();
    if (r.right > W + 1) over.push([desc(el), Math.round(r.left), Math.round(r.right)]); }
  // text clipped inside its own box (ellipsis or hidden overflow)
  const clipped = [];
  for (const el of document.querySelectorAll('body *')) { if (!vis(el)) continue; if (![...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
    if (el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).overflowX !== 'visible') clipped.push([desc(el), el.getAttribute('title') ? 'title' : 'NO title']); }
  // targets
  const small = [];
  for (const el of document.querySelectorAll('button, a[href], input, select, textarea, [role=slider], [role=button], [role=tab], summary, label.check')) {
    if (!vis(el)) continue; const r = el.getBoundingClientRect(); if (r.width < 44 || r.height < 44) small.push([desc(el), Math.round(r.width), Math.round(r.height), el.disabled ? 'disabled' : '']); }
  // contrast
  const low = {};
  for (const el of document.querySelectorAll('body *')) { if (!vis(el)) continue;
    if (![...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
    const cs = getComputedStyle(el); let fg = parse(cs.color); if (!fg) continue; const bg = bgOf(el); const o = opac(el);
    fg = [fg[0], fg[1], fg[2], fg[3] * o]; const eff = blend(fg, bg); const L1 = lum(eff), L2 = lum(bg);
    const ratio = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05); const size = parseFloat(cs.fontSize); const bold = parseInt(cs.fontWeight) >= 700;
    const need = (size >= 24 || (size >= 18.66 && bold)) ? 3 : 4.5; const dis = el.closest('button:disabled, [aria-disabled=true]') ? ' (disabled)' : '';
    if (ratio < need) { const k = `${cs.color}|${eff.slice(0,3).map(Math.round)}|${bg.slice(0,3).map(Math.round)}|${size}`; (low[k] = low[k] || {ratio: ratio.toFixed(2), size, fg: eff.slice(0,3).map(Math.round), bg: bg.slice(0,3).map(Math.round), opacity: o.toFixed(2), els: []}).els.push(desc(el) + dis); } }
  return {W, scrollWidth: document.documentElement.scrollWidth, over: over.slice(0, 30), clipped: clipped.slice(0, 40), small, low: Object.values(low).map(v => ({...v, els: [...new Set(v.els)].slice(0, 6), n: v.els.length}))};
}
