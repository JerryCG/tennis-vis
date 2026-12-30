/* TennisVis core: day and night sessions, live charts, tooltip, timeline.
   Charts register themselves with TV.chart(kind, factory) and appear wherever the page has
   <div data-tv="kind" data-src="/feed/..."> or data-json="...". See AGENTS.md, "Live charts". */
(function () {
  'use strict';
  const TV = window.TV = window.TV || {};
  const root = document.documentElement;

  /* ---- small helpers ---- */
  TV.reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
  TV.flag = ioc => `/assets/flags/${/^[A-Z]{3}$/.test(ioc || '') ? ioc : 'none'}.svg`;
  TV.num = x => Math.round(x).toLocaleString('en-US');
  TV.el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
  TV.date = (iso, style) => new Date(iso + 'T12:00:00').toLocaleDateString('en-GB', style || { day: 'numeric', month: 'short', year: 'numeric' });
  TV.store = {
    get(k, or) { try { const v = localStorage.getItem('tv-' + k); return v == null ? or : JSON.parse(v); } catch (e) { return or; } },
    set(k, v) { try { localStorage.setItem('tv-' + k, JSON.stringify(v)); } catch (e) { /* private window */ } },
  };
  /* Open one of the site's own pages without reloading, as dcc.Link does. */
  TV.go = href => {
    history.pushState({}, '', href);
    window.dispatchEvent(new CustomEvent('_dashprivate_pushstate'));
    window.scrollTo(0, 0);
  };
  /* A link that works like dcc.Link, with new tabs still possible. */
  TV.link = (href, text, cls) => {
    const a = TV.el('a', cls, text); a.href = href;
    a.addEventListener('click', e => { if (e.button || e.ctrlKey || e.metaKey || e.shiftKey) return; e.preventDefault(); TV.go(href); });
    return a;
  };

  /* ---- the address ----
     Pages write their choices into the address with TV.note, which Dash does not notice. `step` adds a step to the browser's history.
     Dash then still remembers the older address and does nothing when a link or the back button leads to it: build the page again for it. */
  let noted = null;
  TV.note = (href, step) => { history[step ? 'pushState' : 'replaceState'](history.state, '', href); noted = location.pathname + location.search; if (step) left(); };
  const rebuild = e => {
    const at = window.dash_component_api && window.dash_component_api.getLayout('_pages_location'), here = location.pathname + location.search;
    const quiet = e.type === 'popstate' && (!noted || noted === here); noted = null;
    if (quiet || !at || at.props.pathname + (at.props.search || '') !== here) return;
    window.dash_clientside.set_props('_pages_content', { children: [] });
    window.dash_clientside.set_props('_pages_location', { search: location.search });
  };
  addEventListener('popstate', rebuild); addEventListener('_dashprivate_pushstate', rebuild);
  /* A link to a place on the same page only scrolls. Dash would take it for a new address. */
  document.addEventListener('click', e => {
    const a = e.target.closest && e.target.closest('a[href^="#"]'), to = a && document.getElementById(a.hash.slice(1));
    if (!to || e.button || e.ctrlKey || e.metaKey || e.shiftKey) return;
    e.preventDefault(); TV.note(a.hash);
    if (to.tabIndex < 0) to.tabIndex = -1;
    to.focus({ preventScroll: true }); to.scrollIntoView();
  });

  /* ---- arriving ----
     The charts of a new page are still growing. So go to a place again whenever the page changes its height, for four seconds or until the visitor takes over. */
  let leave = () => {};
  const stay = go => {
    leave(); const end = new AbortController(), grows = new ResizeObserver(go), late = setTimeout(() => leave(), 4000);
    leave = () => { leave = () => {}; clearTimeout(late); grows.disconnect(); end.abort(); };
    for (const by of ['wheel', 'pointerdown', 'keydown']) addEventListener(by, () => leave(), { signal: end.signal });
    grows.observe(document.getElementById('content'));
  };
  /* An address with #part opens there. */
  TV.arrive = name => {
    const at = document.getElementById(name || location.hash.slice(1) || ' '), page = document.getElementById('content');
    if (!at || at === page || !page.contains(at)) return null;
    stay(() => at.scrollIntoView({ behavior: 'instant' })); return at;
  };
  /* The Back button leads to the place where the visitor was. The browser tries that while the page before is still there, which is often too short. */
  const entry = () => window.navigation && navigation.currentEntry && navigation.currentEntry.key, places = new Map(), opened = new Map();      // opened: which lists under "Show all" were open when the visitor left
  const near = b => b.closest('[id]').id, open = b => b.getAttribute('aria-expanded') === 'true';
  const each = () => { const all = [...document.querySelectorAll('#content .show-all')]; return all.map(b => [b, near(b) + ' ' + all.filter(x => near(x) === near(b)).indexOf(b)]); };      // each button and its name on the page
  const unfold = list => each().forEach(([b, name]) => { if (open(b) !== list.includes(name)) turn(b); });
  let at = entry();        // the step of the history that the page on the screen belongs to
  const left = () => { if (at) opened.set(at, each().filter(([b]) => open(b)).map(([, name]) => name)); at = entry(); };
  let followed = false, back = null, lists = [], shown = '', held = '';      // the path of the page that is open, and the last control that had the focus
  addEventListener('focusin', e => { const c = e.target; held = c.type === 'radio' && c.name ? `input[name="${CSS.escape(c.name)}"]:checked` : c.id ? '#' + CSS.escape(c.id) : c.classList[0] ? `#content .${CSS.escape(c.classList[0])}` : ''; });
  addEventListener('scroll', () => { const at = entry(); if (at) places.set(at, scrollY); }, { passive: true });
  addEventListener('popstate', () => { left(); leave(); followed = false; back = places.get(entry()) ?? null; lists = opened.get(entry()) || []; });
  addEventListener('_dashprivate_pushstate', () => { left(); leave(); followed = true; back = null; lists = []; setTimeout(() => { if (followed) TV.arrive(); }); });       // also a link to a part of the page that is open
  /* A new page is there (called by app.py). The link that led to it is gone with the old page, or is another one now, because pages share their first elements.
     So the focus goes to the title, or to the part that the address names. A page that puts it into a field of its own keeps it there,
     and a choice that only changes the same page keeps the focus on its control. */
  TV.opened = () => requestAnimationFrame(() => {
    nameChoices(); const y = back, list = lists, link = followed, part = y == null && !list.length ? TV.arrive() : stay(() => { unfold(list); if (y != null) scrollTo({ top: y, behavior: 'instant' }); }); followed = false; back = null; lists = [];
    const named = document.querySelector('#content .stack[data-title]'); if (named) setTimeout(() => { if (named.isConnected) document.title = named.dataset.title + ' | 果子狸のTennisVis'; }, 60);      // a moment after Dash has written the name of the page
    const on = document.activeElement, same = shown === location.pathname && !part && held && document.querySelector(held), to = part || same || document.querySelector('#content h1'); shown = location.pathname;
    if (link && to && to !== on && (on === document.body || on.matches('#menu .find, #content :not(input, textarea)'))) { if (to.tabIndex < 0) to.tabIndex = -1; to.focus({ preventScroll: true }); }
  });

  /* ---- "Show all" and folded controls ---- see show_all() and fold() in tennisvis/ui.py */
  document.addEventListener('click', e => {
    const b = e.target.closest && e.target.closest('.show-all, .fold-button'); if (!b) return;
    if (b.matches('.fold-button')) { const f = b.parentNode, to = f.dataset.open !== 'true'; f.dataset.open = String(to); b.setAttribute('aria-expanded', String(to)); return; }
    turn(b); const box = b.previousElementSibling;
    if (box.classList.contains('cut') && box.getBoundingClientRect().top < 0) box.scrollIntoView();
  });
  function turn(b) {
    const all = !b.previousElementSibling.classList.toggle('cut'); b.dataset.more = b.dataset.more || b.textContent;
    b.textContent = all ? 'Show fewer' : b.dataset.more; b.setAttribute('aria-expanded', String(all));
  }

  /* ---- phones ---- one listener for the whole site: a page with data-small="<id of a dcc.Store>" hears when the screen becomes small or wide */
  const small = matchMedia('(max-width: 760px)');
  TV.small = () => small.matches;
  small.addEventListener('change', () => document.querySelectorAll('[data-small]').forEach(el => window.dash_clientside.set_props(el.dataset.small, { data: small.matches })));

  /* ---- sessions ---- */
  const system = matchMedia('(prefers-color-scheme: light)');
  const listeners = new Set();
  TV.session = () => root.dataset.theme === 'day' ? 'day' : 'night';
  TV.onSession = fn => { listeners.add(fn); return () => listeners.delete(fn); };
  /* Night colours sent by Python go through TV.tint. */
  const DAY = window.TV_DAY || {};
  const hex2 = n => Number(n).toString(16).padStart(2, '0');
  TV.tint = c => {
    if (TV.session() !== 'day' || typeof c !== 'string') return c;
    const low = c.toLowerCase();
    if (DAY[low]) return DAY[low];
    const m = /^rgba\((\d+), ?(\d+), ?(\d+), ?([\d.]+)\)$/.exec(low);
    const day = m && DAY['#' + hex2(m[1]) + hex2(m[2]) + hex2(m[3])];
    return day ? `rgba(${parseInt(day.slice(1, 3), 16)},${parseInt(day.slice(3, 5), 16)},${parseInt(day.slice(5, 7), 16)},${m[4]})` : c;
  };

  const mark = () => {
    document.querySelector('meta[name=theme-color]').content = getComputedStyle(root).getPropertyValue('--page');     // the status bar above the installed app
    document.querySelectorAll('.session').forEach(b => {
      const day = TV.session() === 'day';
      b.setAttribute('aria-pressed', String(day));
      b.title = day ? 'Day session. Switch to night' : 'Night session. Switch to day';
      b.setAttribute('aria-label', b.title);
    });
  };
  const apply = to => { root.dataset.theme = to; mark(); listeners.forEach(fn => fn(to)); };
  TV.setSession = (to, from) => {
    if (to === TV.session()) return;
    if (!document.startViewTransition || TV.reduced() || !from) return apply(to);
    const r = from.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    const reach = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
    document.startViewTransition(() => apply(to)).ready.then(() => root.animate(
      { clipPath: [`circle(0 at ${x}px ${y}px)`, `circle(${reach}px at ${x}px ${y}px)`] },
      { duration: 620, easing: 'cubic-bezier(.3,0,.2,1)', pseudoElement: '::view-transition-new(root)' })).catch(() => {});
  };
  document.addEventListener('click', e => {
    const b = e.target.closest && e.target.closest('.session');
    if (!b) return;
    const to = TV.session() === 'day' ? 'night' : 'day';
    TV.store.set('session', to);
    TV.setSession(to, b);
  });
  system.addEventListener('change', () => { if (!TV.store.get('session')) apply(system.matches ? 'day' : 'night'); });
  /* paper is white: print in the day session */
  let lent = false;       // the day session is only on loan
  TV.printing = false;
  addEventListener('beforeprint', () => {
    TV.printing = true; lent = TV.session() === 'night'; if (lent) apply('day');
    TV.paper([...document.querySelectorAll('main .graph-box, main .dash-graph')].filter(x => !x.parentNode.closest('.graph-box')));
  });
  /* A chart keeps the size it has on the screen and is made smaller as a whole, see "Paper" in style.css. */
  TV.shrink = w => Math.min(1, Math.floor(690 / w * 64) / 64);       // in steps of 1/64: browsers print a canvas only in these sizes
  TV.paper = charts => charts.forEach(x => {
    const w = x.clientWidth, h = x.clientHeight; if (!w) return;
    x.classList.add('tv-paper'); x.style.setProperty('--wide', w + 'px'); x.style.setProperty('--tall', h + 'px'); x.style.setProperty('--paper', TV.shrink(w));
  });
  addEventListener('afterprint', () => {
    TV.printing = false; if (lent) apply('night'); lent = false;
    document.querySelectorAll('.tv-paper').forEach(x => { x.classList.remove('tv-paper'); for (const k of ['--wide', '--tall', '--paper']) x.style.removeProperty(k); });
  });

  /* ---- Plotly charts: always sent in night colours, recoloured here ---- */
  const DATA = new Set(['x', 'y', 'z', 'customdata', 'hovertext', 'ids', 'lat', 'lon', 'locations', 'hovertemplate', 'meta']);
  const recolour = (v, key) => {
    if (typeof v === 'string') return v[0] === '#' || v.startsWith('rgba') ? TV.tint(v) : v;
    if (!v || typeof v !== 'object' || ArrayBuffer.isView(v) || DATA.has(key)) return v;
    if (Array.isArray(v)) return typeof v[0] === 'number' ? v : v.map(x => recolour(x));
    const out = {}; for (const k in v) out[k] = recolour(v[k], k); return out;
  };
  const wrap = P => {
    if (!P || P.__tv || !P.react) return P;
    P.__tv = true;
    const react = P.react, animate = P.animate;
    const node = g => typeof g === 'string' ? document.getElementById(g) : g;
    const draw = (gd, f, time) => {
      const l = recolour(f.layout);
      if (l && (time === 0 || TV.reduced())) delete l.transition;       // with a duration of 0 Plotly would still finish a moment later, too late for paper
      return react.call(P, gd, { ...f, data: recolour(f.data), layout: l });
    };
    /* Dash waits for every move to end before it starts the next, so quick choices would queue up. Here a new figure waits only for the move that is
       running, and the newest one replaces those that wait. The first drawing is not a move. */
    const move = (el, f) => {
      const done = draw(el, f), late = new Promise(r => setTimeout(r, 2000)), end = () => { const next = el.__next; el.__next = null; el.__moving = !!next; if (next && el.isConnected) move(el, next); };
      el.__moving = true; Promise.race([done, late]).then(end, end);
      return done;
    };
    P.react = function (gd, fig, layout, config) {
      const f = Array.isArray(fig) || !fig ? { data: fig, layout, config } : fig, el = node(gd), first = !el || !el._fullLayout;
      if (el) el.__tv = f;
      if (first) return draw(gd, f);
      if (el.__moving) el.__next = f; else move(el, f);
      return Promise.resolve(el);
    };
    P.animate = function (gd, frames, opts) {
      const el = node(gd);
      if (el && frames && frames.data) { el.__tv = { ...(el.__tv || {}), data: frames.data, layout: frames.layout }; frames = { ...frames, data: recolour(frames.data), layout: recolour(frames.layout) }; }
      return animate.call(P, gd, frames, opts);
    };
    TV.onSession(() => document.querySelectorAll('.js-plotly-plot').forEach(gd => {
      if (gd.__tv) draw(gd, gd.__tv, 0);
    }));
    return P;
  };
  let plotly = wrap(window.Plotly);
  Object.defineProperty(window, 'Plotly', { configurable: true, get: () => plotly, set: v => { plotly = wrap(v); } });

  /* ---- tooltip: one for the whole page, filled with text only ---- */
  let tip;
  TV.tip = {
    /* at: a pointer event or {clientX, clientY}. info: {title, flag, rows: [[label, value, colour]], note} */
    show(at, info) {
      if (!tip) { tip = TV.el('div', 'tv-tip'); tip.setAttribute('role', 'status'); document.body.append(tip); }
      const head = TV.el('div', 'tv-tip-head');
      if (info.flag) { const i = new Image(18, 18); i.src = TV.flag(info.flag); i.alt = ''; head.append(i); }
      head.append(TV.el('strong', '', info.title));
      const parts = [head];
      (info.rows || []).forEach(([label, value, colour]) => {
        const r = TV.el('div', 'tv-tip-row');
        if (colour) { const k = TV.el('i'); k.style.background = colour; r.append(k); }
        r.append(TV.el('b', '', value), TV.el('span', '', label)); parts.push(r);
      });
      if (info.note) parts.push(TV.el('div', 'tv-tip-note', info.note));
      tip.replaceChildren(...parts); tip.classList.add('on');
      const w = tip.offsetWidth, h = tip.offsetHeight, gap = 14;
      const x = at.clientX + gap + w > innerWidth - 6 ? at.clientX - gap - w : at.clientX + gap;
      const y = at.clientY + gap + h > innerHeight - 6 ? at.clientY - gap - h : at.clientY + gap;
      tip.style.transform = `translate(${Math.max(6, x)}px, ${Math.max(6, y)}px)`;
    },
    hide() { if (tip) tip.classList.remove('on'); },
  };
  /* any element of a page: data-tip='{"title": ..., "rows": [[label, value]], "note": ...}' */
  let tipped = null, touch = false;
  const tipOf = e => e.target.closest ? e.target.closest('[data-tip]') : null;
  const tipOn = (e, at) => { const t = tipOf(e); if (t && at) { tipped = t; TV.tip.show(at, JSON.parse(t.dataset.tip)); } else if (tipped) tipOff(); };
  const tipOff = () => { tipped = null; TV.tip.hide(); };
  document.addEventListener('pointerdown', e => { touch = e.pointerType === 'touch'; }, true);
  document.addEventListener('pointermove', e => { if (e.pointerType !== 'touch') tipOn(e, e); });
  document.addEventListener('focusin', e => { const t = tipOf(e), r = t && t.getBoundingClientRect(); tipOn(e, r && e.target.matches(':focus-visible') ? { clientX: r.right, clientY: r.top } : null); });
  document.addEventListener('click', e => { const t = tipOf(e); if (touch && t && t !== tipped && !t.closest('a, button')) tipOn(e, e); else if (tipped) tipOff(); });       // a finger taps, and taps again to close
  /* It goes when anything scrolls, also a table in the page, and when the browser takes a finger for a swipe. */
  addEventListener('scroll', tipOff, { passive: true, capture: true }); document.addEventListener('pointercancel', tipOff);

  /* An open Dash dropdown puts the focus on the chosen option, where letters do nothing: send them to its search box. */
  document.addEventListener('keydown', e => {
    const open = e.target.closest && e.target.closest('.dash-dropdown-content'), box = open && open.querySelector('.dash-dropdown-search');
    if (box && e.target !== box && e.key.length === 1 && e.key !== ' ' && !e.ctrlKey && !e.metaKey && !e.altKey) box.focus();
  }, true);

  /* Screen readers: a group of choices and a dropdown carry the name that stands above them, or the one that the box around them gives as data-name. */
  let named = 0;
  const nameChoices = () => document.querySelectorAll('.switch, .dash-checklist, .field .dash-dropdown[aria-labelledby]').forEach(el => {
    const own = el.closest('[data-name]'); if (own) { el.setAttribute('role', 'radiogroup'); el.setAttribute('aria-label', own.dataset.name); return; }
    if (el.closest('[role=group][aria-label]')) return;       // has its own name
    const field = el.closest('.field'), card = el.closest('section, .card');
    const name = field ? field.querySelector('label, .label') : card && card.querySelector('h2, h3') || document.querySelector('main h1');
    if (!name || el.contains(name)) return;
    name.id = name.id || 'tv-name-' + ++named;
    if (el.matches('.dash-dropdown')) { const own = el.getAttribute('aria-labelledby'); if (!own.startsWith(name.id)) el.setAttribute('aria-labelledby', name.id + ' ' + own); return; }
    el.setAttribute('role', el.querySelector('[type=checkbox]') ? 'group' : 'radiogroup'); el.setAttribute('aria-labelledby', name.id);
  });

  /* ---- live charts ---- */
  const kinds = {}, alive = new Map(), answers = new Map();
  /* A request can be lost while the server is being replaced: at every release, and now and then in between.
     All requests of this site only read, so a lost one is asked again, for about eight seconds. */
  const ask = window.fetch, again = async (...given) => {
    for (let wait = 500; ; wait *= 2) {
      try {
        const answer = await ask(...given);
        if (wait > 4000 || ![502, 503, 504].includes(answer.status)) return answer;
      } catch (e) {
        if (wait > 4000 || e.name === 'AbortError') throw e;
      }
      await new Promise(done => setTimeout(done, wait));
    }
  };
  /* A page or a board that takes longer than a moment shows a moving line under the bar, and one that never came says so. Moving charts and the finder say it themselves. */
  const waits = new Set(), gone = new Map();       // gone: the parts of this page that did not come, with the number of the question
  let asked = 0, page = 0;       // page: the question that brought the page on the screen
  const lost = (part, turn, yes) => {
    if (turn < Math.max(page, gone.get(part) || 0)) return;       // it belongs to a page that was left, or the same was asked again
    if (yes) gone.set(part, turn); else if (part.includes('_pages_content')) { page = turn; gone.clear(); } else gone.delete(part);
    const said = document.querySelector('.tv-lost');
    if (!gone.size) return said && said.remove();
    if (said) return;
    const box = TV.el('div', 'tv-lost'), retry = TV.el('button', 'plain', 'Try again'); box.setAttribute('role', 'alert'); retry.onclick = () => location.reload();
    box.append(TV.el('p', '', 'No answer. Is there a connection?'), retry); document.body.append(box);
  };
  window.fetch = async (...given) => {
    if (!String(given[0].url || given[0]).includes('/_dash-update-component')) return again(...given);
    const mine = {}, turn = ++asked, part = (/"output":"((?:[^"\\]|\\.)*)"/.exec(given[1] && given[1].body) || ['', ''])[1], late = setTimeout(() => { waits.add(mine); root.dataset.waits = ''; }, 600);
    try {
      const answer = await again(...given);
      lost(part, turn, answer.status >= 500); return answer;
    } catch (e) {
      if (e.name !== 'AbortError') lost(part, turn, true);
      throw e;
    } finally {
      clearTimeout(late); waits.delete(mine); if (!waits.size) delete root.dataset.waits;
    }
  };

  /* factory(el) builds the chart inside el and returns {update(data, first), resize(width, height), session(name), print(), destroy()}. Only update is required.
     print() draws everything at once, before paper: also what waits to be seen. */
  TV.chart = (kind, factory) => { kinds[kind] = factory; document.querySelectorAll(`[data-tv="${kind}"]`).forEach(mount); };
  TV.load = src => {
    if (!answers.has(src)) {
      if (answers.size > 24) answers.delete(answers.keys().next().value);
      answers.set(src, fetch(src).then(r => { if (!r.ok) throw new Error(`${r.status} ${src}`); return r.json(); }).catch(e => { answers.delete(src); throw e; }));
    }
    return answers.get(src);
  };
  const boxes = new ResizeObserver(list => list.forEach(({ target, contentRect: c }) => {
    const it = alive.get(target);
    if (it && it.chart && it.chart.resize && c.width && (c.width !== it.w || c.height !== it.h)) { it.w = c.width; it.h = c.height; it.chart.resize(c.width, c.height); }
  }));
  function mount(el) {
    const inline = el.dataset.json, src = inline || el.dataset.src, kind = el.dataset.tv;
    let it = alive.get(el);
    if (!it) { it = { chart: null, src: null }; alive.set(el, it); boxes.observe(el); }
    if (!src || it.src === src || !kinds[kind]) return;
    it.src = src; if (!inline) el.dataset.state = 'loading';
    (inline ? Promise.resolve().then(() => JSON.parse(inline)) : TV.load(src)).then(data => {
      if (it.src !== src || !el.isConnected) return;
      const first = !it.chart;
      if (first) { el.replaceChildren(); it.w = el.clientWidth; it.h = el.clientHeight; it.chart = kinds[kind](el); }
      it.chart.update(data, first);
      el.dataset.state = 'ready';
    }).catch(e => {
      console.error(e); if (it.src !== src) return;
      it.src = null; el.dataset.state = 'error';
      if (!it.chart) {
        const again = TV.el('button', 'plain', 'Try again'); again.onclick = () => mount(el);
        el.replaceChildren(TV.el('p', 'tv-error', 'This chart could not load.'), again);
      }
    });
  }
  const drop = el => { const it = alive.get(el); if (!it) return; alive.delete(el); boxes.unobserve(el); if (it.chart && it.chart.destroy) it.chart.destroy(); TV.tip.hide(); };
  const watch = () => {
    document.querySelectorAll('[data-tv]').forEach(mount);
    new MutationObserver(list => {
      let gone = false, choices = false;
      for (const m of list) {
        if (m.type === 'attributes') { mount(m.target); continue; }
        gone = gone || m.removedNodes.length > 0;
        m.addedNodes.forEach(n => { if (n.nodeType !== 1) return; if (n.matches('[data-tv]')) mount(n); n.querySelectorAll('[data-tv]').forEach(mount); if (n.matches('.session') || n.querySelector('.session')) mark(); const here = n.querySelector('.trail a.here'); if (here && here.offsetLeft + here.offsetWidth > here.parentNode.clientWidth - 14) here.parentNode.scrollLeft = here.offsetLeft + here.offsetWidth + 44 - here.parentNode.clientWidth; choices = choices || !!n.querySelector('.switch, .dash-checklist, .dash-dropdown'); });
      }
      if (choices) nameChoices();
      if (gone) for (const el of [...alive.keys()]) if (!el.isConnected) drop(el);
    }).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['data-src', 'data-json'] });
    mark();
  };
  TV.onSession(to => alive.forEach(it => it.chart && it.chart.session && it.chart.session(to)));
  addEventListener('beforeprint', () => alive.forEach(it => it.chart && it.chart.print && it.chart.print()));
  if (document.body) watch(); else addEventListener('DOMContentLoaded', watch);

  /* ---- timeline: play, scrub and set the speed. Shared by the race, the lines and the map ----
     o = {frames, marks: [[position, text]], label(t) for screen readers, pace: frames per second at 1x,
          span: frames in a year, key: remembers the speed, onTime(t, playing)}
     Positions are fractions of frames, so charts can draw between two lists. */
  TV.timeline = (host, o) => {
    const speeds = [0.25, 0.5, 1, 2, 4], last = () => Math.max(0, o.frames - 1);
    let t = 0, playing = false, seen = true, raf = 0, before = 0, speed = TV.store.get('speed-' + o.key, 1), resume = false, finger = null;
    if (!speeds.includes(speed)) speed = 1;
    const bar = TV.el('div', 'tv-timeline');
    const play = TV.el('button', 'tv-play'); play.type = 'button';
    play.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path class="p" d="M7 4.5v15l13-7.5z"/><path class="s" d="M6 4.5h4.5v15H6zM13.5 4.5H18v15h-4.5z"/><path class="r" d="M12 5a7 7 0 1 1-6.6 4.7l2 .7A5 5 0 1 0 12 7v3.2L7.2 6 12 1.8z"/></svg>';
    const rail = TV.el('div', 'tv-rail'); rail.tabIndex = 0; rail.setAttribute('role', 'slider'); rail.setAttribute('aria-label', o.name || 'Date');
    const fill = TV.el('div', 'tv-fill'), head = TV.el('div', 'tv-head'), ticks = TV.el('div', 'tv-ticks');
    rail.append(ticks, fill, head);
    const pace = TV.el('div', 'tv-speed'); pace.setAttribute('role', 'group'); pace.setAttribute('aria-label', 'Speed');
    const name = s => ({ 0.25: '¼×', 0.5: '½×' })[s] || s + '×';
    const buttons = speeds.map(s => {
      const b = TV.el('button', '', name(s)); b.type = 'button';
      if (o.span) b.title = `One year in ${+(o.span / (o.pace * s)).toFixed(1)} seconds`;
      b.onclick = () => { speed = TV.small() && s === speed ? speeds[(speeds.indexOf(s) + 1) % speeds.length] : s; TV.store.set('speed-' + o.key, speed); paint(); };       // phones show only the chosen speed, and a tap goes to the next
      return b;
    });
    pace.append(TV.el('span', '', 'Speed'), ...buttons);
    bar.append(play, rail, pace); host.append(bar);

    let wide = 0, said = {};
    const say = (k, v) => { if (said[k] !== v) { said[k] = v; rail.setAttribute(k, v); } };      // writing an attribute costs a layout, so only when it changes
    const paint = () => {
      const f = last() ? t / last() : 0;
      fill.style.transform = `scaleX(${f})`; head.style.transform = `translate3d(${(f * wide).toFixed(2)}px,0,0)`;
      if (!playing) { say('aria-valuemin', 0); say('aria-valuemax', last()); say('aria-valuenow', Math.round(t)); if (o.label) say('aria-valuetext', o.label(t)); }
      const state = playing ? 'playing' : t >= last() ? 'ended' : 'paused';
      if (bar.dataset.state !== state) { bar.dataset.state = state; play.title = { playing: 'Pause', ended: 'Play from the start', paused: 'Play' }[state]; play.setAttribute('aria-label', play.title); }
      buttons.forEach((b, i) => b.setAttribute('aria-pressed', String(speeds[i] === speed)));
    };
    const move = to => { t = Math.max(0, Math.min(last(), to)); paint(); o.onTime(t, playing); };
    const step = now => {
      raf = 0; if (!playing) return;
      const dt = Math.max(0, Math.min(0.1, (now - before) / 1000));      // the first frame can be older than the click
      before = now;
      let to = t + dt * o.pace * speed;
      if (to >= last()) playing = false;
      move(to); run();
    };
    const run = () => { if (playing && seen && !document.hidden && !raf) raf = requestAnimationFrame(step); };
    const start = () => { if (playing) return; if (t >= last()) t = 0; playing = true; before = performance.now(); paint(); run(); };
    const stop = () => { if (!playing) return; playing = false; cancelAnimationFrame(raf); raf = 0; paint(); o.onTime(t, false); };
    play.onclick = () => playing ? stop() : start();
    const at = e => { const r = rail.getBoundingClientRect(); return (e.clientX - r.left) / r.width * last(); };
    const hold = e => { finger = null; if (!rail.classList.contains('held')) { resume = playing; stop(); rail.classList.add('held'); } move(at(e)); };
    const release = () => { if (!rail.classList.contains('held')) return; rail.classList.remove('held'); move(o.whole ? Math.round(t) : t); if (resume) start(); };
    /* A finger that goes up or down scrolls the page and leaves the time alone. It counts for the time when it goes sideways, or lifts where it came down. */
    rail.addEventListener('pointerdown', e => { rail.setPointerCapture(e.pointerId); if (e.pointerType === 'touch') finger = [e.clientX, e.clientY]; else hold(e); });
    rail.addEventListener('pointermove', e => { if (finger ? Math.abs(e.clientX - finger[0]) > Math.max(3, Math.abs(e.clientY - finger[1])) : rail.classList.contains('held')) hold(e); });
    rail.addEventListener('pointerup', e => { if (finger) hold(e); release(); }); rail.addEventListener('pointercancel', () => { finger = null; release(); });
    rail.addEventListener('keydown', e => {
      const by = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1, PageUp: o.span || 10, PageDown: -(o.span || 10), Home: -Infinity, End: Infinity }[e.key];
      if (e.key === ' ' || e.key === 'Enter') { e.preventDefault(); playing ? stop() : start(); return; }
      if (by === undefined) return; e.preventDefault(); stop(); move(Math.round(t) + by);
    });
    const eye = new IntersectionObserver(all => { seen = all.at(-1).isIntersecting; before = performance.now(); run(); }); eye.observe(host);
    const wake = () => { before = performance.now(); run(); }; document.addEventListener('visibilitychange', wake);
    const setTicks = () => {
      const all = o.marks || [];
      ticks.replaceChildren(...all.map(([p, text]) => { const m = TV.el('span', text ? 'named' : '', text || ''); m.style.left = `${last() ? p / last() * 100 : 0}%`; return m; }));
      setTimeout(thin);
    };
    /* A year that would touch the next one is left out. The newest always stays. */
    const thin = () => {
      const words = document.createRange(); let edge = Infinity;
      const out = [...ticks.querySelectorAll('.named')].reverse().map(m => { words.selectNodeContents(m); const b = words.getBoundingClientRect(), off = b.width > 0 && b.right > edge - 8; if (b.width && !off) edge = b.left; return [m, off]; });
      out.forEach(([m, off]) => m.classList.toggle('off', off));
    };
    setTicks(); paint();
    const track = new ResizeObserver(([x]) => { wide = x.contentRect.width; paint(); thin(); }); track.observe(rail);
    return {
      el: bar, get t() { return t; }, get playing() { return playing; }, get speed() { return speed; },
      set: move, play: start, pause: stop,
      /* new data: change frames, marks and so on, and go to a position */
      reset(more, to) { stop(); Object.assign(o, more); setTicks(); move(to ?? last()); },
      destroy() { playing = false; cancelAnimationFrame(raf); eye.disconnect(); track.disconnect(); document.removeEventListener('visibilitychange', wake); },
    };
  };
})();
