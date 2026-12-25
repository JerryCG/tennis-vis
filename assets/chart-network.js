/* The Grand Slam network: four Slams, their champions, and a line for every pair, as thick as the titles won there.
   Everybody has one place, found by plan(): champions of several Slams between them, clear of the lines of others, champions of one Slam in a fan around it. At rest it is quiet: thin lines that
   grow faint on their way, names only for the greatest, and one row below; the pointer lights the lines, and the timeline comes when the years are played. The network is one canvas: discs and
   names are drawn once as small pictures and then only moved, which keeps the motion smooth on slow machines.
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
  const PULL = .0042, DRAG = .88, REST = 2600;      // the spring: soft, and without swinging. REST: milliseconds after the last year until the timeline leaves
  const SPOTS = [[1, 0, 1], [-1, 0, 1], [0, 1], [0, -1], [.78, .62], [-.78, .62], [.78, -.62], [-.78, -.62], [.93, .36, 1], [-.93, .36, 1], [.93, -.36, 1], [-.93, -.36, 1], [.45, .89], [-.45, .89], [.45, -.89], [-.45, -.89]];       // where a name can stand
  const ZOOM = { rg: 1.075, wc: 1.06 };      // the white corners of these two files stay outside the circle
  const ROW = 44;
  const sheets = matchMedia('(max-width: 899px) and (min-height: 501px), (max-width: 699px)');       // here the list is a sheet from below, as in the styles. A phone held sideways is too low for that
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
      const image = new Image(); image.src = '/assets/slams/' + logo; image.onload = () => { if (begun && !raf) draw(1, 0, settled); };
      return { hub: true, i, name, code, image, x: 0, y: 0, px: 0, py: 0, sx: 0, sy: 0, vx: 0, vy: 0, r: 30, n: 0, lit: 1, face: null, asked: 0 };
    });
    opener.type = shut.type = rest.type = 'button'; rest.title = 'Back to all years'; rest.setAttribute('aria-label', rest.title); words.setAttribute('aria-hidden', 'true'); side.id = 'net-side'; side.inert = true; side.setAttribute('aria-label', 'Champions'); shut.setAttribute('aria-label', 'Close');
    opener.setAttribute('aria-controls', side.id); opener.setAttribute('aria-expanded', 'false');
    stage.append(year, canvas, said); side.append(shut, panel, way); under.append(words, opener); foot.append(time, under); el.append(stage, side, foot);

    /* ---- state ---- */
    let W = 0, H = 0, S = 1, dpr = 1, data, wins = [], cursor = 0, tl, colours = {}, step = 0;
    let boxes = [], aside = 0, beside = 0, lift = 0, sunk = 0, crowd = 1;       // aside, lift: what the list covers of the side and of the lower part, on the way to beside and sunk. crowd: dots shrink a little when there are many
    let pace = 0, raf = 0, then = 0, owed = 0, count = 0, begun = false, seen = false, settled = false, opening = true;       // pace: how far the fastest moved in the last step. opening: everybody still springs apart
    let over = null, telling = null, told = null, chosen = null, current = null, held = null, down = null, playing = false, panelAt = 0, panelWait = 0, open = false;       // telling: whose tooltip is open, told: where it lies
    let keyed = false, spot = null, hushed = 0;       // the keyboard has the stage, and the last one it was on
    const people = new Map(); let live = [];
    const packed = (n = live.length) => clamp(Math.sqrt((W < 600 ? 48 : 66) / Math.max(1, n)), W < 600 ? .7 : .74, 1);
    let known = 11, timed = false, restAt = 0;       // known: this many titles earn a name and a number at rest, so that five or six champions have them. The list and the pointer tell the others
    const fame = () => { const best = live.map(n => n.n).sort((a, b) => b - a)[W < 600 ? 5 : 6] || 0; known = Math.max(4, best + 1); };
    const radius = (n, c = crowd) => Math.max(2.1 * clamp(n, 0, 1), 26 * S * Math.pow(c, clamp(1.4 - n / MOST, .4, 1.4)) * Math.pow(Math.max(0, n) / MOST, .7) * (1 - .15 * clamp(2 - n, 0, 1)));       // the greatest carry the picture and shrink least, one title is a tiny dot
    const thick = w => Math.max(.8, S * (.35 + .75 * w));       // of a line, for so many titles
    const focus = () => held || over || current || chosen;
    const keys = () => keyed ? current || (spot && (spot.hub || spot.n) ? spot : null) || chosen || live.reduce((a, b) => b.n > a.n ? b : a, live[0] || hubs[0]) : null;       // where the keyboard is: a ring shows it
    const quiet = () => { TV.tip.hide(); if (telling) { telling = null; stir(); } };

    /* ---- colours: read once for each session, because a canvas cannot use CSS variables ---- */
    function read() {
      const css = getComputedStyle(el), get = k => css.getPropertyValue(k).trim();
      colours = { card: get('--card'), ink: get('--ink'), link: get('--net-link'), alpha: +get('--net-link-alpha'), dot: get('--net-dot'), rim: get('--net-rim'), great: get('--net-great'), focus: get('--accent'), onDot: get('--net-on-dot'), onGreat: get('--net-on-great'), slam: SLAMS.map(s => get('--slam-' + s[1])) };
      pen.fillStyle = colours.link; const link = pen.fillStyle, thin = a => link + Math.round(a * 255).toString(16).padStart(2, '0');
      colours.fade = Array.from({ length: 9 }, (_, i) => {
        const t = i / 8, g = ctx.createLinearGradient(0, 0, 1, 0); [[0, thin(.5)], [.2, link], [.45, thin(.5 + t * .15)], [1, thin(.16 + t * .44)]].forEach(([at, c]) => g.addColorStop(at, c)); return g;
      });       // light falls from the Slams: a line grows faint on its way to a champion, the less the more they won
      people.forEach(n => { n.tag = null; });       // names are redrawn in the new colours
    }

    /* ---- places ----
       right and low are the edges of the free part of the stage: the list covers its side, and on a small screen the sheet covers its lower half while somebody is chosen. */
    function posts(side, below) {       // where the Slams belong
      const w = W - side * 1.13, h = H - below, at = W < 600 ? PHONE : w > h * 1.15 ? WIDE : TALL;       // beside the list the discs leave a little air for the champions on the outer side
      return hubs.map((hub, i) => {
        const x = at[i][0] * w, r = hub.r; let y = clamp(at[i][1] * h, r + 9, h - r - 9);
        for (const b of boxes) if (!b.year && x + r > b.x0 && x - r < b.x1 && y + r > b.y0 && y - r < b.y1) y = b.below > 0 ? b.y1 + r + 8 : b.y0 - r - 8;
        return [x, y];
      });
    }
    function anchors() { posts(aside, lift).forEach((p, i) => { [hubs[i].ax, hubs[i].ay] = p; }); }
    /* Everybody has one place, made from all their titles: also while the years play, so that little has to move at the end. The places are found again only when the stage, its other parts
       or the data change, and the same stage always gives the same picture. Whoever won one Slam only stands in a fan around it, on the outer side and in the order of the years. */
    let post = [], fans = [], lone = [], seated = [], todo = [], right = 0, low = 0, few = 11, strict = 0;
    const inBox = (x, y, r, years) => boxes.some(b => (years || !b.year) && x > b.x0 - r && x < b.x1 + r && y > b.y0 - r && y < b.y1 + r);
    function plan() {
      if (!data || !W) return;
      const side = open ? beside : 0, cast = [...people.values()].filter(n => n.total).sort((a, b) => a.order - b.order), crowded = packed(cast.length); right = W - side; low = H - sunk; post = posts(side, sunk); lone = []; seated = []; strict = 0;
      few = sunk ? 99 : Math.max(4, (cast.map(n => n.total).sort((a, b) => b - a)[W < 600 ? 5 : 6] || 0) + 1);       // so many titles earn a name, which needs room. Above the sheet only the chosen one has a name
      cast.forEach(n => { n.taken = false; n.gr = radius(n.total, crowded); });
      fans = post.map((p, i) => fan(i, cast.filter(n => n.all[i] === n.total)));
      const many = cast.filter(n => n.whole > 1).sort((a, b) => b.total - a.total || a.order - b.order); todo = [...many, ...many, ...many, ...many];
    }
    function fan(i, group) {
      const [x, y] = post[i], m = group.length, r = hubs[i].r, step = Math.min(.44, 3.9 / Math.max(1, m - 1)), near = 1 - .45 * clamp((m - 12) / 6, 0, 1), dx = x - right / 2, dy = y - low / 2, out = Math.abs(dx) < Math.abs(dy) ? Math.atan2(dy, dx * .4) : Math.atan2(dy * .4, dx);
      const gap = Math.min(60, 30 + 2.2 * m) * S, rx = Math.max(12, Math.min(gap, Math.min(x, right - x) - r - 14)), ry = Math.max(12, Math.min(gap, Math.min(y, low - y) - r - 14)); let best = Infinity, at = [], turned = out, tight = 1;
      for (let t = 1; t > .45; t -= .11) for (let k = 0; k < 27; k++) {       // turned or narrowed where a part of the page is in the way
        const turn = out + (k % 2 ? 1 : -1) * Math.ceil(k / 2) * .11; let cost = Math.abs(turn - out) * 14 + (1 - t) * 40; if (cost >= best) continue;
        const spots = group.map((n, j) => { const a = turn + (j - (m - 1) / 2) * step * t, f = j % 2 ? near : 1; return [Math.cos(a) * (r + (rx + n.gr) * f), Math.sin(a) * (r + (ry + n.gr) * f)]; });
        for (let j = 0; j < m && cost < best; j++) {
          const [dx, dy] = spots[j], px = x + dx, py = y + dy, e = group[j].gr; if (px < e + 7 || px > right - e - 7 || py < e + 7 || py > low - e - 7) cost += 60; if (inBox(px, py, e + 2, true)) cost += 60; for (const b of boxes) if (cross(b.x0 + 8, b.y0 + 6, b.x1 - 8, b.y1 - 6, x, y, px, py)) cost += 60;
          post.forEach((q, o) => { if (o !== i && Math.hypot(q[0] - px, q[1] - py) < hubs[o].r + e + 14) cost += 60; });
        }
        if (cost < best) { best = cost; at = spots; turned = turn; tight = t; }
      }
      group.forEach((n, j) => { [n.offx, n.offy] = at[j]; n.taken = true; lone.push([x + at[j][0], y + at[j][1], n.gr]); });
      return { turn: turned, half: step * tight * m / 2 + .15, far: Math.max(rx, ry) };
    }
    /* Whoever won several stands near the middle of their Slams, but off the lines of the others, with their own lines clear of the others and with room for a name if they are great.
       The greatest choose first, then all look again. A little in every frame, so that nobody waits for it. */
    const RINGS = [[0, 1], [18, 7], [36, 9], [56, 11], [78, 13], [102, 15], [130, 17], [162, 18]].flatMap(([d, n]) => Array.from({ length: n }, (_, i) => [d, d * Math.cos(i * 6.2832 / n + d), d * Math.sin(i * 6.2832 / n + d)]));
    const beam = (hx, hy, x, y, px, py) => {      // how far a point is from a line that starts at a Slam
      const lx = x - hx, ly = y - hy, dx = px - hx, dy = py - hy, l2 = lx * lx + ly * ly, t = (dx * lx + dy * ly) / l2; return t < 0 || t > 1 ? 1e3 : Math.abs(dx * ly - dy * lx) / Math.sqrt(l2);
    };
    const apart = (px, py, x0, y0, x1, y1) => Math.hypot(clamp(px, x0, x1) - px, clamp(py, y0, y1) - py);
    function title(n, x, y, most, strong) {       // what the best side for a name costs
      const tall = high(); let least = most; n.here = null;
      for (let s = 0; s < SPOTS.length; s++) {
        const [ox, oy] = spotAt(s, n.gr + 6, n.long, tall), x0 = x + ox, y0 = y + oy, x1 = x0 + n.long, y1 = y0 + tall; let cost = s * .8; if (x0 < 4 || y0 < 2 || x1 > right - 4 || y1 > low - 2) continue;
        const thread = (i, tx, ty, w) => { const e = thick(w) / 2 + 1, l = cross(x0 - e, y0 - e, x1 + e, y1 + e, post[i][0], post[i][1], tx, ty); if (l) cost += l * Math.min(w, 9) * .12 + (w > 4 ? 110 + 120 * strict : 0); };
        for (const b of boxes) if (x0 < b.x1 && x1 > b.x0 && y0 < b.y1 && y1 > b.y0) cost += 99;
        for (let i = 0; i < 4; i++) { if (apart(post[i][0], post[i][1], x0, y0, x1, y1) < hubs[i].r + 5) cost += 99; if (n.all[i] > 1) thread(i, x, y, n.all[i]); }
        for (const [i, tx, ty, w] of strong) { if (cost >= least) break; thread(i, tx, ty, w); }
        for (const p of lone) if (p[0] > x0 - 12 && p[0] < x1 + 12 && p[1] > y0 - 12 && p[1] < y1 + 12 && apart(p[0], p[1], x0, y0, x1, y1) < p[2] + 4) cost += 80;
        for (const m of seated) {
          if (m === n) continue; if (cost >= least) break; const gap = apart(m.gx, m.gy, x0, y0, x1, y1) - m.gr, wish = m.total >= GREAT ? 22 : 10; if (gap < wish) cost += (gap < (m.total >= GREAT ? 15 : 2) ? 110 : 25) + wish - gap;       // place() would refuse that side
          if (m.box && x0 < m.box[2] + 8 && x1 > m.box[0] - 8 && y0 < m.box[3] + 3 && y1 > m.box[1] - 3) cost += 60;
        }
        if (cost < least) { least = cost; n.here = [s, x0, y0, x1, y1]; }
      }
      return least;
    }
    function seat(n) {
      let cx = 0, cy = 0; const own = []; for (let i = 0; i < 4; i++) if (n.all[i]) { const w = n.all[i], [x, y] = post[i]; cx += x * w / n.total; cy += y * w / n.total; own.push([x, y, thick(w) / 2 + 5 * S, 7 + 3 * w, i, w]); }
      const r = n.gr, great = n.total >= few, firm = .22 + .7 * n.total / MOST; let best = Infinity, bx = cx, by = cy, box = null;
      const strong = []; if (great) for (const m of seated) if (m !== n) for (let i = 0; i < 4; i++) if (m.all[i] > 1) strong.push([i, m.gx, m.gy, m.all[i]]);
      for (const [d, ox, oy] of RINGS) {
        let cost = d * firm; if (cost >= best) break;       // the more titles, the nearer to the middle
        const x = cx + ox * S, y = cy + oy * S; if (x < r + 10 || x > right - r - 10 || y < r + 8 || y > low - r - 8) continue;
        if (inBox(x, y, r + 4, true)) cost += 200;
        if (own.length > 2) for (let i = 0; i < own.length; i++) { const [ax, ay] = own[i], [bx, by] = own[(i + 1) % own.length], e = ((by - ay) * (x - ax) - (bx - ax) * (y - ay)) / Math.hypot(bx - ax, by - ay); if (e > 0) cost += e / S * (.4 + firm); }       // between their Slams, not beside them
        for (let i = 0; i < 4; i++) {
          const dx = x - post[i][0], dy = y - post[i][1], f = fans[i], far = Math.hypot(dx, dy) - hubs[i].r - r; if (far < 36 * S) cost += (36 * S - far) * 3;
          if (far < f.far + 14 * S && (dx * Math.cos(f.turn) + dy * Math.sin(f.turn)) / (far + hubs[i].r + r) > Math.cos(Math.min(3, f.half))) cost += 70;       // that is the place of its own champions
          for (const o of own) if (o[4] !== i && beam(o[0], o[1], x, y, post[i][0], post[i][1]) < hubs[i].r + 6) cost += 80;       // no line runs behind another Slam
        }
        for (const p of lone) { const gap = Math.hypot(x - p[0], y - p[1]) - r - p[2]; if (gap < 16 * S) cost += 16 * S - gap; }
        for (const b of boxes) if (!b.year) for (const o of own) if (cross(b.x0, b.y0, b.x1, b.y1, o[0], o[1], x, y)) cost += 40;       // nor behind the words
        for (const m of seated) {
          if (m === n) continue; if (cost >= best) break;
          const gap = Math.hypot(x - m.gx, y - m.gy) - r - m.gr, wish = (great && m.total >= few ? 80 : great || m.total >= few ? 42 : 30) * S; if (gap < wish) cost += (wish - gap);
          for (let i = 0; i < 4; i++) if (m.all[i]) { const need = r + thick(m.all[i]) / 2 + 5 * S, by = beam(post[i][0], post[i][1], m.gx, m.gy, x, y); if (by < need) cost += (1.5 - by / need) * (7 + 3 * m.all[i]); }
          for (const o of own) { const need = m.gr + o[2], by = beam(o[0], o[1], x, y, m.gx, m.gy); if (by < need) cost += (1.5 - by / need) * o[3]; }
          if (m.box) { const b = m.box; if (apart(x, y, b[0], b[1], b[2], b[3]) < r + 8) cost += 110; for (const o of own) if (o[5] > 1) { const l = cross(b[0], b[1], b[2], b[3], o[0], o[1], x, y); if (l) cost += l * o[5] * .06 + (o[5] > 4 ? 170 * strict : 0); } }
        }
        if (great && cost < best) cost = title(n, x, y, best - cost, strong) + cost;
        if (cost < best) { best = cost; bx = x; by = y; box = great ? n.here : null; }
      }
      n.gx = bx; n.gy = by; n.offx = bx - cx; n.offy = by - cy; n.box = box && box.slice(1); n.side = box ? box[0] : -1; if (!n.taken) { n.taken = true; seated.push(n); }
    }
    const search = ms => { const until = performance.now() + ms; while (todo.length && performance.now() < until) { seat(todo.shift()); if (!todo.length && !strict) again(); } };
    function again() {       // whose name still lies on a strong line looks for another place, with whoever has that line, even if it is further from the middle
      strict = 1; const some = new Set(); for (const n of seated) if (n.box) for (const m of seated) for (let i = 0; i < 4; i++) if (m.all[i] > 4) { const e = thick(m.all[i]) / 2 + 1, [x0, y0, x1, y1] = n.box; if (cross(x0 - e, y0 - e, x1 + e, y1 + e, post[i][0], post[i][1], m.gx, m.gy)) some.add(n).add(m); }
      if (some.size) { const first = [...some].sort((a, b) => a.total - b.total || a.order - b.order); todo = [...first, ...first, ...seated.filter(n => !some.has(n)), ...first]; }
    }
    /* what stands on the stage: other parts of the page, and the year, which has a place of its own. right, below: the way out */
    function clear() {
      const s = stage.getBoundingClientRect(), tight = open && beside > 0 && W - beside < NARROW; boxes = []; el.classList.toggle('net-tight', tight);
      const add = (e, isYear) => {
        const r = e.getBoundingClientRect(), [x0, x1, y0, y1] = [r.left - s.left - 14, r.right - s.left + 14, r.top - s.top - 10, r.bottom - s.top + 10].map(Math.round), below = y0 + y1 < H ? 1 : -1;
        if (r.width && r.bottom > s.top && r.top < s.bottom && (isYear || !tight || below > 0)) boxes.push({ x0, x1, y0, y1, right: x0 + x1 < W ? 1 : -1, below, year: isYear });
      };
      if (el.dataset.clear) document.querySelectorAll(el.dataset.clear).forEach(e => add(e, false));
      add(year, true);
    }

    /* ---- motion: everybody glides to their place, like on a soft spring, and nobody touches ---- */
    function goals() {
      for (const n of live) {
        let sum = 0, mx = 0, my = 0, x = n.offx, y = n.offy; n.slams = 0; for (let i = 0; i < 4; i++) if (n.per[i]) { n.slams++; n.only = i; sum += n.per[i]; mx += hubs[i].x * n.per[i]; my += hubs[i].y * n.per[i]; }
        if (!sum) { n.tox = n.x; n.toy = n.y; continue; }       // on the way out
        for (let i = 0; i < 4; i++) { x += hubs[i].x * n.all[i] / n.total; y += hubs[i].y * n.all[i] / n.total; }
        mx /= sum; my /= sum; let f = 1;       // with the last title they are there. Before, they stand between the Slams they have won and that place; with one Slam on its inner side, if others follow
        if (sum < n.total && n.whole > 1) f = n.slams > 1 ? .5 + .5 * sum / n.total : Math.min(.85, Math.max(.25 + .5 * sum / n.total, (hubs[n.only].r + n.r + 30 * S) / (Math.hypot(x - mx, y - my) || 1)));
        n.tox = mx + (x - mx) * f; n.toy = my + (y - my) * f;
      }
    }
    let room4 = 0, X, Y, R, M;      // plain numbers: this runs 60 times a second, also on phones
    function tick() {
      count++;
      const all = [...hubs, ...live], N = all.length, wish = open ? beside : 0; for (const n of all) { n.px = n.x; n.py = n.y; }
      if (aside !== wish || lift !== sunk) {       // the network makes room for the list, as a whole
        const w = W - aside, h = H - lift; aside += (wish - aside) * .07; lift += (sunk - lift) * .07; if (Math.abs(wish - aside) < .5) aside = wish; if (Math.abs(sunk - lift) < .5) lift = sunk; anchors();
        const fx = (W - aside) / w, fy = (H - lift) / h; for (const n of all) { n.x *= fx; n.y *= fy; }
      }
      const edge = W - aside, base = H - lift;
      crowd += (packed() - crowd) * .04;
      for (const n of live) {      // a champion swells like a ball that is hit: a spring with a small bounce
        n.grow = (n.grow + (n.n - n.shown) * .09) * .66; n.shown += n.grow; n.r = radius(n.shown);
        for (let i = 0; i < 4; i++) { n.wide[i] += (n.per[i] - n.wide[i]) * .13; if (n.flash[i] > .02) n.flash[i] *= .982; else n.flash[i] = 0; }
      }
      goals();
      for (const h of hubs) { h.vx += (h.ax - h.x) * PULL; h.vy += (h.ay - h.y) * PULL; }
      for (const n of live) {
        if (!n.slams) continue; n.vx += (n.tox - n.x) * PULL; n.vy += (n.toy - n.y) * PULL;
        if (n === held) for (let i = 0; i < 4; i++) if (n.per[i]) { const p = .09 * PULL * Math.min(4, n.per[i]); hubs[i].vx += (n.x - hubs[i].x) * p; hubs[i].vy += (n.y - hubs[i].y) * p; }       // whoever is pulled away pulls the Slams along
      }
      if (N > room4) { room4 = N + 40; [X, Y, R, M] = Array.from({ length: 4 }, () => new Float64Array(room4)); }
      for (let i = 0; i < N; i++) {
        const n = all[i]; R[i] = n.r; M[i] = n === held ? 1e6 : i < 4 ? 900 : n.r * n.r + 4;
        if (n === held) { X[i] = n.x + (n.hx - n.x) * .4; Y[i] = n.y + (n.hy - n.y) * .4; n.vx = n.vy = 0; } else { X[i] = n.x + (n.vx *= DRAG); Y[i] = n.y + (n.vy *= DRAG); }
        if (i > 3 && n.whole === 1 && n.slams && n !== held) { X[i] += X[n.only] - hubs[n.only].x; Y[i] += Y[n.only] - hubs[n.only].y; }      // a fan moves with its disc
      }
      for (let turn = 0; turn < 2; turn++) {
        for (let i = 0; i < N; i++) for (let j = Math.max(4, i + 1); j < N; j++) {
          const gap = R[i] + R[j] + (i < 4 ? 13 * S : 5 * S); let dx = X[j] - X[i], dy = Y[j] - Y[i]; if (dx > gap || dx < -gap || dy > gap || dy < -gap) continue;
          let d = Math.sqrt(dx * dx + dy * dy); if (d >= gap) continue; if (d < .01) { dx = .1; dy = j % 2 ? .1 : -.1; d = .14; }
          const by = (gap - d) / d * .5, f = M[j] / (M[i] + M[j]); X[i] -= dx * by * f; Y[i] -= dy * by * f; X[j] += dx * by * (1 - f); Y[j] += dy * by * (1 - f);
        }
        for (let i = 0; i < N; i++) {
          const m = R[i] + 7; X[i] = clamp(X[i], m, edge - m); Y[i] = clamp(Y[i], m, base - m);
          if (i > 3) for (const b of boxes) {     // these corners are taken
            if ((b.year && !timed) || X[i] < b.x0 - R[i] || X[i] > b.x1 + R[i] || Y[i] < b.y0 - R[i] || Y[i] > b.y1 + R[i]) continue;
            const dx = b.right > 0 ? b.x1 + R[i] - X[i] : X[i] - b.x0 + R[i], dy = b.below > 0 ? b.y1 + R[i] - Y[i] : Y[i] - b.y0 + R[i]; if (dx < dy) X[i] += b.right * dx * .2; else Y[i] += b.below * dy * .2;
          }
        }
      }
      pace = 0; for (let i = 0; i < N; i++) { const n = all[i]; n.x = X[i]; n.y = Y[i]; pace = Math.max(pace, Math.abs(n.x - n.px), Math.abs(n.y - n.py)); } if (pace < 1.6 * S) opening = false;
    }
    const stir = () => { settled = false; pace = Math.max(pace, .5); run(); };      // the first frame can come before the first step

    /* ---- the loop: runs only while something moves and the chart is on screen ---- */
    const run = () => { if (!raf && begun && seen && !document.hidden) { then = performance.now(); raf = requestAnimationFrame(frame); } };
    function frame(now) {
      raf = 0; const dt = Math.min(100, Math.max(0, now - then)); then = now; owed += dt;
      let n = 0; while (owed >= TICK && n < 3) { tick(); owed -= TICK; n++; } if (n === 3) owed = Math.min(owed, TICK);
      search(4); const moving = draw(owed / TICK, dt);
      sweep();
      settled = !moving && pace < .02 && !held && !playing && !todo.length;
      if (settled) { place(); draw(1, 1000, true); } else raf = requestAnimationFrame(frame);
    }

    /* ---- pictures of discs and names, made once at the resolution of the screen ---- */
    const sheet = (w, h) => { const c = document.createElement('canvas'); c.width = Math.ceil(w * dpr); c.height = Math.ceil(h * dpr); const p = c.getContext('2d'); p.scale(dpr, dpr); return [c, p]; };
    const ring = () => W < 600 ? 3.5 : 5;       // around every Slam, in the colour of its lines
    /* The logo of a Slam, round and in the size of its disc. The files are large, so the browser opens them beside the drawing and they are cut one after the other. Until then the disc is plain, or keeps its old picture. */
    let cutting = Promise.resolve();
    function face(h) {
      const im = h.image, r = h.r - ring(), size = 2 * r, px = Math.round(size * dpr); if (!im.complete || !im.naturalWidth || h.asked === px) return; h.asked = px;
      const cut = () => {
        if (h.asked !== px) return; let now = Math.min(im.naturalWidth, im.naturalHeight) / (ZOOM[h.code] || 1), from = im, x = (im.naturalWidth - now) / 2, y = (im.naturalHeight - now) / 2;
        while (now > px * 2) {       // halve in steps, or the small letters break up
          const half = Math.max(px, Math.round(now / 2)), c = document.createElement('canvas'); c.width = c.height = half; const p = c.getContext('2d'); p.imageSmoothingQuality = 'high'; p.drawImage(from, x, y, now, now, 0, 0, half, half); from = c; x = y = 0; now = half;
        }
        const [c, p] = sheet(size, size); p.beginPath(); p.arc(r, r, r, 0, 7); p.clip(); p.imageSmoothingQuality = 'high'; p.drawImage(from, x, y, now, now, 0, 0, size, size); h.face = c; if (begun && !raf) draw(1, 0, settled);
      };
      cutting = cutting.then(() => im.decode()).then(cut, cut);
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
    const weight = (n, w) => n.slams < 2 ? .72 : Math.min(1, .46 + .07 * w);       // one title: a hair, many: a band. The short lines around a Slam are a little stronger, or its champions would look like loose dots
    const fading = n => colours.fade[n.slams < 2 ? 6 : Math.round(clamp((n.shown - 3) / 11, 0, 1) * 8)];
    /* A strip from the Slam to the champion. It is one unit long and stretched into place, so the fading colours are made only once. from: where it begins, from 0 to 1 */
    const strip = (h, n, w, from) => {
      const dx = n.sx - h.sx, dy = n.sy - h.sy, l = Math.sqrt(dx * dx + dy * dy) || 1, at = Math.max(0, 1 - from / l); ctx.setTransform(dpr * dx, dpr * dy, -dpr * dy / l, dpr * dx / l, dpr * h.sx, dpr * h.sy); ctx.fillRect(from ? at : 0, -w / 2, from ? 1 - at : 1, w);
    };
    function draw(f, dt, still) {
      const k = 1 - Math.exp(-dt / 90), lit = lights(), on = focus(), at = keys(), some = !!on, slam = on && on.hub ? on.i : -1; let moving = false;
      const ease = (from, to) => { const x = from + (to - from) * k; if (Math.abs(to - x) < .004) return to; moving = true; return x; };
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H);
      for (const h of hubs) { h.sx = still ? h.x : h.px + (h.x - h.px) * f; h.sy = still ? h.y : h.py + (h.y - h.py) * f; }
      for (const n of live) {
        n.sx = still ? n.x : n.px + (n.x - n.px) * f; n.sy = still ? n.y : n.py + (n.y - n.py) * f;
        n.lit = ease(n.lit, lit(n)); n.glow = ease(n.glow, some && lit(n) ? 1 : 0); n.red = ease(n.red, n.n >= GREAT ? 1 : 0);
        if (Math.abs(n.n - n.shown) > .01 || Math.abs(n.grow) > .004) moving = true;
      }
      const faint = colours.alpha * Math.max(.6, crowd * crowd);       // the more lines, the fainter
      const thread = (n, i, from) => {      // the line of a champion to one Slam: warm and faint, or in the colour of the Slam. from: only the last bit of it
        const h = hubs[i], hue = n.hue[i], w = thick(n.wide[i]) * (1 + .3 * hue) + .8 * hue, base = n.slams < 2 ? colours.alpha * Math.max(.8, crowd) : faint;
        if (hue < 1) { ctx.globalAlpha = base * (1 - hue) * n.dull[i] * weight(n, n.wide[i]); ctx.fillStyle = fading(n); strip(h, n, w, from); }
        if (hue) { ctx.globalAlpha = hue; ctx.fillStyle = colours.slam[i]; strip(h, n, w, from); }
      };
      for (const n of live) for (let i = 0; i < 4; i++) {      // quiet lines first
        const hue = Math.max(Math.min(1, n.flash[i] * 1.7), n.glow * (slam < 0 || slam === i ? 1 : 0)); n.hue[i] = hue > .02 ? hue : 0; if (n.flash[i]) moving = true;
        n.dull[i] = .22 + .78 * (slam < 0 || slam === i ? 1 : 1 - n.glow) * n.lit; if (n.wide[i] >= .03 && !n.hue[i]) thread(n, i, 0);
      }
      for (const n of live) for (let i = 0; i < 4; i++) if (n.wide[i] >= .03 && n.hue[i]) thread(n, i, 0);
      /* The lines of others stop a little before a champion, the own ones reach the disc: so nobody seems to stand on a line of somebody else */
      const air = n => n.r + (n.slams > 1 ? 5 * S * Math.min(1, n.shown) * n.lit : .5); ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.globalAlpha = 1; ctx.fillStyle = colours.card; if (!TV.printing) ctx.globalCompositeOperation = 'destination-out'; ctx.beginPath();       // on paper the lines would go with it
      for (const h of hubs) { ctx.moveTo(h.sx + h.r + 3, h.sy); ctx.arc(h.sx, h.sy, h.r + 3, 0, 7); }
      for (const n of live) if (n.r >= .3) { const r = air(n); ctx.moveTo(n.sx + r, n.sy); ctx.arc(n.sx, n.sy, r, 0, 7); }
      ctx.fill(); ctx.globalCompositeOperation = 'source-over';
      for (const n of live) if (n.slams > 1 && n.r >= .3 && n.lit > .05) {
        const r = air(n), round = n.n > 6; if (round) { ctx.save(); ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.beginPath(); ctx.arc(n.sx, n.sy, r, 0, 7); ctx.clip(); }       // a strong line is cut round, like the gap: no seam
        for (let i = 0; i < 4; i++) if (n.wide[i] >= .03) thread(n, i, round ? r + 6 : r); if (round) ctx.restore();
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const circle = (n, r, colour) => { ctx.globalAlpha = 1; ctx.strokeStyle = colour; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(n.sx, n.sy, r, 0, 7); ctx.stroke(); };
      const ringed = (n, r) => { const own = n === on || n === chosen; if (own) circle(n, r + 4, colours.ink); if (n === at) circle(n, r + (own ? 8 : 5), colours.focus); };       // the ring of the keyboard has the colour of every focus on the site
      for (const h of hubs) {
        h.lit = ease(h.lit, !some || on === h || (!on.hub && on.per[h.i]) ? 1 : .35); face(h);
        ctx.globalAlpha = h.lit; ctx.fillStyle = colours.slam[h.i]; ctx.beginPath(); ctx.arc(h.sx, h.sy, h.r, 0, 7); ctx.fill();
        if (h.face) { const r = h.r - ring(); ctx.drawImage(h.face, h.sx - r, h.sy - r, 2 * r, 2 * r); }
        ringed(h, h.r);
      }
      ctx.textAlign = 'center'; ctx.textBaseline = 'alphabetic';
      for (const n of live) {
        const r = n.r; if (r < .3) continue; const show = .22 + .78 * n.lit;
        ctx.beginPath(); ctx.arc(n.sx, n.sy, r, 0, 7);
        if (n.red < 1) { ctx.globalAlpha = show; ctx.fillStyle = colours.dot; ctx.fill(); if (colours.rim !== 'none') { ctx.strokeStyle = colours.rim; ctx.lineWidth = Math.min(1.5, r * .4); ctx.stroke(); } }
        if (n.red > 0) { ctx.globalAlpha = show * n.red; ctx.fillStyle = colours.great; ctx.fill(); }
        ringed(n, r);
        /* the number in a disc: all titles of the greatest, or the titles at the Slam that is pointed at or chosen */
        const about = slam >= 0 && n.per[slam] ? slam : -1, sum = about < 0 ? n.n >= known || n === on ? n.n : 0 : n.per[about], fits = r >= (sum > 9 ? 11.4 : 10);
        if (about !== n.about && n.say > .1) n.say = ease(n.say, 0); else { n.about = about; if (sum) n.told = sum; n.say = ease(n.say, sum && fits ? 1 : 0); }
        if (n.say) { const size = Math.max(14, r * .92); ctx.globalAlpha = n.say * n.lit; ctx.fillStyle = n.red > .5 ? colours.onGreat : colours.onDot; ctx.font = `800 ${size}px Archivo, sans-serif`; ctx.fillText(n.told, n.sx, n.sy + size * .35); }
      }
      if (count % 5 === 0 || still) place();
      for (const n of live) {
        n.seen = ease(n.seen, n.named ? (some && !lit(n) ? sunk ? 0 : .22 : 1) : 0); if (n.spot < 0 || (n.seen === 0 && !n.named)) continue;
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
    const spotAt = (s, g, long, tall) => { const [ux, uy, flat] = SPOTS[s]; return [ux > 0 ? ux * g : ux < 0 ? ux * g - long : -long / 2, flat ? uy * g - tall / 2 - 1 : uy > 0 ? uy * g - (ux ? 5 : 2) : uy * g - tall + (ux ? 5 : 0)]; };
    const cross = (x0, y0, x1, y1, ax, ay, bx, by) => {      // how far the line from a to b runs through a box
      const dx = bx - ax, dy = by - ay; let t0 = 0, t1 = 1, u, v;
      if ((ax < x0 && bx < x0) || (ax > x1 && bx > x1) || (ay < y0 && by < y0) || (ay > y1 && by > y1)) return 0;
      if (dx) { u = (x0 - ax) / dx; v = (x1 - ax) / dx; t0 = Math.max(t0, Math.min(u, v)); t1 = Math.min(t1, Math.max(u, v)); }
      if (dy) { u = (y0 - ay) / dy; v = (y1 - ay) / dy; t0 = Math.max(t0, Math.min(u, v)); t1 = Math.min(t1, Math.max(u, v)); }
      return t1 > t0 ? (t1 - t0) * Math.sqrt(dx * dx + dy * dy) : 0;
    };
    function place() {
      const f = focus(), now = performance.now(), tall = high(), taken = boxes.filter(b => !b.year || timed).map(b => [b.x0, b.y0, b.x1, b.y1]), lines = []; if (telling) taken.push(told);
      const rank = n => (n === f || n === chosen ? 1e4 : 0) + (f && f.hub && n.per[f.i] ? 2000 + 100 * n.per[f.i] : 0) + (n.news > now ? 1000 : 0) + n.n, ringed = n => n === f || n === chosen;
      const want = live.filter(n => n.n > 0 && (!opening || n === f) && n !== telling && (n.n >= known || n.news > now || ringed(n) || (f && f.hub && n.per[f.i] > 1))).sort((a, b) => rank(b) - rank(a) || a.order - b.order);       // the name of whoever is pointed at stands in the tooltip
      const best3 = f && f.hub ? want.filter(n => n.per[f.i]).slice(0, 3) : [];       // the first three of a Slam get a name before all others, if need be over dimmed ones and the smallest dots
      for (const n of live) for (let i = 0; i < 4; i++) if (n.wide[i] > 1.6) lines.push([hubs[i], n, n.wide[i]]);
      const keep = new Set(), calm = !playing && pace < 1 && done(); let missed = false;
      for (const n of want) {
        const first = best3.includes(n); if (missed && !first && !playing) continue;
        let best = Infinity, spot = -1, bx = 0, by = 0;
        const rx = n.long + n.r + 32, ry = n.r + tall + 30, dots = [], near = [];      // look only at what is close
        for (const o of hubs) if (Math.abs(o.sx - n.sx) < rx + o.r && Math.abs(o.sy - n.sy) < ry + o.r) dots.push([o.sx, o.sy, first && o !== f ? o.r - 8 : o.r + 4]);
        for (const o of live) if (o !== n && o.r >= 1 && Math.abs(o.sx - n.sx) < rx + o.r && Math.abs(o.sy - n.sy) < ry + o.r) dots.push([o.sx, o.sy, o.r + 1, o.n >= GREAT ? 2 : 1, n === chosen || (first && (!o.per[f.i] || o.r < 6))]);
        for (const l of lines) if (cross(n.sx - rx, n.sy - ry, n.sx + rx, n.sy + ry, l[0].sx, l[0].sy, l[1].sx, l[1].sy)) near.push(l);
        for (let away = 0; away < (first || n.n >= known ? 15 : 8); away += 7) for (let s = 0; s < SPOTS.length; s++) {      // the greatest may stand further out
          const [ox, oy] = spotAt(s, n.r + (ringed(n) ? 10 : 6) + away, n.long, tall), x0 = n.sx + ox, y0 = n.sy + oy, x1 = x0 + n.long, y1 = y0 + tall; let cost = s * .8 + away * 3 - (n.spot === s && n.named ? 22 : 0) - (calm && n.side === s ? 30 : 0);
          if (cost >= best || x0 < 3 || y0 < 0 || x1 > W - aside - 3 || y1 > H - lift - 1 || taken.some(b => x0 < b[2] + 5 && x1 > b[0] - 5 && y0 < b[3] && y1 > b[1])) continue;
          let free = true;
          for (const [ox2, oy2, o, big, dim] of dots) {
            const gap = apart(ox2, oy2, x0, y0, x1, y1) - o; if (dim) { cost += gap < 0 ? 30 + 4 * o : first && gap < 10 ? (10 - gap) * 3 : 0; continue; }       // over others, but never without a name
            if (gap < 0 || (big === 2 && gap < 14) || (big && away && gap < away + 2)) { free = false; break; }       // a name so near to a red disc would be read as its name
            if (big && gap < 16) cost += (16 - gap) * 5 * big;      // so close to another champion it would look like the wrong name
          }
          if (!free) continue;
          for (const [h, o, w] of near) { if (cost >= best) break; const e = thick(w) / 2 + 1, l = cross(x0 - e, y0 - e, x1 + e, y1 + e, h.sx, h.sy, o.sx, o.sy); if (l) cost += l * Math.min(w, 9) * .16 + (w > 4.5 ? 140 : 0); }      // never on a strong line while there is another side
          if (cost < best) { best = cost; spot = s; bx = ox; by = oy; }
        }
        if (spot < 0) { if (first || sunk) missed = true; continue; }       // a lesser champion with a name beside a better one without would look like the better one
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
    function enter(n, h) {       // out of the Slam, on the side where the place is
      const from = hubs[h]; let x = n.offx, y = n.offy; for (let i = 0; i < 4; i++) { x += hubs[i].x * n.all[i] / n.total; y += hubs[i].y * n.all[i] / n.total; }
      n.on = true; if (!live.includes(n)) { live.push(n); live.sort((a, b) => a.order - b.order); }
      if (n.shown < .05) { const dx = x - from.x, dy = y - from.y, d = from.r * .7 / (Math.hypot(dx, dy) || 1); n.x = n.px = n.sx = from.x + dx * d; n.y = n.py = n.sy = from.y + dy * d; n.vx = n.vy = 0; n.shown = n.grow = 0; }
    }
    function leave(n) { n.on = false; n.shown = n.grow = 0; n.wide.fill(0); n.named = false; n.seen = 0; n.tag = null; if (!n.wins.length) people.delete(n.id); if (over === n) over = null; if (current === n) current = null; if (spot === n) spot = null; if (telling === n) { telling = null; TV.tip.hide(); } }
    function go(t, play) {
      const at = start() + t + 1e-6, was = cursor, clock = performance.now(); let fast = tl ? tl.speed : 1;
      while (cursor < wins.length && wins[cursor].at <= at) {
        const w = wins[cursor++], n = w.who; n.n++; n.per[w.slam]++; hubs[w.slam].n++; if (!n.on) enter(n, w.slam);
        if (play) { n.flash[w.slam] = 1; n.news = clock + 700 + 1100 / fast; }
      }
      while (cursor > 0 && wins[cursor - 1].at > at) { const w = wins[--cursor]; w.who.n--; w.who.per[w.slam]--; hubs[w.slam].n--; w.who.news = 0; }
      const y = String(Math.max(data.first, Math.ceil(start() + t - 1e-4))), next = year.textContent !== y; if (next) year.textContent = y;
      if (play !== playing) { playing = play; stage.classList.toggle('playing', play); if (play) over = null; }
      if (play || !done()) timeline(true); if (!play && done()) later(); else clearTimeout(restAt);
      if (cursor !== was) { fame(); if (!play && begun && TV.reduced()) finish(); else stir(); } else if (play) run();
      if (cursor !== was || next) fillPanel();       // the list says up to which year it counts
    }
    /* The timeline with its speeds and the year comes with the first press on play, in the place of the other choices and the caption. It leaves by its cross, with Escape, or by itself
       after the last year, unless the pointer is on the rail, the speeds or the cross, or the keyboard is in it. */
    function timeline(to) { if (to === timed) return; timed = to; clearTimeout(restAt); el.classList.toggle('net-timed', to); if (begun) stir(); }
    function resting() {
      clearTimeout(restAt); if (!timed) return; const inside = foot.contains(document.activeElement); tl.pause(); people.forEach(n => { n.news = 0; }); if (!done()) tl.set(data.last - start()); clearTimeout(restAt); timeline(false);
      if (inside) time.querySelector('.tv-play').focus({ preventScroll: true });
    }
    function busy() {
      const at = document.activeElement; if (time.querySelector('.tv-rail.held') || (time.contains(at) && !at.matches('.tv-play') && at.matches(':focus-visible'))) return true;
      return matchMedia('(hover: hover)').matches && !!time.querySelector(':is(.tv-rail, .tv-speed, .net-rest):hover');
    }
    const later = () => { clearTimeout(restAt); if (timed) restAt = setTimeout(() => { if (playing || !done()) return; if (busy()) later(); else resting(); }, REST); };
    const marks = () => {
      const room = Math.max(150, W - (innerWidth <= 764 ? 10 : 380)) / (data.last - start()), by = [10, 20, 50].find(s => s * room > 46) || 50, out = [];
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
        sub.textContent = n ? `${plural(n, 'title')}${done() ? `, ${won[0].year}${won[n - 1].year > won[0].year ? '–' + won[n - 1].year : ''}` : ` ${span()}`}` : `No title ${span()}`;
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
          row.onpointerenter = e => { if (e.pointerType === 'mouse') { over = people.get(n.id) || null; stir(); } }; row.onpointerleave = () => { over = null; stir(); };
          li.style.transform = `translateY(${Math.min(i + 1, top.length) * ROW}px)`; li.style.opacity = 0;
          r = { li, row, parts, num }; rows.set(n.id, r); list.append(li); void li.offsetWidth;
        }
        r.li.style.transform = `translateY(${i * ROW}px)`; r.li.style.opacity = 1; r.num.textContent = v;
        let x = 0; r.parts.forEach((p, s) => { const c = slam < 0 ? n.per[s] : s === slam ? v : 0; p.style.transform = `translateX(${x / max * 100}%) scaleX(${c / max})`; x += c; });
      });
      if (!playing) list.append(...top.map(o => rows.get(o[0].id).li));     // reading order follows the ranking
      list.style.height = top.length * ROW + 'px';
    }
    function choose(n) { chosen = n; current = over = null; quiet(); fillPanel(true); remember(); if (open && begun && cover()) arrange(); stir(); }
    /* What the list covers: a side of the stage, or on a small screen its lower part. There the network keeps its size while the whole list is open, but whoever is chosen stays in sight:
       everybody gathers in the free part above the sheet. */
    function cover() {
      const was = beside + ',' + sunk; beside = sheets.matches ? 0 : side.offsetWidth + 12;
      sunk = open && chosen && !beside ? Math.round(clamp(stage.getBoundingClientRect().bottom - innerHeight + side.offsetHeight, 0, Math.max(0, H - 180))) : 0; return was !== beside + ',' + sunk;
    }
    function arrange() { plan(); if (TV.reduced()) finish(); else stir(); }
    function remember() {       // a link or the back button brings all of it back
      const q = new URLSearchParams(location.search), put = (k, v) => v ? q.set(k, v) : q.delete(k), was = String(q);
      put('tour', data.tour !== 'M' && data.tour); put('era', data.era !== 'open' && data.era); put('who', chosen && (chosen.hub ? chosen.code : chosen.id));
      const now = String(q); if (now !== was) TV.note(location.pathname + (now && '?' + now) + location.hash);
    }
    const named = () => { const who = new URLSearchParams(location.search).get('who'); return hubs.find(h => h.code === who) || people.get(who) || null; };
    const here = location.pathname, follow = () => { if (location.pathname !== here) return; chosen = named(); over = current = null; show(!!chosen); fillPanel(true); if (begun && cover()) arrange(); stir(); };       // a link led from Home to Home
    addEventListener('_dashprivate_pushstate', follow);
    function show(to) {      // the list, over the side of the stage or as a sheet from below
      if (to === open) return; open = to; side.inert = !to; el.classList.toggle('net-listing', to); opener.setAttribute('aria-expanded', String(to));
      if (to) fillPanel(true); cover(); clear(); if (begun) arrange();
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
      return { title: n.name, flag: n.ioc || 'none', rows: [[n.n === 1 ? 'Grand Slam title' : 'Grand Slam titles', n.n], ...SLAMS.map((s, i) => [s[0], n.per[i], `var(--slam-${s[1]})`]).filter(r => r[1])], note: n.n >= GREAT ? `Red: ${GREAT} titles or more` : '' };
    };
    /* The tooltip stands still beside a Slam or a champion, on the outer side. It never covers the words of the page, a Slam or the one it tells about, and as little as it can of the lines
       that are lit, of the others and of their names. */
    function tell(n, e) {
      TV.tip.show(e, about(n)); if (telling !== n) { telling = n; stir(); } const tip = document.querySelector('.tv-tip'), bright = lights(), ends = n.hub ? [] : hubs.filter(h => n.per[h.i]), lean = n.hub ? 26 : 8;
      const w = tip.offsetWidth, h = tip.offsetHeight, s = stage.getBoundingClientRect(), edge = W - aside, out = Math.atan2(n.y - H / 2, n.x - edge / 2), toX = Math.min(edge + 35, innerWidth - 8 - s.left) - w, toY = Math.min(H + 6, innerHeight - 8 - s.top) - h; let best = Infinity, bx = 0, by = 0;
      for (let far = 0; far < 14; far++) for (let i = 0; i < 40; i++) {
        const a = i * .15708, d = n.r + (n.hub ? 10 : 12) + far * 16, ux = Math.cos(a), uy = Math.sin(a), x = clamp(n.x + ux * d + (ux - 1) * w / 2, 8 - s.left, toX), y = clamp(n.y + uy * d + (uy - 1) * h / 2, 8 - s.top, toY);
        const gap = apart(n.x, n.y, x, y, x + w, y + h) - n.r; let cost = gap * (.4 + .006 * gap) + (1 - Math.cos(a - out)) * lean + (gap < 8 ? 1e3 : 0) + (open ? 12 * Math.max(0, x + w - edge - 12) : 0); if (cost >= best) continue;
        for (const p of hubs) if (apart(p.x, p.y, x, y, x + w, y + h) < p.r + 6) cost += 400; for (const p of ends) cost += cross(x, y, x + w, y + h, p.x, p.y, n.x, n.y) * .6;
        for (const b of boxes) if ((!b.year || timed) && x < b.x1 - 8 && x + w > b.x0 + 8 && y < b.y1 - 6 && y + h > b.y0 - 34) cost += y + h > b.y0 + 6 ? 600 : 70;       // just above them its shadow would dim the words
        for (const p of live) {
          if (cost >= best) break; if (p === n) continue; const lit = bright(p); if (p.r > .5 && apart(p.x, p.y, x, y, x + w, y + h) < p.r + 5) cost += lit ? 60 + 30 * p.per[n.i] : 8 + 3 * p.n;
          if (p.named && x < p.x + p.tx + p.long + 4 && x + w > p.x + p.tx - 4 && y < p.y + p.ty + 20 && y + h > p.y + p.ty - 2) cost += lit ? 90 : 25;
        }
        if (cost < best) { best = cost; bx = x; by = y; }
      }
      told = [bx, by, bx + w, by + h]; tip.style.transform = `translate(${Math.round(s.left + bx)}px, ${Math.round(s.top + by)}px)`;
    }
    const find = (x, y, reach) => {
      let best = null, near = Infinity;
      for (const h of hubs) if (Math.hypot(h.sx - x, h.sy - y) < h.r + 2) return h;
      for (const n of live) { if (n.n < 1) continue; const d = Math.hypot(n.sx - x, n.sy - y) - n.r; if (d < reach && d < near) { near = d; best = n; } }
      return best;
    };
    let box = null; const local = e => { box = box || stage.getBoundingClientRect(); return [e.clientX - box.left, e.clientY - box.top]; };
    const forget = () => { box = null; quiet(); };
    stage.addEventListener('pointerdown', e => {
      if (e.button || !begun) return; box = null; keyed = false; spot = null; const [x, y] = local(e), n = find(x, y, e.pointerType === 'mouse' ? 9 : 16);
      down = { n, x: e.clientX, y: e.clientY, id: e.pointerId };
    });
    stage.addEventListener('pointermove', e => {
      if (!begun) return; const [x, y] = local(e);
      if (down && down.n && !held && Math.hypot(e.clientX - down.x, e.clientY - down.y) > 4) { held = down.n; held.hx = held.x; held.hy = held.y; stage.setPointerCapture(e.pointerId); stage.classList.add('held'); quiet(); }
      if (held) { held.hx = clamp(x, held.r, W - held.r); held.hy = clamp(y, held.r, H - held.r); stir(); return; }
      if (e.pointerType !== 'mouse') return;
      const n = find(x, y, 9), same = n === over; if (!same) { over = n; current = null; stage.classList.toggle('on', !!n); stir(); }
      if (!n) quiet(); else if (telling !== n || pace > .5) tell(n, e);
    });
    const drop = () => { if (held) { held = null; stage.classList.remove('held'); stir(); } down = null; };
    stage.addEventListener('pointerup', e => {
      if (!held && down) {
        const n = down.n; if (!n) close(); else { if (n !== chosen) choose(n); show(true); }
        if (e.pointerType !== 'mouse') { side.style.pointerEvents = 'none'; clearTimeout(hushed); hushed = setTimeout(() => { side.style.pointerEvents = ''; }, 400); }       // the sheet comes up under the finger, but the click that the browser sends after a tap is not for it
      }
      drop();
    });
    stage.addEventListener('pointercancel', drop);
    stage.addEventListener('pointerleave', e => { if (held || e.pointerType !== 'mouse') return; quiet(); if (over) { over = null; stage.classList.remove('on'); stir(); } });
    stage.addEventListener('keydown', e => {
      const go = { ArrowRight: [1, 0], ArrowLeft: [-1, 0], ArrowDown: [0, 1], ArrowUp: [0, -1] }[e.key];
      if (e.key === 'Escape') { if (current) { current = null; quiet(); stir(); } return; }
      if (!go && !(keyed && (e.key === 'Enter' || e.key === ' '))) return; e.preventDefault(); keyed = true; const at = keys();
      if (!go) { choose(at); current = spot = at; show(true); return; }
      const from = current || (at === chosen ? chosen : null), some = [...hubs, ...live.filter(n => n.n)]; let best = null, near = Infinity;
      if (!from) best = at;       // the first press lights the one with the ring
      else for (const n of some) { const dx = n.x - from.x, dy = n.y - from.y, f = dx * go[0] + dy * go[1], s = Math.abs(dx * go[1]) + Math.abs(dy * go[0]); if (n === from || f <= 1 || s > f * 1.6) continue; const d = f + s * 2; if (d < near) { near = d; best = n; } }
      if (!best) return stir(); over = null; current = spot = best; stir(); const r = stage.getBoundingClientRect(); said.textContent = `${best.name}, ${plural(best.n, 'title')}`;
      tell(best, { clientX: r.left + best.sx + best.r, clientY: r.top + best.sy });
    });
    stage.addEventListener('focus', () => { if (!stage.matches(':focus-visible')) return; keyed = true; spot = null; stir(); });
    stage.addEventListener('blur', () => { if (!keyed && !current) return; keyed = false; current = null; quiet(); stir(); });
    const away = e => { if (!stage.contains(e.target)) quiet(); };       // after a tap the numbers stay until the next one
    document.addEventListener('pointerdown', away); addEventListener('scroll', forget, { passive: true });

    /* ---- size, start ---- */
    function size() {
      const w = stage.clientWidth, h = stage.clientHeight; if (!w || (w === W && h === H && dpr === Math.min(2, devicePixelRatio || 1))) return false;
      const was = [W, H]; W = w; H = h; dpr = Math.min(2, devicePixelRatio || 1); S = clamp(Math.sqrt(W * H / 640000), .62, 1.2); box = null;
      canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr);
      hubs.forEach(n => { n.r = Math.round(W < 600 ? 21 : 32.5 * S); });      // smaller than before, so that the champions lead
      if (was[0]) for (const n of [...hubs, ...live]) { n.x = n.px = n.x * W / was[0]; n.y = n.py = n.y * H / was[1]; }
      cover(); if (open) { aside = beside; lift = sunk; } clear(); anchors(); measure(); plan(); return true;
    }
    const settle = f => {      // everybody at their place, or a part of the way there from the middle
      hubs.forEach(h => { h.x = h.ax; h.y = h.ay; }); goals(); hubs.forEach(h => { h.tox = h.x; h.toy = h.y; });
      for (const n of [...hubs, ...live]) { n.x = n.px = W / 2 + (n.tox - W / 2) * f; n.y = n.py = H / 2 + (n.toy - H / 2) * f; n.vx = n.vy = 0; }
    };
    const sweep = () => { live = live.filter(p => { const gone = p.n === 0 && p.shown < .06; if (gone) leave(p); return !gone; }); };
    function finish() { search(Infinity); aside = open ? beside : 0; lift = sunk; anchors(); live.forEach(n => { n.shown = n.n; n.r = radius(n.shown); n.flash.fill(0); }); sweep(); crowd = packed(); settle(1); for (let i = 0; i < 300 && (i < 40 || pace > .01); i++) tick(); settled = true; place(); draw(1, 5000, true); }
    function begin() {       // everything opens from the middle, like a flower
      if (begun || !seen || !data) return; begun = true; cover(); clear(); if (open) { aside = beside; lift = sunk; } anchors(); plan(); if (el.dataset.clear) document.querySelectorAll(el.dataset.clear).forEach(e => around.observe(e));
      stage.classList.add('begun'); if (TV.reduced()) return finish();
      search(30); settle(.4); live.forEach(n => { n.shown = n.grow = 0; }); pace = 99; stir();
    }
    const frameSize = new ResizeObserver(() => fit()); frameSize.observe(stage);       // the desk below can change its height without the whole chart changing
    /* The name in the bar grows when a visitor comes from another page, and the caption changes its length: the champions make room. */
    let lookAt = 0; const look = () => { const was = JSON.stringify(boxes); clear(); if (JSON.stringify(boxes) === was) return; anchors(); arrange(); };
    const around = new ResizeObserver(() => { look(); clearTimeout(lookAt); lookAt = setTimeout(look, 600); });
    const eye = new IntersectionObserver(all => { seen = all.at(-1).isIntersecting; if (!seen) return; if (begun) run(); else begin(); }, { threshold: [0, .12] }); eye.observe(stage);
    const wake = () => run(), repaint = () => { if (begun) draw(1, 0, settled); }; document.addEventListener('visibilitychange', wake); addEventListener('afterprint', repaint);
    if (document.fonts) Promise.all([document.fonts.load('600 15px "Source Sans 3"'), document.fonts.load('800 20px Archivo')]).then(() => { measure(); if (begun) arrange(); }, () => {});
    function fit() { if (!size()) return; if (data) { const old = step; if (marks() && old !== step) tl.reset({ marks: marks() }, tl.t); } if (!begun) return; if (TV.reduced()) finish(); else { draw(1, 0, true); stir(); } }
    read(); size();

    return {
      update(d) {
        const keepYear = data && !done() ? now() : null, again = playing; data = d;
        const found = new Set(); wins = d.wins.map(([p, slam, y, month, rival, score]) => ({ id: d.people[p][0], slam, year: y, at: y - 1 + .1 + .85 * month / 11, rival: d.rivals[rival], score }));
        people.forEach(n => { n.n = 0; n.per.fill(0); n.wins = []; n.flash.fill(0); n.news = 0; }); hubs.forEach(h => { h.n = 0; }); cursor = 0;
        d.people.forEach(([id, name, ioc], i) => {
          let n = people.get(id); found.add(id);
          if (!n) { n = { id, name, ioc, x: W / 2, y: H / 2, px: 0, py: 0, sx: 0, sy: 0, vx: 0, vy: 0, r: 0, n: 0, shown: 0, grow: 0, per: [0, 0, 0, 0], wide: [0, 0, 0, 0], flash: [0, 0, 0, 0], hue: [0, 0, 0, 0], dull: [1, 1, 1, 1], lit: 1, glow: 0, red: 0, offx: 0, offy: 0, tox: 0, toy: 0, gx: 0, gy: 0, gr: 0, side: -1, box: null, here: null, slams: 0, only: 0, about: -1, told: 0, say: 0, all: [0, 0, 0, 0], total: 0, whole: 0, seen: 0, named: false, fresh: true, tag: null, spot: -1, label: name, long: 60, ox: 0, oy: 0, tx: 0, ty: 0, news: 0, wins: [] }; people.set(id, n); }
          n.order = i;
        });
        const same = new Map(); people.forEach(n => { const s = last(n.name); same.set(s, (same.get(s) || 0) + (found.has(n.id) ? 1 : 0)); }); people.forEach(n => { n.twin = same.get(last(n.name)) > 1; });
        wins.sort((a, b) => a.at - b.at).forEach((w, i) => { w.who = people.get(w.id); w.on = () => i < cursor; w.who.wins.push(w); });
        people.forEach(n => { n.all = [0, 0, 0, 0]; n.wins.forEach(w => { n.all[w.slam]++; }); n.total = n.wins.length; n.whole = n.all.filter(x => x).length; });
        measure();
        chosen = named(); if (chosen && !chosen.hub && !found.has(chosen.id)) chosen = null;
        opener.textContent = `All ${d.people.length} champions`; view = ''; over = current = null; remember();
        plan(); const to = keepYear === null ? d.last - start() : clamp(Math.round(keepYear) - start(), 0, d.last - start());
        if (!tl) { tl = TV.timeline(time, timing()); tl.el.append(rest); tl.set(to); } else tl.reset(timing(), to);
        if (chosen && !open) show(true); else fillPanel(true);
        fame(); opening = true; if (!begun) begin(); else if (TV.reduced()) finish(); else { pace = 99; stir(); if (again) tl.play(); }
      },
      session() { read(); if (begun) draw(1, 0, settled); },
      print() { if (!data) return; seen = true; begin(); finish(); },
      destroy() { cancelAnimationFrame(raf); raf = 1; clearTimeout(hushed); clearTimeout(panelWait); clearTimeout(restAt); clearTimeout(lookAt); eye.disconnect(); frameSize.disconnect(); around.disconnect(); if (tl) tl.destroy(); document.removeEventListener('visibilitychange', wake); document.removeEventListener('pointerdown', away); document.removeEventListener('keydown', escape); removeEventListener('_dashprivate_pushstate', follow); removeEventListener('scroll', forget); removeEventListener('afterprint', repaint); },
    };
  });
})();
