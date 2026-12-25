/* The Grand Slam network: four Slams, their champions, and a line for every pair, as thick as the titles won there.
   A small force layout of its own keeps champions between the Slams they won. At rest it is quiet: thin lines that grow faint on their way, names only for the greatest, and one row below;
   the pointer lights the lines, and the timeline comes when the years are played. The network is one canvas: discs and names are
   drawn once as small pictures and then only moved, which keeps the motion smooth on slow machines.
   The panel is HTML and lists every champion, so everything can also be reached with a keyboard and a screen reader. It is closed at first,
   and the network steps aside when it opens. data-clear on the element names other parts of the page that stand on the stage: champions keep away from them.
   The tour, the period and the chosen champion or Slam are in the address: ?tour=W&era=all&who=<player id, or ao, rg, wc, us>.
   Data: tennisvis/charts/network.py. */
(function () {
  'use strict';
  const TV = window.TV;
  const SLAMS = [['Australian Open', 'ao', 'australianopen.png'], ['Roland Garros', 'rg', 'rolandgarros.jpg'], ['Wimbledon', 'wc', 'wimbledon.jpg'], ['US Open', 'us', 'usopen.png']];
  const WIDE = [[.55, .81], [.155, .53], [.45, .19], [.845, .47]], TALL = [[.54, .845], [.165, .53], [.46, .15], [.835, .47]], PHONE = [[.54, .845], [.19, .53], [.46, .15], [.81, .47]];
  const NARROW = 760;       // beside the list, a stage of this width has no room for words in its lower corner
  const GREAT = 20, MOST = 24, TICK = 1000 / 60, YEAR = 1.2;      // seconds for one year at 1x
  const SPOTS = [[1, 0], [-1, 0], [0, 1], [0, -1], [.78, .62], [-.78, .62], [.78, -.62], [-.78, -.62], [.93, .36], [-.93, .36], [.93, -.36], [-.93, -.36]];
  const ZOOM = { rg: 1.075, wc: 1.06 };      // the white corners of these two files stay outside the circle
  const ROW = 44;
  const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
  const plural = (n, one) => `${TV.num(n)} ${one}${n === 1 ? '' : 's'}`;
  const pen = document.createElement('canvas').getContext('2d');

  TV.chart('network', el => {
    /* ---- parts ---- */
    const stage = TV.el('div', 'net-stage'), foot = TV.el('div', 'net-foot'), time = TV.el('div', 'net-time'), under = TV.el('div', 'net-under');
    const year = TV.el('div', 'net-year'), canvas = TV.el('canvas'), said = TV.el('div', 'net-said'), side = TV.el('section', 'net-side'), panel = TV.el('div', 'net-panel'), way = TV.el('div', 'net-way');
    const opener = TV.el('button', 'net-open'), shut = TV.el('button', 'net-shut', '×'), words = TV.el('span', 'net-words', 'Play the years'), rest = TV.el('button', 'net-rest', '×');
    const ctx = canvas.getContext('2d');
    canvas.setAttribute('aria-hidden', 'true'); year.setAttribute('aria-hidden', 'true'); said.setAttribute('aria-live', 'polite');
    stage.tabIndex = 0; stage.setAttribute('role', 'application'); stage.setAttribute('aria-label', 'Network of champions. Arrow keys move from champion to champion, Enter shows the titles, Escape goes back.');
    const hubs = SLAMS.map(([name, code, logo], i) => {
      const image = new Image(); image.src = '/assets/slams/' + logo; image.onload = () => { hubs[i].face = null; if (begun) draw(1, 0, settled); };
      return { hub: true, i, name, code, image, x: 0, y: 0, px: 0, py: 0, sx: 0, sy: 0, vx: 0, vy: 0, r: 30, n: 0, lit: 1 };
    });
    opener.type = shut.type = rest.type = 'button'; rest.title = 'Back to all years'; rest.setAttribute('aria-label', rest.title); words.setAttribute('aria-hidden', 'true'); side.id = 'net-side'; side.inert = true; side.setAttribute('aria-label', 'Champions'); shut.setAttribute('aria-label', 'Close');
    opener.setAttribute('aria-controls', side.id); opener.setAttribute('aria-expanded', 'false');
    stage.append(year, canvas, said); side.append(shut, panel, way); under.append(words, opener); foot.append(time, under); el.append(stage, side, foot);

    /* ---- state ---- */
    let W = 0, H = 0, S = 1, dpr = 1, data, wins = [], cursor = 0, tl, colours = {}, step = 0;
    let dated = false, boxes = [], aside = 0, beside = 0, crowd = 1;       // dots shrink a little when there are many
    let alpha = 0, warm = 0, cool = .03, drag = .6, raf = 0, then = 0, owed = 0, count = 0, begun = false, seen = false, settled = false, hungry = false;
    let over = null, chosen = null, current = null, held = null, down = null, playing = false, panelAt = 0, panelWait = 0, open = false;
    const people = new Map(); let live = [];
    const packed = (n = live.length) => clamp(Math.sqrt((W < 600 ? 48 : 66) / Math.max(1, n)), W < 600 ? .66 : .74, 1);
    let known = 11, timed = false, restAt = 0;       // known: this many titles earn a name and a number at rest, so that five or six champions have them. The list and the pointer tell the others
    const fame = () => { const best = live.map(n => n.n).sort((a, b) => b - a)[W < 600 ? 5 : 6] || 0; known = Math.max(4, best + 1); };
    const radius = (n, crowded = crowd) => Math.max(2.3 * clamp(n, 0, 1), 26 * S * crowded * Math.pow(Math.max(0, n) / MOST, .7));       // the greatest carry the picture
    const thick = w => Math.max(.8, S * (.35 + .75 * w));       // of a line, for so many titles
    const focus = () => held || over || current || chosen;

    /* ---- colours: read once for each session, because a canvas cannot use CSS variables ---- */
    function read() {
      const css = getComputedStyle(el), get = k => css.getPropertyValue(k).trim();
      colours = { card: get('--card'), ink: get('--ink'), link: get('--net-link'), alpha: +get('--net-link-alpha'), dot: get('--net-dot'), rim: get('--net-rim'), great: get('--net-great'), onDot: get('--net-on-dot'), onGreat: get('--net-on-great'), slam: SLAMS.map(s => get('--slam-' + s[1])) };
      pen.fillStyle = colours.link; const link = pen.fillStyle, thin = a => link + Math.round(a * 255).toString(16).padStart(2, '0');
      colours.fade = Array.from({ length: 9 }, (_, i) => {
        const t = i / 8, g = ctx.createLinearGradient(0, 0, 1, 0); [[0, thin(.5)], [.2, link], [.45, thin(.5 + t * .15)], [1, thin(.16 + t * .44)]].forEach(([at, c]) => g.addColorStop(at, c)); return g;
      });       // light falls from the Slams: a line grows faint on its way to a champion, the less the more they won
      people.forEach(n => { n.tag = null; });       // names are redrawn in the new colours
    }

    /* ---- forces ---- */
    function posts(aside) {       // where the Slams belong
      const w = W - aside * 1.13, at = W < 600 ? PHONE : w > H * 1.15 ? WIDE : TALL;       // beside the list the discs leave a little air for the champions on the outer side
      return hubs.map((h, i) => {
        const x = at[i][0] * w; let y = at[i][1] * H;
        for (const b of boxes) if (!b.year && x + h.r > b.x0 && x - h.r < b.x1 && y + h.r > b.y0 && y - h.r < b.y1) y = b.below > 0 ? b.y1 + h.r : b.y0 - h.r;
        return [x, y];
      });
    }
    function anchors() { posts(aside).forEach((p, i) => { [hubs[i].ax, hubs[i].ay] = p; }); }
    /* Whoever won one Slam only stands around it on the outer side, in the order of the years: an even fan, in two rows when there are many. */
    const fan = (x, y, i, many, right) => {
      const gap = Math.min(66, 32 + 2.4 * many) * S, r = hubs[i].r, step = Math.min(.44, 3.9 / Math.max(1, many - 1));
      return { many, step, out: Math.atan2(y - H / 2, x - right / 2), rx: Math.min(gap, Math.min(x, right - x) - r - 18), ry: Math.min(gap, Math.min(y, H - y) - r - 18), near: 1 - .45 * clamp((many - 12) / 6, 0, 1) };
    };
    /* Forces alone leave champions on the lines of others, as if they were connected to them. So whoever won several Slams gets a seat: near the middle of their Slams, but off the lines
       of the others, and with their own lines clear of the others. The greatest choose first, then all look again. A few in every tick, so that nobody waits for it; the same every time. */
    const RINGS = [[0, 1], [20, 8], [40, 10], [62, 12], [88, 14], [118, 16], [152, 16]].flatMap(([d, n]) => Array.from({ length: n }, (_, i) => [d, d * Math.cos(i * 6.2832 / n + d), d * Math.sin(i * 6.2832 / n + d)]));
    let todo = [], seated = [], post = [], fanned = [];
    function tidy() {
      const cast = live.filter(n => n.n > 0 && n.per.filter(x => x).length > 1).sort((a, b) => b.n - a.n || a.order - b.order); seated = []; post = posts(open ? beside : 0);
      const crowded = packed(live.filter(n => n.n > 0).length); live.forEach(n => { n.taken = false; }); cast.forEach(n => { n.gr = radius(n.n, crowded); }); todo = [...cast, ...cast, ...cast];
      fanned = post.map((p, i) => fan(p[0], p[1], i, live.filter(n => n.n > 0 && n.per[i] === n.n).length, W - (open ? beside : 0)));
    }
    const beam = (hx, hy, x, y, px, py) => {      // how far a point is from a line that starts at a Slam
      const lx = x - hx, ly = y - hy, dx = px - hx, dy = py - hy, l2 = lx * lx + ly * ly, t = (dx * lx + dy * ly) / l2; return t < 0 || t > 1 ? 1e3 : Math.abs(dx * ly - dy * lx) / Math.sqrt(l2);
    };
    function seat(n) {
      let cx = 0, cy = 0; const own = []; for (let i = 0; i < 4; i++) if (n.per[i]) { cx += post[i][0] * n.per[i] / n.n; cy += post[i][1] * n.per[i] / n.n; own.push([post[i][0], post[i][1], thick(n.per[i]) / 2 + 4 * S, 7 + 3 * n.per[i], i]); }
      const r = n.gr, right = W - (open ? beside : 0), named = n.n >= known; let best = Infinity, bx = cx, by = cy;
      for (const [d, ox, oy] of RINGS) {
        let cost = d * .2; if (cost >= best) break;
        const x = cx + ox * S, y = cy + oy * S; if (x < r + 10 || x > right - r - 10 || y < r + 8 || y > H - r - 8) continue;
        for (const b of boxes) if (!b.year && x > b.x0 - r && x < b.x1 + r && y > b.y0 - r && y < b.y1 + r) cost += 200;
        for (let i = 0; i < 4; i++) {
          const dx = x - post[i][0], dy = y - post[i][1], f = fanned[i], far = Math.hypot(dx, dy) - hubs[i].r - r; if (far < 34 * S) cost += (34 * S - far) * 3;
          if (far < Math.max(f.rx, f.ry) + 14 * S && (dx * Math.cos(f.out) + dy * Math.sin(f.out)) / (far + hubs[i].r + r) > Math.cos(f.step * f.many / 2 + .15)) cost += 70;       // that is the place of its own champions
          for (const o of own) if (o[4] !== i && beam(o[0], o[1], x, y, post[i][0], post[i][1]) < hubs[i].r + 6) cost += 80;       // no line runs behind another Slam
        }
        for (const m of seated) {
          if (m === n) continue; if (cost >= best) break;
          const gap = Math.hypot(x - m.gx, y - m.gy) - r - m.gr, wish = (named && m.n >= known ? 80 : named || m.n >= known ? 40 : 30) * S; if (gap < wish) cost += (wish - gap);
          for (let i = 0; i < 4; i++) if (m.per[i]) { const need = r + thick(m.per[i]) / 2 + 4 * S, by = beam(post[i][0], post[i][1], m.gx, m.gy, x, y); if (by < need) cost += (1.5 - by / need) * (7 + 3 * m.per[i]); }
          for (const o of own) { const need = m.gr + o[2], by = beam(o[0], o[1], x, y, m.gx, m.gy); if (by < need) cost += (1.5 - by / need) * o[3]; }
        }
        if (cost < best) { best = cost; bx = x; by = y; }
      }
      n.gx = bx; n.gy = by; n.offx = bx - cx; n.offy = by - cy; if (!n.taken) { n.taken = true; seated.push(n); }
    }
    /* what stands on the stage: other parts of the page, and the year while the network plays, where it has a place of its own. right, below: the way out */
    function clear() {
      const s = stage.getBoundingClientRect(), tight = open && beside > 0 && W - beside < NARROW; boxes = []; el.classList.toggle('net-tight', tight);
      const add = (e, isYear) => {
        const r = e.getBoundingClientRect(), x0 = r.left - s.left - 14, x1 = r.right - s.left + 14, y0 = r.top - s.top - 10, y1 = r.bottom - s.top + 10, below = y0 + y1 < H ? 1 : -1;
        if (r.width && r.bottom > s.top && r.top < s.bottom && (isYear || !tight || below > 0)) boxes.push({ x0, x1, y0, y1, right: x0 + x1 < W ? 1 : -1, below, year: isYear });
      };
      if (el.dataset.clear) document.querySelectorAll(el.dataset.clear).forEach(e => add(e, false));
      if (W < 600 || tight) add(year, true);
    }
    let room4 = 0, X, Y, R, Q, G, M, AX, AY;      // plain numbers: this runs 60 times a second, also on phones
    function tick() {
      alpha += (warm - alpha) * cool; count++;
      const wish = open ? beside : 0; if (aside !== wish) { aside += (wish - aside) * .07; if (Math.abs(wish - aside) < .5) aside = wish; anchors(); }       // the network makes room for the list
      const a = alpha, right = W - aside, all = [...hubs, ...live], loners = [0, 0, 0, 0];
      for (const n of all) { n.px = n.x; n.py = n.y; }
      crowd += (packed() - crowd) * .04;
      if (todo.length) { alpha = Math.max(alpha, .4); for (let k = 0; k < 3 && todo.length; k++) seat(todo.shift()); }
      for (const n of live) {      // a champion swells like a ball that is hit: a spring with a small bounce
        n.grow = (n.grow + (n.n - n.shown) * .09) * .66; n.shown += n.grow; n.r = radius(n.shown);
        n.slams = 0; for (let i = 0; i < 4; i++) { n.wide[i] += (n.per[i] - n.wide[i]) * .13; if (n.per[i]) { n.slams++; n.only = i; } if (n.flash[i] > .02) n.flash[i] *= .982; else n.flash[i] = 0; }
        if (n.slams === 1) n.nth = loners[n.only]++;
      }
      for (const h of hubs) { h.vx += (h.ax - h.x) * .14 * a; h.vy += (h.ay - h.y) * .14 * a; }
      const fans = hubs.map((h, i) => fan(h.x, h.y, i, loners[i], right));
      const pull = (playing ? .12 : .24) * a;
      for (const n of live) {
        if (n.slams === 1) {        // one Slam only: around its disc, on the outer side
          const h = hubs[n.only], f = fans[n.only], at = f.out + (n.nth - (f.many - 1) / 2) * f.step, near = n.nth % 2 ? f.near : 1;
          n.vx += (h.x + Math.cos(at) * (h.r + (f.rx + n.r) * near) - n.x) * pull; n.vy += (h.y + Math.sin(at) * (h.r + (f.ry + n.r) * near) - n.y) * pull;
        } else if (n.slams) {       // several: between them, nearer to the ones won more often
          let tx = 0, ty = 0; for (let i = 0; i < 4; i++) { tx += hubs[i].x * n.per[i]; ty += hubs[i].y * n.per[i]; }
          n.vx += (tx / n.n + n.offx - n.x) * pull; n.vy += (ty / n.n + n.offy - n.y) * pull; if (playing) { n.offx *= .97; n.offy *= .97; }
        }
        if (n === held) for (let i = 0; i < 4; i++) if (n.per[i]) { const p = .012 * Math.min(4, n.per[i]) * a; hubs[i].vx += (n.x - hubs[i].x) * p; hubs[i].vy += (n.y - hubs[i].y) * p; }
      }
      const N = all.length; if (N > room4) { room4 = N + 40; [X, Y, R, Q, G, M, AX, AY] = Array.from({ length: 8 }, () => new Float64Array(room4)); }
      const big = W < 600 ? 22 : 13, far = 240 * S, far2 = far * far, S2 = S * S * a;
      for (let i = 0; i < N; i++) {
        const n = all[i]; X[i] = n.x; Y[i] = n.y; R[i] = n.r; AX[i] = AY[i] = 0; Q[i] = (18 + 2.4 * n.r) * (playing ? n.slams === 1 ? .25 : 1 : .1);       // while the years play there are no seats yet
        G[i] = i < 4 ? 0 : n.need + (n.n >= 14 ? big : n.n >= known ? 10 : 4 * S);       // room for a name
        M[i] = n === held ? 1e6 : i < 4 ? 900 : n.r * n.r + 4;
      }
      for (let i = 0; i < N; i++) for (let j = Math.max(4, i + 1), x = X[i], y = Y[i]; j < N; j++) {      // everybody keeps a distance
        const dx = X[j] - x, dy = Y[j] - y; let d2 = dx * dx + dy * dy; if (d2 > far2) continue; if (d2 < 120) d2 = 120;
        const push = (i < 4 ? 150 : Q[i] + Q[j]) * S2 / d2; AX[j] += dx * push; AY[j] += dy * push; if (i > 3) { AX[i] -= dx * push; AY[i] -= dy * push; }
      }
      for (let i = 0; i < N; i++) {
        const n = all[i]; if (n === held) { X[i] += (n.hx - n.x) * .4; Y[i] += (n.hy - n.y) * .4; n.vx = n.vy = 0; continue; }
        n.vx = (n.vx + AX[i]) * drag; n.vy = (n.vy + AY[i]) * drag; X[i] += n.vx; Y[i] += n.vy;
      }
      for (let turn = 0; turn < 2; turn++) {
        for (let i = 0; i < N; i++) for (let j = i + 1; j < N; j++) {      // and never touches
          const gap = R[i] + R[j] + (i < 4 ? 13 * S : G[i] + G[j]); let dx = X[j] - X[i], dy = Y[j] - Y[i]; if (dx > gap || dx < -gap || dy > gap || dy < -gap) continue;
          let d = Math.sqrt(dx * dx + dy * dy); if (d >= gap) continue; if (d < .01) { dx = .1; dy = j % 2 ? .1 : -.1; d = .14; }
          const by = (gap - d) / d * .5, f = M[j] / (M[i] + M[j]); X[i] -= dx * by * f; Y[i] -= dy * by * f; X[j] += dx * by * (1 - f); Y[j] += dy * by * (1 - f);
        }
        for (let i = 0; i < N; i++) {
          const m = R[i] + 7; X[i] = clamp(X[i], m, right - m); Y[i] = clamp(Y[i], m, H - m);
          if (i > 3) for (const b of boxes) {     // these corners are taken
            if ((b.year && !dated) || X[i] < b.x0 - R[i] || X[i] > b.x1 + R[i] || Y[i] < b.y0 - R[i] || Y[i] > b.y1 + R[i]) continue;
            const dx = b.right > 0 ? b.x1 + R[i] - X[i] : X[i] - b.x0 + R[i], dy = b.below > 0 ? b.y1 + R[i] - Y[i] : Y[i] - b.y0 + R[i]; if (dx < dy) X[i] += b.right * dx * .06; else Y[i] += b.below * dy * .06;
          }
        }
      }
      for (let i = 0; i < N; i++) { all[i].x = X[i]; all[i].y = Y[i]; }
    }
    const heat = (a, slow) => { if (a) { alpha = Math.max(alpha, a); cool = slow || .03; } settled = false; run(); };

    /* ---- the loop: runs only while something moves and the chart is on screen ---- */
    const run = () => { if (!raf && begun && seen && !document.hidden) { then = performance.now(); raf = requestAnimationFrame(frame); } };
    function frame(now) {
      raf = 0; const dt = Math.min(100, Math.max(0, now - then)); then = now; owed += dt;
      let n = 0; while (owed >= TICK && n < 3) { tick(); owed -= TICK; n++; } if (n === 3) owed = Math.min(owed, TICK);
      const moving = draw(owed / TICK, dt);
      live = live.filter(p => { const gone = p.n === 0 && p.shown < .06; if (gone) leave(p); return !gone; });
      settled = !moving && alpha < .003 && !warm && !playing && !hungry;
      if (settled) { place(); draw(1, 1000, true); } else raf = requestAnimationFrame(frame);
    }

    /* ---- pictures of discs and names, made once at the resolution of the screen ---- */
    const sheet = (w, h) => { const c = document.createElement('canvas'); c.width = Math.ceil(w * dpr); c.height = Math.ceil(h * dpr); const p = c.getContext('2d'); p.scale(dpr, dpr); return [c, p]; };
    const ring = () => W < 600 ? 3.5 : 5;       // around every Slam, in the colour of its lines
    function face(h) {
      const im = h.image; if (!im.complete || !im.naturalWidth) return null;
      const r = h.r - ring(), size = 2 * r, zoom = ZOOM[h.code] || 1, side = Math.min(im.naturalWidth, im.naturalHeight) / zoom; let from = im, sx = (im.naturalWidth - side) / 2, sy = (im.naturalHeight - side) / 2, now = side;
      while (now > size * dpr * 2) {       // halve in steps, or the small letters break up
        const half = Math.max(size * dpr, Math.round(now / 2)), c = document.createElement('canvas'); c.width = c.height = half; const p = c.getContext('2d'); p.imageSmoothingQuality = 'high'; p.drawImage(from, sx, sy, now, now, 0, 0, half, half); from = c; sx = sy = 0; now = half;
      }
      const [c, p] = sheet(size, size); p.beginPath(); p.arc(r, r, r, 0, 7); p.clip(); p.imageSmoothingQuality = 'high'; p.drawImage(from, sx, sy, now, now, 0, 0, size, size); return c;
    }
    function tag(n) {
      const w = n.long + 8, h = high() + 8, [c, p] = sheet(w, h); p.font = font(); p.textBaseline = 'alphabetic'; p.lineJoin = 'round'; p.lineWidth = 4.5;
      p.strokeStyle = colours.card; p.strokeText(n.label, 5, h / 2 + 5); p.fillStyle = colours.ink; p.fillText(n.label, 5, h / 2 + 5); return c;
    }

    /* ---- drawing ---- */
    function lights() {     // who is lit and who is dimmed
      const f = focus(); if (!f) return () => 1;
      if (f.hub) return n => n.per[f.i] ? 1 : 0;
      return n => n === f ? 1 : 0;
    }
    const weight = w => Math.min(1, .46 + .07 * w);       // one title: a hair, many: a band
    const fading = n => colours.fade[n.slams < 2 ? 3 : Math.round(clamp((n.shown - 3) / 11, 0, 1) * 8)];
    const line = (h, n, w) => {      // a strip from the Slam to the champion. It is one unit long and stretched into place, so the fading colours are made only once
      const dx = n.sx - h.sx, dy = n.sy - h.sy, l = Math.sqrt(dx * dx + dy * dy) || 1; ctx.setTransform(dpr * dx, dpr * dy, -dpr * dy / l, dpr * dx / l, dpr * h.sx, dpr * h.sy); ctx.fillRect(0, -w / 2, 1, w);
    };
    function draw(f, dt, still) {
      const k = 1 - Math.exp(-dt / 90), lit = lights(), on = focus(), some = !!on; let moving = false;
      const ease = (from, to) => { const x = from + (to - from) * k; if (Math.abs(to - x) < .004) return to; moving = true; return x; };
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H);
      for (const h of hubs) { h.sx = still ? h.x : h.px + (h.x - h.px) * f; h.sy = still ? h.y : h.py + (h.y - h.py) * f; }
      for (const n of live) {
        n.sx = still ? n.x : n.px + (n.x - n.px) * f; n.sy = still ? n.y : n.py + (n.y - n.py) * f;
        n.lit = ease(n.lit, lit(n)); n.glow = ease(n.glow, some && lit(n) ? 1 : 0); n.red = ease(n.red, n.n >= GREAT ? 1 : 0);
        if (Math.abs(n.n - n.shown) > .01 || Math.abs(n.grow) > .004) moving = true;
      }
      const faint = colours.alpha * Math.max(.6, crowd * crowd);       // the more lines, the fainter
      for (const n of live) for (let i = 0; i < 4; i++) {      // quiet lines first
        if (n.wide[i] < .03) continue; const h = hubs[i], hue = Math.max(Math.min(1, n.flash[i] * 1.7), n.glow * (on && on.hub && on !== h ? 0 : 1));
        n.hue[i] = hue; n.dull[i] = .22 + .78 * (on && on.hub && on !== h ? 1 - n.glow : 1) * n.lit; if (hue > .02) continue;
        ctx.globalAlpha = faint * n.dull[i] * weight(n.wide[i]); ctx.fillStyle = fading(n); line(h, n, thick(n.wide[i]));
      }
      for (const n of live) for (let i = 0; i < 4; i++) {
        const hue = n.hue[i]; if (n.wide[i] < .03 || hue <= .02) continue; const h = hubs[i];
        const w = thick(n.wide[i]) * (1 + .3 * hue) + .8 * hue;
        ctx.globalAlpha = faint * (1 - hue) * n.dull[i] * weight(n.wide[i]); ctx.fillStyle = fading(n); line(h, n, w);
        ctx.globalAlpha = hue; ctx.fillStyle = colours.slam[i]; line(h, n, w);
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      for (const h of hubs) {
        h.lit = ease(h.lit, !some || on === h || (!on.hub && on.per[h.i]) ? 1 : .35); if (!h.face) h.face = face(h);
        ctx.globalAlpha = 1; ctx.fillStyle = colours.card; ctx.beginPath(); ctx.arc(h.sx, h.sy, h.r + 3, 0, 7); ctx.fill();
        ctx.globalAlpha = h.lit; ctx.fillStyle = colours.slam[h.i]; ctx.beginPath(); ctx.arc(h.sx, h.sy, h.r, 0, 7); ctx.fill();
        if (h.face) { const r = h.r - ring(); ctx.drawImage(h.face, h.sx - r, h.sy - r, 2 * r, 2 * r); }
        if (h === on || h === chosen) { ctx.globalAlpha = 1; ctx.strokeStyle = colours.ink; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(h.sx, h.sy, h.r + 4, 0, 7); ctx.stroke(); }
      }
      ctx.textAlign = 'center'; ctx.textBaseline = 'alphabetic';
      for (const n of live) {
        const r = n.r; if (r < .3) continue; const calm = Math.min(1, .6 + .06 * n.shown), show = .22 + .78 * n.lit * (calm + (1 - calm) * n.glow);
        ctx.globalAlpha = 1; ctx.fillStyle = colours.card; ctx.beginPath(); ctx.arc(n.sx, n.sy, r + clamp(r * .2, 0, 3), 0, 7); ctx.fill();
        ctx.beginPath(); ctx.arc(n.sx, n.sy, r, 0, 7);
        if (n.red < 1) { ctx.globalAlpha = show; ctx.fillStyle = colours.dot; ctx.fill(); if (colours.rim !== 'none') { ctx.strokeStyle = colours.rim; ctx.lineWidth = Math.min(1.5, r * .4); ctx.stroke(); } }
        if (n.red > 0) { ctx.globalAlpha = show * n.red; ctx.fillStyle = colours.great; ctx.fill(); }
        if (n === on || n === chosen) { ctx.globalAlpha = 1; ctx.strokeStyle = colours.ink; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(n.sx, n.sy, r + 4, 0, 7); ctx.stroke(); }
        if (r >= 12.5 && n.n >= known) { const size = Math.max(14, r * .92); ctx.globalAlpha = n.lit; ctx.fillStyle = n.red > .5 ? colours.onGreat : colours.onDot; ctx.font = `800 ${size}px Archivo, sans-serif`; ctx.fillText(n.n, n.sx, n.sy + size * .35); }
      }
      if (count % 5 === 0 || still) place();
      for (const n of live) {
        n.seen = ease(n.seen, n.named ? (some && !lit(n) ? .22 : 1) : 0); if (n.spot < 0 || (n.seen === 0 && !n.named)) continue;
        const g = 1 - Math.exp(-dt / 70), dx = n.tx - n.ox, dy = n.ty - n.oy;
        if (n.fresh || still) { n.ox = n.tx; n.oy = n.ty; n.fresh = false; } else { n.ox += dx * g; n.oy += dy * g; if (Math.abs(dx) + Math.abs(dy) > .4) moving = true; }
        if (!n.tag) n.tag = tag(n);
        let x = n.sx + n.ox - 4, y = n.sy + n.oy - 4; if (still) { x = Math.round(x * dpr) / dpr; y = Math.round(y * dpr) / dpr; }
        ctx.globalAlpha = n.seen; ctx.drawImage(n.tag, x, y, n.tag.width / dpr, n.tag.height / dpr);
      }
      ctx.globalAlpha = 1;
      return moving;
    }

    /* ---- names: the biggest first, each on the side with most room; a name without room waits ---- */
    const high = () => W < 600 ? 17 : 18, font = () => `600 ${W < 600 ? 14 : 15}px "Source Sans 3", sans-serif`;
    const last = name => (/\b(?:Sanchez|del|de|van|von) \S+$/i.exec(name) || [name.split(' ').pop()])[0];
    /* One form for everybody: full names, or last names where the stage is narrow. */
    function measure() { pen.font = font(); people.forEach(n => { n.label = W < 760 ? (n.twin ? n.name[0] + '. ' : '') + last(n.name) : n.name; n.long = Math.ceil(pen.measureText(n.label).width) + 2; n.spot = -1; n.tag = null; n.named = false; n.seen = 0; }); fame(); }
    const cross = (x0, y0, x1, y1, a, b) => {      // how far a line runs through a box
      const ax = a.sx, ay = a.sy, dx = b.sx - ax, dy = b.sy - ay; let t0 = 0, t1 = 1, u, v;
      if ((ax < x0 && b.sx < x0) || (ax > x1 && b.sx > x1) || (ay < y0 && b.sy < y0) || (ay > y1 && b.sy > y1)) return 0;
      if (dx) { u = (x0 - ax) / dx; v = (x1 - ax) / dx; t0 = Math.max(t0, Math.min(u, v)); t1 = Math.min(t1, Math.max(u, v)); }
      if (dy) { u = (y0 - ay) / dy; v = (y1 - ay) / dy; t0 = Math.max(t0, Math.min(u, v)); t1 = Math.min(t1, Math.max(u, v)); }
      return t1 > t0 ? (t1 - t0) * Math.sqrt(dx * dx + dy * dy) : 0;
    };
    function place() {
      const f = focus(), now = performance.now(), tall = high(), taken = boxes.filter(b => !b.year || dated).map(b => [b.x0, b.y0, b.x1, b.y1]), lines = [];
      const rank = n => (n === f || n === chosen ? 1e4 : 0) + (f && f.hub && n.per[f.i] ? 2000 + 10 * n.per[f.i] : 0) + (n.news > now ? 1000 : 0) + n.n;
      const shy = alpha > .38 && !held, want = live.filter(n => n.n > 0 && (!shy || n === f) && (n.n >= known || n.news > now || n === f || n === chosen || (f && f.hub && n.per[f.i] > 1))).sort((a, b) => rank(b) - rank(a) || a.order - b.order);
      for (const n of live) for (let i = 0; i < 4; i++) if (n.wide[i] > 1.6) lines.push([hubs[i], n, n.wide[i]]);
      const keep = new Set(), calm = !playing && alpha < .3, wishes = calm ? want.filter(n => n.wish) : []; hungry = false;
      for (const n of want) {
        let best = Infinity, spot = -1, bx = 0, by = 0, next = Infinity, wish = null;
        const rx = n.long + n.r + 32, ry = n.r + tall + 30, dots = [], near = [];      // look only at what is close
        for (const o of hubs) if (Math.abs(o.sx - n.sx) < rx + o.r && Math.abs(o.sy - n.sy) < ry + o.r) dots.push([o.sx, o.sy, o.r + 4]);
        for (const o of live) if (o !== n && o.r >= 1 && Math.abs(o.sx - n.sx) < rx + o.r && Math.abs(o.sy - n.sy) < ry + o.r) dots.push([o.sx, o.sy, o.r + 1, o.n >= GREAT ? 2 : 1]);
        for (const l of lines) if (cross(n.sx - rx, n.sy - ry, n.sx + rx, n.sy + ry, l[0], l[1])) near.push(l);
        for (let away = 0; away < (n.n >= 14 ? 15 : 8) && spot < 0; away += 7) for (let s = 0; s < SPOTS.length; s++) {      // the greatest may stand further out
          const wide = n.long;
          const [ux, uy] = SPOTS[s], g = n.r + (n === f || n === chosen ? 10 : 6) + away, ox = ux > 0 ? ux * g : ux < 0 ? ux * g - wide : -wide / 2, oy = uy === 0 ? -tall / 2 - 1 : s > 7 ? uy * g - tall / 2 - 1 : uy > 0 ? uy * g - (ux ? 5 : 2) : uy * g - tall + (ux ? 5 : 0);
          const x0 = n.sx + ox, y0 = n.sy + oy, x1 = x0 + wide, y1 = y0 + tall; let cost = (n.spot === s && n.named ? -26 : 0) + s * 1.5;
          if (x0 < 3 || y0 < 0 || x1 > W - aside - 3 || y1 > H - 1) continue;
          const blocked = taken.some(b => x0 < b[2] + 5 && x1 > b[0] - 5 && y0 < b[3] && y1 > b[1]); if (blocked && (!calm || away)) continue;
          let free = true;
          for (const [ox2, oy2, o, big] of dots) {
            const dx = clamp(ox2, x0, x1) - ox2, dy = clamp(oy2, y0, y1) - oy2, gap = Math.sqrt(dx * dx + dy * dy) - o; if (gap < 0 || (big === 2 && gap < 20) || (big && away && gap < away + 2)) { free = false; break; }       // a name so near to a red disc would be read as its name
            if (big && gap < 16) cost += (16 - gap) * 5 * big;      // so close to another champion it would look like the wrong name
          }
          if (!free) continue;
          for (const [h, o, w] of near) { cost += cross(x0, y0, x1, y1, h, o) * Math.min(w, 8) * .15; }
          if (blocked) { if (cost < next) { next = cost; wish = [ox, oy, wide]; } continue; }
          for (const o of wishes) if (o !== n && o.n <= n.n) { const [wx, wy, ww] = o.wish; if (x0 < o.sx + wx + ww + 5 && x1 > o.sx + wx - 5 && y0 < o.sy + wy + tall && y1 > o.sy + wy) cost += 60; }      // leave the only free side to a smaller neighbour
          if (cost < best) { best = cost; spot = s; bx = ox; by = oy; }
        }
        if (!calm) n.wish = null; else if (spot < 0 && wish && n.n >= known) n.wish = wish;
        if (spot < 0) { const most = clamp(n.n * 4, 24, 40); if (n.n >= known && !playing && alpha < .2 && n.need < most) { n.need = Math.min(most, n.need + 2); hungry = true; } continue; }      // no room yet: push the neighbours away, the greatest the most
        if (playing || alpha > .3) n.need *= .9;
        taken.push([n.sx + bx, n.sy + by, n.sx + bx + n.long, n.sy + by + tall]); keep.add(n);
        if (!n.named && n.seen < .3) n.fresh = true;
        else if (Math.abs(bx - n.tx) + Math.abs(by - n.ty) > 40) { n.fresh = true; n.seen = 0; }      // to the other side: fade in there, never slide over the dot
        n.spot = spot; n.tx = bx; n.ty = by;
      }
      for (const n of live) n.named = keep.has(n);
    }

    /* ---- time ---- */
    const start = () => data.first - 1;       // the timeline begins before the first season, so that season is played like the others
    const now = () => tl ? start() + tl.t : data.last, done = () => cursor >= wins.length;
    function enter(n, h) {
      const turn = n.order * 2.39996, from = hubs[h];
      n.on = true; if (!live.includes(n)) { live.push(n); live.sort((a, b) => a.order - b.order); }
      if (n.shown < .05) { n.x = n.px = n.sx = from.x + Math.cos(turn) * from.r * .7; n.y = n.py = n.sy = from.y + Math.sin(turn) * from.r * .7; n.vx = n.vy = 0; n.shown = n.grow = 0; }
    }
    function leave(n) { n.on = false; n.shown = n.grow = 0; n.wide.fill(0); n.named = false; n.seen = 0; n.tag = null; if (!n.wins.length) people.delete(n.id); if (over === n) over = null; if (current === n) current = null; }
    function go(t, play) {
      const at = start() + t + 1e-6, was = cursor, clock = performance.now(); let fast = tl ? tl.speed : 1;
      while (cursor < wins.length && wins[cursor].at <= at) {
        const w = wins[cursor++], n = w.who; n.n++; n.per[w.slam]++; hubs[w.slam].n++; if (!n.on) enter(n, w.slam);
        if (play) { n.flash[w.slam] = 1; n.news = clock + 700 + 1100 / fast; }
      }
      while (cursor > 0 && wins[cursor - 1].at > at) { const w = wins[--cursor]; w.who.n--; w.who.per[w.slam]--; hubs[w.slam].n--; w.who.news = 0; }
      const y = String(Math.max(data.first, Math.ceil(start() + t - 1e-4))); if (year.textContent !== y) year.textContent = y;
      const end = t >= data.last - start(); dated = play || !end; el.classList.toggle('net-dated', dated);
      if (play !== playing) { playing = play; warm = play ? .1 : 0; drag = play ? .5 : .6; stage.classList.toggle('playing', play); if (play) { over = null; todo = []; } else tidy(); }
      if (play) timeline(true); else if (end) later();
      if (cursor !== was) { fame(); if (!play) tidy(); heat(play ? .1 : .3); fillPanel(); } else if (play) run();
    }
    /* The timeline with its speeds comes with the first press on play, in the place of the other choices, and leaves by its cross, with Escape, or by itself after the last year. */
    function timeline(to) { if (to === timed) return; timed = to; clearTimeout(restAt); el.classList.toggle('net-timed', to); }
    function resting() {
      if (!timed) return; const inside = foot.contains(document.activeElement); tl.pause(); if (!done()) tl.set(data.last - start()); timeline(false); people.forEach(n => { n.news = 0; });
      if (inside) time.querySelector('.tv-play').focus({ preventScroll: true });
    }
    const later = () => { clearTimeout(restAt); if (timed) restAt = setTimeout(() => { if (playing || !done()) return; if ((matchMedia('(hover: hover)').matches && foot.matches(':hover')) || foot.querySelector('.held, .tv-rail:focus-visible, .tv-speed :focus-visible')) later(); else resting(); }, 3200); };
    const marks = () => {
      const room = Math.max(150, W - (W < 600 ? 186 : 380)) / (data.last - start()), by = [10, 20, 50].find(s => s * room > 46) || 50, out = [];
      step = by; for (let y = Math.ceil(data.first / 10) * 10; y <= data.last; y += 10) out.push([y - start(), y % by ? '' : String(y)]); return out;
    };
    const timing = () => ({ frames: data.last - start() + 1, marks: marks(), pace: 1 / YEAR, span: 1, whole: true, key: 'network', name: 'Year', label: t => t < .5 ? `Before ${data.first}` : String(Math.round(start() + t)), onTime: go });

    /* ---- panel ---- */
    let view = '', rows = new Map(), list, sub, detail;
    const slamBar = () => { const b = TV.el('span', 'net-bar'), parts = SLAMS.map(s => { const i = TV.el('i'); i.style.background = `var(--slam-${s[1]})`; b.append(i); return i; }); return [b, parts]; };
    const span = () => done() ? `${data.first}–${data.last}` : cursor ? `by ${year.textContent}` : `before ${data.first}`;
    const back = () => { const b = TV.el('button', 'net-back', 'All champions'); b.type = 'button'; b.onclick = e => { const from = chosen; choose(null); const r = !e.detail && from && rows.get(from.id); if (r) r.row.focus(); }; return b; };
    const small = (h, size) => { const i = new Image(size, size); i.src = h.image.src; i.alt = ''; const s = TV.el('span', `net-logo net-${h.code}`); s.style.width = s.style.height = size + 'px'; s.append(i); return s; };
    function buildPanel() {
      const now = chosen ? chosen.hub ? 'h' + chosen.i : chosen.id : 'all'; if (view === now) return; view = now; rows = new Map(); panel.scrollTop = 0;
      if (chosen && !chosen.hub) {
        const head = TV.el('div', 'net-head'), f = new Image(40, 40); f.src = TV.flag(chosen.ioc); f.alt = chosen.ioc || '';
        const h = TV.el('h3'); h.append(TV.link('/player/' + chosen.id, chosen.name)); sub = TV.el('p', 'net-sub'); const text = TV.el('div'); text.append(h, sub); head.append(f, text);
        const each = TV.el('div', 'net-each'); detail = { nums: hubs.map(s => { const c = TV.el('div'), b = TV.el('b'); c.append(small(s, 34), b); c.title = s.name; each.append(c); return [c, b]; }), list: TV.el('ol', 'net-titles') };
        detail.items = chosen.wins.map(w => {
          const li = TV.el('li'); li.append(TV.el('b', '', w.year), small(hubs[w.slam], 26), TV.el('span', 'net-where', SLAMS[w.slam][0]), TV.el('span', 'net-beat', w.rival ? `beat ${w.rival}` : '')); if (w.score) li.title = w.score; detail.list.append(li); return [w, li];
        });
        panel.replaceChildren(back(), head, each, detail.list); way.replaceChildren(TV.link('/player/' + chosen.id, 'Open the full profile'));
      } else {
        sub = TV.el('p', 'net-sub'); list = TV.el('ol', 'net-list');
        if (chosen) { const head = TV.el('div', 'net-head'), text = TV.el('div'); text.append(TV.el('h3', '', chosen.name), sub); head.append(small(chosen, 40), text); panel.replaceChildren(back(), head, list);
          way.replaceChildren(TV.link(`/tournaments?${data.tour === 'M' ? '' : 'tour=W&'}name=${encodeURIComponent(chosen.name)}`, `Every ${chosen.name} draw`)); }
        else { panel.replaceChildren(TV.el('h3', '', 'Most titles'), sub, list); way.replaceChildren(); }
      }
    }
    function fillPanel(force) {
      if (!open) return;
      const clock = performance.now(); if (!force && clock - panelAt < 110) { clearTimeout(panelWait); panelWait = setTimeout(() => fillPanel(true), 120); return; }
      clearTimeout(panelWait); panelAt = clock; buildPanel();
      if (chosen && !chosen.hub) {
        const won = chosen.wins.filter(w => w.on()), n = won.length;
        sub.textContent = n ? `${plural(n, 'title')}${done() ? `, ${won[0].year}${n > 1 ? '–' + won[n - 1].year : ''}` : ` ${span()}`}` : `No title ${span()}`;
        detail.nums.forEach(([c, b], i) => { b.textContent = chosen.per[i]; c.classList.toggle('none', !chosen.per[i]); }); detail.items.forEach(([w, li]) => { li.hidden = !w.on(); });
        return;
      }
      const slam = chosen ? chosen.i : -1, value = n => slam < 0 ? n.n : n.per[slam], when = n => { let last = 0; for (const w of n.wins) if (w.on() && (slam < 0 || w.slam === slam)) last = w.at; return last; };
      const order = live.filter(n => value(n) > 0).map(n => [n, value(n), when(n)]).sort((a, b) => b[1] - a[1] || a[2] - b[2]), top = order, max = Math.max(1, ...order.map(o => o[1]));
      sub.textContent = `${chosen ? plural(chosen.n, 'title') + ', ' : ''}${plural(order.length, 'champion')}${done() ? ',' : ''} ${span()}`;
      const keep = new Set(top.map(o => o[0].id)), quick = TV.reduced();
      rows.forEach((r, id) => { if (!keep.has(id)) { rows.delete(id); r.li.style.opacity = 0; r.li.style.transform = `translateY(${top.length * ROW}px)`; setTimeout(() => r.li.remove(), quick ? 0 : 400); } });
      top.forEach(([n, v], i) => {
        let r = rows.get(n.id);
        if (!r) {
          const li = TV.el('li'), row = TV.el('button', 'net-row'), f = new Image(24, 24), [bar, parts] = slamBar(), num = TV.el('b'); row.type = 'button'; f.src = TV.flag(n.ioc); f.alt = '';
          const mid = TV.el('span', 'net-who'); mid.append(TV.el('span', '', n.name), bar); row.append(f, mid, num); li.append(row);
          row.onclick = e => { choose(people.get(n.id)); if (!e.detail) panel.querySelector('.net-back').focus(); };
          row.onpointerenter = e => { if (e.pointerType === 'mouse') { over = people.get(n.id) || null; heat(0); } }; row.onpointerleave = () => { over = null; heat(0); };
          li.style.transform = `translateY(${Math.min(i + 1, top.length) * ROW}px)`; li.style.opacity = 0;
          r = { li, row, parts, num }; rows.set(n.id, r); list.append(li); void li.offsetWidth;
        }
        r.li.style.transform = `translateY(${i * ROW}px)`; r.li.style.opacity = 1; r.num.textContent = v;
        let x = 0; r.parts.forEach((p, s) => { const c = slam < 0 ? n.per[s] : s === slam ? v : 0; p.style.transform = `translateX(${x / max * 100}%) scaleX(${c / max})`; x += c; });
      });
      if (!playing) list.append(...top.map(o => rows.get(o[0].id).li));     // reading order follows the ranking
      list.style.height = top.length * ROW + 'px';
    }
    function choose(n) { chosen = n; current = over = null; TV.tip.hide(); fillPanel(true); remember(); heat(0); }
    function remember() {       // a link or the back button brings all of it back
      const q = new URLSearchParams(location.search), put = (k, v) => v ? q.set(k, v) : q.delete(k), was = String(q);
      put('tour', data.tour !== 'M' && data.tour); put('era', data.era !== 'open' && data.era); put('who', chosen && (chosen.hub ? chosen.code : chosen.id));
      const now = String(q); if (now !== was) TV.note(location.pathname + (now && '?' + now) + location.hash);
    }
    const named = () => { const who = new URLSearchParams(location.search).get('who'); return hubs.find(h => h.code === who) || people.get(who) || null; };
    const here = location.pathname, follow = () => { if (location.pathname !== here) return; chosen = named(); over = current = null; show(!!chosen); fillPanel(true); heat(0); };       // a link led from Home to Home
    addEventListener('_dashprivate_pushstate', follow);
    function show(to) {      // the list, over the side of the stage. On a small screen it covers the lower half and the network stays where it is
      if (to === open) return; open = to; side.inert = !to; el.classList.toggle('net-listing', to); opener.setAttribute('aria-expanded', String(to));
      beside = innerWidth >= 900 ? side.offsetWidth + 12 : 0; clear(); if (to) fillPanel(true); if (!begun) return; tidy();
      if (TV.reduced()) { aside = to ? beside : 0; anchors(); finish(); } else heat(.34, .025);
    }
    const close = () => { choose(null); show(false); };
    opener.onclick = e => { if (open) return close(); show(true); if (!e.detail) panel.querySelector('.net-row').focus(); };
    const home = () => (timed ? time.querySelector('.tv-play') : opener).focus();
    shut.onclick = e => { close(); if (!e.detail) home(); };
    words.onclick = () => time.querySelector('.tv-play').click();
    rest.onclick = resting;
    const escape = e => { if (e.key !== 'Escape' || !(open || timed) || (e.target !== document.body && !el.contains(e.target))) return; if (!open) return resting(); const inside = !stage.contains(e.target); close(); if (inside) home(); };
    document.addEventListener('keydown', escape);

    /* ---- pointer and keyboard ---- */
    const about = n => {
      if (n.hub) { const c = live.filter(p => p.per[n.i]), best = Math.max(...c.map(p => p.per[n.i]), 0); return { title: n.name, rows: [[n.n === 1 ? 'title' : 'titles', n.n], [c.length === 1 ? 'champion' : 'champions', c.length]], note: best ? 'Most: ' + c.filter(p => p.per[n.i] === best).slice(0, 3).map(p => p.name).join(', ') + `, ${best}` : '' }; }
      return { title: n.name, flag: n.ioc || 'none', rows: [[n.n === 1 ? 'Grand Slam title' : 'Grand Slam titles', n.n], ...SLAMS.map((s, i) => [s[0], n.per[i], `var(--slam-${s[1]})`]).filter(r => r[1])] };
    };
    const find = (x, y, reach) => {
      let best = null, near = Infinity;
      for (const h of hubs) if (Math.hypot(h.sx - x, h.sy - y) < h.r + 2) return h;
      for (const n of live) { if (n.n < 1) continue; const d = Math.hypot(n.sx - x, n.sy - y) - n.r; if (d < reach && d < near) { near = d; best = n; } }
      return best;
    };
    let box = null; const local = e => { box = box || stage.getBoundingClientRect(); return [e.clientX - box.left, e.clientY - box.top]; };
    const forget = () => { box = null; };
    stage.addEventListener('pointerdown', e => {
      if (e.button || !begun) return; forget(); const [x, y] = local(e), n = find(x, y, e.pointerType === 'mouse' ? 9 : 16);
      down = { n, x: e.clientX, y: e.clientY, id: e.pointerId };
    });
    stage.addEventListener('pointermove', e => {
      if (!begun) return; const [x, y] = local(e);
      if (down && down.n && !held && Math.hypot(e.clientX - down.x, e.clientY - down.y) > 4) { held = down.n; held.hx = held.x; held.hy = held.y; stage.setPointerCapture(e.pointerId); stage.classList.add('held'); TV.tip.hide(); warm = .35; }
      if (held) { held.hx = clamp(x, held.r, W - held.r); held.hy = clamp(y, held.r, H - held.r); heat(.35); return; }
      if (e.pointerType !== 'mouse') return;
      const n = find(x, y, 9); if (n !== over) { over = n; current = null; stage.classList.toggle('on', !!n); heat(0); }
      if (n) TV.tip.show(e, about(n)); else TV.tip.hide();
    });
    const drop = () => { if (held) { held = null; warm = playing ? .1 : 0; stage.classList.remove('held'); heat(.35, .02); } down = null; };
    stage.addEventListener('pointerup', e => {
      if (!held && down) { const n = down.n; if (!n) close(); else { if (n !== chosen) choose(n); show(true); } }
      drop();
    });
    stage.addEventListener('pointercancel', drop);
    stage.addEventListener('pointerleave', e => { if (held || e.pointerType !== 'mouse') return; TV.tip.hide(); if (over) { over = null; stage.classList.remove('on'); heat(0); } });
    stage.addEventListener('keydown', e => {
      const go = { ArrowRight: [1, 0], ArrowLeft: [-1, 0], ArrowDown: [0, 1], ArrowUp: [0, -1] }[e.key];
      if (e.key === 'Escape') { if (current) { current = null; TV.tip.hide(); heat(0); } return; }
      if ((e.key === 'Enter' || e.key === ' ') && current) { e.preventDefault(); const n = current; choose(n); current = n; show(true); return; }
      if (!go) return; e.preventDefault();
      const from = current || chosen, some = [...hubs, ...live.filter(n => n.n)]; let best = null, near = Infinity;
      if (!from) best = live.reduce((a, b) => b.n > a.n ? b : a, live[0]);
      else for (const n of some) { const dx = n.x - from.x, dy = n.y - from.y, f = dx * go[0] + dy * go[1], s = Math.abs(dx * go[1]) + Math.abs(dy * go[0]); if (n === from || f <= 1 || s > f * 1.6) continue; const d = f + s * 2; if (d < near) { near = d; best = n; } }
      if (!best) return; over = null; current = best; heat(0); const r = stage.getBoundingClientRect(); said.textContent = `${best.name}, ${plural(best.n, 'title')}`;
      TV.tip.show({ clientX: r.left + best.sx + best.r, clientY: r.top + best.sy }, about(best));
    });
    stage.addEventListener('blur', () => { if (current) { current = null; TV.tip.hide(); heat(0); } });
    const away = e => { if (!stage.contains(e.target)) TV.tip.hide(); };       // after a tap the numbers stay until the next one
    document.addEventListener('pointerdown', away); addEventListener('scroll', forget, { passive: true });

    /* ---- size, start ---- */
    function size() {
      const w = stage.clientWidth, h = stage.clientHeight; if (!w || (w === W && h === H && dpr === Math.min(2, devicePixelRatio || 1))) return false;
      const was = [W, H]; W = w; H = h; dpr = Math.min(2, devicePixelRatio || 1); S = clamp(Math.sqrt(W * H / 640000), .62, 1.2); box = null;
      canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr);
      hubs.forEach(n => { n.r = Math.round(W < 600 ? 23 : 37 * S); n.face = null; });
      if (was[0]) for (const n of [...hubs, ...live]) { n.x = n.px = n.x * W / was[0]; n.y = n.py = n.y * H / was[1]; }
      beside = innerWidth >= 900 ? side.offsetWidth + 12 : 0; if (open) aside = beside; clear(); anchors(); measure(); tidy(); return true;
    }
    function finish() { while (todo.length) seat(todo.shift()); for (let i = 0; i < 420; i++) { alpha = Math.max(.02, Math.pow(1 - i / 420, 2)); tick(); } alpha = 0; settled = true; place(); draw(1, 5000, true); }
    function begin() {       // everything starts in the middle and springs apart
      if (begun || !seen || !data) return; begun = true; clear(); anchors(); tidy(); if (el.dataset.clear) document.querySelectorAll(el.dataset.clear).forEach(e => around.observe(e));
      hubs.forEach(h => { h.x = h.px = W / 2 + (h.ax - W / 2) * .3; h.y = h.py = H / 2 + (h.ay - H / 2) * .3; });
      live.forEach(n => { const d = 9 * S * Math.sqrt(n.order + 2), a = n.order * 2.39996; n.x = n.px = W / 2 + d * Math.cos(a); n.y = n.py = H / 2 + d * Math.sin(a); n.shown = n.grow = 0; });
      stage.classList.add('begun');
      if (TV.reduced()) { live.forEach(n => { n.shown = n.n; }); finish(); return; }
      drag = .66; heat(1, .022);
    }
    const frameSize = new ResizeObserver(() => fit()); frameSize.observe(stage);       // the desk below can change its height without the whole chart changing
    const around = new ResizeObserver(() => {      // the name in the bar grows when a visitor comes from another page
      const was = JSON.stringify(boxes); clear(); if (JSON.stringify(boxes) === was) return; anchors(); if (TV.reduced()) finish(); else heat(.15);
    });
    const eye = new IntersectionObserver(all => { seen = all.at(-1).isIntersecting; if (!seen) return; if (begun) run(); else begin(); }, { threshold: [0, .12] }); eye.observe(stage);
    const wake = () => run(); document.addEventListener('visibilitychange', wake);
    if (document.fonts) Promise.all([document.fonts.load('600 15px "Source Sans 3"'), document.fonts.load('800 20px Archivo')]).then(() => { measure(); if (begun) { settled = false; place(); run(); } }, () => {});
    function fit() { if (!size()) return; if (data) { const old = step; if (marks() && old !== step) tl.reset({ marks: marks() }, tl.t); } if (!begun) return; if (TV.reduced()) finish(); else { draw(1, 0, true); heat(.4); } }
    read(); size();

    return {
      update(d) {
        const keepYear = data && !done() ? now() : null, again = playing; data = d;
        const found = new Set(); wins = d.wins.map(([p, slam, y, month, rival, score]) => ({ id: d.people[p][0], slam, year: y, at: y - 1 + .1 + .85 * month / 11, rival: d.rivals[rival], score }));
        people.forEach(n => { n.n = 0; n.per.fill(0); n.wins = []; n.flash.fill(0); n.news = 0; }); hubs.forEach(h => { h.n = 0; }); cursor = 0;
        d.people.forEach(([id, name, ioc], i) => {
          let n = people.get(id); found.add(id);
          if (!n) { n = { id, name, ioc, x: W / 2, y: H / 2, px: 0, py: 0, sx: 0, sy: 0, vx: 0, vy: 0, r: 0, n: 0, shown: 0, grow: 0, per: [0, 0, 0, 0], wide: [0, 0, 0, 0], flash: [0, 0, 0, 0], hue: [0, 0, 0, 0], dull: [1, 1, 1, 1], lit: 1, glow: 0, red: 0, need: 0, offx: 0, offy: 0, seen: 0, named: false, fresh: true, tag: null, spot: -1, label: name, long: 60, ox: 0, oy: 0, tx: 0, ty: 0, news: 0, wins: [] }; people.set(id, n); }
          n.order = i;
        });
        const same = new Map(); people.forEach(n => { const s = last(n.name); same.set(s, (same.get(s) || 0) + (found.has(n.id) ? 1 : 0)); }); people.forEach(n => { n.twin = same.get(last(n.name)) > 1; });
        wins.sort((a, b) => a.at - b.at).forEach((w, i) => { w.who = people.get(w.id); w.on = () => i < cursor; w.who.wins.push(w); });
        measure();
        chosen = named(); if (chosen && !chosen.hub && !found.has(chosen.id)) chosen = null;
        opener.textContent = `All ${d.people.length} champions`; view = ''; over = current = null; remember();
        const to = keepYear === null ? d.last - start() : clamp(Math.round(keepYear) - start(), 0, d.last - start());
        if (!tl) { tl = TV.timeline(time, timing()); tl.el.append(rest); tl.set(to); } else tl.reset(timing(), to);
        if (chosen && !open) show(true); else fillPanel(true);
        fame(); if (begun && !again) tidy();
        if (!begun) begin(); else if (TV.reduced()) { live.forEach(n => { n.shown = n.n; }); finish(); } else { heat(.6, .02); if (again) tl.play(); }
      },
      session() { read(); if (begun) draw(1, 0, settled); },
      destroy() { cancelAnimationFrame(raf); raf = 1; clearTimeout(panelWait); clearTimeout(restAt); eye.disconnect(); frameSize.disconnect(); around.disconnect(); if (tl) tl.destroy(); document.removeEventListener('visibilitychange', wake); document.removeEventListener('pointerdown', away); document.removeEventListener('keydown', escape); removeEventListener('_dashprivate_pushstate', follow); removeEventListener('scroll', forget); },
    };
  });
})();
