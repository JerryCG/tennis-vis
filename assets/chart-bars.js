/* Ranked bars. Rows are real HTML (links and text), so they work with a keyboard and a screen reader.
   Data: tennisvis/charts/moving.py, bars(). New data moves the rows to their new places and counts the numbers up or down.
   All motion is transform and opacity: a bar is as wide as its row and slides in from the left behind a clip. */
(function () {
  'use strict';
  const TV = window.TV, TIME = 850, GAP = 8;
  const pen = document.createElement('canvas').getContext('2d');
  const measure = (font, text) => { pen.font = font; return pen.measureText(text).width; };
  /* The easing of chart-bars.css, so that a number and its bar arrive together. */
  const ease = (() => {
    const N = 80, xs = [], ys = [], at = (t, a, b) => 3 * (1 - t) * (1 - t) * t * a + 3 * (1 - t) * t * t * b + t * t * t;
    for (let i = 0; i <= N; i++) { xs.push(at(i / N, .33, .12)); ys.push(at(i / N, .02, 1)); }
    return x => { if (x <= 0) return 0; if (x >= 1) return 1; let i = 1; while (xs[i] < x) i++; return ys[i - 1] + (ys[i] - ys[i - 1]) * (x - xs[i - 1]) / (xs[i] - xs[i - 1]); };
  })();
  /* A person's name that fits: "Juan Martin del Potro", "J. Martin del Potro", "J. M. del Potro"; "A. Davidovich Fokina", "Davidovich Fokina". */
  const shorten = (name, font, room) => {
    const words = name.trim().split(/\s+/), n = words.length, short = k => words.map((w, i) => i < k ? w[0] + '.' : w).join(' ');
    const small = words.findIndex(w => w[0] !== w[0].toUpperCase()), last = small > 0 ? small : n - 1;
    const tries = [name, short(1), ...(small > 0 ? [short(last)] : n > 2 ? [words.slice(1).join(' ')] : []), `${words[0][0]}. ${words.slice(last).join(' ')}`];
    return n < 2 ? name : tries.slice(0, -1).find(t => measure(font, t) <= room) || tries.slice(0, -1).find(t => measure(font, t) * 14 / 15 <= room) || tries.pop();
  };

  TV.chart('bars', el => {
    const key = TV.el('div', 'tv-key'), list = TV.el('ol', 'bars-list'), none = TV.el('p', 'tv-error'), more = TV.el('p', 'note');
    el.append(key, list, none, more);
    const rows = new Map();
    let data, num, format, shown = false, seen = false, width = 0, names = 0, raf = 0, tapped = false, short = false;
    const text = v => num.format(v) + (data.unit || '');
    const said = (r, b = short) => b && r.brief || r.text || text(r.value);       // what stands at the end of a bar. A row can bring shorter words for bars that have little room
    const step = () => data.step || 38, base = () => data.base || 0;
    const max = () => (data.max || Math.max(...data.rows.map(r => r.value), base())) - base() || 1;
    const move = (node, x, y) => { node.style.transform = `translate(${x}px, ${y || 0}px)`; };

    /* ---- tooltip: by mouse, by tap and by keyboard ---- */
    const facts = r => r.tip || (r.parts ? data.keys.map((k, i) => [k.name, num.format(r.parts[i]), `var(--s${k.slot})`]) : null);
    const tell = (it, at) => { const f = facts(it.row); if (f || it.cut) TV.tip.show(at, { title: it.row.name, flag: it.row.ioc, rows: f || [] }); };
    const away = e => { if (tapped && !list.contains(e.target)) { tapped = false; TV.tip.hide(); } };
    document.addEventListener('pointerdown', away);

    function make(r) {
      const li = TV.el('li'), place = TV.el('span', 'bars-place'), who = TV.el('div', 'bars-who'), track = TV.el('div', 'bars-track');
      const clip = TV.el('div', 'bars-clip'), veil = TV.el('i', 'bars-veil'), bar = TV.el('div', 'bars-bar'), end = TV.el('div', 'bars-end'), val = TV.el('b', 'bars-val'), note = TV.el('span', 'bars-note');
      if (r.ioc !== undefined) { const f = new Image(22, 22); f.src = TV.flag(r.ioc); f.alt = ''; f.loading = 'lazy'; who.append(f); }
      const name = r.href ? TV.link(r.href, r.name) : TV.el('span', '', r.name), said = TV.el('span', 'bars-said');
      val.setAttribute('aria-hidden', 'true'); note.setAttribute('aria-hidden', 'true');
      who.append(name); clip.append(veil, bar); end.append(val, note); track.append(clip, end); li.append(place, who, said, track); list.append(li);
      const it = { li, place, name, bar, veil, clip, end, val, note, said, track, segs: [], sig: '', now: base(), cur: 0, row: r };
      li.addEventListener('pointermove', e => { if (e.pointerType !== 'touch') tell(it, e); });
      li.addEventListener('pointerleave', e => { if (e.pointerType !== 'touch') TV.tip.hide(); });
      li.addEventListener('click', e => { if (e.target.closest('a') || matchMedia('(hover: hover)').matches) return; tapped = true; tell(it, e); });
      name.addEventListener('focus', () => { if (!name.matches(':focus-visible')) return; const b = li.getBoundingClientRect(); tell(it, { clientX: b.left + 24, clientY: b.bottom - 6 }); });
      name.addEventListener('blur', TV.tip.hide);
      return it;
    }

    /* The parts of a row that change with the data but do not move. */
    function dress(it, r) {
      it.row = r;
      const slot = r.slot || data.slot || 1; it.li.style.setProperty('--c', `var(--s${slot})`); it.li.dataset.slot = slot;
      it.li.classList.toggle('faded', !!r.faded);
      it.place.textContent = r.place || ''; it.note.textContent = r.note || '';
      it.said.textContent = [r.text || text(r.value), r.note, ...(facts(r) || []).map(f => `${f[0]} ${f[1]}`)].filter(Boolean).join(', ');
      const sig = r.parts ? data.keys.map(k => k.slot).join() : '';
      if (sig === it.sig) return;
      it.sig = sig; it.segs.forEach(s => s.node.remove());
      it.segs = r.parts ? data.keys.map((k, i) => {
        const node = TV.el('div', 'bars-seg'), n = TV.el('b'); n.setAttribute('aria-hidden', 'true');
        node.style.setProperty('--c', `var(--s${k.slot})`); node.dataset.slot = k.slot; node.style.zIndex = data.keys.length - i; node.append(n); it.clip.append(node); move(node, it.cur - width);
        return { node, n };
      }) : [];
      it.bar.hidden = !!r.parts;
    }

    /* Sizes for the rows of the data: how wide the names are, how long each bar, and where its number and words stand. */
    function plan() {
      const all = data.rows, S = step(), small = width < 600, split = !!data.keys, size = S < 34 ? 17 : 19;
      const nameFont = `500 ${small ? 15 : 16}px "Source Sans 3", sans-serif`, valFont = `800 ${size}px Archivo, sans-serif`, noteFont = '400 15px "Source Sans 3", sans-serif';
      const lead = (all.some(r => r.place) ? small ? 25 : 30 : 0) + (all.some(r => r.ioc !== undefined) ? small ? 29 : 31 : 0) + 12;
      const who = Math.floor(Math.min(Math.max(48, ...all.map(r => measure(nameFont, r.name))) + lead + 3, width * (small ? .52 : .46))), room = width - who;
      const broad = b => all.map(r => measure(valFont, said(r, b)) * 1.08 + 1); let brief = false, wide = broad(false);
      const words = all.map(r => r.note ? measure(noteFont, r.note) + 12 : 0), part = all.map(r => Math.min(1, Math.max(0, (r.value - base()) / max())));
      const best = Math.max(...part, 0) || 1, inside = i => wide[i] + 2 * GAP + 2;
      /* The largest scale at which every row has room for its number, in the bar or after it, and for its words. */
      const fit = notes => {
        const need = (i, out) => (out ? wide[i] + GAP + 2 : 0) + (notes ? words[i] : 0); let s = room, was = 0;
        while (s !== was) { was = s; s = all.reduce((x, r, i) => part[i] ? Math.min(x, (room - 1 - need(i, split || was * part[i] < inside(i))) / part[i]) : x, was); }
        return s;
      };
      let notes = words.some(Boolean), scale = fit(notes);
      if (scale * best < 110 && all.some(r => r.brief)) { brief = true; wide = broad(true); scale = fit(notes); }
      if (notes && scale * best < 78) { notes = false; scale = fit(false); }      // too narrow: the words are in the tooltip
      const after = i => notes ? words[i] : 0;
      const row = all.map((r, i) => {
        const w = shown ? Math.max(r.value > base() ? 3 : 0, Math.round(scale * part[i])) : 0, out = split || !shown || w < inside(i);
        const taken = (out ? wide[i] + GAP + 6 : 0) + (after(i) && after(i) + 6);      // the line of the row starts again after the words, unless only a stub is left
        return { w, out, val: out ? wide[i] + 2 * GAP : 0, note: out ? wide[i] + GAP + 2 : 0, hide: room - w - taken < 30 ? room : taken };
      });
      return { S, small, size, nameFont, lead, who, notes, brief, scale, wide, row };
    }
    function place(p) {
      names = p.who;
      if (short !== p.brief) { short = p.brief; data.rows.forEach(r => { const it = rows.get(r.id); if (r.brief && it.now === r.value) it.val.textContent = it.wrote = said(r); }); }
      list.style.setProperty('--who', `${p.who}px`); list.style.setProperty('--step', `${p.S}px`); list.style.setProperty('--size', `${p.size}px`);
      list.style.height = `${data.rows.length * p.S}px`; list.classList.toggle('quiet', !p.notes); list.classList.toggle('small', p.small);
      data.rows.forEach((r, i) => {
        const it = rows.get(r.id), to = p.row[i], space = p.who - p.lead;
        if (it.recount) { it.now = base() + it.cur / p.scale * max(); it.recount = false; }
        const fits = r.href && r.href.startsWith('/player/') ? shorten(r.name, p.nameFont, space) : r.name;
        if (it.name.textContent !== fits) it.name.textContent = fits;
        it.name.style.fontSize = p.small && measure(p.nameFont, fits) > space ? '14px' : '';
        it.cut = fits !== r.name; if (it.cut) { it.name.title = r.name; it.name.setAttribute('aria-label', r.name); } else { it.name.removeAttribute('title'); it.name.removeAttribute('aria-label'); }
        it.li.style.zIndex = data.rows.length - i; it.li.style.opacity = 1; move(it.li, 0, i * p.S); move(it.track, p.who);
        it.w = to.w; move(it.bar, to.w - width); move(it.end, to.w); move(it.veil, to.w); it.veil.style.width = `${to.hide}px`;
        it.val.classList.toggle('out', to.out); move(it.val, to.val); move(it.note, to.note);
        if (it.segs.length) pieces(it, r, to.w);
      });
    }
    /* Pieces lie on top of each other, the first one in front, each ending where the next begins. One title never gets too thin to see. */
    function pieces(it, r, w) {
      const total = r.parts.reduce((a, b) => a + b, 0) || 1, size = r.parts.map(p => p ? Math.max(shown ? 5 : 0, w * p / total) : 0);
      size[size.indexOf(Math.max(...size))] -= size.reduce((a, b) => a + b, 0) - w;
      const last = r.parts.reduce((a, p, k) => p ? k : a, 0); let x = 0;
      it.segs.forEach((s, k) => {
        s.x = x += size[k]; move(s.node, x - width);
        s.node.classList.toggle('none', !r.parts[k]); s.node.classList.toggle('last', k === last);
        s.n.textContent = r.parts[k] || ''; s.n.classList.toggle('on', size[k] > measure('700 19px Archivo, sans-serif', String(r.parts[k])) + 14);
      });
    }

    function count(delay) {
      cancelAnimationFrame(raf);
      const start = performance.now(), quick = TV.reduced() || !seen, its = data.rows.map(r => rows.get(r.id));
      its.forEach((it, i) => { it.from = it.now; it.was = it.cur; it.wrote = null; it.at = start - i % 4 * 12; });
      const tick = now => {
        let busy = false;
        its.forEach((it, i) => {
          const t = quick ? 1 : (now - start - i * delay) / TIME, f = ease(t), done = t >= 1;
          busy = busy || !done;
          it.now = it.from + (it.row.value - it.from) * f; it.cur = it.was + (it.w - it.was) * f;
          if (!done && now - it.at < 45) return;         // drawing outlined text is the dear part, and nobody reads faster: rows take turns
          it.at = now;
          const s = done ? said(it.row) : text(it.now);
          if (s !== it.wrote) { it.wrote = s; it.val.textContent = s; }
        });
        if (busy) raf = requestAnimationFrame(tick); else settle();
      };
      tick(start);
    }
    /* Reading order follows the ranking. The nodes move once the rows stand still, because moving a node stops its motion. */
    function settle() {
      const order = data.rows.map(r => rows.get(r.id).li), had = document.activeElement;
      if (order.some((li, i) => list.children[i] !== li)) { list.append(...order); if (had && list.contains(had) && had !== document.activeElement) had.focus({ preventScroll: true }); }
    }

    /* Bars grow the first time they are seen. Away from the screen new data is simply put in place. */
    const eye = new IntersectionObserver(all => { const x = all.at(-1);
      seen = x.isIntersecting;
      if (shown || !data || !seen || (x.intersectionRatio < .12 && x.intersectionRect.height < 180)) return;
      shown = true;
      const delay = Math.min(30, 420 / data.rows.length);
      data.rows.forEach((r, i) => rows.get(r.id).li.style.setProperty('--wait', `${i * delay}ms`));
      place(plan()); count(delay);
    }, { threshold: [0, .05, .12, .3] });
    eye.observe(el);
    const still = () => { list.classList.add('still'); place(plan()); void list.offsetWidth; list.classList.remove('still'); };
    document.fonts.ready.then(() => { if (data && el.isConnected) place(plan()); });
    /* Paper has another width than the screen, so there lengths are shares of the row. Planned for a narrow page, so that every number has its place. */
    function paper() {
      const was = seen; seen = false; shown = true; width = Math.min(el.clientWidth, 620); still(); count(0); seen = was;
      const share = x => `(100% - ${names}px) * ${x / (width - names)}`;
      rows.forEach(it => {
        it.bar.style.transform = `translateX(calc(${share(it.w)} - 100%))`; it.segs.forEach(s => { s.node.style.transform = `translateX(calc(${share(s.x)} - 100%))`; });
        it.veil.style.transform = it.end.style.transform = 'none'; it.veil.style.left = `calc(${share(it.w)} - 1px)`; it.end.style.left = `calc(${share(it.w)} - ${16 * it.w / (width - names)}px)`;
      });
    }
    const back = () => { if (!data) return; width = el.clientWidth; rows.forEach(it => { it.veil.style.left = it.end.style.left = ''; }); still(); };
    addEventListener('afterprint', back);

    return {
      update(d, first) {
        const keep = new Set(d.rows.map(r => r.id)), slots = new Map();
        rows.forEach(it => { if (!keep.has(it.row.id)) slots.set(it.li.dataset.at, it); });
        data = d; width = el.clientWidth;
        num = new Intl.NumberFormat('en-US', { minimumFractionDigits: d.digits || 0, maximumFractionDigits: d.digits || 0, useGrouping: !d.plain });
        const now = [d.unit, d.digits, d.base, d.max].join(), changed = !first && now !== format; format = now;
        const legend = d.keys && d.keys.length > 1 && d.rows.length ? d.keys : [];
        key.replaceChildren(...legend.map(k => { const s = TV.el('span'), i = TV.el('i'); i.style.background = `var(--s${k.slot})`; s.append(i, k.name); return s; })); key.hidden = !legend.length;
        const p = plan();
        d.rows.forEach((r, i) => {
          let it = rows.get(r.id);
          if (!it) {
            it = make(r); rows.set(r.id, it); it.li.classList.add('new');
            const was = slots.get(String(i));        // takes over the bar of a row that leaves from the same place, or comes up from below
            if (was) { it.now = was.now; it.cur = was.cur; was.li.classList.add('under'); }
            move(it.li, 0, (shown && !was ? d.rows.length : i) * p.S); it.li.style.opacity = shown ? 0 : 1; move(it.track, names); move(it.bar, it.cur - width); move(it.end, it.cur); move(it.veil, it.cur);
            const out = !was || was.val.classList.contains('out'); move(it.val, out ? p.row[i].val || p.wide[i] + 2 * GAP : 0); move(it.note, out ? p.row[i].note || p.wide[i] + GAP + 2 : 0);
            dress(it, r); if (was) it.segs.forEach((s, k) => { if (was.segs[k]) move(s.node, (s.x = was.segs[k].x) - width); });
          }
          it.recount = changed && shown; it.li.dataset.at = i; it.li.style.setProperty('--wait', '0ms');
          dress(it, r);
        });
        rows.forEach((it, id) => { if (!keep.has(id)) { rows.delete(id); it.li.style.zIndex = 0; it.li.style.opacity = it.li.classList.contains('under') ? 1 : 0; it.li.classList.add('gone'); setTimeout(() => it.li.remove(), TV.reduced() || !seen ? 0 : 420); } });
        none.textContent = d.rows.length ? '' : d.empty || 'Nothing matches this selection.'; none.hidden = !!d.rows.length; more.textContent = d.more || ''; more.hidden = !d.more;
        if (seen || !shown) { void list.offsetWidth; place(p); } else still();
        d.rows.forEach(r => rows.get(r.id).li.classList.remove('new'));
        if (shown) count(0); else { settle(); eye.unobserve(el); eye.observe(el); }
      },
      session() { list.classList.add('still'); void list.offsetWidth; list.classList.remove('still'); },       // colours change at once
      resize(w) { if (!data || w === width || TV.printing) return; width = w; still(); },
      print() { if (data) paper(); },
      destroy() { cancelAnimationFrame(raf); eye.disconnect(); document.removeEventListener('pointerdown', away); removeEventListener('afterprint', back); },
    };
  });
})();
