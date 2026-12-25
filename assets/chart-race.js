/* The ranking race: the Top 10 of every weekly list, played as one steady movement.
   Data: tennisvis/charts/race.py. A position on the timeline is a number of weeks since the first list.
   Points are read between two lists by date. Bar lengths, places and the axis then follow with springs that use the
   real time between two frames, so a slow computer shows fewer frames and never a jump. */
(function () {
  'use strict';
  const TV = window.TV, BARS = 10, WEEK = 7, DAY = 864e5;
  const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const YEAR_IN = 24;                       // seconds for one year at 1x. Half of that speed is the pace of the original chart
  const STEP = 1.3;                         // seconds from one change of places to the next
  const ORDER = ['', '1st', '2nd', '3rd'];
  const pen = document.createElement('canvas').getContext('2d');
  const clamp = (x, a, b) => x < a ? a : x > b ? b : x;
  const count = n => { n = Math.round(n); return n < 1000 ? String(n) : Math.floor(n / 1000) + ',' + String(n % 1000).padStart(3, '0'); };
  const two = n => String(n).padStart(2, '0');
  /* A critically damped spring, solved exactly: it eases in and out, never overshoots, and holds for any time step. */
  const spring = (s, to, w, dt) => {
    const gap = s.x - to, pull = s.v + w * gap, fade = Math.exp(-w * dt);
    s.x = to + (gap + pull * dt) * fade; s.v = (s.v - w * pull * dt) * fade;
  };
  const put = (node, key, value) => { if (node[key] !== value) node[key] = value; };

  TV.chart('race', el => {
    const plot = TV.el('div', 'race-plot'), when = TV.el('div', 'race-when'), axis = TV.el('div', 'race-axis'), field = TV.el('div', 'race-rows');
    const chart = TV.el('div', 'race-chart'), line = TV.el('div', 'race-day'), dayText = TV.el('span'), monthBox = TV.el('span', 'race-month');
    const months = MONTHS.map(m => TV.el('span', '', m)), yearText = TV.el('div', 'race-year'), noteText = TV.el('div', 'race-note');
    monthBox.append(...months); line.append(dayText, monthBox); when.append(line, yearText, noteText); chart.append(axis, field); plot.append(when, chart); el.append(plot);
    const rows = new Map(), ticks = new Map(), flags = new Set();
    let data, lists, env, clock, scale = null, t = 0, at = 0, base = 0, stride = 1, playing = false, fresh = true, paper = false;             // scale: the points at the end of the axis
    let raf = 0, before = 0, wrote = 0, hurry = 0, held = false, started = false, touched = false, wait = 0, later = 0;
    let step = 44, room = 600, wide = 700, small = false, brief = false, dpr = 1;       // brief: first names as a letter
    let mouse = null, tipKey = '', dateKey = '', soon = -1;

    /* ---- the data ---- */
    const dateOf = day => new Date(data.zero + day * DAY);
    const words = day => { const d = dateOf(day); return `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()}`; };
    function read(d) {
      data = { ...d, zero: Date.parse(d.start + 'T00:00:00Z') };
      lists = d.lists.map(([day, flat]) => {
        const who = new Map();
        for (let i = 0; i < flat.length; i += 2) who.set(flat[i], { place: i / 2, points: flat[i + 1] });
        return { day, who, best: flat[1], least: flat[flat.length - 1] };
      });
      data.weeks = lists[lists.length - 1].day / WEEK;
      data.notes = d.notes.map(([a, b, text]) => [(Date.parse(a) - data.zero) / DAY, (Date.parse(b) - data.zero) / DAY, text]);
      env = envelope();
      const seen = new Set(); lists.forEach(l => l.who.forEach((x, p) => { if (x.place < BARS) seen.add(p); })); data.known = [...seen];       // everybody who was ever on the screen
    }
    /* The end of the axis for every list: the best points in the months around it, smoothed, so the axis glides instead of
       shaking with every result. Where the rules changed and everybody's points doubled in a week, the axis changes in that week too. */
    function envelope() {
      const n = lists.length, factor = new Array(n).fill(1), reach = 63;
      for (let i = 1; i < n; i++) {
        const q = []; lists[i].who.forEach((b, p) => { const a = lists[i - 1].who.get(p); if (a && a.points) q.push(b.points / a.points); });
        const m = q.sort((a, b) => a - b)[q.length >> 1];
        factor[i] = factor[i - 1] * (m > 1.4 || m < .72 ? m : 1);
      }
      const best = lists.map((l, i) => l.best / factor[i]);
      const around = (from, fold) => from.map((_, i) => {
        let a = i, b = i; while (a > 0 && lists[i].day - lists[a - 1].day <= reach) a--; while (b < n - 1 && lists[b + 1].day - lists[i].day <= reach) b++;
        return fold(from, a, b);
      });
      const most = around(best, (x, a, b) => { let m = 0; for (let k = a; k <= b; k++) m = Math.max(m, x[k]); return m; });
      const mean = (x, a, b) => { let s = 0; for (let k = a; k <= b; k++) s += x[k]; return s / (b - a + 1); };
      return around(most, mean).map((x, i) => x * factor[i]);
    }
    const listAt = day => { while (at < lists.length - 1 && lists[at + 1].day <= day) at++; while (at > 0 && lists[at].day > day) at--; return at; };
    const nearest = day => { const i = listAt(day); return i < lists.length - 1 && lists[i + 1].day - day < day - lists[i].day ? i + 1 : i; };

    /* ---- rows ---- */
    const short = name => { const [first, ...rest] = name.split(' '); return rest.length ? `${first[0]}. ${rest.join(' ')}` : name; };
    const nameFont = () => `600 ${small ? 15 : 17}px "Source Sans 3", sans-serif`;
    function make(p) {
      const [name, land, id] = data.players[p], [slot, country] = data.lands[land] || [1, 'Country unknown'];
      const li = TV.el('div', 'race-row'), who = TV.link('/player/' + id, brief ? short(name) : name, 'race-name'), track = TV.el('div', 'race-track');
      const bar = TV.el('div', 'race-bar'), fill = TV.el('div', 'race-fill'), flag = new Image(), points = TV.el('b', 'race-points');
      flag.src = TV.flag(land); flag.alt = ''; flag.draggable = false; fill.style.setProperty('--c', `var(--s${slot})`);
      bar.append(fill, flag, points); track.append(bar); li.append(who, track); field.append(li);
      const r = { p, name, land, country, slot, li, who, bar, points, y: { x: BARS + 1.4, v: 0 }, n: { x: 0, v: 0 }, place: BARS + 1, want: 0, born: 0, shown: '', seen: true, front: 0 };
      who.setAttribute('aria-label', name);
      rows.set(p, r); return r;
    }
    function drop(r) { r.li.remove(); if (rows.get(r.p) === r) rows.delete(r.p); }
    /* Ask for the flags of the coming two years before they are needed. */
    function fetchFlags(i) {
      const k = Math.floor(i / 25); if (k === soon) return; soon = k;
      for (let j = i; j < Math.min(lists.length, i + 110); j += 5) lists[j].who.forEach((_, p) => { const c = data.players[p][1]; if (!flags.has(c)) { flags.add(c); new Image().src = TV.flag(c); } });
    }

    /* ---- where everything should be at this moment ----
       While it plays, the bars move from one list to one a few weeks later, and all changes of place happen together half way.
       So bars pass each other once in a while and not all the time, at every speed. At rest the chart shows the exact list. */
    function aim() {
      const day = t * WEEK, moving = playing && !TV.reduced() && !paper, i = moving ? listAt(day) : nearest(day), weeks = moving ? Math.max(1, Math.round(clock.speed * 52 / YEAR_IN * STEP)) : 1;
      if (!moving || weeks !== stride) { stride = weeks; base = i; }
      const from = i - (i - base) % stride, next = Math.min(from + stride, lists.length - 1), a = lists[from], b = lists[next];
      const span = Math.min((stride + 1) * WEEK, b.day - a.day), f = moving && span ? clamp(1 - (b.day - day) / span, 0, 1) : 0;      // after a long pause the points move in the last weeks
      const end = env[from] + (env[next] - env[from]) * f, order = (f < .5 ? a : b).who, now = [];
      const add = p => {
        const x = a.who.get(p), y = f ? b.who.get(p) : x, low = x ? x.points : a.least * .985, high = y ? y.points : b.least * .985;
        now.push({ p, want: low + (high - low) * f, place: order.has(p) ? order.get(p).place : 99 });
      };
      a.who.forEach((_, p) => add(p)); if (f) b.who.forEach((_, p) => { if (!a.who.has(p)) add(p); });
      now.sort((x, y) => x.place - y.place);
      const here = new Set();
      now.forEach((q, place) => {
        here.add(q.p);
        let r = rows.get(q.p);
        if (!r) {
          r = make(q.p);
          if (fresh) { r.y.x = place; r.born = performance.now(); } else r.n.x = q.want * scale.x / end;       // a new race grows from zero, later players come from below at full length
        }
        r.place = place; r.want = q.want; r.gone = false;
      });
      rows.forEach(r => { if (!here.has(r.p)) { r.gone = true; r.place = BARS + 1.4; } });
      if (now.length) fresh = false;
      if (!scale) scale = { x: end, v: 0 };
      scale.to = end;
      date(i); fetchFlags(i);
      return i;
    }
    function date(i) {
      const d = dateOf(lists[i].day), quick = playing && clock.speed > 1, key = i + (quick ? 'q' : ''); if (key === dateKey) return; dateKey = key;
      put(dayText, 'textContent', two(d.getUTCDate())); put(dayText, 'hidden', quick);
      months.forEach((m, k) => m.classList.toggle('on', k === d.getUTCMonth())); put(yearText, 'textContent', String(d.getUTCFullYear()));
      const n = data.notes.find(([a, b]) => lists[i].day >= a && lists[i].day <= b);
      if (n) put(noteText, 'textContent', n[2]);
      noteText.classList.toggle('on', !!n);
    }

    /* ---- one frame: springs first, then all writing, no reading of the page ---- */
    function frame(now) {
      raf = 0; if (!data) return;
      const dt = clamp((now - before) / 1000, .001, .05); before = now;
      const i = aim(), still = TV.reduced() || paper;
      if (held) hurry = now + 700;                       // the timeline was moved by hand: follow quickly
      const quick = now < hurry, pull = quick ? 20 : 9, glide = quick ? 16 : 7.5;
      let busy = false;
      if (still) { scale.x = scale.to; scale.v = 0; } else spring(scale, scale.to, pull, dt);
      busy = Math.abs(scale.x - scale.to) > scale.to * 2e-4;
      rows.forEach(r => {
        if (still) { r.n.x = r.want; r.y.x = r.place; r.n.v = r.y.v = 0; } else { spring(r.n, r.want, pull, dt); spring(r.y, r.place, glide, dt); }
        const a = Math.abs(r.n.x - r.want) > Math.max(.4, scale.to * 1e-4) || Math.abs(r.n.v) > scale.to * 2e-3, b = Math.abs(r.y.x - r.place) > .002 || Math.abs(r.y.v) > .02;
        if (!a) { r.n.x = r.want; r.n.v = 0; } if (!b) { r.y.x = r.place; r.y.v = 0; }
        r.busy = a || b; busy = busy || r.busy;
      });
      if (!busy) { scale.x = scale.to; scale.v = 0; }
      /* The numbers count about twenty times a second. All other frames only move things, which costs the browser very little. */
      const top = scale.x, rest = !busy && !playing, writing = now - wrote > 48; if (writing) wrote = now;
      rows.forEach(r => {
        const y = r.y.x, seen = y < BARS - .06;
        if (r.gone && !seen) return drop(r);
        if (now - r.born < 400) busy = true;
        if (seen !== r.seen) { r.seen = seen; r.li.style.visibility = seen ? '' : 'hidden'; }
        if (!seen) return;
        /* The better placed player passes in front. The name and number behind fade while they are covered, so no two texts overlap. */
        let near = 1; rows.forEach(q => { if (q.place < r.place && !q.gone) near = Math.min(near, Math.abs(q.y.x - y)); });
        const front = r.gone ? 0 : BARS + 5 - r.place, text = clamp((near - .32) / .4, 0, 1).toFixed(3), born = still ? 1 : clamp((now - r.born - 60) / 300, 0, 1);
        const light = (clamp((BARS - .1 - y) / .8, 0, 1) * born).toFixed(3);
        if (front !== r.front) { r.front = front; r.li.style.zIndex = front; }
        if (light !== r.light) { r.light = light; r.li.style.opacity = light; }
        if (text !== r.text) { r.text = text; r.who.style.opacity = text; r.points.style.opacity = text; }
        const px = clamp(r.n.x / top, 0, 1.03) * room, x = rest ? Math.round(px * dpr) / dpr : px;
        const ty = (y * step).toFixed(2), tx = (x - room).toFixed(2);
        if (ty !== r.ty) { r.ty = ty; r.li.style.transform = `translate3d(0,${ty}px,0)`; }
        if (tx !== r.tx) { r.tx = tx; r.bar.style.transform = `translate3d(${tx}px,0,0)`; }
        if (rest || !r.busy || writing) { const s = count(r.n.x); if (s !== r.shown) { r.shown = s; r.points.textContent = s; } }
      });
      const grid = axisAt(top, dt, still, rest);
      if (mouse) hover(i);
      if (busy || grid) wake(); else if (rest) settle();
    }
    function wake() { if (!raf) { if (performance.now() - before > 60) before = performance.now() - 16; raf = requestAnimationFrame(frame); } }

    function axisAt(top, dt, still, rest) {
      const gap = d3.tickStep(0, top, small ? 2 : room < 700 ? 4 : 5), last = top * (wide - 18) / room;
      for (let v = 0; v <= last; v += gap) if (!ticks.has(v)) {
        const node = TV.el('div', 'race-tick'); node.append(TV.el('span', '', v ? count(v) : '0')); axis.append(node); ticks.set(v, { node, o: 0 });
      }
      let busy = false;
      ticks.forEach((k, v) => {
        const x = v / top * room, on = v % gap === 0 ? clamp((wide - 14 - x) / 40, 0, 1) : 0;
        k.o = still ? on : k.o + (on - k.o) * (1 - Math.exp(-dt * 6)); if (Math.abs(on - k.o) < .01) k.o = on; else busy = true;
        if (!k.o && !on) { k.node.remove(); ticks.delete(v); return; }
        const o = k.o.toFixed(3), tx = (rest && !busy ? Math.round(x * dpr) / dpr : x).toFixed(2);
        if (o !== k.shown) { k.shown = o; k.node.style.opacity = o; }
        if (tx !== k.tx) { k.tx = tx; k.node.style.transform = `translate3d(${tx}px,0,0)`; }
      });
      return busy;
    }
    /* At rest the rows stand in reading order, for the keyboard and for screen readers. */
    function settle() {
      if (mouse || field.contains(document.activeElement)) return;
      const want = [...rows.values()].sort((a, b) => a.place - b.place).map(r => r.li);
      if (want.some((li, i) => field.children[i] !== li)) field.append(...want);
    }

    /* ---- hover: the exact list behind the moving bars ---- */
    function hover(i) {
      const box = mouse.box, slot = Math.floor((mouse.clientY - box.top) / step), list = lists[i];
      if (slot < 0 || slot >= BARS) return leave();
      let r = null; rows.forEach(q => { if (!q.gone && q.place === slot) r = q; });
      const mine = r && list.who.get(r.p); if (!mine) return;
      const key = `${i}/${r.p}/${mouse.clientX}/${mouse.clientY}`; if (key === tipKey) return; tipKey = key;
      if (mouse.row !== r) { if (mouse.row) mouse.row.li.classList.remove('on'); mouse.row = r; r.li.classList.add('on'); }
      const n = data.notes.find(([a, b, text]) => list.day >= a && list.day <= b && /^Estimated/.test(text));
      TV.tip.show(mouse, { title: r.name, flag: r.land, rows: [['points', count(mine.points), `var(--s${r.slot})`], ['place', ORDER[mine.place + 1] || mine.place + 1 + 'th']], note: `${r.country}, ${words(list.day)}${n ? '. ' + n[2] : ''}` });
    }
    function leave() { if (!mouse) return; if (mouse.row) mouse.row.li.classList.remove('on'); mouse = null; tipKey = ''; TV.tip.hide(); wake(); }
    field.addEventListener('pointermove', e => {
      const row = mouse && mouse.row; mouse = { clientX: e.clientX, clientY: e.clientY, box: field.getBoundingClientRect(), row }; wake();
    });
    field.addEventListener('pointerleave', e => { if (e.pointerType === 'mouse') leave(); });
    field.addEventListener('pointerdown', e => { if (e.pointerType !== 'mouse') { const row = mouse && mouse.row; mouse = { clientX: e.clientX, clientY: e.clientY, box: field.getBoundingClientRect(), row }; wake(); } });
    const away = e => { if (mouse && !field.contains(e.target)) leave(); };
    document.addEventListener('pointerdown', away); addEventListener('scroll', leave, { passive: true }); addEventListener('resize', size);

    /* ---- size ---- */
    function size() {
      const width = el.clientWidth; if (!width) return;
      small = width < 620; brief = width < 900; el.classList.toggle('small', small); dpr = window.devicePixelRatio || 1;
      const low = innerHeight <= 480;       // a phone on its side
      const free = document.documentElement.clientHeight - field.getBoundingClientRect().top - scrollY;       // ten bars, the timeline and the end of the card fit on one screen
      step = Math.floor((small ? clamp((free - 88) / BARS, low ? 26 : 32, 40) : clamp((free - 100) / BARS, low ? 27 : 30, 56)) * dpr) / dpr;       // whole pixels keep the text sharp
      el.style.setProperty('--row', step + 'px');
      pen.font = nameFont();
      const longest = data ? Math.max(...data.known.map(p => pen.measureText(brief ? short(data.players[p][0]) : data.players[p][0]).width)) : 150;
      const names = Math.ceil(Math.min(longest + 14, width * (small ? .36 : .24)));
      pen.font = `800 ${small ? 16 : 19}px Archivo, sans-serif`;
      wide = width - names; room = Math.max(60, wide - Math.ceil(pen.measureText('16,785').width) - 16);
      el.style.setProperty('--names', names + 'px'); el.style.setProperty('--room', room + 'px'); el.style.setProperty('--year', Math.min(step * 4.1, wide * .155) + 'px');
      rows.forEach(r => { r.tx = r.ty = null; put(r.who, 'textContent', brief ? short(r.name) : r.name); });
      ticks.forEach(k => { k.tx = null; });
      if (clock) { label(); wake(); }
    }
    document.fonts.ready.then(() => { if (el.isConnected) size(); });

    /* ---- timeline ---- */
    const years = () => {
      const out = [], first = new Date(data.zero).getUTCFullYear(), last = dateOf(lists[lists.length - 1].day).getUTCFullYear();
      for (let y = first; y <= last; y++) { const w = Math.max(0, (Date.UTC(y, 0, 1) - data.zero) / DAY / WEEK); out.push([w, y % 5 ? '' : String(y)]); }
      return out;
    };
    const label = () => clock.el.querySelectorAll('.tv-ticks .named').forEach(s => s.classList.toggle('half', s.textContent.endsWith('5')));
    /* A race that the visitor stopped or moved tells the page its week: data-tells names the date field that follows it. A race that only plays says nothing.
       The page answers with data-week, also when somebody chooses a date there, and the race goes to that week and waits. */
    const tell = () => { if (!playing) window.dash_clientside.set_props(el.dataset.tells, { date: dateOf(lists[nearest(t * WEEK)].day).toISOString().slice(0, 10) }); };
    const asked = () => { const day = (Date.parse(el.dataset.week) - data.zero) / DAY; return day >= 0 ? lists[listAt(day)].day / WEEK : null; };
    const obey = new MutationObserver(() => {
      const to = data && asked(); if (to === null || !clock || !playing && Math.abs(to - t) < .5) return;
      touched = true; clearTimeout(wait); clock.pause(); hurry = performance.now() + 700; clock.set(to); clearTimeout(later);
    });
    obey.observe(el, { attributes: true, attributeFilter: ['data-week'] });
    let spoken = '', spokenAt = -1;
    const say = x => {
      if (!data) return '';
      const i = nearest(x * WEEK); if (i === spokenAt) return spoken; spokenAt = i;
      const first = [...lists[i].who.entries()][0]; return spoken = `${words(lists[i].day)}. First: ${data.players[first[0]][0]}, ${count(first[1].points)} points`;
    };
    function build() {
      clock = TV.timeline(el, {
        frames: data.weeks + 1, marks: years(), label: say, pace: 52 / YEAR_IN, span: 52, key: 'race', name: 'Date of the ranking list', whole: true,
        onTime(x, on) { t = x; playing = on; if (!data) return; wake(); clearTimeout(later); if (touched && !on) later = setTimeout(tell, 500); },
      });
      const rail = clock.el.querySelector('.tv-rail');
      const mine = () => { touched = true; clearTimeout(wait); };
      clock.el.addEventListener('pointerdown', e => { if (!rail.contains(e.target)) mine(); }, true);
      clock.el.addEventListener('keydown', mine, true);
      new MutationObserver(() => { held = rail.classList.contains('held'); if (held) mine(); hurry = performance.now() + 700; }).observe(rail, { attributes: true, attributeFilter: ['class'] });
    }
    const eye = new IntersectionObserver(all => { const x = all.at(-1);
      if (!x.isIntersecting || started) return;
      started = true; eye.disconnect(); before = performance.now(); wake();
      if (!TV.reduced()) wait = setTimeout(() => { if (!touched) clock.play(); }, 1100);
    }, { threshold: .4 });

    return {
      update(d, first) {
        const going = playing, day = first ? null : data.zero + t * WEEK * DAY;
        rows.forEach(r => { r.li.classList.add('bye'); setTimeout(() => r.li.remove(), 260); }); rows.clear(); fresh = true;       // the players of the other tour fade
        read(d); at = 0; dateKey = ''; tipKey = ''; spokenAt = -1; soon = -1; flags.clear();
        const last = data.weeks;
        if (first) {
          const week = asked();       // from the address: shown as it is, without playing
          t = week !== null ? week : TV.reduced() ? last : d.from / WEEK;
          build(); size(); clock.set(t); touched = week !== null; cancelAnimationFrame(raf); raf = 0;       // wait until the chart is on the screen
          date(nearest(t * WEEK)); eye.observe(plot);
        } else {
          size(); clock.reset({ frames: last + 1, marks: years() }, clamp((day - data.zero) / DAY / WEEK, 0, last)); label();
          if (going) clock.play();
        }
      },
      resize: size,
      /* On paper every chart of the page keeps the width it was drawn for, and shrinks if that is wider than a sheet (page-dynamics.css). */
      print() {
        if (data) { cancelAnimationFrame(raf); paper = true; frame(performance.now()); paper = false; }       // the nearest list, at rest, also while the race plays
        TV.paper(el.closest('.stack').querySelectorAll('.tv-race, .tv-lines'));
      },
      destroy() { cancelAnimationFrame(raf); clearTimeout(wait); clearTimeout(later); eye.disconnect(); obey.disconnect(); if (clock) clock.destroy(); document.removeEventListener('pointerdown', away); removeEventListener('scroll', leave); removeEventListener('resize', size); },
    };
  });
})();
