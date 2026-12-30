/* The Top 100 on the map: circles at the birthplaces, or countries shaded by their number of players, at any date.
   Data: tennisvis/charts/map.py. Land is one canvas, circles and names another on top of it.
   Two smaller charts follow the date of the map: "map-bars" (countries with most players) and "map-trend" (the same over time). */
(function () {
  'use strict';
  const TV = window.TV, WORLD = '/assets/geo/world.json';
  const clamp = (x, a, b) => Math.max(a, Math.min(b, x)), mix2 = (a, b, f) => a + (b - a) * f;
  const NARROW = 760, calm = matchMedia('(prefers-reduced-motion: reduce)');

  /* ---- shapes ----
     World coordinates: Mercator, one unit wide, starting in the Bering strait so that Russia stays in one piece. */
  const X = lon => ((lon + 169 + 360) % 360) / 360;
  const Y = lat => .5 - Math.log(Math.tan(Math.PI / 4 + clamp(lat, -84, 84) * Math.PI / 360)) / (2 * Math.PI);
  /* One level of detail for each range of zoom (width of the world in pixels): points closer than half a pixel are left out. */
  const LEVELS = [1500, 4000, 10000, 26000, 80000];
  /* Where the number of a country goes, when the middle of its largest part is a bad place. */
  const MIDDLE = { 840: [-98.5, 39.3], 643: [39, 56.5], 124: [-102, 54.5], 578: [8.8, 61.2], 752: [14.8, 60.2], 246: [26.2, 62.6], 250: [2.5, 46.7], 826: [-1.4, 52.7], 191: [16.3, 45.55],
    152: [-71.2, -33.8], 392: [138, 36.2], 208: [9.2, 56.1], 300: [22, 39.4], 380: [12.2, 43], 704: [107.8, 14.4], 360: [111, -1], 458: [102, 4.2], 554: [171.6, -43.4], 376: [34.95, 31.3], 40: [14.6, 47.6] };

  function decode(topo) {
    const { scale: [a, b], translate: [c, d] } = topo.transform;
    const arcs = topo.arcs.map(arc => {
      let x = 0, y = 0, u = 0; const out = new Float64Array(arc.length * 2);
      arc.forEach(([dx, dy], i) => {
        x += dx; y += dy; const v = X(x * a + c);
        u = i ? v + Math.round(u - v) : v;            // no jump where the world is cut
        out[2 * i] = u; out[2 * i + 1] = Y(y * b + d);
      });
      return out;
    });
    const owner = new Map(), shared = new Set();
    const lands = topo.objects.countries.geometries.map((g, n) => {
      const rings = (g.type === 'Polygon' ? [g.arcs] : g.arcs || []).flat().map(ids => {
        let end, x0 = 9, x1 = -9, y0 = 9, y1 = -9, area = 0, cx = 0, cy = 0;
        const parts = ids.map(id => {
          const k = id < 0 ? ~id : id, arc = arcs[k], m = arc.length;
          if (owner.has(k) && owner.get(k) !== n) shared.add(k); else owner.set(k, n);
          const from = id < 0 ? arc[m - 2] : arc[0], to = id < 0 ? arc[0] : arc[m - 2], shift = end === undefined ? 0 : Math.round(end - from);
          end = to + shift;
          for (let i = 0; i < m; i += 2) {
            const u = arc[i] + shift, v = arc[i + 1]; if (u < x0) x0 = u; if (u > x1) x1 = u; if (v < y0) y0 = v; if (v > y1) y1 = v;
            if (i) { const pu = arc[i - 2] + shift, pv = arc[i - 1], w = (pu * v - u * pv) * (id < 0 ? -1 : 1); area += w; cx += (pu + u) * w; cy += (pv + v) * w; }
          }
          return [k, id < 0, shift];
        });
        const back = -Math.floor((x0 + x1) / 2);
        return { parts, back, x0: x0 + back, x1: x1 + back, y0, y1, area: Math.abs(area), cx: cx / (3 * area) + back, cy: cy / (3 * area), size: Math.max(x1 - x0, y1 - y0) };
      });
      const main = rings.reduce((p, r) => r.area > p.area ? r : p, rings[0]), at = MIDDLE[+g.id];
      const big = rings.filter(r => r.area > main.area * .12 && Math.hypot(r.cx - main.cx, r.cy - main.cy) < Math.max(main.size * 1.6, .02));
      return { n, id: g.id || g.properties.name, rings, main, x: at ? X(at[0]) : main.cx, y: at ? Y(at[1]) : main.cy,
        box: [Math.min(...big.map(r => r.x0)), Math.min(...big.map(r => r.y0)), Math.max(...big.map(r => r.x1)), Math.max(...big.map(r => r.y1))],
        all: [Math.min(...rings.map(r => r.x0)), Math.min(...rings.map(r => r.y0)), Math.max(...rings.map(r => r.x1)), Math.max(...rings.map(r => r.y1))] };
    });
    const levels = [];
    const level = n => {
      if (levels[n]) return levels[n];
      const tol = .5 / LEVELS[n], thin = arcs.map(arc => {
        const m = arc.length, out = [arc[0], arc[1]]; let u = arc[0], v = arc[1];
        for (let i = 2; i < m - 2; i += 2) if (Math.abs(arc[i] - u) > tol || Math.abs(arc[i + 1] - v) > tol) { u = arc[i]; v = arc[i + 1]; out.push(u, v); }
        out.push(arc[m - 2], arc[m - 1]); return out;
      });
      const each = lands.map(l => {
        const p = new Path2D();
        for (const r of l.rings) {
          if (r.size * LEVELS[n] < 1.5 && r !== l.main) continue;
          let first = true;
          for (const [k, turned, shift] of r.parts) {
            const t = thin[k], s = shift + r.back;
            if (turned) for (let i = t.length - 2; i >= 0; i -= 2) { first ? p.moveTo(t[i] + s, t[i + 1]) : p.lineTo(t[i] + s, t[i + 1]); first = false; }
            else for (let i = 0; i < t.length; i += 2) { first ? p.moveTo(t[i] + s, t[i + 1]) : p.lineTo(t[i] + s, t[i + 1]); first = false; }
          }
          p.closePath();
        }
        return p;
      });
      const all = new Path2D(), lines = new Path2D(); each.forEach(p => all.addPath(p));
      for (const k of shared) { const t = thin[k]; lines.moveTo(t[0], t[1]); for (let i = 2; i < t.length; i += 2) lines.lineTo(t[i], t[i + 1]); }
      return levels[n] = { each, all, lines };
    };
    return { lands, level, by: new Map(lands.slice().sort((p, q) => p.main.area - q.main.area).map(l => [l.id, l])) };
  }
  let world = null, coming = null;
  const shapes = () => coming || (coming = TV.load(WORLD).then(t => world = decode(t)).catch(e => { coming = null; throw e; }));
  /* The shapes start loading together with the page, not after its data. */
  const early = () => { if (location.pathname.startsWith('/geotennis')) TV.load(WORLD).catch(() => {}); };
  early(); addEventListener('_dashprivate_pushstate', early);

  /* ---- data ---- */
  /* Usual points by rank, on today's scale: for the lists before 1990, which have none. */
  const USUAL = [[1, 10000], [2, 7800], [3, 6600], [5, 5200], [10, 3400], [20, 2150], [30, 1650], [50, 1150], [70, 880], [100, 640]];
  const usual = r => {
    const i = Math.max(1, USUAL.findIndex(u => u[0] >= Math.min(r, 100))), [a, p] = USUAL[i - 1], [b, q] = USUAL[i];
    return Math.exp(mix2(Math.log(p), Math.log(q), Math.log(Math.max(1, r) / a) / Math.log(b / a)));
  };
  function prepare(d) {
    if (d.ready) return d.ready;
    const players = d.players.map(([id, name, c, lon, lat, place], n) => ({ n, id, name, c, x: lon === undefined ? null : X(lon), y: lon === undefined ? null : Y(lat), key: lon + ' ' + lat, place, best: 101 }));
    const countries = d.countries.map(([ioc, name, shape], n) => ({ n, ioc, name, shape, series: new Float32Array(d.lists.length), sum: 0 }));
    const lists = d.lists.map(([date, ids, ranks, points, guesses], i) => {
      const guess = new Set(guesses || []);
      const rows = ids.map((n, k) => {
        const rank = ranks ? ranks[k] : k + 1, p = players[n]; p.best = Math.min(p.best, rank); countries[p.c].series[i]++; countries[p.c].sum++;
        return { p, rank, points: points ? points[k] : null, guess: guess.has(k) };
      });
      return { date, long: TV.date(date), year: +date.slice(0, 4), day: TV.date(date, { day: 'numeric', month: 'long' }), rows, points: !!points, late: guess.size > 0, old: date < '2009' };
    });
    return d.ready = { tour: d.tour, places: d.places, players, countries, lists, last: lists.length - 1 };
  }
  /* As ui.rank_text() in Python: exact for the first five, then about, then a range. The first is ESTIMATES in tennisvis/config.py. */
  const rankText = r => !r.guess || r.rank <= 5 ? String(r.rank) : r.rank <= 50 ? '~' + r.rank : (lo => `${lo}-${lo > 51 ? lo + 9 : 60}`)(Math.max(51, Math.floor((r.rank - 1) / 10) * 10 + 1));

  /* What the map shows now, for the charts that follow it. */
  const now = { data: null, t: 0, focus: null, fns: new Set(), map: null, tell() { this.fns.forEach(f => f()); } };
  const between = (series, t) => { const i = Math.floor(t), f = t - i; return f ? mix2(series[i], series[i + 1], f) : series[i]; };

  /* ---- the map ---- */
  const REGIONS = [['Europe', [-10.5, 35.8, 41, 61.6]], ['World', [-168, -50, 190, 72]], ['North America', [-124, 15, -62, 58.5]], ['South America', [-82, -41, -34, 13]], ['Asia and Australia', [16, -45, 190, 61]]];
  const SMALL = { 0: [-11, 36, 33, 60], 1: [-127, -50, 180, 72], 4: [62, -45, 180, 57] };       // the same on narrow screens
  const COUNTS = [1, 2, 3, 5, 7, 10, 15, 20, 30];
  const ICON = { in: 'M12 5v14M5 12h14', out: 'M5 12h14' };
  const pen = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
  pen.canvas.width = pen.canvas.height = 1;

  TV.chart('map', el => {
    /* -- parts -- */
    const make = (tag, cls, into, text) => { const e = TV.el(tag, cls, text); into.append(e); return e; };
    /* on wide screens the date and the buttons lie on the map, on narrow ones around it (chart-map.css) */
    const area = make('div', 'map-area', el), date = make('div', 'map-date', area), year = make('strong', '', date, '2000'), day = make('span', 'map-day', date, '1 January'), late = make('span', 'map-late', date);
    const zoomer = make('div', 'map-zoom', area), stage = make('div', 'map-stage', area), land = make('canvas', 'map-land', stage), top = make('canvas', 'map-top', stage);
    stage.tabIndex = 0; stage.setAttribute('role', 'application');
    const hint = make('div', 'map-hint', stage), card = make('div', 'map-card', stage);
    hint.setAttribute('aria-hidden', 'true'); card.hidden = true; card.setAttribute('role', 'dialog');
    const button = (icon, title, fn) => {
      const b = make('button', '', zoomer); b.type = 'button'; b.title = title; b.setAttribute('aria-label', title); b.onclick = fn;
      const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), p = document.createElementNS('http://www.w3.org/2000/svg', 'path'); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true'); p.setAttribute('d', ICON[icon]); s.append(p); b.append(s);
    };
    button('in', 'Zoom in', () => step(1.8)); button('out', 'Zoom out', () => step(1 / 1.8));
    const regions = make('div', 'seg map-regions', area); regions.setAttribute('role', 'group'); regions.setAttribute('aria-label', 'Go to a part of the world');
    const spots = REGIONS.map(([name], i) => { const b = make('button', '', regions, name); b.type = 'button'; b.onclick = () => go(i); return b; });
    const foot = make('div', 'map-foot', el), under = make('div', 'map-under', foot), key = make('div', 'map-key', under), note = make('p', 'note', under);
    const more = make('button', 'plain', under, 'Show the list'), list = make('div', 'map-list', foot), about = make('p', 'note top', list), table = make('div', 'scroll cut', list), all = make('button', 'plain show-all', list, 'Show all players');
    more.type = all.type = 'button'; more.setAttribute('aria-expanded', 'false'); all.setAttribute('aria-expanded', 'false'); table.tabIndex = 0; list.hidden = true;

    /* -- state -- */
    let d = null, T = 0, near = -1, mode = 'place', mix = 0, tl = null, narrow = false;
    let W = 0, H = 0, dpr = 1, kE = 1, V = d3.zoomIdentity, part = Math.max(0, REGIONS.findIndex(r => r[0] === el.dataset.region)), here = part, wheel = null, moved = 0;      // here is -1 away from the regions
    let C = {}, shade = [], landOld = true, placeOld = true, raf = 0, idle = true, last = 0, seen = false, age = 0;
    let hover = null, hoverLand = null, cardAt = null, snap = 0;
    const live = new Set(), plates = new Map(); let stamp = 0;
    const g = land.getContext('2d', { alpha: false }), c = top.getContext('2d');
    const quick = () => calm.matches || TV.printing;

    /* -- colours: the tokens of this session as rgb, readable for the canvas -- */
    function colours() {
      plates.clear();
      const css = getComputedStyle(el), rgb = name => { pen.clearRect(0, 0, 1, 1); pen.fillStyle = css.getPropertyValue(name).trim(); pen.fillRect(0, 0, 1, 1); const [r, q, b] = pen.getImageData(0, 0, 1, 1).data; return `rgb(${r}, ${q}, ${b})`; };
      C = { sea: rgb('--map-sea'), land: rgb('--map-land'), border: rgb('--map-border'), coast: rgb('--map-coast'), halo: rgb('--map-halo'), ink: rgb('--ink'), rim: rgb('--map-rim') };
      const ramp = d3.interpolateRgbBasis([1, 2, 3, 4, 5].map(i => rgb('--map-rank-' + i)));
      C.rank = Array.from({ length: 100 }, (_, i) => ramp(Math.pow(i / 99, .62)));
      const q = COUNTS.map((_, i) => rgb('--q' + (i + 1)));
      const scale = d3.scaleLinear().domain([0, ...COUNTS]).range([C.land, ...q]).interpolate(d3.interpolateRgb).clamp(true);
      shade = Array.from({ length: 301 }, (_, i) => scale(i / 10));
      C.dark = q.map(x => { const { l } = d3.lab(x); return l > 49.5; });
      C.over = n => { const { l } = d3.lab(shade[clamp(Math.round(n * 10), 0, 300)]); return l > 49.5 ? '#000000' : '#ffffff'; };
    }

    /* -- where things are -- */
    const spotOf = (n, more) => { const r = n.getBoundingClientRect(), s = stage.getBoundingClientRect(); return [r.left - s.left - more, r.top - s.top - more, r.right - s.left + more, r.bottom - s.top + more]; };
    /* Where the date and the buttons lie on the map, a region stands clear of them, as near to the middle as it can. The world gets the whole map: they only cover sea there. */
    const fit = i => {
      const [west, south, east, north] = narrow && SMALL[i] || REGIONS[i][1], x0 = X(west), x1 = X(east), y0 = Y(north), y1 = Y(south); let l = 0, t = 0, r = W;
      if (i !== 1 && spotOf(regions, 0)[1] < H) { l = spotOf(date, 12)[2]; t = spotOf(regions, 8)[3]; r = spotOf(zoomer, 8)[0]; }
      const k = Math.min((r - l) / (x1 - x0), (H - t) / (y1 - y0)), w = k * (x1 - x0);
      return d3.zoomIdentity.translate(clamp((W - w) / 2, l, r - w) - k * x0, (H + t) / 2 - k * (y0 + y1) / 2).scale(k);
    };
    const growth = () => clamp(Math.pow(V.k / kE, .36), .5, 1.7);
    const R = () => clamp(Math.min(W, H * 1.3) * .042, 17, 29) * growth();
    const sx = p => p.x * V.k + V.x, sy = p => p.y * V.k + V.y;

    /* -- zoom: drag, double click, pinch, Ctrl and wheel, buttons, keys -- */
    const box = d3.select(stage);
    const zoom = d3.zoom().extent(() => [[0, 0], [W, H]]).clickDistance(4)
      .filter(e => e.target === top && !e.button && !e.ctrlKey && e.type !== 'wheel' && (!e.touches || e.touches.length > 1))
      .on('start', e => { if (e.sourceEvent) { stage.classList.add('held'); hint.classList.remove('on'); wheel = null; TV.tip.hide(); hover = hoverLand = null; } })
      .on('zoom', e => { V = e.transform; landOld = placeOld = true; if (e.sourceEvent || wheel) { here = -1; showRegion(); } shut(); want(); })
      .on('end', () => { stage.classList.remove('held'); legend(); });
    box.call(zoom);
    const fly = to => {
      wheel = null; shut(); TV.tip.hide(); hover = hoverLand = null;
      if (quick()) return box.interrupt().call(zoom.transform, to);
      const v = t => [(W / 2 - t.x) / t.k, (H / 2 - t.y) / t.k, W / t.k];
      box.interrupt().transition().duration(clamp(d3.interpolateZoom(v(V), v(to)).duration * .62, 350, 1700)).ease(d3.easeCubicInOut).call(zoom.transform, to);
    };
    const showRegion = () => {
      spots.forEach((b, i) => b.setAttribute('aria-pressed', String(i === here)));
      const b = spots[here]; if (b && regions.scrollWidth > regions.clientWidth) regions.scrollBy({ left: b.getBoundingClientRect().left + b.offsetWidth / 2 - regions.getBoundingClientRect().left - regions.clientWidth / 2, behavior: quick() ? 'instant' : 'smooth' });       // narrow screens: the row shows the chosen one
    };
    const go = i => { here = part = i; showRegion(); fly(fit(i)); keep(); };
    const step = by => { wheel = null; here = -1; showRegion(); quick() ? box.interrupt().call(zoom.scaleBy, by) : box.interrupt().transition().duration(320).ease(d3.easeCubicOut).call(zoom.scaleBy, by); };
    const say = text => { hint.textContent = text; hint.classList.add('on'); clearTimeout(say.off); say.off = setTimeout(() => hint.classList.remove('on'), 1300); };
    stage.addEventListener('wheel', e => {
      if (!e.ctrlKey && !e.metaKey) { if (performance.now() - moved < 900) say(`Hold ${/Mac/.test(navigator.platform) ? '⌘' : 'Ctrl'} and scroll to zoom`); return; }
      e.preventDefault(); box.interrupt(); shut();
      const by = Math.pow(2, -e.deltaY * (e.deltaMode === 1 ? .05 : .002) * (Math.abs(e.deltaY) < 40 && !e.deltaMode ? 6 : 2)), r = stage.getBoundingClientRect(), [lo, hi] = zoom.scaleExtent();
      wheel = { k: clamp((wheel ? wheel.k : V.k) * by, lo, hi), at: [e.clientX - r.left, e.clientY - r.top] };
      if (quick()) { zoom.scaleTo(box, wheel.k, wheel.at); wheel = null; } else want();
    }, { passive: false });
    let finger = null;
    stage.addEventListener('touchstart', e => { finger = e.touches.length === 1 && e.target === top ? [e.touches[0].clientX, e.touches[0].clientY] : null; }, { passive: true });
    stage.addEventListener('touchmove', e => {          // one finger scrolls the page; a sideways swipe means the map
      if (!finger || e.touches.length !== 1) return;
      const x = Math.abs(e.touches[0].clientX - finger[0]), y = Math.abs(e.touches[0].clientY - finger[1]);
      if (x > 18 && x > y * 1.4) { say('Use two fingers to move the map'); finger = null; } else if (y > 18) finger = null;
    }, { passive: true });
    stage.addEventListener('mousedown', e => { if (e.target === top) e.preventDefault(); });
    stage.addEventListener('keydown', e => {
      if (e.key === 'Escape') { shut(); return; }
      if (e.target !== stage || e.ctrlKey || e.metaKey || e.altKey) return;
      const by = { ArrowLeft: [90, 0], ArrowRight: [-90, 0], ArrowUp: [0, 90], ArrowDown: [0, -90] }[e.key];
      if (by) { e.preventDefault(); here = -1; showRegion(); (quick() ? box : box.interrupt().transition().duration(200)).call(zoom.translateBy, by[0] / V.k, by[1] / V.k); }
      else if (e.key === '+' || e.key === '=') step(1.8); else if (e.key === '-') step(1 / 1.8); else if (e.key === '0') go(0); else return;
      e.preventDefault();
    });

    /* -- places on one list: size from the points, and players of one town side by side -- */
    const settings = new Map();
    function setting(i) {
      if (settings.has(i)) return settings.get(i);
      const l = d.lists[i], out = new Map(), towns = new Map();
      for (const r of l.rows) {
        if (r.p.x === null) continue;
        const points = r.points === null ? usual(r.rank) : r.points * (l.old ? 2 : 1);          // the tour doubled its scale in 2009
        const s = { u: Math.sqrt(Math.max(points, 60) / 12000), rank: r.rank, ox: 0, oy: 0, row: r };
        out.set(r.p, s); if (towns.has(r.p.key)) towns.get(r.p.key).push(s); else towns.set(r.p.key, [s]);
      }
      towns.forEach(all => {
        if (all.length < 2) return;
        const pack = all.sort((a, b) => a.row.p.best - b.row.p.best || a.row.p.n - b.row.p.n).map(s => ({ r: s.u + .035, s }));     // a fixed order, so nobody jumps
        d3.packSiblings(pack).forEach(q => { q.s.ox = q.x; q.s.oy = q.y; });
      });
      if (settings.size > 60) settings.delete(settings.keys().next().value);
      settings.set(i, out); return out;
    }

    /* -- one step of motion: everything follows its target, so playing, scrubbing and changing the tour all look alike -- */
    function settle(dt) {
      let busy = false;
      const still = quick(), f = still ? 1 : 1 - Math.exp(-dt / ((age += dt) > 1 ? .07 : .2)), slow = still ? 1 : 1 - Math.exp(-dt / .085), quickly = still ? 1 : 1 - Math.exp(-dt / .04);
      const chase = (o, k, to, e, by = f) => { const gap = to - o[k]; if (Math.abs(gap) > e) { o[k] += gap * by; busy = true; } else o[k] = to; };
      const goal = mode === 'country' ? 1 : 0;
      if (mix !== goal) { mix = still ? goal : clamp(mix + Math.sign(goal - mix) * dt / .42, 0, 1); landOld = placeOld = true; busy = true; }
      if (wheel) {
        const k = V.k * Math.pow(wheel.k / V.k, 1 - Math.exp(-dt / .06)), done = Math.abs(Math.log(wheel.k / k)) < .002;
        zoom.scaleTo(box, done ? wheel.k : k, wheel.at); if (done) wheel = null; else busy = true;
      }
      const t = still ? Math.round(T) : T, i = Math.floor(t), part = t - i;
      stamp++;
      if (d.places) {
        const a = setting(i), b = part ? setting(i + 1) : a;
        a.forEach((s, p) => {
          const e = b.get(p); p.stamp = stamp; live.add(p);
          if (e) { p.ta = 1; p.tr = mix2(s.u, e.u, part); p.tx = mix2(s.ox, e.ox, part); p.ty = mix2(s.oy, e.oy, part); p.tk = mix2(s.rank, e.rank, part); }
          else { p.ta = 1 - part; p.tr = s.u * (1 - part * .6); p.tx = s.ox; p.ty = s.oy; p.tk = s.rank; }
        });
        if (part) b.forEach((e, p) => { if (p.stamp === stamp) return; p.stamp = stamp; live.add(p); p.ta = part; p.tr = e.u * (.4 + .6 * part); p.tx = e.ox; p.ty = e.oy; p.tk = e.rank; });
      }
      for (const p of live) {
        if (p.stamp !== stamp) { p.ta = 0; p.tr = p.r * .5; }
        if (p.a === undefined || p.a === 0 && p.r === 0) { p.a = p.r = 0; p.ox = p.tx; p.oy = p.ty; p.k = p.tk; p.dim = 1; p.la = p.hold = 0; p.side = p.next = 0; p.named = p.tall = false; }
        chase(p, 'a', p.ta, .004); chase(p, 'r', p.tr, .0008); chase(p, 'ox', p.tx, .002); chase(p, 'oy', p.ty, .002); chase(p, 'k', p.tk, .1);
        chase(p, 'dim', now.focus === null || now.focus === p.c ? 1 : .13, .01, slow);
        const on = p.named && p.side === p.next; if (p.side !== p.next && p.la < .06) { p.side = p.next; p.la = 0; }
        if (!on) p.hold = still ? 0 : .13; else if (p.hold > 0) { p.hold -= dt; busy = true; }        // a new name waits until the old ones around it are gone
        chase(p, 'la', on && p.hold <= 0 ? 1 : 0, .02, on ? slow : quickly);
        if (p.ta === 0 && p.a < .01) { p.a = p.r = p.la = 0; p.named = false; live.delete(p); }
      }
      let turned = false;
      d.countries.forEach(o => {
        const to = between(o.series, t); if (o.v === undefined) o.v = 0; if (o.dim === undefined) o.dim = 1;
        const was = o.v; chase(o, 'v', to, .01, slow); if (o.v !== was) turned = true;
        const di = o.dim; chase(o, 'dim', now.focus === null || now.focus === o.n ? 1 : .25, .01, slow); if (di !== o.dim) turned = true;
      });
      if (turned && mix > 0) landOld = true;
      return busy;
    }

    /* -- drawing -- */
    const levelOf = () => { const n = LEVELS.findIndex(k => V.k * Math.min(dpr, 1.5) <= k * 1.25); return world.level(n < 0 ? LEVELS.length - 1 : n); };
    function drawLand() {
      landOld = false; g.setTransform(1, 0, 0, 1, 0, 0); g.fillStyle = C.sea; g.fillRect(0, 0, land.width, land.height);
      if (!world) return;
      const L = levelOf(), x0 = -V.x / V.k, y0 = -V.y / V.k, x1 = x0 + W / V.k, y1 = y0 + H / V.k;
      g.setTransform(V.k * dpr, 0, 0, V.k * dpr, V.x * dpr, V.y * dpr);
      const seen = l => l.all[0] < x1 && l.all[2] > x0 && l.all[1] < y1 && l.all[3] > y0;
      g.fillStyle = C.land;
      world.lands.forEach((l, i) => { if (seen(l)) g.fill(L.each[i]); });
      const thin = (V.k > 9000 ? 1.1 : .8) / V.k; g.lineJoin = 'round';
      if (mix > 0) { g.strokeStyle = C.coast; g.lineWidth = thin * 1.2; d.countries.forEach(o => {
        if (o.v < .02 || !o.land || !seen(o.land)) return; const path = L.each[o.land.n];
        g.globalAlpha = mix * o.dim; g.fillStyle = shade[clamp(Math.round(o.v * 10), 0, 300)]; g.fill(path); g.globalAlpha *= Math.min(1, o.v); g.stroke(path);
      }); }
      g.globalAlpha = 1; g.strokeStyle = C.border; g.lineWidth = thin; g.stroke(L.lines);
    }

    /* names: the best players first, at the first free side of their circle; they stay where they were as long as they can */
    const widths = new Map(), FONT = '"Source Sans 3", sans-serif', face = p => p.tall ? `700 16px ${FONT}` : `600 14px ${FONT}`;
    const wide = p => { const f = face(p), k = f + p.name; if (!widths.has(k)) { c.font = f; widths.set(k, c.measureText(p.name).width); } return widths.get(k); };
    const corners = [];
    function side(p, n, x, y, r, w) {        // [left, top, right, bottom] of the name at side n: right, left, below, above
      const h = p.tall ? 9 : 8, gap = 5;
      return n === 0 ? [x + r + gap, y - h, x + r + gap + w, y + h] : n === 1 ? [x - r - gap - w, y - h, x - r - gap, y + h] : n === 2 ? [x - w / 2, y + r + 2, x + w / 2, y + r + 2 + 2 * h] : [x - w / 2, y - r - 2 - 2 * h, x + w / 2, y - r - 2];
    }
    const hit = (a, b) => a[0] < b[2] && a[2] > b[0] && a[1] < b[3] && a[3] > b[1];
    function placeNames() {
      placeOld = false; if (!d.places) return;
      const big = R(), taken = corners.slice(), on = [], moving = tl && tl.playing, sticky = p => p.named ? moving ? 14 : 5 : 0;
      live.forEach(p => { p.on = false; });
      setting(near).forEach((s, p) => {           // laid out for the whole list, not for the moments between two
        const x = sx(p) + s.ox * big, y = sy(p) + s.oy * big, r = s.u * big;
        if (x > 0 && x < W && y > 0 && y < H) { on.push([p, x, y, r, s.rank - sticky(p), s.rank]); p.on = true; p.tall = s.rank <= (p.tall ? 12 : 10); }
      });
      live.forEach(p => { if (!p.on) p.named = false; });
      on.sort((a, b) => a[4] - b[4]);
      const discs = on.map(([p, x, y, r, , rank]) => { const q = r * .78; return [x - q, y - q, x + q, y + q, p, r, rank]; });
      for (const [p, x, y, r, , rank] of on) {
        const w = wide(p), kept = p.named || p.la > 0; let got = -1;
        for (const n of kept ? [p.next, 0, 1, 2, 3] : [0, 1, 2, 3]) {
          const b = side(p, n, x, y, r, w), stay = moving && kept && n === p.next;         // while time runs, a name gives way only to better players
          if (b[0] < 4 || b[2] > W - 4 || b[1] < 4 || b[3] > H - 4 || taken.some(t => hit(b, t)) || discs.some(o => o[4] !== p && o[5] > 3.5 && !(stay && o[6] > rank) && hit(b, o))) continue;
          taken.push([b[0] - 5, b[1] - 1, b[2] + 5, b[3] + 1]); got = n; break;
        }
        p.named = got >= 0; if (got >= 0) p.next = got;
      }
    }
    /* every name is drawn once, then copied in each frame */
    function plate(p, w) {
      const f = face(p), id = f + p.name; let q = plates.get(id);
      if (!q) {
        q = document.createElement('canvas'); q.width = Math.ceil((w + 8) * dpr); q.height = Math.ceil(26 * dpr); const z = q.getContext('2d');
        z.scale(dpr, dpr); z.font = f; z.textBaseline = 'middle'; z.lineJoin = 'round'; z.lineWidth = 4; z.strokeStyle = C.halo; z.fillStyle = C.ink; z.strokeText(p.name, 4, 14); z.fillText(p.name, 4, 14);
        if (plates.size > 220) plates.delete(plates.keys().next().value); plates.set(id, q);
      }
      return q;
    }
    function name(p, big, alpha, n = p.side) {
      const x = sx(p) + p.ox * big, y = sy(p) + p.oy * big, r = p.r * big, w = wide(p), b = side(p, n, x, y, r, w), q = plate(p, w);
      c.globalAlpha = alpha; c.drawImage(q, Math.round((b[0] - 4) * dpr) / dpr, Math.round(((b[1] + b[3]) / 2 - 13) * dpr) / dpr, q.width / dpr, q.height / dpr);
    }
    /* a number that does not fit inside its country goes on a disc instead */
    const fits = new Map();
    function tight(o, L, digits) {
      const id = o.n + ' ' + digits + ' ' + Math.round(Math.log2(V.k) * 5);
      if (!fits.has(id)) {
        if (fits.size > 4000) fits.clear();
        const l = o.land, path = L.each[l.n], a = (8 + 8 * digits) / V.k, b = 11 / V.k;
        fits.set(id, ![[-a, 0], [a, 0], [0, -b], [0, b]].every(([u, v]) => pen.isPointInPath(path, l.x + u, l.y + v)));
      }
      return fits.get(id);
    }
    function drawTop() {
      c.setTransform(1, 0, 0, 1, 0, 0); c.clearRect(0, 0, top.width, top.height); c.setTransform(dpr, 0, 0, dpr, 0, 0);
      c.lineJoin = 'round'; c.textBaseline = 'middle'; c.textAlign = 'left';
      const show = 1 - mix, big = R();
      if (show > 0 && live.size) {
        if (placeOld) placeNames();
        const all = [...live].sort((a, b) => b.r - a.r);
        c.lineWidth = 1.25; c.strokeStyle = C.rim;
        for (const p of all) {
          const x = sx(p) + p.ox * big, y = sy(p) + p.oy * big, r = Math.max(.1, p.r * big * (.55 + .45 * show)); if (x < -r || x > W + r || y < -r || y > H + r) continue;
          c.globalAlpha = p.a * p.dim * show * .95; c.fillStyle = C.rank[clamp(Math.round(p.k) - 1, 0, 99)];
          c.beginPath(); c.arc(x, y, r, 0, 7); c.fill(); c.stroke();
        }
        all.sort((a, b) => b.k - a.k); for (const p of all) if (p.la > .02 && p !== hover) name(p, big, p.la * Math.min(1, p.a * 1.4) * p.dim * show);
        if (hover && hover.a > .3) {
          const x = sx(hover) + hover.ox * big, y = sy(hover) + hover.oy * big; c.globalAlpha = 1; c.lineWidth = 2.5; c.strokeStyle = C.ink;
          c.beginPath(); c.arc(x, y, hover.r * big + 1.5, 0, 7); c.stroke();
          name(hover, big, 1, hover.named ? hover.side : x + hover.r * big + wide(hover) + 10 < W ? 0 : 1);
        }
      }
      if (mix > 0 && world) {
        const L = levelOf();
        if (hoverLand && hoverLand.land) {
          c.setTransform(V.k * dpr, 0, 0, V.k * dpr, V.x * dpr, V.y * dpr); c.globalAlpha = mix; c.strokeStyle = C.ink; c.lineWidth = 2 / V.k; c.stroke(L.each[hoverLand.land.n]);
          c.setTransform(dpr, 0, 0, dpr, 0, 0);
        }
        c.textAlign = 'center'; const taken = corners.slice();
        d.countries.filter(o => o.land && o.v > .4).sort((a, b) => Math.round(b.v) - Math.round(a.v) || b.land.main.area - a.land.main.area).forEach(o => {
          const l = o.land, x = l.x * V.k + V.x, y = l.y * V.k + V.y; if (x < -20 || x > W + 20 || y < -20 || y > H + 20) { o.dot = null; return; }
          const n = String(Math.max(1, Math.round(o.v))), size = 13 + Math.min(11, Math.sqrt(o.v) * 2), m = l.main, w = (m.x1 - m.x0) * V.k, h = (m.y1 - m.y0) * V.k, small = tight(o, L, n.length);
          const half = small ? 12 : size * .36 * n.length + 2, b = [x - half, y - (small ? 12 : size * .55), x + half, y + (small ? 12 : size * .55)];
          if (taken.some(t => hit(b, t))) { o.dot = null; return; }
          taken.push(b); o.dot = small ? [x, y] : null;
          c.globalAlpha = mix * clamp((o.v - .4) * 3, 0, 1) * (o.dim < 1 ? Math.max(.3, o.dim) : 1);
          if (small) { c.beginPath(); c.arc(x, y, 12, 0, 7); c.fillStyle = shade[clamp(Math.round(o.v * 10), 10, 300)]; c.fill(); c.lineWidth = 1.5; c.strokeStyle = o === hoverLand ? C.ink : C.border; c.stroke(); }
          c.fillStyle = C.over(Math.max(1, o.v)); c.font = `800 ${small ? 14 : size.toFixed(1)}px Archivo, sans-serif`;
          c.fillText(n, x, y + 1);
          if (small) return;
          c.font = `600 13px ${FONT}`; if (!widths.has(o.name)) widths.set(o.name, c.measureText(o.name).width);
          const lw = widths.get(o.name), low = [x - lw / 2, y + size * .5, x + lw / 2, y + size * .5 + 16];
          if (lw + 14 < w && h > 58 && !taken.some(t => t !== b && hit(low, t))) { taken.push(low); c.fillText(o.name, x, y + size * .5 + 8); }
        });
      }
      c.globalAlpha = 1;
    }

    const want = () => { if (TV.printing && d) frame(performance.now()); else if (!raf && seen && d) raf = requestAnimationFrame(frame); };       // paper does not wait for the next frame
    function frame(at) {
      raf = 0; const dt = idle ? 1 / 60 : Math.min(.05, (at - last) / 1000); last = at;
      const busy = settle(dt);
      if (landOld) drawLand();
      drawTop(); idle = !busy;
      if (busy) want();
    }

    /* -- pointing at things -- */
    const spotAt = (x, y, reach) => {
      const big = R(), found = [];
      if (mode === 'place') { for (const p of live) if (p.a > .4) { const q = Math.hypot(sx(p) + p.ox * big - x, sy(p) + p.oy * big - y), r = p.r * big; if (q < r + reach) found.push([q / (r + reach) + r * .002, p]); } }
      return found.sort((a, b) => a[0] - b[0]).map(f => f[1]);
    };
    const landAt = (x, y) => {
      if (!world || mode !== 'country') return null;
      const on = d.countries.filter(o => o.land && o.series[near]);
      const dot = on.find(o => o.dot && Math.hypot(o.dot[0] - x, o.dot[1] - y) < 14); if (dot) return dot;
      const L = levelOf(), u = (x - V.x) / V.k, v = (y - V.y) / V.k;
      return on.find(o => o.land.all[0] <= u && o.land.all[2] >= u && o.land.all[1] <= v && o.land.all[3] >= v && pen.isPointInPath(L.each[o.land.n], u, v)) || null;
    };
    const rowOf = p => d.lists[near].rows.find(r => r.p === p);
    const people = o => d.lists[near].rows.filter(r => r.p.c === o.n);
    const info = p => {
      const r = rowOf(p), rows = [];
      if (r) { rows.push(['on ' + d.lists[near].long, 'No. ' + rankText(r)]); if (r.points !== null) rows.push(['ranking points', TV.num(r.points)]); }
      return { title: p.name, flag: d.countries[p.c].ioc, rows, note: 'Born in ' + p.place + (r && r.guess ? '. Rank and points are estimated' : '') };
    };
    const landInfo = (o, most = 8) => {
      const all = people(o), rows = all.slice(0, most).map(r => [r.p.name, rankText(r) + '.']);
      return { title: `${o.name}: ${all.length} ${all.length === 1 ? 'player' : 'players'}`, flag: o.ioc, rows, note: all.length > most ? `and ${all.length - most} more` : '' };
    };
    const spot = e => { const r = stage.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
    let mx = 0, my = 0;
    top.addEventListener('pointermove', e => {
      if (e.clientX !== mx || e.clientY !== my) { mx = e.clientX; my = e.clientY; moved = performance.now(); }
      if (e.pointerType === 'touch' || e.buttons || !d || !card.hidden) return;
      const [x, y] = spot(e), p = spotAt(x, y, 4)[0] || null, o = p ? null : landAt(x, y);
      if (p !== hover || o !== hoverLand) { hover = p; hoverLand = o; want(); }
      stage.classList.toggle('over', !!(p || o));
      if (p) TV.tip.show(e, info(p)); else if (o) TV.tip.show(e, landInfo(o)); else TV.tip.hide();
    });
    top.addEventListener('pointerleave', e => { if (e.pointerType === 'touch' || !card.hidden) return; hover = hoverLand = null; TV.tip.hide(); want(); });
    top.addEventListener('click', e => {
      if (!d) return;
      const touch = e.pointerType === 'touch', [x, y] = spot(e), all = spotAt(x, y, touch ? 12 : 4), o = all.length ? null : landAt(x, y);
      if (!touch && all.length) { const to = '/player/' + all[0].id; TV.tip.hide(); if (e.ctrlKey || e.metaKey) window.open(to, '_blank', 'noopener'); else TV.go(to); return; }
      if (all.length) open([x, y], all.length === 1 ? null : `${all.length} players here`, all.map(rowOf).filter(Boolean), all.length === 1);
      else if (o) { TV.tip.hide(); open([x, y], landInfo(o).title, people(o), false, o); } else shut();
    });

    /* A small list with links: for taps, and for the players of a country. */
    function open(at, title, rows, one, land) {
      card.replaceChildren(); if (!rows.length) return shut();
      const close = make('button', 'map-close', card, '×'); close.type = 'button'; close.setAttribute('aria-label', 'Close'); close.onclick = shut;
      if (title) { const h = make('strong', 'map-card-title', card); if (land) { const i = new Image(20, 20); i.src = TV.flag(land.ioc); i.alt = ''; h.append(i); } h.append(title); }
      const ol = make('ul', '', card);
      rows.forEach(r => {
        const li = make('li', '', ol), i = new Image(20, 20); i.src = TV.flag(d.countries[r.p.c].ioc); i.alt = '';
        if (land) li.append(TV.el('b', '', rankText(r) + '.')); else li.append(i);
        li.append(TV.link('/player/' + r.p.id, r.p.name));
        if (!land) li.append(TV.el('span', '', `No. ${rankText(r)}${r.points === null ? '' : `, ${TV.num(r.points)} points`}${r.guess ? ', estimated' : ''}`));
        if (one) li.append(TV.el('span', '', 'Born in ' + r.p.place));
      });
      if (land) card.append(TV.link(`/players?tour=${d.tour}&country=${land.ioc}`, 'More players of this country', 'map-card-more'));
      card.setAttribute('aria-label', title || rows[0].p.name); card.hidden = false; hover = one ? rows[0].p : null; hoverLand = land || null;
      if (!narrow) {
        const w = card.offsetWidth, h = card.offsetHeight; card.style.left = clamp(at[0] + 16 + w > W ? at[0] - 16 - w : at[0] + 16, 8, Math.max(8, W - w - 8)) + 'px'; card.style.top = clamp(at[1] - h / 2, 8, Math.max(8, H - h - 8)) + 'px';
      } else card.style.left = card.style.top = '';
      cardAt = near; want();
    }
    function shut() { if (card.hidden) return; card.hidden = true; cardAt = null; hover = hoverLand = null; want(); }

    /* -- words around the map -- */
    function words() {
      const l = d.lists[near], men = d.tour === 'M', known = l.rows.filter(r => r.p.x !== null).length;
      year.textContent = l.year; day.textContent = l.day;
      const more = l.late ? 'Estimated from match results' : '';
      if (late.textContent !== more) { late.textContent = more; size(true); }
      stage.setAttribute('aria-label', `Map of ${men ? "the men's" : "the women's"} Top 100 on ${l.long}. Arrow keys move it, plus and minus zoom. Show the list below it to read the same players as a table.`);
      const text = [];
      if (mode === 'place') {
        text.push(`${known === l.rows.length ? 'All' : `${known} of the`} ${l.rows.length} birthplaces are known.`);
        text.push(!l.points ? 'This list has no points, so the size follows the rank.' : l.old ? 'The larger the circle, the more ranking points. Points before 2009 count double, because the tour then doubled its scale.' : 'The larger the circle, the more ranking points.');
      } else {
        const gone = d.countries.filter(o => !o.shape && o.series[near]);
        text.push(gone.length ? `Not on the map: ${gone.map(o => `${o.series[near]} ${o.series[near] === 1 ? 'player' : 'players'} of ${o.name}`).join(', ')}, because ${gone.length === 1 ? 'that country no longer exists' : 'those countries no longer exist'}.` : 'Every player of this list is on the map.');
        text.push('Each player counts for the last country they played for, in all years.');
        if (!d.places) text.push('Birthplaces are known for men only.');
      }
      note.textContent = text.join(' ');
      if (!list.hidden) names();
    }
    function names() {
      const l = d.lists[near], t = TV.el('table', 'data'), head = make('tr', '', make('thead', '', t)), body = make('tbody', '', t);
      [['num', 'Rank'], ['', 'Player'], ['num map-extra', 'Points'], ['map-of-country', 'Country'], ...(d.places ? [['map-of-place', 'Birthplace']] : [])].forEach(([cls, x]) => { make('th', cls, head, x).scope = 'col'; });
      l.rows.forEach((r, n) => {
        const tr = make('tr', n < 10 ? '' : 'rest', body), o = d.countries[r.p.c]; make('td', 'num', tr, rankText(r));
        const who = make('td', '', tr), i = new Image(20, 20); i.src = TV.flag(o.ioc); i.alt = ''; i.className = 'flag'; i.loading = 'lazy'; who.append(i, TV.link('/player/' + r.p.id, r.p.name));
        make('td', 'num map-extra', tr, r.points === null ? '–' : TV.num(r.points)); make('td', 'map-of-country', tr, o.name); if (d.places) make('td', 'map-of-place', tr, r.p.place || 'Not known');
      });
      table.replaceChildren(t); about.textContent = l.late ? `Estimated from match results, ${l.long}. ~ means about.` : `Official list of ${l.long}.`;
    }
    more.onclick = () => { list.hidden = !list.hidden; more.setAttribute('aria-expanded', String(!list.hidden)); more.textContent = list.hidden ? 'Show the list' : 'Hide the list'; if (!list.hidden && d) names(); };
    function legend() {
      const kind = mode + (mode === 'place' ? Math.round(R()) : '') + TV.session(); if (legend.was === kind || !d) return; legend.was = kind;
      if (mode === 'country') {
        key.replaceChildren(TV.el('span', 'map-key-name', 'Players'), ...COUNTS.map((n, i) => { const s = TV.el('span', 'map-step', i === COUNTS.length - 1 ? n + '+' : String(n)); s.style.background = `var(--q${i + 1})`; s.style.color = C.dark[i] ? '#000000' : '#ffffff'; return s; }));
      } else {
        const big = R();
        key.replaceChildren(TV.el('span', 'map-key-name', 'Rank'), ...[1, 5, 10, 25, 50, 100].map(r => { const s = TV.el('span', 'map-dot'), i = TV.el('i'), q = 2 * big * Math.sqrt(usual(r) / 12000); i.style.width = i.style.height = q + 'px'; i.style.background = C.rank[r - 1]; s.append(i, String(r)); return s; }));
      }
    }

    /* -- time -- */
    const marks = () => { const first = new Map(); d.lists.forEach((l, i) => { if (!first.has(l.year)) first.set(l.year, i); }); return [...first].filter(([y]) => !narrow || y % 10 === 0).map(([y, i]) => [i, y % (narrow ? 10 : 5) === 0 && i <= d.last - 2 ? String(y) : '']); };
    function rest() {       // stop on a real list, not between two
      const from = tl.t, to = Math.round(from), start = performance.now(); if (from === to) return;
      if (quick()) return tl.set(to);
      const go = at => { const f = Math.min(1, (at - start) / 200); snap = 0; if (tl.playing || tl.el.querySelector('.held')) return; tl.set(f === 1 ? to : mix2(from, to, 1 - (1 - f) * (1 - f))); if (f < 1) snap = requestAnimationFrame(go); };
      snap = requestAnimationFrame(go);
    }
    let ran = false;
    function onTime(t, playing) {
      T = t; const n = Math.round(t); if (!playing && ran) placeOld = true;
      if (n !== near) { near = n; placeOld = true; words(); if (cardAt !== null && cardAt !== n) shut(); if (hover || hoverLand) { TV.tip.hide(); hover = hoverLand = null; } }
      if (ran && !playing && !snap) setTimeout(() => { if (!snap && !tl.playing && !tl.el.querySelector('.held')) rest(); });
      ran = playing; now.t = t; now.tell(); want(); keep();
    }
    function setMode() {
      const to = d && d.places && el.dataset.view !== 'country' ? 'place' : 'country';
      if (to === mode && setMode.done) return; mode = to; if (!setMode.done) mix = to === 'country' ? 1 : 0; setMode.done = true;
      placeOld = landOld = true; hover = hoverLand = null; shut(); words(); legend(); want(); keep();
    }
    /* The address holds the tour, the view, the region and the date, so a map can be shared and the Back button returns to it.
       The link named by data-list leads to the whole list of the same date. */
    let later = 0, leads = '';
    function address() {
      clearTimeout(later); later = 0; if (!d || !location.pathname.startsWith('/geotennis')) return;
      const q = new URLSearchParams();
      if (d.tour !== 'M') q.set('tour', d.tour);
      if (d.places && mode === 'country') q.set('view', mode);
      if (part) q.set('region', REGIONS[part][0]);
      if (near !== d.last) q.set('date', d.lists[near].date);
      const to = location.pathname + (String(q) && '?' + q); if (to !== location.pathname + location.search) TV.note(to);
      const on = new URLSearchParams(); if (d.tour !== 'M') on.set('tour', d.tour); if (near !== d.last) on.set('week', d.lists[near].date);
      const href = '/dynamics' + (String(on) && '?' + on) + '#top100'; if (href !== leads) window.dash_clientside.set_props(el.dataset.list, { href: leads = href });
    }
    function keep() { if (!later && !(tl && tl.playing)) later = setTimeout(address, 300); }
    const eyes = new MutationObserver(() => { if (d) setMode(); }); eyes.observe(el, { attributes: true, attributeFilter: ['data-view'] });
    const sight = new IntersectionObserver(all => { const x = all.at(-1); seen = x.isIntersecting; if (seen) { idle = true; want(); } }); sight.observe(stage);
    now.fns.add(want); document.addEventListener('pointerdown', outside); function outside(e) { address(); if (!card.hidden && !stage.contains(e.target)) shut(); }

    /* -- size -- */
    /* names stay clear of the date and the buttons */
    function corner() {
      corners.length = 0; corners.push(spotOf(date, 6), spotOf(zoomer, 6), spotOf(regions, 4)); placeOld = true;
    }
    function size(again) {
      const w = stage.clientWidth, h = stage.clientHeight; if (!w || w === W && h === H && again !== true) return;
      if (w === W && h === H) return corner();
      const old = W ? { x: (W / 2 - V.x) / V.k, y: (H / 2 - V.y) / V.k, k: V.k / kE } : null, was = narrow;
      plates.clear(); W = w; H = h; narrow = w < NARROW; dpr = Math.min(2, window.devicePixelRatio || 1);
      for (const x of [land, top]) { x.width = Math.round(w * dpr); x.height = Math.round(h * dpr); }
      kE = fit(0).k; const all = fit(1).k;
      zoom.scaleExtent([all * .8, 60000]).translateExtent([[-.06, Y(84)], [1.06, Y(-62)]]);
      if (!old || here >= 0) box.interrupt().call(zoom.transform, fit(Math.max(0, here)));
      else { const k = old.k * kE; box.interrupt().call(zoom.transform, d3.zoomIdentity.translate(W / 2 - old.x * k, H / 2 - old.y * k).scale(k)); }
      corner();
      if (d && was !== narrow && tl && !tl.playing) tl.reset({ marks: marks() }, tl.t);
      landOld = placeOld = true; legend(); want();
    }

    const api = {
      /* bring a country into view */
      country(o) {
        if (!o.land) return; const [x0, y0, x1, y1] = o.land.box, k = Math.min(W * .62 / (x1 - x0), H * .62 / (y1 - y0), kE * 2.6);
        here = -1; showRegion(); fly(d3.zoomIdentity.translate(W / 2 - k * (x0 + x1) / 2, H / 2 - k * (y0 + y1) / 2).scale(k));
        stage.scrollIntoView({ block: 'nearest', behavior: quick() ? 'auto' : 'smooth' });
      },
      /* move the timeline to a list */
      list(i) {
        if (tl.playing) tl.pause(); cancelAnimationFrame(snap); if (quick()) return tl.set(i);
        const from = tl.t, start = performance.now(), run = at => { const f = Math.min(1, (at - start) / 700); if (tl.playing || tl.el.querySelector('.held')) { snap = 0; return; } snap = f < 1 ? requestAnimationFrame(run) : 0; tl.set(mix2(from, i, d3.easeCubicInOut(f))); };
        snap = requestAnimationFrame(run);
      },
      info: landInfo,
    };

    colours(); showRegion(); size();
    Promise.all([document.fonts.load(`600 14px "Source Sans 3"`), document.fonts.load('850 60px Archivo')]).then(() => {
      widths.clear(); plates.clear(); if (here >= 0) box.interrupt().call(zoom.transform, fit(here)); corner(); want();
    }, () => {});
    shapes().then(w => { if (d) join(); landOld = true; want(); return w; }, () => { note.textContent = 'The outlines of the countries could not load.'; });
    const join = () => d.countries.forEach(o => { o.land = world.by.get(o.shape) || null; });

    return {
      update(raw) {
        const going = tl && tl.playing; if (tl) tl.pause(); cancelAnimationFrame(snap); snap = 0;
        const newest = d && near === d.last, before = d ? d.lists[near].date : el.dataset.date; d = prepare(raw); settings.clear(); live.clear(); d.players.forEach(p => { p.a = p.r = p.la = 0; p.named = false; }); now.data = d; now.focus = null; now.map = api;
        d.countries.forEach(o => { o.v = o.dim = undefined; o.dot = null; }); fits.clear(); if (world) join();
        let to = d.last;
        const far = l => Math.abs(new Date(l.date) - new Date(before));
        if (!newest && before && before < d.lists[d.last].date) to = d.lists.reduce((best, l, i) => far(l) < far(d.lists[best]) ? i : best, 0);        // the nearest: the other tour has other days
        near = -1; ran = false;
        const more = { frames: d.lists.length, marks: marks(), label: t => d.lists[Math.round(t)].long };
        if (!tl) { tl = TV.timeline(foot, { ...more, pace: 2.5, span: 4, key: 'map', name: 'Date of the ranking', onTime }); foot.prepend(tl.el); tl.el.querySelector('.tv-rail').addEventListener('pointerup', () => { if (!tl.playing) rest(); }); tl.set(to); }
        else tl.reset(more, to);
        setMode(); placeOld = landOld = true; legend.was = null; legend(); want();
        if (going && to < d.last) tl.play();        // the other tour goes on from the same date
      },
      resize: size,
      session() { colours(); legend.was = null; legend(); landOld = placeOld = true; want(); },
      print() {
        el.style.setProperty('--paper', TV.shrink(W)); stage.style.setProperty('--broad', W + 'px'); stage.style.setProperty('--high', H + 'px'); landOld = placeOld = true; want();       // the whole map shrinks to a sheet
        const flat = document.createElement('canvas'), f = flat.getContext('2d'); flat.width = land.width; flat.height = land.height; f.drawImage(land, 0, 0); f.drawImage(top, 0, 0);
        land.width = flat.width; g.drawImage(flat, 0, 0); landOld = true;       // one picture: browsers print an upper canvas on white, which hides the land
      },
      destroy() { cancelAnimationFrame(raf); cancelAnimationFrame(snap); clearTimeout(say.off); clearTimeout(later); if (tl) tl.destroy(); eyes.disconnect(); sight.disconnect(); now.fns.delete(want); box.interrupt(); document.removeEventListener('pointerdown', outside); if (now.map === api) { now.map = now.data = null; } },
    };
  });

  /* ---- countries with most players, at the date of the map ---- */
  TV.chart('map-bars', el => {
    const FEW = 10, list = TV.el('ol', 'map-bars cut'), more = TV.el('button', 'plain show-all', 'Show all countries'); more.type = 'button'; more.setAttribute('aria-expanded', 'false'); el.append(list, more);      // 10-core.js turns the class and the words of the button
    let ROW = 37, top = FEW, rows = new Map(), d = null, W = 0, who = 150, raf = 0, last = 0, idle = true, seen = false, age = 0;
    function row(o) {
      const li = TV.el('li'), b = TV.el('button', 'map-bars-who'), i = new Image(22, 22), track = TV.el('div', 'map-bars-track'), end = TV.el('div', 'map-bars-end'), n = TV.el('b', 'map-bars-n');
      i.src = TV.flag(o.ioc); i.alt = ''; b.type = 'button'; b.append(i, TV.el('span', '', o.name)); b.setAttribute('aria-label', o.shape ? `Show ${o.name} on the map` : `${o.name}, not on the map`); b.onclick = () => now.map && now.map.country(o);
      end.append(TV.el('div', 'map-bars-bar'), n); track.append(end); li.append(b, track); list.append(li);
      li.addEventListener('pointermove', e => { if (e.pointerType === 'touch' || !now.map) return; now.focus = o.n; now.tell(); TV.tip.show(e, now.map.info(o, 10)); });
      li.addEventListener('pointerleave', () => { TV.tip.hide(); if (now.focus === o.n) { now.focus = null; now.tell(); } });
      return { o, li, end, n, y: ROW * top, w: 0, a: 0, was: {} };
    }
    more.onclick = () => { top = top === FEW ? most() : FEW; measure(); idle = true; want(); };
    const most = () => Math.max(...d.lists.map((_, i) => d.countries.filter(o => o.series[i]).length));       // on any date, so the page does not grow and shrink while time runs
    function measure() { W = el.clientWidth; ROW = innerWidth > NARROW ? 37 : 40; list.style.height = ROW * top + 'px'; if (d) { pen.font = `500 ${W < 480 ? 15 : 16}px "Source Sans 3", sans-serif`; who = Math.min(W * .44, 44 + Math.max(...d.countries.filter(o => o.sum > 40).map(o => pen.measureText(o.name).width))); } list.style.setProperty('--who', Math.round(who) + 'px'); }
    function draw(at) {
      raf = 0; if (!d) return; const still = calm.matches || TV.printing, dt = idle ? 1 / 60 : Math.min(.05, (at - last) / 1000), f = still ? 1 : 1 - Math.exp(-dt / ((age += dt) > 1 ? .1 : .22)); last = at;
      const t = still ? Math.round(now.t) : now.t, near = Math.round(t), best = d.countries.map(o => [o, between(o.series, t)]).filter(x => x[1] > 0).sort((a, b) => b[1] - a[1] || b[0].sum - a[0].sum).slice(0, top);
      const widest = best.length ? best[0][1] : 1, room = W - who - 6; let busy = false;
      const chase = (r, k, to, e) => { const gap = to - r[k]; if (Math.abs(gap) > e) { r[k] += gap * f; busy = true; } else r[k] = to; };
      rows.forEach(r => { r.on = false; });
      best.forEach(([o, v], i) => { let r = rows.get(o.n); if (!r) { r = row(o); r.y = Math.min(i + 1, top) * ROW; rows.set(o.n, r); } r.on = true; r.to = i * ROW; r.v = v; });
      rows.forEach((r, n) => {
        chase(r, 'y', r.on ? r.to : ROW * top, .3); chase(r, 'a', r.on ? 1 : 0, .01); chase(r, 'w', r.on ? Math.max(3, room * r.v / widest) : 0, .4);
        if (!r.on && r.a < .02) { r.li.remove(); rows.delete(n); return; }
        const put = (k, v, write) => { if (r.was[k] !== v) write(r.was[k] = v); };        // touch only what changes
        put('n', String(Math.max(r.on ? 1 : 0, Math.round(r.o.series[near]))), v => { r.n.textContent = v; });
        put('y', `translate3d(0, ${r.y.toFixed(1)}px, 0)`, v => { r.li.style.transform = v; }); put('a', r.a.toFixed(2), v => { r.li.style.opacity = v; });
        put('w', `translate3d(${r.w.toFixed(1)}px, 0, 0)`, v => { r.end.style.transform = v; }); put('out', r.w < 44, v => r.n.classList.toggle('out', v));
      });
      if (!busy) {        // reading order, once nothing moves and nobody is using the list
        const order = best.map(([o]) => rows.get(o.n).li);
        if (order.some((li, i) => list.children[i] !== li) && !list.matches(':hover, :focus-within')) list.append(...order);
      }
      idle = !busy; if (busy) want();
    }
    const want = () => { if (TV.printing) draw(performance.now()); else if (!raf && (seen || !rows.size)) raf = requestAnimationFrame(draw); };       // the rows are there at once, for the keyboard; they grow when seen
    const follow = () => { if (now.data !== d) { d = now.data; if (d) { if (top !== FEW) top = most(); list.replaceChildren(); rows = new Map(); idle = true; measure(); } } want(); };
    const eye = new IntersectionObserver(all => { const x = all.at(-1); seen = x.isIntersecting; want(); }, { threshold: .1 }); eye.observe(el);
    now.fns.add(follow); measure();
    document.fonts.load('500 16px "Source Sans 3"').then(() => { measure(); want(); }, () => {});
    return { update: follow, resize() { measure(); want(); }, print: want, destroy() { now.fns.delete(follow); cancelAnimationFrame(raf); eye.disconnect(); } };
  });

  /* ---- the leading countries over time: the hundred places, shared out ---- */
  TV.chart('map-trend', el => {
    const key = TV.el('div', 'map-trend-key'), box = TV.el('div', 'map-trend-box'); el.append(key, box);
    const svg = d3.select(box).append('svg').attr('role', 'img'), bands = svg.append('g'), grid = svg.append('g').attr('class', 'map-grid'), names = svg.append('g').attr('class', 'map-names'), over = svg.append('rect').attr('fill', 'transparent').style('cursor', 'pointer');
    const rule = TV.el('div', 'map-rule'); box.append(rule);
    const H = 360;
    let d = null, lead = [], W = 0, x = null, y = null, days = null, raf = 0, values = [], shift = '', seen = false;
    function build() {
      const pad = { l: 34, r: 6, t: 8, b: 28 }, by = d.countries.slice().sort((a, b) => b.sum - a.sum), rest = { name: 'All others', n: -1, series: new Float32Array(d.lists.length) };
      by.slice(8).forEach(o => o.series.forEach((v, i) => { rest.series[i] += v; }));
      lead = [...by.slice(0, 8), rest]; days = d.lists.map(l => new Date(l.date + 'T12:00:00'));
      const colour = i => i < 8 ? `var(--map-band-${i + 1})` : 'var(--map-rest)';
      x = d3.scaleTime([days[0], days[d.last]], [pad.l, W - pad.r]); y = d3.scaleLinear([0, 100], [H - pad.b, pad.t]);
      /* the shape is the mean of the lists half a year around each date; early lists do not always have a hundred names, so it is scaled to a hundred */
      const share = lead.map(() => new Float32Array(days.length));
      days.forEach((_, i) => { const from = Math.max(0, i - 2), to = Math.min(d.last, i + 2); let all = 0; lead.forEach((o, k) => { for (let j = from; j <= to; j++) share[k][i] += o.series[j]; all += share[k][i]; }); share.forEach(q => { q[i] *= 100 / all; }); });
      svg.attr('viewBox', `0 0 ${W} ${H}`).attr('width', W).attr('height', H).attr('aria-label', `How the Top 100 divides between ${lead.map(o => o.name).join(', ')} since ${d.lists[0].year}`);
      const at = lead.map(() => new Float32Array(days.length)); days.forEach((_, i) => { let sum = 0; lead.forEach((o, k) => { at[k][i] = sum; sum += share[k][i]; }); });
      const area = d3.area().x((_, i) => x(days[i])).curve(d3.curveMonotoneX);
      bands.selectAll('path').data(lead).join('path').attr('d', (o, k) => area.y0((_, i) => y(at[k][i])).y1((_, i) => y(at[k][i] + share[k][i]))(days)).style('fill', (_, i) => colour(i));
      grid.selectAll('*').remove();
      [0, 25, 50, 75, 100].forEach(v => { grid.append('line').attr('x1', pad.l).attr('x2', W - pad.r).attr('y1', y(v)).attr('y2', y(v)); grid.append('text').attr('x', pad.l - 8).attr('y', y(v)).attr('dy', '.35em').attr('text-anchor', 'end').text(v); });
      const every = W < 560 ? 10 : 5; d3.timeYear.every(every).range(days[0], days[d.last]).forEach(v => { if (x(v) < W - 20) grid.append('text').attr('x', x(v)).attr('y', H - 6).attr('text-anchor', 'middle').text(v.getFullYear()); });
      /* each name goes where its band is thickest and wide enough to hold it */
      pen.font = '700 15px "Source Sans 3", sans-serif'; names.selectAll('*').remove();
      lead.forEach((o, k) => {
        const w = pen.measureText(o.name).width / 2 + 8; let best = 0, where = 0;
        days.forEach((q, i) => {
          const mid = x(q); if (mid - w < pad.l || mid + w > W - pad.r) return; let low = -1e9, high = 1e9;       // the free strip under and over the name
          for (let j = i; j >= 0 && x(days[j]) > mid - w; j--) { low = Math.max(low, at[k][j]); high = Math.min(high, at[k][j] + share[k][j]); }
          for (let j = i; j < days.length && x(days[j]) < mid + w; j++) { low = Math.max(low, at[k][j]); high = Math.min(high, at[k][j] + share[k][j]); }
          if (high - low > best) { best = high - low; where = [mid, y((low + high) / 2)]; }
        });
        if (where && y(0) - y(best) > 17) names.append('text').style('stroke', k < 8 ? `var(--map-band-${k + 1})` : 'var(--map-rest)').attr('x', where[0]).attr('y', where[1]).attr('dy', '.35em').attr('text-anchor', 'middle').classed('rest', k === 8).text(o.name);
      });
      over.attr('x', pad.l).attr('y', 0).attr('width', Math.max(0, W - pad.l - pad.r)).attr('height', H - pad.b); rule.style.top = pad.t + 'px'; rule.style.height = H - pad.b - pad.t + 'px';
      values = lead.map((o, i) => { const b = TV.el('span'), k = TV.el('i'), n = TV.el('b'); k.style.background = colour(i); b.append(k, TV.el('span', '', o.name), n); b.onpointerenter = () => light(o); b.onpointerleave = () => light(null); return { n, was: '' }; });
      key.replaceChildren(...values.map(v => v.n.parentNode)); light(null); shift = ''; draw();
    }
    const light = o => bands.selectAll('path').classed('dim', q => o && q !== o);
    function draw() {
      raf = 0; if (!d || !x) return; const i = Math.floor(now.t), f = now.t - i, near = Math.round(now.t), at = `translate3d(${(f ? mix2(x(days[i]), x(days[i + 1]), f) : x(days[i])).toFixed(1)}px, 0, 0)`;
      if (at !== shift) rule.style.transform = shift = at;
      lead.forEach((o, k) => { const n = String(o.series[near]); if (values[k].was !== n) values[k].n.textContent = values[k].was = n; });
    }
    const want = () => { if (TV.printing) draw(); else if (!raf && seen) raf = requestAnimationFrame(draw); };
    const eye = new IntersectionObserver(all => { seen = all.at(-1).isIntersecting; want(); }); eye.observe(el);
    const size = force => { const w = box.clientWidth; if (!d || !w || !force && w === W) return; W = w; build(); };
    const follow = () => { if (now.data !== d) { d = now.data; size(true); } else want(); };
    const nearest = e => clamp(d3.bisectCenter(days, x.invert(d3.pointer(e, svg.node())[0])), 0, d.last);
    over.on('pointermove', e => {
      const i = nearest(e); TV.tip.show(e, { title: d.lists[i].long, rows: lead.map((o, k) => [o.name, String(o.series[i]), k < 8 ? `var(--map-band-${k + 1})` : 'var(--map-rest)']).reverse(), note: e.pointerType === 'touch' ? '' : 'Click to move the map to this date' });
    }).on('pointerleave', TV.tip.hide).on('click', e => { if (now.map) now.map.list(nearest(e)); });
    now.fns.add(follow); document.fonts.load('700 15px "Source Sans 3"').then(() => { if (x) build(); }, () => {});
    return { update: follow, resize: () => size(), destroy() { now.fns.delete(follow); cancelAnimationFrame(raf); eye.disconnect(); } };
  });
})();
