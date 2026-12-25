/* Records Search: more filters, the years that can be chosen, the link to copy, and the top of the list after turning a page. */
(function () {
  'use strict';
  const TV = window.TV, at = e => e.target.closest && e.target.closest('.rec-year'); let tipped = false;

  document.addEventListener('pointermove', e => {
    const c = at(e), d = c && c.dataset;
    if (d && e.pointerType === 'mouse') TV.tip.show(e, { title: d.year, rows: [['won', d.won, 'var(--won)'], ['lost', d.lost, 'var(--lost)']] }); else if (tipped) TV.tip.hide();
    tipped = !!d;
  });
  document.addEventListener('click', e => {
    if (!e.target.closest) return;
    const year = at(e), more = e.target.closest('.rec-more'), copy = e.target.closest('.rec-copy');
    if (year) {
      TV.tip.hide(); const y = year.getAttribute('aria-pressed') === 'true' ? null : year.dataset.year;       // the chosen year again: back to all
      window.dash_clientside.set_props('rec-dates', { start_date: y && y + '-01-01', end_date: y && y + '-12-31' });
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
