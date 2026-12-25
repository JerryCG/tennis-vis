/* Stats Visualization: the sheet with players and filters on small screens, the index that follows the reader, charts that move when they come into view,
   and one player in front of the others in Moving win percentage. The page calls TV.stats() when it is there. */
(function () {
  'use strict';
  const TV = window.TV, side = () => document.getElementById('st-side'), isOpen = () => !!side() && side().dataset.open === 'true';

  /* ---- the sheet ---- on wide screens the same element stands beside the charts, see page-stats.css */
  function sheet(to) {
    const box = side(), button = document.querySelector('.st-change'); if (!box || isOpen() === to) return;
    box.dataset.open = String(to); button.setAttribute('aria-expanded', String(to));
    if (to) { box.setAttribute('role', 'dialog'); box.scrollTop = 0; box.querySelector('.st-done').focus({ preventScroll: true }); } else { box.removeAttribute('role'); if (box.contains(document.activeElement)) button.focus({ preventScroll: true }); }
  }
  document.addEventListener('click', e => {
    if (!e.target.closest || !side()) return;
    if (e.target.closest('.st-change')) sheet(true);
    else if (e.target.closest('.st-done, .st-index a') || (isOpen() && e.target.isConnected && !e.target.closest('#st-side'))) sheet(false);
  });
  document.addEventListener('focusin', e => { if (isOpen() && !e.target.closest('#st-side, .st-change')) sheet(false); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && isOpen() && !document.querySelector('#st-side [data-state=open]')) sheet(false); }, true);      // a list that is open in it closes first
  matchMedia('(min-width: 1100px)').addEventListener('change', () => sheet(false));

  TV.stats = () => {
    const page = document.getElementById('st-page'), links = new Map([...page.querySelectorAll('.st-index a')].map(a => [a.hash.slice(1), a]));
    page.classList.add('watched');
    const seen = new IntersectionObserver(list => list.forEach(x => { if (x.isIntersecting) { x.target.classList.add('seen'); seen.unobserve(x.target); } }), { rootMargin: '0px 0px -18% 0px' });
    /* two cards can stand side by side: then both are marked, and the part they belong to */
    const mark = (a, on) => on ? a.setAttribute('aria-current', 'true') : a.removeAttribute('aria-current');
    const here = new IntersectionObserver(list => {
      list.forEach(x => mark(links.get(x.target.id), x.isIntersecting));
      links.forEach((a, id) => { if (id.startsWith('part-')) mark(a, a.parentNode.querySelector(':scope > div [aria-current]')); });
    }, { rootMargin: '-30% 0px -69% 0px' });
    page.querySelectorAll('.st-card').forEach(c => { seen.observe(c); here.observe(c); });

    const old = { 'at-serve': 'at-match', 'at-points': 'at-match' }, name = location.hash.slice(1), at = name && document.getElementById(old[name] || name);
    if (name === 'at-points') window.dash_clientside.set_props('st-match', { value: 'dominance' });
    if (at) {       // the cards above it still grow while their charts arrive: stay with it until the visitor takes over
      const go = new ResizeObserver(() => at.scrollIntoView()), stop = () => go.disconnect(); go.observe(page); setTimeout(stop, 5000);
      for (const by of ['wheel', 'pointerdown', 'keydown']) addEventListener(by, stop, { once: true });
    }

    /* Moving win percentage: the player whose name or line is pointed at comes forward. A click keeps him or her there. */
    const card = document.getElementById('at-form'); let kept = null, over = null;
    const lead = name => {
      const plot = card.querySelector('.js-plotly-plot'), data = plot && plot.data || []; if (!data.some(t => t.name === name)) name = null;
      data.forEach(t => plot.querySelectorAll('.scatterlayer .trace' + t.uid).forEach(g => { g.classList.toggle('back', !!name && t.name !== name); g.classList.toggle('front', t.name === name); }));
      card.querySelectorAll('[data-name]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.name === kept)));
    };
    const keep = name => { kept = name === kept ? null : name; lead(kept); };
    const near = (e, plot) => { const p = e.points.map(p => [Math.abs(p.y - e.yvals[0]) * (plot.clientHeight - 66), p.data.name]).sort((a, b) => a[0] - b[0])[0]; return p && p[0] < 20 ? p[1] : null; };
    const key = e => e.target.closest('[data-name]');
    for (const on of ['pointerover', 'focusin']) card.addEventListener(on, e => {
      const plot = card.querySelector('.js-plotly-plot'), b = key(e);
      if (plot && plot.on && !plot.armed) {
        plot.armed = true;
        plot.on('plotly_hover', e => { over = near(e, plot); lead(over || kept); }); plot.on('plotly_unhover', () => lead(kept)); plot.on('plotly_afterplot', () => lead(kept));
        plot.on('plotly_click', () => keep(over));
      }
      if (b) lead(b.dataset.name);
    });
    for (const off of ['pointerout', 'focusout']) card.addEventListener(off, e => { if (key(e)) lead(kept); });
    card.addEventListener('click', e => { const b = key(e); if (b) keep(b.dataset.name); });
    return TV.small();
  };
})();
