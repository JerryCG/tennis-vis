/* The line race: titles won over the years or by age. Data: tennisvis/charts/lines.py.
   Every line has a shape for Scores and one for Ranks. New data and the switch between the two bend it from the
   shape on screen to the new one. While the chart plays, only the lines that still grow are drawn again. */
(function () {
  'use strict';
  const TV = window.TV, MORPH = 950, INTRO = 3000, YEAR = 12, PACE = YEAR / .7;      // the timeline counts months; a year takes 0.7 seconds
  const SVG = 'http://www.w3.org/2000/svg';
  const svg = (tag, cls, host) => { const e = document.createElementNS(SVG, tag); if (cls) e.setAttribute('class', cls); if (host) host.append(e); return e; };
  const inOut = x => x < .5 ? 4 * x * x * x : 1 - Math.pow(2 - 2 * x, 3) / 2;
  const soft = x => x <= 0 ? 0 : x >= 1 ? 1 : x * x * (3 - 2 * x);
  const mix = (a, b, f) => a + (b - a) * f;
  const upTo = (list, x) => { let a = 0, b = list.length; while (a < b) { const m = (a + b) >> 1; if (list[m] <= x) a = m + 1; else b = m; } return a; };
  const step = (sizes, unit, room) => sizes.find(s => s * unit >= room) || sizes[sizes.length - 1];

  /* ---- shapes: {x, y, k}. Points up to index k are the career, the rest is the quiet part after it ---- */

  /* A level that changes at given moments, as a smooth line. Each change takes `rise` years around its date, and all are complete at the end. */
  function bend(x0, xe, xl, base, dates, rise, X) {
    const changes = dates.map(([t, d]) => [Math.min(t + rise / 2, t > xe ? xl : xe), d]);
    const at = x => { let y = base; for (const [t, d] of changes) { if (x > t - rise) y += d * soft((x - t + rise) / rise); else break; } return y; };
    const knots = new Set([x0, xe, xl]);
    for (const [t, d] of changes) {
      const n = Math.max(3, Math.min(10, Math.ceil(Math.hypot(d, (X(t) - X(t - rise))) / 2.5)));
      for (let j = 0; j <= n; j++) { const x = t - rise + rise * j / n; if (x > x0 && x < xl) knots.add(x); }
    }
    const xs = [...knots].sort((a, b) => a - b), x = [], y = []; let k = 0;
    xs.forEach((v, i) => {
      const px = X(v), py = at(v), n = x.length;
      if (n > 1 && i < xs.length - 1 && v !== xe && n - 1 !== k) {          // leave out points on a straight piece
        const nx = X(xs[i + 1]), ny = at(xs[i + 1]), f = (px - x[n - 1]) / (nx - x[n - 1] || 1);
        if (Math.abs(mix(y[n - 1], ny, f) - py) < .08) return;
      }
      x.push(px); y.push(py); if (v === xe) k = x.length - 1;
    });
    return { x, y, k };
  }
  /* Where each point lies along its part, 0 to 1 for the career and 1 to 2 after it: the same place in two shapes. */
  const along = s => s.x.map((x, i) => {
    const a = i <= s.k ? s.x[0] : s.x[s.k], b = i <= s.k ? s.x[s.k] : s.x[s.x.length - 1];
    return (i <= s.k ? 0 : 1) + (b > a ? (x - a) / (b - a) : i === s.k ? 1 : 0);
  });
  function resample(s, u, us) {
    const x = [], y = []; let j = 0;
    for (const v of us) {
      while (j < u.length - 1 && u[j + 1] < v) j++;
      const a = u[j], b = u[Math.min(j + 1, u.length - 1)], f = b > a ? Math.max(0, Math.min(1, (v - a) / (b - a))) : 0, n = Math.min(j + 1, u.length - 1);
      x.push(mix(s.x[j], s.x[n], f)); y.push(mix(s.y[j], s.y[n], f));
    }
    return { x, y };
  }
  function between(from, to) {
    const a = along(from), b = along(to), us = [...new Set([...a, ...b].map(v => Math.round(v * 1e5) / 1e5))].sort((p, q) => p - q);
    return { a: resample(from, a, us), b: resample(to, b, us), k: Math.max(0, us.indexOf(1)) };
  }
  const blend = (m, f) => ({ x: m.a.x.map((x, i) => mix(x, m.b.x[i], f)), y: m.a.y.map((y, i) => mix(y, m.b.y[i], f)), k: m.k });
  const height = (s, x) => {
    const n = s.x.length - 1, i = Math.max(1, Math.min(n, upTo(s.x, x)));
    if (n < 1 || x <= s.x[0]) return s.y[0]; if (x >= s.x[n]) return s.y[n];
    return s.x[i] > s.x[i - 1] ? mix(s.y[i - 1], s.y[i], (x - s.x[i - 1]) / (s.x[i] - s.x[i - 1])) : s.y[i];
  };
  /* The path from point i to point j, or to the place `stop` when that comes first. */
  const write = (x, y) => Math.round(x * 100) / 100 + ' ' + Math.round(y * 100) / 100;
  function path(s, i, j, stop) {
    const till = s.x[j] <= stop ? j : Math.max(i, upTo(s.x, stop) - 1);
    if (!s.d) s.d = {};
    let c = s.d[i]; if (!c || c.n > till) c = s.d[i] = { n: i, d: 'M' + write(s.x[i], s.y[i]) };        // what is written stays written, the tip is added
    while (c.n < till) { c.n++; c.d += 'L' + write(s.x[c.n], s.y[c.n]); }
    return till === j ? c.d : c.d + 'L' + write(stop, height(s, stop));
  }

  /* Places for labels in one column, from top to bottom: as near as possible to where they belong, `gap` apart. */
  function spread(items, gap, top, bottom) {
    const blocks = [];
    items.forEach((it, i) => {
      let b = { sum: (it.y - i * gap) * it.w, w: it.w, n: 1 };
      while (blocks.length && blocks[blocks.length - 1].sum / blocks[blocks.length - 1].w > b.sum / b.w) { const p = blocks.pop(); b = { sum: p.sum + b.sum, w: p.w + b.w, n: p.n + b.n }; }
      blocks.push(b);
    });
    let i = 0; const most = bottom - (items.length - 1) * gap;
    for (const b of blocks) for (let k = 0; k < b.n; k++, i++) items[i].at = Math.max(top, Math.min(most, b.sum / b.w)) + i * gap;
  }

  TV.chart('lines', el => {
    const tools = TV.el('div', 'ln-tools'), seg = TV.el('div', 'seg'), hint = TV.el('p', 'ln-hint');
    const stage = TV.el('div', 'ln-stage'), note = TV.el('p', 'note ln-note'), none = TV.el('p', 'tv-error ln-none');
    seg.setAttribute('role', 'group'); seg.setAttribute('aria-label', 'What the lines show');
    const modes = [['scores', 'Scores'], ['ranks', 'Ranks']].map(([id, text]) => { const b = TV.el('button', '', text); b.type = 'button'; b.onclick = () => turn(id); seg.append(b); return [id, b]; });
    tools.append(seg, hint);
    stage.tabIndex = 0; stage.setAttribute('role', 'group'); stage.setAttribute('aria-label', 'Totals on any date: use the left and right arrow keys');
    const back = svg('svg', 'ln-axes', stage), front = svg('svg', 'ln-paths', stage), glow = svg('g', '', front), ink = svg('g', '', front);
    const ties = svg('svg', 'ln-ties', stage), hair = TV.el('div', 'ln-hair'), now = TV.el('div', 'ln-now');
    stage.append(hair, now); back.setAttribute('aria-hidden', 'true'); front.setAttribute('aria-hidden', 'true'); ties.setAttribute('aria-hidden', 'true');
    el.append(tools, stage);

    const all = new Map(), slots = new Map();       // lines on screen, and the colour each player keeps
    let data, G, timeline, mode = 'scores', lean = 0, leanFrom = 0, months = 0;
    let raf = 0, last = 0, morph = null, intro = null, seen = false, auto = false, pointer = null, lit = null, ticks = new Map(), stack = [];       // stack: the labels at the tips, from top to bottom

    /* ---- geometry ---- */
    const lines = () => [...all.values()].filter(l => !l.gone);
    const active = () => lines().filter(l => l.p.t.length);

    /* Everything that follows from the data and the size of the chart, for one mode. */
    function shapes(which) {
      const { X, rise, unit } = G, rows = active();
      const begin = l => Math.min(l.p.t[0] + rise / 2, l.p.end) - rise, events = rows.flatMap(l => l.p.t.map((t, n) => ({ t, l, n: n + 1 }))).sort((a, b) => a.t - b.t || a.l.slot - b.l.slot), out = new Map();
      if (which === 'scores') {
        /* players level on titles for some time run side by side: whoever arrives takes the nearest free lane */
        const leaves = (l, n) => Math.min(l.p.end, l.p.t[n] || Infinity);
        const lane = new Map(), moves = new Map(rows.map(l => [l, []])); let widest = 0;
        events.forEach(e => {
          const taken = rows.filter(o => o !== e.l && upTo(o.p.t, e.t) === e.n && (Math.min(leaves(o, e.n), leaves(e.l, e.n)) - e.t) * G.scale > 14).map(o => lane.get(o) || 0);
          const free = [0, 1, -1, 2, -2, 3, -3, 4].find(n => !taken.includes(n));
          moves.get(e.l).push([e.t, free]); lane.set(e.l, free); widest = Math.max(widest, Math.abs(free));
        });
        const apart = Math.min(G.thick + 1.5, .42 * unit / Math.max(1, widest));
        rows.forEach(l => {
          let was = 0; const changes = moves.get(l).map(([t, n]) => { const d = -unit + (n - was) * apart; was = n; return [t, d]; });
          out.set(l, bend(begin(l), l.p.end, l.p.end, G.floor, changes, rise, X));
        });
      } else {
        const changes = new Map(rows.map(l => [l, []])), place = new Map(), slow = Math.max(.5, Math.min(1.6, 24 / G.scale));
        [...new Set(events.map(e => e.t))].forEach(t => order(t).forEach((l, i) => { const old = place.get(l); if (old !== i) { changes.get(l).push([t, i, old]); place.set(l, i); } }));
        rows.forEach(l => {
          const [first, ...rest] = changes.get(l);
          out.set(l, bend(begin(l), l.p.end, Math.max(l.p.end, l.known), G.place(first[1]), rest.filter(c => c[0] <= l.known).map(([t, i, old]) => [t, G.place(i) - G.place(old)]), slow, X));
        });
      }
      return out;
    }
    /* Players by titles at a moment. On equal totals whoever got there first is ahead. */
    const order = x => active().map(l => ({ l, n: upTo(l.p.t, x) })).filter(o => o.n)
      .sort((a, b) => b.n - a.n || a.l.p.t[a.n - 1] - b.l.p.t[b.n - 1] || a.l.slot - b.l.slot).map(o => o.l);

    function measure() {
      const W = stage.clientWidth, H = stage.clientHeight, rows = active(), narrow = W < 520, wide = W >= 680;
      stage.classList.toggle('ln-small', narrow); el.classList.toggle('ln-wide', wide);
      lines().forEach(l => { l.name.textContent = narrow ? l.p.short : l.p.name; l.sum.textContent = l.total = l.p.t.length; });
      lines().forEach(l => { l.w = l.link.offsetWidth; });
      const R = narrow ? 10 : 12, gap = narrow ? 11 : 15, left = wide ? 68 : narrow ? 25 : 32, right = R + gap + Math.max(40, ...rows.map(l => l.w)) + 2;
      const ends = rows.map(l => l.p.end), x1 = rows.length ? Math.max(...ends) : new Date().getFullYear(), top = 32 + R + 3, floor = H - R - 5;
      const most = Math.max(4, ...rows.map(l => l.p.t.length)), unit = (floor - top) / most, room = W - left - right;
      let rise = .5, x0 = x1 - 3;
      for (let i = 0; i < 2; i++) { x0 = Math.min(x1 - 3, Math.floor(Math.min(...rows.map(l => l.p.t[0]), x1) - rise)); rise = Math.max(.5, 9 * (x1 - x0) / room); }
      const scale = room / (x1 - x0), n = Math.max(1, rows.length);
      lines().forEach(l => { l.known = data.by === 'age' && l.p.active ? l.p.end : x1; });
      G = { W, H, narrow, R, gap, left, right, top, floor, unit, x0, x1, scale, rise, most, n, thick: narrow ? 4.5 : 5.5, line: narrow ? 19 : 21,
        X: x => left + (x - x0) * scale, year: px => x0 + (px - left) / scale, value: v => floor - v * unit, place: i => top + (floor - top) * (n === 1 ? .5 : (i + .15) / (n - .7)) };
      months = Math.round((x1 - x0) * YEAR * 100) / 100;
      for (const s of [back, front, ties]) { s.setAttribute('width', W); s.setAttribute('height', H); }
      stage.style.setProperty('--thick', G.thick); el.style.setProperty('--left', left + 'px'); el.style.setProperty('--right', right + 'px');
      hair.style.height = H - 32 + 'px';
      lines().forEach(l => { l.to = {}; l.rest = {}; });
      for (const m of ['scores', 'ranks']) { shapes(m).forEach((s, l) => { l.to[m] = s; }); settle(m); }
    }

    /* Where the label of a finished career stays: beside its end, clear of the lines and the other labels. */
    function settle(m) {
      const rows = active(), over = rows.filter(l => (m === 'ranks' ? l.known : l.p.end) < G.x1 - .02), going = rows.filter(l => !over.includes(l));
      const spot = l => { const s = l.to[m], i = m === 'ranks' ? s.x.length - 1 : s.k; return [s.x[i], s.y[i]]; };
      const boxes = [], heads = rows.map(l => { const [x, y] = spot(l); return { l, x, y }; });
      const column = going.map((l, i) => ({ l, i, y: spot(l)[1], w: 1 })).sort((a, b) => a.y - b.y || a.i - b.i); spread(column, G.line, 43, G.H - 9);
      column.forEach(c => { const x = G.X(G.x1) + G.R + G.gap; boxes.push([x, c.at - 10, x + c.l.w, c.at + 10]); });
      const crossed = (box, s, end) => {
        let sum = 0; const [a, b, c, d] = [box[0] - 4, box[1] - 4, box[2] + 4, box[3] + 4];
        for (let i = 1; i <= end; i++) {
          if (s.x[i] < a || s.x[i - 1] > c || Math.max(s.y[i], s.y[i - 1]) < b || Math.min(s.y[i], s.y[i - 1]) > d) continue;
          const dx = s.x[i] - s.x[i - 1] || 1e-6, dy = s.y[i] - s.y[i - 1] || 1e-6;
          const from = Math.max(0, (a - s.x[i - 1]) / dx, Math.min((b - s.y[i - 1]) / dy, (d - s.y[i - 1]) / dy)), to = Math.min(1, (c - s.x[i - 1]) / dx, Math.max((b - s.y[i - 1]) / dy, (d - s.y[i - 1]) / dy));
          if (to > from) sum += (to - from) * Math.hypot(dx, dy);
        }
        return sum;
      };
      over.sort((a, b) => b.p.t.length - a.p.t.length).forEach(l => {
        const [hx, hy] = spot(l), w = l.w * .92, half = 9; let best, least = Infinity;
        const tries = [[G.R + 7, 0, hx > G.X(G.x1) - 70 ? -2 : 5], [G.R + 10, -18, 14], [G.R + 10, 18, 14]];
        [21, 39, 57, 75, 95, 120].forEach((far, i) => [-1, 1].forEach(side => tries.push([8 - w, side * far, i * 13 + (side > 0 ? 1.5 : 0)], [-w / 2, side * far, i * 13 + 3], [-8, side * far, i * 13 + 5], [-w - 12, side * far, i * 13 + 8])));
        for (const [dx, dy, base] of tries) {
          const box = [hx + dx, hy + dy - half, hx + dx + w, hy + dy + half]; let cost = base;
          if (box[0] < G.left - 4 || box[2] > G.W || box[1] < 33 || box[3] > G.H) continue;
          for (const o of rows) cost += crossed(box, o.to[m], o.to[m].x.length - 1) * (o === l ? .8 : 1);
          for (const b of boxes) { const x = Math.min(box[2], b[2]) - Math.max(box[0], b[0]), y = Math.min(box[3], b[3]) - Math.max(box[1], b[1]); if (x > -4 && y > -1) cost += 200 + x * 3; }
          for (const h of heads) if (h.l !== l && h.x > box[0] - G.R - 2 && h.x < box[2] + G.R + 2 && h.y > box[1] - G.R && h.y < box[3] + G.R) cost += 60;
          if (cost < least) { least = cost; best = { dx, dy, w }; }
        }
        l.rest[m] = best || { dx: 8 - w, dy: hy > G.H / 2 ? -21 : 21, w };
        const r = l.rest[m]; boxes.push([hx + r.dx, hy + r.dy - half, hx + r.dx + w, hy + r.dy + half]);
      });
    }

    /* ---- axes: every tick glides to its new place ---- */
    function axes(animate) {
      const want = new Map(), kind = data.by;
      const named = step([1, 2, 5, 10, 20, 50], G.scale, G.narrow ? 42 : 46), small = step([1, 5, 10, 50], G.scale, 4.5);
      for (let y = Math.ceil(G.x0); y <= G.x1; y++) if (y % small === 0 || y % named === 0) want.set(kind + y, { x: G.X(y), y: 0, text: y % named === 0 ? String(y) : '', year: y });
      if (mode === 'scores') { const by = step([1, 2, 5, 10, 20, 25, 50, 100], G.unit, 25); for (let v = 0; v <= G.most; v += by) want.set('v' + v, { x: 0, y: G.value(v), text: String(v), value: v }); }
      else active().forEach((l, i) => want.set('r' + (i + 1), { x: 0, y: G.place(i), text: String(i + 1), value: i + 1 }));
      ticks.forEach((t, id) => { if (!want.has(id)) { t.from = { x: t.x, y: t.y, o: t.o }; const now = t.year !== undefined && t.kind === kind ? { x: G.X(t.year), y: 0 } : t; t.goal = { x: now.x, y: now.y, o: 0 }; } });
      want.forEach((w, id) => {
        let t = ticks.get(id);
        if (!t) {
          const g = svg('g', w.year !== undefined ? 'ln-tx' : 'ln-ty' + (w.value === 0 ? ' base' : ''), back), line = svg('line', '', g), text = svg('text', '', g);
          t = { g, line, label: text, x: w.x, y: w.y, o: 0, year: w.year, kind }; ticks.set(id, t);
        }
        if (t.label.textContent !== w.text) t.label.textContent = w.text;
        t.g.classList.toggle('named', !!w.text);
        if (w.year !== undefined) { t.line.setAttribute('y1', w.text ? 23 : 26); t.line.setAttribute('y2', 32); t.label.setAttribute('y', 17); }
        else { t.line.setAttribute('x1', G.left - 5); t.line.setAttribute('x2', G.X(G.x1)); t.label.setAttribute('x', G.left - 11); t.label.setAttribute('dy', '.35em'); }
        t.from = { x: t.x, y: t.y, o: t.o }; t.goal = { x: w.x, y: w.y, o: 1 };
      });
      if (!axes.top) { axes.top = svg('line', 'ln-top', back); axes.word = svg('text', 'ln-word', back); }
      for (const [k, v] of [['x1', G.left - 5], ['x2', G.X(G.x1)], ['y1', 32], ['y2', 32]]) axes.top.setAttribute(k, v);
      axes.word.textContent = kind === 'age' ? 'Age' : ''; axes.word.setAttribute('y', 17);
      if (!animate) glide(1);
    }
    function glide(f) {
      ticks.forEach((t, id) => {
        if (f === 1 && !t.goal.o) { t.g.remove(); ticks.delete(id); return; }
        t.x = mix(t.from.x, t.goal.x, f); t.y = mix(t.from.y, t.goal.y, f); t.o = mix(t.from.o, t.goal.o, t.goal.o > t.from.o ? Math.max(0, f * 2 - 1) : Math.min(1, f * 2));
        t.g.setAttribute('transform', `translate(${t.x.toFixed(1)},${t.y.toFixed(1)})`); t.g.style.opacity = t.o === 1 ? '' : t.o;
      });
    }

    /* ---- one line ---- */
    function make(p) {
      const l = { p, id: p.id, slot: p.slot, total: 0, on: false, ox: 0, oy: 0, vx: 0, vy: 0, cur: null, quiet: null };
      l.halo = svg('path', 'ln-halo', glow); l.g = svg('g', 'ln-line', ink); l.tail = svg('path', 'ln-tail', l.g); l.path = svg('path', 'ln-path', l.g); l.tie = svg('path', 'ln-tie', ties);
      l.head = TV.el('div', 'ln-head'); l.ball = TV.el('span', 'ln-ball'); const flag = new Image(); flag.src = TV.flag(p.ioc); flag.alt = ''; flag.draggable = false; l.ball.append(flag); l.head.append(l.ball);
      l.label = TV.el('div', 'ln-label'); l.link = TV.link('/player/' + p.id, '', 'ln-link'); l.link.draggable = false; l.name = TV.el('span'); l.sum = TV.el('b'); l.link.append(l.name, l.sum); l.label.append(l.link);
      l.dot = TV.el('div', 'ln-dot');
      stage.append(l.dot, l.head, l.label);
      l.parts = [l.halo, l.g, l.tie, l.head, l.label, l.dot];
      l.link.addEventListener('focus', () => light(l)); l.link.addEventListener('blur', () => light(null));
      return l;
    }
    function drop(l) {
      l.gone = true; l.parts.forEach(e => e.classList.add('gone'));
      setTimeout(() => { l.parts.forEach(e => e.remove()); if (all.get(l.id) === l) all.delete(l.id); }, TV.reduced() ? 0 : 320);
    }
    const light = l => { if (lit === l) return; if (lit) lit.parts.forEach(e => e.classList.remove('lit')); lit = l; stage.classList.toggle('pick', !!l); if (l) { l.parts.forEach(e => e.classList.add('lit')); glow.append(l.halo); ink.append(l.g); } };

    /* ---- drawing ---- */
    const wake = () => { if (!raf) raf = requestAnimationFrame(draw); };
    const until = () => timeline && timeline.t < months - .001 ? Math.min(G.x1, G.x0 + timeline.t / YEAR) : G.x1;

    function trace(l, stop) {        // write the shape of one line into the page, up to its head
      const s = l.cur, end = Math.min(stop, s.x[s.x.length - 1]);
      if (l.shape === s && l.till === end) return;
      const d = path(s, 0, s.k, stop); l.shape = s; l.till = end;
      l.halo.setAttribute('d', d); l.path.setAttribute('d', d);
      l.tail.setAttribute('d', lean > 0 && end > s.x[s.k] ? path(s, s.k, s.x.length - 1, stop) : '');
    }

    function draw(time) {
      raf = 0; if (!G) return;
      const dt = Math.min(.05, (time - last) / 1000 || .016), quick = TV.reduced(); last = time;
      let more = false;
      if (intro) {
        if (intro.start === undefined) intro.start = time;
        const f = Math.min(1, (time - intro.start) / INTRO);
        auto = true; timeline.set(months * (f < .5 ? 2 * f * f : 1 - Math.pow(2 - 2 * f, 2) / 2)); auto = false;
        if (f === 1) intro = null; else more = true;
      }
      const x = until(), X = G.X(x), done = x >= G.x1, rows = active(), live = timeline && (timeline.playing || !!intro);
      if (morph) {
        if (morph.start === undefined) morph.start = time;
        const f = quick ? 1 : Math.min(1, (time - morph.start) / MORPH), e = inOut(f);
        lean = mix(leanFrom, mode === 'ranks' ? 1 : 0, e);
        rows.forEach(l => { l.cur = f === 1 ? l.to[mode] : blend(l.morph, e); l.grow = l.fresh ? e : 1; });
        glide(e);
        if (f === 1) { morph = null; rows.forEach(l => { l.fresh = false; l.morph = null; }); } else more = true;
      }

      const tips = [], ranks = mode === 'ranks';
      rows.forEach(l => {
        const s = l.cur, start = s.x[0], career = s.x[s.k], known = s.x[s.x.length - 1];
        const stop = l.grow < 1 ? mix(start, career, l.grow) : Infinity;
        l.hx = Math.min(stop, lean === 0 ? Math.min(done ? Infinity : X, career) : lean === 1 ? Math.min(done ? Infinity : X, known) : mix(Math.min(done ? Infinity : X, career), Math.min(done ? Infinity : X, known), lean));
        l.hy = height(s, l.hx);
        const on = done || X > start;
        if (on) trace(l, l.hx); else if (l.shape) { l.shape = null; for (const e of [l.halo, l.path, l.tail]) e.setAttribute('d', ''); }
        l.over = x > l.p.end + .02 || (done && l.p.end < G.x1 - .02); l.fixed = l.over && (!ranks || l.known < G.x1 - .02);
        if (on !== l.on) { l.on = on; l.head.classList.toggle('on', on); l.jump = true; }
        const told = on && l.grow === 1; if (told !== l.told) { l.told = told; l.label.classList.toggle('on', told); l.jump = true; }
        if (l.over !== l.quiet) { l.quiet = l.over; l.head.classList.toggle('quiet', l.over); l.label.classList.toggle('quiet', l.over); }
        if (!on) return;
        const total = Math.max(1, upTo(l.p.t, done ? Infinity : x));
        if (total !== l.total) { if (timeline.playing && total > l.total && !quick) l.ball.animate([{ scale: 1 }, { scale: 1.28, offset: .3 }, { scale: 1 }], { duration: 420, easing: 'ease-out' }); l.total = total; l.sum.textContent = total; }
        if (!l.fixed && l.told) tips.push(l);
      });
      /* labels at the tips push each other apart, and give way to labels that stay */
      const column = queue(tips, live).map(l => ({ l, y: l.hy, w: 1 }));
      const lx = (done ? G.X(G.x1) : X) + G.R + G.gap, widest = Math.max(0, ...column.map(c => c.l.w));
      const ahead = column.length ? rows.filter(l => l.told && l.fixed && l.hx + l.rest[mode].dx < lx + widest + 4 && l.hx + l.rest[mode].dx + l.rest[mode].w > lx - 4) : [];
      ahead.forEach(l => { const y = l.hy + l.rest[mode].dy, at = column.findIndex(c => c.y > y); column.splice(at < 0 ? column.length : at, 0, { l: null, y, w: 1e6 }); });
      spread(column, G.line, 43, G.H - 9);
      column.forEach(c => { if (c.l) { c.l.tx = G.R + G.gap; c.l.ty = c.at - c.l.hy; } });
      rows.forEach(l => {
        if (!l.told) { l.tie.style.opacity = 0; if (l.on) l.jump = true; l.ox = G.R + G.gap; l.oy = 0; return; }
        if (l.fixed) { l.tx = l.rest[mode].dx; l.ty = l.rest[mode].dy; }
        if (l.jump || quick) { l.ox = l.tx; l.oy = l.ty; l.vx = l.vy = 0; l.jump = false; }
        else if (spring(l, l.fixed ? .22 : .09, l.fixed ? .08 : .11, dt)) more = true;      // upwards first on the way to its place, so it does not cross its own head
      });
      const rest = !more && !live;
      stage.classList.toggle('moving', !rest);
      rows.forEach(l => {
        if (!l.on) return;
        const y = l.hy + l.oy, left = l.hx + l.ox;
        l.head.style.transform = rest ? `translate(${l.hx.toFixed(1)}px,${l.hy.toFixed(1)}px)` : `translate3d(${l.hx.toFixed(2)}px,${l.hy.toFixed(2)}px,0)`;
        l.label.style.transform = rest ? `translate(${Math.round(left)}px,${Math.round(y) - 14}px)` : `translate3d(${left.toFixed(2)}px,${(y - 14).toFixed(2)}px,0)`;
        l.box = [left, y]; if (l.told) tie(l, left, y);
      });
      cover(rows);
      if (!done || now.classList.contains('on')) mark(x, X, done);
      if (pointer) point();
      if (more) wake();
    }
    /* The order of the labels at the tips. While the chart plays, two of them change places only when the lower one leads by a full title. */
    function queue(tips, live) {
      stack = stack.filter(l => tips.includes(l));
      tips.forEach(l => { if (!stack.includes(l)) { const at = stack.findIndex(o => o.hy > l.hy); stack.splice(at < 0 ? stack.length : at, 0, l); } });
      if (!live) return stack.sort((a, b) => a.hy - b.hy || a.slot - b.slot);
      const lead = mode === 'ranks' ? 0 : Math.max(.9 * G.unit, 6);
      for (let i = 1; i < stack.length; i++) for (let k = i; k > 0 && stack[k].hy < stack[k - 1].hy - lead; k--) [stack[k - 1], stack[k]] = [stack[k], stack[k - 1]];
      return stack;
    }
    /* Where two labels cross, the lower one fades until it is free again, so no two names print over each other. */
    function cover(rows) {
      const told = rows.filter(l => l.on && l.told).sort((a, b) => a.fixed - b.fixed || b.total - a.total || stack.indexOf(a) - stack.indexOf(b));
      told.forEach((l, i) => {
        let near = 1; const [x, y] = l.box;
        for (const o of told.slice(0, i)) if (x < o.box[0] + o.w && o.box[0] < x + l.w) near = Math.min(near, Math.abs(o.box[1] - y) / G.line);
        const seen = Math.max(0, Math.min(1, (near - .5) / .3)).toFixed(2); if (seen !== l.clear) { l.clear = seen; l.link.style.opacity = seen; }
      });
    }
    /* A label follows its goal like a weight on a damped spring. True while it still moves. */
    function spring(l, across, up, dt) {
      let moving = false;
      for (const [p, v, t, smooth] of [['ox', 'vx', 'tx', across], ['oy', 'vy', 'ty', up]]) {
        const o = 2 / smooth, k = o * dt, e = 1 / (1 + k + .48 * k * k + .235 * k * k * k);
        const gap = l[p] - l[t], push = (l[v] + o * gap) * dt;
        l[v] = (l[v] - o * push) * e; l[p] = l[t] + (gap + push) * e;
        if (Math.abs(l[p] - l[t]) < .15 && Math.abs(l[v]) < 4) { l[p] = l[t]; l[v] = 0; } else moving = true;
      }
      return moving;
    }
    /* The thin line from a head to a label that had to move away. */
    function tie(l, left, y) {
      const w = l.w * (l.quiet ? .92 : 1), dx = left > l.hx ? left - 4 - l.hx : left + w < l.hx ? left + w + 4 - l.hx : 0, dy = y - l.hy, r = G.R * (l.quiet ? .8 : 1) + 2;
      const show = dx ? Math.max(0, Math.min(1, (Math.abs(dy) - 3) / 6)) : Math.max(0, Math.min(1, (Math.abs(dy) - 28) / 8));
      l.tie.style.opacity = show; if (!show) return;
      const a = l.hx, b = l.hy, end = dx ? [a + dx, y] : [a, y - Math.sign(dy) * 10];
      if (dx) { const s = a + Math.sign(dx) * r, m = (s + end[0]) / 2; l.tie.setAttribute('d', `M${s.toFixed(1)},${b.toFixed(1)}C${m.toFixed(1)},${b.toFixed(1)} ${m.toFixed(1)},${end[1].toFixed(1)} ${end[0].toFixed(1)},${end[1].toFixed(1)}`); }
      else l.tie.setAttribute('d', `M${a.toFixed(1)},${(b + Math.sign(dy) * r).toFixed(1)}L${end[0].toFixed(1)},${end[1].toFixed(1)}`);
    }
    /* The year at the front of the lines, on the axis. Printed years make room for it. */
    function mark(x, X, done) {
      const text = String(Math.floor(x + .001)); if (now.textContent !== text) now.textContent = text;
      now.classList.toggle('on', !done); now.style.transform = `translate3d(${X.toFixed(2)}px,0,0)`;
      ticks.forEach(t => { if (t.year === undefined) return; const o = done ? '' : String(Math.max(0, Math.min(1, (Math.abs(t.x - X) - 30) / 12))); if (t.label.style.opacity !== o) t.label.style.opacity = o; });
    }

    /* ---- pointing at a date ---- */
    const when = x => data.by === 'age' ? (m => `${Math.floor(m / 12)} years${m % 12 ? `, ${m % 12} month${m % 12 > 1 ? 's' : ''}` : ''}`)(Math.floor(x * 12 + .01))
      : new Date(Date.UTC(Math.floor(x), Math.min(11, Math.floor((x % 1) * 12)), 15)).toLocaleDateString('en-GB', { month: 'long', year: 'numeric', timeZone: 'UTC' });
    function point() {
      const limit = until(), x = Math.max(G.x0, Math.min(limit, G.year(pointer.x))), X = G.X(x);
      hair.style.transform = `translate(${X.toFixed(1)}px,32px)`; hair.classList.add('on');
      const list = order(x).filter(l => x <= l.known + 1e-6); let near = null, least = Infinity;
      active().forEach(l => {
        const shown = !morph && l.on && X >= l.cur.x[0] && X <= l.hx + .5 && list.includes(l), y = shown ? height(l.cur, X) : 0;
        l.dot.classList.toggle('on', shown && X < l.hx - G.R - 3);
        if (shown) { l.dot.style.transform = `translate(${X.toFixed(1)}px,${y.toFixed(1)}px)`; const d = Math.abs(y - pointer.y); if (pointer.near && d < least) { least = d; near = l; } }
      });
      if (pointer.on) near = pointer.on;
      light(near);
      const key = [x.toFixed(2), near && near.id, list.length].join(); if (key === pointer.key && !pointer.moved) return;
      pointer.key = key; pointer.moved = false;
      const rows = list.map(l => [l.p.name, String(upTo(l.p.t, x)), `var(--s${l.slot})`]);
      const who = near && list.includes(near) ? near : null, n = who ? upTo(who.p.t, x) : 0;
      TV.tip.show(pointer.at, { title: when(x), rows, note: who ? `${who.p.short}, latest title: ${data.events[who.p.e[n - 1]]} ${who.p.y[n - 1]}` : rows.length ? '' : 'No title yet' });
      const place = document.querySelector('.tv-tip'); if (place && who) [...place.querySelectorAll('.tv-tip-row')].forEach((r, i) => r.classList.toggle('ln-mine', list[i] === who));
    }
    function leave() {
      if (!pointer) return; pointer = null; TV.tip.hide(); hair.classList.remove('on'); light(null);
      all.forEach(l => l.dot.classList.remove('on'));
    }
    const aim = e => {
      if (!G || !active().length) return;
      const r = stage.getBoundingClientRect(), over = e.target.closest && e.target.closest('.ln-label');
      pointer = { x: e.clientX - r.left, y: e.clientY - r.top, at: { clientX: e.clientX, clientY: e.clientY }, near: true, moved: true, on: over && active().find(l => l.label === over), touch: e.pointerType === 'touch' };
      wake();
    };
    stage.addEventListener('pointermove', e => { if (e.pointerType !== 'touch' || pointer) aim(e); });
    stage.addEventListener('pointerdown', aim);
    stage.addEventListener('pointerleave', e => { if (e.pointerType !== 'touch') leave(); });
    stage.addEventListener('pointercancel', leave);
    stage.addEventListener('focus', () => { if (stage.matches(':focus-visible')) key(0); });
    stage.addEventListener('blur', leave);
    stage.addEventListener('keydown', e => {
      if (e.target !== stage) return; if (e.key === 'Escape') return leave();
      const by = { ArrowLeft: -1, ArrowRight: 1, PageDown: -5 * YEAR, PageUp: 5 * YEAR, Home: -1e5, End: 1e5 }[e.key];
      if (by === undefined) return; e.preventDefault(); key(by * (e.key.startsWith('Arrow') && !e.shiftKey ? 3 : 1));
    });
    function key(by) {
      if (!G || !active().length) return;
      const x = Math.max(G.x0, Math.min(until(), (pointer ? G.year(pointer.x) : until()) + by / YEAR)), r = stage.getBoundingClientRect();
      pointer = { x: G.X(x), y: 0, at: { clientX: r.left + G.X(x), clientY: r.top + 40 }, near: false, moved: true }; wake();
    }
    const outside = e => { if (pointer && pointer.touch && !stage.contains(e.target)) leave(); };
    document.addEventListener('pointerdown', outside); addEventListener('scroll', leave, { passive: true });

    /* ---- changes ---- */
    function turn(to) {
      if (to === mode || !G) return;
      mode = to; says(); reshape(); axes(true); wake();
    }
    function says() {
      modes.forEach(([id, b]) => b.setAttribute('aria-pressed', String(id === mode)));
      hint.textContent = mode === 'ranks' ? 'On equal totals, the first to get there leads.' : 'Each step up is a title.';
    }
    /* Start bending every line from where it is now to where it belongs. */
    function reshape() {
      leanFrom = lean; morph = {};
      active().forEach(l => { const to = l.to[mode]; if (l.cur) { l.morph = between(l.cur, to); l.cur = blend(l.morph, 0); l.grow = 1; } else { l.fresh = true; l.grow = 0; l.cur = to; l.morph = between(to, to); } });
      if (TV.reduced()) { lean = mode === 'ranks' ? 1 : 0; }
    }
    function still() {           // at once, without motion
      morph = null; lean = mode === 'ranks' ? 1 : 0;
      active().forEach(l => { l.cur = l.to[mode]; l.grow = 1; l.fresh = false; l.jump = true; });
    }
    const clock = () => {
      const small = step([1, 5, 10, 50], G.scale, 4.5), marks = [];       // the years stand on the axis right above
      for (let y = Math.ceil(G.x0); y <= G.x1; y++) if (y % small === 0) marks.push([(y - G.x0) * YEAR, '']);
      return { frames: months + 1, marks, name: data.by === 'age' ? 'Age' : 'Date', label: t => when(Math.min(G.x1, G.x0 + t / YEAR)) };
    };
    const eye = new IntersectionObserver(([v]) => {
      if (!v.isIntersecting || seen || !G) return; seen = true; eye.disconnect();
      if (!TV.reduced() && active().length) { intro = {}; wake(); }
    }, { threshold: .35 });

    return {
      update(d, first) {
        data = d; leave(); light(null);
        says();
        const keep = new Set(d.players.map(p => p.id));
        all.forEach(l => { if (!keep.has(l.id) && !l.gone) drop(l); });
        slots.forEach((s, id) => { if (!keep.has(id)) slots.delete(id); });
        d.players.forEach(p => {
          if (!slots.has(p.id)) { const used = new Set(slots.values()), other = d.players.some(o => o !== p && slots.get(o.id) === p.slot); slots.set(p.id, other ? [1, 2, 3, 4, 5, 6, 7, 8].find(n => !used.has(n)) : p.slot); }
          let l = all.get(p.id); if (!l || l.gone) { l = make(p); all.set(p.id, l); }
          l.p = p; l.slot = slots.get(p.id); if (!p.t.length) { l.cur = null; l.on = l.told = false; [l.halo, l.path, l.tail].forEach(e => e.setAttribute('d', '')); l.tie.style.opacity = 0; [l.head, l.label].forEach(e => e.classList.remove('on')); }
          l.parts.forEach(e => e.style.setProperty('--c', `var(--s${l.slot})`));
        });
        const any = d.players.some(p => p.t.length);
        none.textContent = d.note || 'Choose at least one player.'; note.textContent = any ? d.note || '' : '';
        el.classList.toggle('ln-empty', !any);
        if (any) none.remove(); else stage.append(none);
        const waits = !seen && any && !TV.reduced();        // not on screen yet: it is still drawn when it gets there
        measure(); axes(!first && !waits);
        if (!timeline) {
          still();
          timeline = TV.timeline(el, { ...clock(), pace: PACE, span: YEAR, key: 'lines', onTime: () => { if (!auto) intro = null; wake(); } });
          el.append(note); auto = true; timeline.set(TV.reduced() || !any ? months : 0); auto = false; eye.observe(stage);
          document.fonts.load('700 16px "Source Sans 3"').then(() => { if (el.isConnected) this.resize(); }).catch(() => {});
        } else {
          if (waits) still(); else reshape();
          intro = null; auto = true; timeline.reset(clock(), waits ? 0 : months); auto = false;
        }
        wake();
      },
      resize() {
        if (!data || !stage.clientWidth) return;
        const playing = timeline.playing, ran = intro; leave();
        measure(); axes(false); still();
        auto = true; timeline.reset(clock(), Math.min(months, timeline.t)); auto = false; intro = ran;
        if (playing) timeline.play(); wake();
      },
      print() {
        if (!G || !active().length || (seen && !intro)) return;
        seen = true; eye.disconnect(); intro = null; auto = true; timeline.set(months); auto = false; cancelAnimationFrame(raf); draw(performance.now());
      },
      destroy() {
        cancelAnimationFrame(raf); raf = 0; G = null; eye.disconnect(); if (timeline) timeline.destroy();
        document.removeEventListener('pointerdown', outside); removeEventListener('scroll', leave);
      },
    };
  });
})();
