/* The draw of a tournament. Columns scroll sideways natively; a phone shows one round at a time, and a swipe or a tap on a round goes on.
   The first round in view sets the rows: later matches sit between the two they came from, and earlier rounds fold into them. Data: tree() in pages/tournaments.py. */
(function () {
  'use strict';
  const TV = window.TV;
  const ENTRY = { Q: 'Qualifier', WC: 'Wild card', LL: 'Lucky loser', PR: 'Protected ranking', SR: 'Special ranking', SE: 'Special exempt', ALT: 'Alternate' };
  const NS = 'http://www.w3.org/2000/svg', pen = document.createElement('canvas').getContext('2d');
  const HEAD = 36, STEP = 82, FONT = '600 16px "Source Sans 3", sans-serif', mouse = matchMedia('(hover: hover)');
  const svg = (tag, cls) => { const e = document.createElementNS(NS, tag); e.setAttribute('class', cls); return e; };
  const time = m => `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, '0')} min`;
  /* Felix Auger Aliassime, F. Auger Aliassime, Auger Aliassime. Juan Carlos Ferrero, J. C. Ferrero, Ferrero. n: how many of the words are first names */
  const forms = (name, n) => { const w = name.split(' '), family = w.slice(n).join(' '); return n ? [name, w.slice(0, n).map(x => /^M(rs|me|iss)$/.test(x) ? x : x[0] + '.').join(' ') + ' ' + family, family] : [name]; };

  TV.chart('bracket', el => {
    const strip = TV.el('div', 'tn-strip'), thumb = TV.el('i', 'tn-thumb'), say = TV.el('p', 'tn-say'), box = TV.el('div', 'tn-scroll'), field = TV.el('div', 'tn-field');
    strip.setAttribute('role', 'group'); strip.setAttribute('aria-label', 'Go to a round');
    box.tabIndex = 0; box.setAttribute('role', 'region'); box.setAttribute('aria-label', el.getAttribute('aria-label'));
    const wires = svg('svg', 'tn-wires'), lines = svg('path', 'tn-lines'), best = svg('path', 'tn-best'), glow = svg('path', 'tn-glow');
    wires.append(lines, best, glow); box.append(field); el.append(strip, say, box);
    let M = [], P = [], R = 0, buttons = [], heads = [], tables = [], view = 4, col = 0, gap = 44, wide = 0, y = [], width = 0, high = 64;
    let at = 0, raf = 0, idle = 0, moving = false, hold = -1, holdY = 0, shift = 0, lit = -1, pinned = -1, wait = 0, drawn = false, trace;

    /* rows for every first round: matches without earlier ones in view take the next free row, the others the middle of theirs */
    function arrange() {
      tables = Array.from({ length: R }, (_, from) => {
        const row = new Float64Array(M.length); let free = 0;
        const go = i => { const kids = M[i].kids.filter(k => M[k].r >= from); if (!kids.length) row[i] = free++; else { kids.forEach(go); row[i] = (row[kids[0]] + row[kids[kids.length - 1]]) / 2; } };
        go(M.length - 1);
        for (let i = M.length - 1; i >= 0; i--) if (M[i].r < from) row[i] = row[M[i].up];
        return { row, n: free };
      });
    }

    function match(m) {
      const d = TV.el('div', 'tn-match');
      const sets = [...m.score.matchAll(/(\d+)-(\d+)/g)].map(s => [+s[1], +s[2]]);
      m.sides = m.p.map((p, k) => {
        const won = k === m.win, me = won ? 0 : 1, who = P[p], s = TV.el('div', won ? 'tn-side win' : 'tn-side');
        s.dataset.p = p;
        const f = new Image(20, 20); f.src = TV.flag(who.ioc); f.alt = ''; f.loading = 'lazy';
        const name = who.id ? TV.link(`/player/${who.id}`, who.name, 'tn-name') : TV.el('span', 'tn-name', who.name); name.title = who.name; name.draggable = false;
        s.append(f, name);
        if (who.mark) { const k = TV.el('span', 'tn-mark', who.mark); k.title = ENTRY[who.mark] || (+who.mark ? 'Seed ' + who.mark : ''); s.append(k); }
        const score = TV.el('span', 'tn-score');
        sets.forEach(x => score.append(TV.el('span', x[me] > x[1 - me] ? 'win' : '', x[me])));
        const why = !won && { RET: 'ret.', 'W/O': 'walkover', DEF: 'default' }[m.status]; if (why) s.append(TV.el('span', 'tn-why', why));
        const tick = TV.el('span', 'tn-tick'); if (won) { tick.setAttribute('role', 'img'); tick.setAttribute('aria-label', 'won'); } else tick.setAttribute('aria-hidden', 'true');
        s.append(score, tick); d.append(s);
        return { s, name, who, sets: sets.length, used: 17 + 28 + 8 + 16 + (who.mark ? 10 + 8 * String(who.mark).length : 0) + (why ? 12 + 7 * why.length : 0) };
      });
      return d;
    }

    function build(d) {
      R = d.rounds.length; pinned = lit = -1; drawn = false;
      P = d.players.map(p => ({ id: p[0], name: p[1], ioc: p[2], mark: p[3], forms: forms(p[1], p[4]), all: [] }));
      const same = new Map(); P.forEach(({ forms: f }) => same.set(f[2], (same.get(f[2]) || 0) + 1)); P.forEach(({ forms: f }) => { if (same.get(f[2]) > 1) f.length = Math.min(f.length, 2); });       // Serena and Venus keep their initials
      M = d.matches.map(m => ({ r: m[0], up: m[1], p: m[2], win: m[3], score: m[4], status: m[5], minutes: m[6], chance: m[7], kids: [] }));
      M.forEach((m, i) => { if (m.up >= 0) M[m.up].kids.push(i); m.p.forEach(p => P[p].all.push(i)); });
      heads = d.rounds.map(r => TV.el('h3', 'tn-round', r[1]));
      M.forEach(m => { m.el = match(m); });
      field.replaceChildren(wires, ...heads, ...M.map(m => m.el));
      buttons = d.rounds.map((r, i) => {
        const b = TV.el('button'); b.type = 'button'; b.title = r[1];
        b.append(TV.el('span', 'long', r[1]), TV.el('span', 'brief', r[0])); b.onclick = () => jump(i); return b;
      });
      strip.replaceChildren(thumb, ...buttons); strip.style.setProperty('--n', R);
      arrange(); hint();
    }

    const last = () => Math.max(0, R - view);
    const jump = i => box.scrollTo({ left: Math.max(0, Math.min(i, last())) * col, behavior: TV.reduced() ? 'auto' : 'smooth' });

    function measure(from) {
      width = box.clientWidth; if (!width) return;
      const fit = width >= 1060 ? 4 : width >= 760 ? 3 : width >= 520 ? 2 : 1;
      view = Math.min(fit, R); gap = view === 1 ? 22 : 38; box.classList.toggle('single', view === 1);
      const digit = view === 1 ? 16 : 18; field.style.setProperty('--digit', digit + 'px');
      col = view === 1 ? width : Math.min(480, Math.floor((width + gap) / view)); wide = col - gap;       // on a phone the lines leave the screen towards the next round
      field.style.width = `${view === 1 ? R * col : R * col - gap}px`;
      field.style.setProperty('--wide', wide + 'px');
      heads.forEach((h, i) => { h.style.transform = `translateX(${i * col}px)`; });
      pen.font = FONT;
      P.forEach(p => { p.room = wide; }); M.forEach(m => m.sides.forEach(({ who, used, sets }) => { who.room = Math.min(who.room, wide - used - sets * digit - 2); }));       // one form for the whole draw: the one that fits everywhere
      P.forEach(p => { p.text = p.forms.find(t => pen.measureText(t).width <= p.room); p.size = p.text ? '' : '14px'; p.text = p.text || p.forms[p.forms.length - 1]; });
      M.forEach(m => m.sides.forEach(({ name, who }) => { if (name.textContent !== who.text) name.textContent = who.text; name.style.fontSize = who.size; }));
      strip.hidden = R <= view; strip.classList.toggle('small', width / R < 118); strip.style.setProperty('--view', view);
      high = M.length ? M[0].el.offsetHeight || 64 : 64;
      at = Math.max(0, Math.min(from, last())); box.scrollLeft = at * col; paint(at); settle();
    }

    function paint(f) {
      const a = Math.min(R - 1, Math.floor(f + 1e-3)), b = Math.min(R - 1, a + 1), t = Math.max(0, f - a), A = tables[a], B = tables[b], still = t < .004;
      M.forEach((m, i) => { const v = (A.row[i] + (B.row[i] - A.row[i]) * t + .5) * STEP; y[i] = still ? Math.round(v) : v; });
      shift = hold < 0 ? 0 : holdY - y[hold];
      M.forEach((m, i) => {
        const o = Math.max(0, Math.min(1, 1 - (f - m.r)));
        m.el.style.transform = `translate(${m.r * col}px, ${HEAD + y[i] - high / 2}px)`;
        if (o !== m.o) { m.o = o; m.el.style.opacity = o; m.el.style.visibility = o ? 'visible' : 'hidden'; }
      });
      heads.forEach((h, i) => { h.style.opacity = Math.max(0, Math.min(1, 1 - (f - i) * 1.6)); });
      field.style.height = `${HEAD + (A.n + (B.n - A.n) * t) * STEP + Math.max(0, shift)}px`;
      field.style.transform = shift ? `translateY(${shift}px)` : '';
      thumb.style.transform = `translateX(${f * 100 / view}%)`;
      buttons.forEach((x, i) => { const on = String(i > f - .5 && i < f + view - .5); if (x.getAttribute('aria-pressed') !== on) x.setAttribute('aria-pressed', on); });
      wire(f);
    }

    const elbow = i => {
      const m = M[i], x0 = m.r * col + wide, x1 = M[m.up].r * col, y0 = HEAD + y[i], y1 = HEAD + y[m.up], d = y1 - y0, mid = x1 - gap / 2;
      if (Math.abs(d) < 1) return `M${x0} ${y0}H${x1}`;
      const q = Math.min(9, Math.abs(d) / 2), s = Math.sign(d) * q;
      return `M${x0} ${y0}H${mid - q}Q${mid} ${y0} ${mid} ${y0 + s}V${y1 - s}Q${mid} ${y1} ${mid + q} ${y1}H${x1}`;
    };
    const winner = m => m.p[m.win];
    const way = p => P[p].all.filter(i => M[i].up >= 0 && winner(M[i]) === p).map((i, n) => n ? elbow(i).replace('M', 'L') : elbow(i)).join('');
    function wire(f) {
      let d = ''; const first = Math.floor(f) - 1;
      M.forEach((m, i) => { if (m.up >= 0 && m.r >= first) d += elbow(i); });
      lines.setAttribute('d', d);
      best.setAttribute('d', way(winner(M[M.length - 1])));
      glow.setAttribute('d', lit < 0 ? '' : way(lit));
    }
    /* draw a line from its first match to its last */
    const run = (path, ms) => {
      if (trace) trace.cancel(); if (TV.reduced()) return;
      path.setAttribute('pathLength', 1); path.style.strokeDasharray = 1;
      trace = path.animate([{ strokeDashoffset: 1 }, { strokeDashoffset: 0 }], { duration: ms, easing: 'cubic-bezier(.4,0,.2,1)' });
      trace.onfinish = trace.oncancel = () => { path.style.strokeDasharray = ''; path.removeAttribute('pathLength'); };
    };

    /* While the rounds move, the match in the middle of the screen stays where it is. Afterwards the page scroll takes over the difference. */
    function settle() {
      clearTimeout(idle); if (!moving && !shift) return;
      moving = false; const by = shift; hold = -1; paint(at);
      if (by) window.scrollBy({ top: -by, behavior: 'instant' });
      document.documentElement.style.overflowAnchor = '';
    }
    const frame = () => { raf = 0; at = Math.min(R - 1, Math.max(0, box.scrollLeft / col)); paint(at); };
    box.addEventListener('scroll', () => {
      if (Math.abs(box.scrollLeft / col - at) < .002) return;
      TV.tip.hide();
      if (!moving) {
        moving = true; document.documentElement.style.overflowAnchor = 'none';
        const top = field.getBoundingClientRect().top;
        if (top < 60) {
          const mid = innerHeight * .5 - top - HEAD, r = Math.round(at); let near = Infinity;
          M.forEach((m, i) => { const d = Math.abs(y[i] - mid); if (m.r >= r && m.r < r + view && d < near) { near = d; hold = i; } });
          if (hold >= 0) holdY = y[hold];
        }
      }
      if (!raf) raf = requestAnimationFrame(frame);
      clearTimeout(idle); idle = setTimeout(done, 180);
    }, { passive: true });
    const done = () => {
      if (raf) { cancelAnimationFrame(raf); frame(); } settle();
      const r = Math.round(at); if (pinned >= 0 && !P[pinned].all.some(i => M[i].r >= r && M[i].r < r + view)) light(pinned = -1);       // not in these rounds any more
    };
    box.addEventListener('scrollend', done);
    let touch = null;
    box.addEventListener('touchstart', e => { touch = view === 1 && e.touches.length === 1 ? e.touches[0] : null; }, { passive: true });
    box.addEventListener('touchend', e => {
      if (!touch) return;
      const to = e.changedTouches[0], x = to.clientX - touch.clientX, y = to.clientY - touch.clientY; touch = null;
      if (Math.abs(x) > 48 && Math.abs(x) > 2 * Math.abs(y)) jump(Math.round(at) - Math.sign(x));
    }, { passive: true });

    /* one player's way through the draw */
    const hint = () => { say.textContent = mouse.matches ? 'Point at a player to follow them through the draw.' : 'Tap a score to follow that player. Swipe, or tap a round, to move through the draw.'; };
    function story(p) {
      const who = P[p], ms = who.all.map(i => M[i]), wins = ms.filter(m => winner(m) === p), end = ms.find(m => winner(m) !== p);
      const n = wins.length, minutes = ms.every(m => m.minutes) ? ms.reduce((a, m) => a + m.minutes, 0) : 0, where = m => ({ F: 'final', SF: 'semifinals', QF: 'quarterfinals', AF: 'all-comers final' })[key[m.r]] || full[m.r].replace('R', 'r');
      const ending = end ? `lost to ${P[winner(end)].name} in the ${where(end)}` : 'won the title';
      return [who.name, `: ${n ? `${n} ${n === 1 ? 'win' : 'wins'}, ` : ''}${ending}${minutes ? `, ${time(minutes)} on court` : ''}.`];
    }
    let key = [], full = [];
    function light(p) {
      if (p === lit) return;
      if (lit >= 0) P[lit].all.forEach(i => { M[i].el.classList.remove('on'); M[i].sides.forEach(x => x.s.classList.remove('lit')); });
      lit = p; field.classList.toggle('following', p >= 0);
      if (p < 0) { glow.setAttribute('d', ''); hint(); return; }
      P[p].all.forEach(i => { M[i].el.classList.add('on'); M[i].sides[M[i].p.indexOf(p)].s.classList.add('lit'); });
      glow.setAttribute('d', way(p)); run(glow, 260 + 110 * P[p].all.length);
      const [a, b] = story(p); say.replaceChildren(TV.el('strong', '', a), b);
    }
    const sideOf = e => e.target.closest && e.target.closest('.tn-side');
    const tip = (e, s) => {
      const m = M.find(x => x.el === s.parentNode); if (!m) return;
      const [w, l] = [winner(m), m.p[1 - m.win]].map(p => P[p].name), rows = [];
      rows.push([full[m.r].replace(/s$/, ''), m.score || 'Score not known']);
      if (m.minutes) rows.push(['on court', time(m.minutes)]);
      if (m.chance != null) rows.push(['chance before the match, by Elo', m.chance + '%']);
      TV.tip.show(e, { title: `${w} beat ${l}`, rows });
    };
    /* after a tap: under the match, or over it when the screen ends, so that the score stays in sight */
    const beside = s => {
      const b = s.parentNode.getBoundingClientRect(), x = Math.max(b.left, 8) - 14;
      tip({ clientX: x, clientY: b.bottom - 6 }, s);
      const h = document.querySelector('.tv-tip').offsetHeight;
      if (b.bottom + h + 14 > innerHeight) tip({ clientX: x, clientY: b.top - h - 22 }, s);
    };
    /* The mouse has to rest on a player before the draw follows them, so crossing the draw changes nothing. A click holds the player. */
    const soon = (p, ms) => { clearTimeout(wait); if (pinned < 0 && p !== lit) wait = setTimeout(() => light(p), ms); };
    field.addEventListener('pointerover', e => { if (e.pointerType !== 'mouse') return; const s = sideOf(e); if (s) soon(+s.dataset.p, 150); else soon(-1, 350); });
    field.addEventListener('pointermove', e => { if (e.pointerType !== 'mouse') return; const s = sideOf(e); if (s) tip(e, s); else TV.tip.hide(); });
    field.addEventListener('pointerleave', e => { if (e.pointerType !== 'mouse') return; soon(-1, 150); TV.tip.hide(); });
    field.addEventListener('click', e => { if (e.target.closest('a')) return; clearTimeout(wait); const s = sideOf(e), p = s ? +s.dataset.p : -1; pinned = p === pinned ? -1 : p; light(pinned); if (!s || pinned < 0) TV.tip.hide(); else if (e.pointerType === 'mouse') tip(e, s); else beside(s); });
    field.addEventListener('focusin', e => { const s = sideOf(e); if (s) light(+s.dataset.p); });
    field.addEventListener('focusout', () => light(pinned));

    const eye = new IntersectionObserver(all => { if (all.at(-1).isIntersecting && !drawn) { drawn = true; run(best, 900); } }, { rootMargin: '0px 0px -25% 0px' });
    let kept = 0;
    const back = () => { box.style.width = ''; measure(kept); };
    addEventListener('afterprint', back);
    return {
      update(d, first) {
        clearTimeout(wait); light(-1); key = d.rounds.map(r => r[0]); full = d.rounds.map(r => r[1]);
        build(d);
        if (!first && !TV.reduced()) box.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 260, easing: 'ease-out' });
        const w = box.clientWidth; measure(w >= 760 ? R : R - 3);
        if (first) document.fonts.load(FONT).then(() => measure(at), () => {});
        eye.disconnect(); eye.observe(box);
      },
      resize() { if (box.clientWidth !== width && !TV.printing) measure(Math.round(at)); },
      print() { if (trace) trace.cancel(); light(pinned = -1); kept = Math.round(at); const from = kept + Math.max(0, view - 3); box.style.width = '980px'; measure(from); },       // three rounds, which chart-bracket.css makes as small as the paper
      destroy() { cancelAnimationFrame(raf); clearTimeout(idle); clearTimeout(wait); eye.disconnect(); removeEventListener('afterprint', back); if (trace) trace.cancel(); document.documentElement.style.overflowAnchor = ''; },
    };
  });
})();
