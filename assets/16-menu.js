/* The menu: three groups with a small panel each, and on small screens one sheet with all of them.
   A panel opens under the mouse, with a click, a tap or the keyboard. Arrow keys walk through it, Escape closes it, and it closes when the focus leaves it. */
(function () {
  'use strict';
  const TV = window.TV, menu = () => document.getElementById('menu'), groups = () => [...document.querySelectorAll('#menu .group')], button = g => g.querySelector('.group-button'), links = g => [...g.querySelectorAll('a')];
  const sheet = matchMedia('(max-width: 900px)');       // the same width as in style.css
  const isOpen = el => el.dataset.open === 'true';
  let timer = 0, held = null;       // held: the group that a click keeps open

  function set(g, to) {
    if (!g || isOpen(g) === to) return;
    if (to) groups().forEach(x => x !== g && set(x, false));
    g.dataset.open = String(to); button(g).setAttribute('aria-expanded', String(to));
    if (!to && held === g) held = null;
  }
  const shut = () => { clearTimeout(timer); groups().forEach(g => set(g, false)); };

  /* the sheet */
  function setSheet(to) {
    const nav = menu(), b = nav && nav.querySelector('.menu-button'); if (!b || isOpen(nav) === to) return false;
    nav.dataset.open = String(to); b.setAttribute('aria-expanded', String(to)); return b;
  }

  document.addEventListener('pointerover', e => {
    if (e.pointerType !== 'mouse' || sheet.matches || !e.target.closest) return;
    const g = e.target.closest('#menu .group'); clearTimeout(timer);
    if (g) { if (!isOpen(g)) timer = setTimeout(() => set(g, true), groups().some(isOpen) ? 0 : 90); }
    else if (!held && groups().some(isOpen)) timer = setTimeout(shut, 220);
  });
  document.addEventListener('click', e => {
    if (!e.target.closest || !menu()) return;
    if (e.target.closest('.menu-button')) {
      const to = !isOpen(menu()); setSheet(to);
      if (to && !e.detail) setTimeout(() => menu().querySelector('.links a').focus(), 40);        // opened with a key: go to the first page
      return;
    }
    const b = e.target.closest('.group-button'), g = b && b.closest('.group');
    if (g) { clearTimeout(timer); const to = !(isOpen(g) && held === g); set(g, to); held = to ? g : null; return; }
    if (!e.target.closest('.group-panel') || e.target.closest('a')) shut();
    if (!e.target.closest('#menu .links') || e.target.closest('a')) setSheet(false);
  });
  document.addEventListener('focusin', e => { if (!menu()) return; const g = e.target.closest('#menu .group'); groups().forEach(x => x !== g && set(x, false)); if (!e.target.closest('#menu')) setSheet(false); });
  document.addEventListener('keydown', e => {
    if (!e.target.closest || !menu()) return;
    if (e.key === 'Escape') {
      const g = groups().find(isOpen); if (g) { const inside = g.contains(document.activeElement); shut(); if (inside) button(g).focus(); return; }
      const b = setSheet(false); if (b) b.focus(); return;
    }
    const g = e.target.closest('#menu .group'); if (!g || e.ctrlKey || e.metaKey || e.altKey) return;
    const at = links(g).indexOf(e.target), all = sheet.matches ? [...menu().querySelectorAll('.links a')] : links(g), here = all.indexOf(e.target);
    const down = { ArrowDown: 1, ArrowUp: -1 }[e.key], side = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (down) { e.preventDefault(); if (!sheet.matches) set(g, true); all[here < 0 ? (down > 0 ? 0 : all.length - 1) : (here + down + all.length) % all.length].focus(); }
    else if (e.key === 'Home' && at > 0) { e.preventDefault(); all[0].focus(); }
    else if (e.key === 'End' && at >= 0) { e.preventDefault(); all[all.length - 1].focus(); }
    else if (side && !sheet.matches) {
      e.preventDefault(); const row = groups(), next = row[(row.indexOf(g) + side + row.length) % row.length];
      if (isOpen(g)) set(next, true);
      (at >= 0 ? links(next)[0] : button(next)).focus();
    }
  });
  sheet.addEventListener('change', () => { shut(); setSheet(false); });
  addEventListener('popstate', () => { shut(); if (menu()) setSheet(false); });

  /* Men or women: the last choice on any page goes along in the links of the menu. An address that names a tour always wins. */
  const TOURED = /^\/(dynamics|geotennis|elo|players|ds|leaderboard|tournaments)?$/;
  TV.mine = href => { const [path, part] = href.split('#'); return TV.store.get('tour', 'M') === 'W' && TOURED.test(path) ? path + '?tour=W' + (part ? '#' + part : '') : href; };
  document.addEventListener('change', e => {
    const box = e.target.closest && e.target.closest('.tour-choice'); if (!box) return;
    TV.store.set('tour', [...box.querySelectorAll('input')].indexOf(e.target) === 1 ? 'W' : 'M');
    const go = window.dash_clientside.set_props, bare = a => a.getAttribute('href').split('?')[0];
    document.querySelectorAll('#menu .links a').forEach(a => go({ type: 'nav', href: bare(a) }, { href: TV.mine(bare(a)) }));
    go('brand', { href: TV.mine('/') });
    document.querySelectorAll('.trail a').forEach(a => go({ type: 'near', href: bare(a) }, { href: TV.mine(bare(a)) }));
  });
})();
