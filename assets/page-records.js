/* Records Search: more filters, the years that can be chosen, the link to copy, and the top of the list after turning a page. */
(function () {
  'use strict';
  const TV = window.TV, at = e => e.target.closest && e.target.closest('.rec-year'); let tipped = false;
  const tell = (d, place) => TV.tip.show(place, { title: d.year, rows: [['won', d.won, 'var(--won)'], ['lost', d.lost, 'var(--lost)']] });
  const choose = year => {
    TV.tip.hide(); const y = year.getAttribute('aria-pressed') === 'true' ? null : year.dataset.year;       // the chosen year again: back to all
    window.dash_clientside.set_props('rec-dates', { start_date: y && y + '-01-01', end_date: y && y + '-12-31' });
  };

  document.addEventListener('pointermove', e => {
    const c = at(e), d = c && c.dataset;
    if (e.pointerType !== 'mouse') return;
    if (d) tell(d, e); else if (tipped) TV.tip.hide();
    tipped = !!d;
  });

  /* A finger is wider than a year. It takes the nearest one with matches, slides to the right one while the tooltip stands above the chart, and chooses it when it is lifted. */
  let years = null, held = null, lifted = 0;
  const hold = to => { if (held) held.classList.remove('held'); held = to; if (to) to.classList.add('held'); };
  const slide = e => {
    const mid = b => { const r = b.getBoundingClientRect(); return Math.abs(r.left + r.width / 2 - e.clientX); };
    hold([...years.querySelectorAll('.rec-year:not(:disabled)')].reduce((a, b) => mid(b) < mid(a) ? b : a));
    tell(held.dataset, { clientX: held.getBoundingClientRect().left - 40, clientY: years.getBoundingClientRect().top - 112 });
  };
  document.addEventListener('pointerdown', e => { years = e.pointerType !== 'mouse' && e.target.closest ? e.target.closest('.rec-years') : null; if (years) slide(e); });
  document.addEventListener('pointermove', e => { if (years) slide(e); });
  document.addEventListener('pointerup', () => { if (!years) return; const y = held; years = null; hold(null); lifted = performance.now(); choose(y); });
  document.addEventListener('pointercancel', () => { if (!years) return; years = null; hold(null); TV.tip.hide(); });       // the page scrolls instead
  document.addEventListener('click', e => {
    if (!e.target.closest) return;
    const year = at(e), more = e.target.closest('.rec-more'), copy = e.target.closest('.rec-copy');
    if (year) {
      if (performance.now() - lifted > 700) choose(year);
    } else if (more) {
      const form = more.parentNode, to = form.dataset.open !== 'true'; form.dataset.open = String(to); more.setAttribute('aria-expanded', String(to)); more.textContent = to ? 'Fewer filters' : 'More filters';
    } else if (copy && copy.textContent !== 'Copied') {
      const text = copy.textContent; navigator.clipboard.writeText(location.href).then(() => { copy.textContent = 'Copied'; setTimeout(() => { copy.textContent = text; }, 1600); }, () => {});
    } else if (e.target.closest('.rec-pager button')) {       // the old height stays until the new rows are there, so nothing jumps
      const list = document.querySelector('.rec-list'), rows = document.getElementById('rec-table');
      if (list.getBoundingClientRect().top < 0) { list.dataset.turned = 1; rows.style.minHeight = rows.offsetHeight + 'px'; }
    }
  });
  TV.recordsTurned = () => {
    const list = document.querySelector('.rec-list'); if (!list || !list.dataset.turned) return;
    requestAnimationFrame(() => { delete list.dataset.turned; list.scrollIntoView({ behavior: 'instant', block: 'start' }); document.getElementById('rec-table').style.minHeight = ''; });
  };
})();
