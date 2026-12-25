/* Find any player or page from anywhere: press / or Ctrl+K. */
(function () {
  'use strict';
  const TV = window.TV; let box, input, list, items = [], on = 0, asked = 0, opener;
  const PAGES = () => [...document.querySelectorAll('#menu a')].map(a => ({ page: true, name: a.textContent, href: a.getAttribute('href') }));

  function build() {
    box = TV.el('dialog', 'finder'); box.setAttribute('aria-label', 'Find a player or page');
    input = TV.el('input'); input.type = 'text'; input.placeholder = 'Find a player or page'; input.setAttribute('role', 'combobox');
    input.setAttribute('aria-label', 'Find a player or page'); input.setAttribute('aria-controls', 'finder-list'); input.setAttribute('aria-expanded', 'true'); input.autocomplete = 'off'; input.spellcheck = false;
    list = TV.el('ul'); list.id = 'finder-list'; list.setAttribute('role', 'listbox');
    box.append(input, list, TV.el('p', 'finder-keys', 'Enter opens the profile. Esc closes.')); document.body.append(box);
    input.addEventListener('input', ask);
    input.addEventListener('keydown', e => {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); on = (on + (e.key === 'ArrowDown' ? 1 : -1) + items.length) % (items.length || 1); paint(); }
      if (e.key === 'Enter' && items[on]) { e.preventDefault(); open(items[on]); }
    });
    box.addEventListener('click', e => { if (e.target === box) box.close(); });
    box.addEventListener('close', () => { if (opener && opener.isConnected) opener.focus(); });
  }
  const open = it => {
    box.close();
    if (!it.page) TV.store.set('recent', [it, ...TV.store.get('recent', []).filter(r => r.id !== it.id)].slice(0, 6));
    TV.go(it.page ? it.href : `/player/${it.id}`);
  };
  const paint = () => {
    list.replaceChildren(...items.map((it, i) => {
      const li = TV.el('li'); li.id = 'finder-' + i; li.setAttribute('role', 'option'); li.setAttribute('aria-selected', String(i === on));
      if (it.page) li.append(TV.el('span', 'finder-page', 'Page')); else { const f = new Image(24, 24); f.src = TV.flag(it.ioc); f.alt = ''; li.append(f); }
      li.append(TV.el('span', 'finder-name', it.name));
      if (!it.page) li.append(TV.el('span', 'finder-more', `${it.tour === 'M' ? 'Men' : 'Women'}, ${it.from || '?'}–${it.to || '?'}`));
      li.addEventListener('pointermove', () => { if (on !== i) { on = i; paint(); } }); li.addEventListener('click', () => open(it));
      return li;
    }));
    if (!items.length) list.append(TV.el('li', 'finder-none', 'No player or page has this name.'));
    if (items[on]) { input.setAttribute('aria-activedescendant', 'finder-' + on); list.children[on].scrollIntoView({ block: 'nearest' }); }
  };
  async function ask() {
    const q = input.value.trim(), me = ++asked, low = q.toLowerCase(); on = 0;
    if (q.length < 2) { items = q ? PAGES().filter(p => p.name.toLowerCase().includes(low)) : [...TV.store.get('recent', []), ...PAGES()]; return paint(); }
    await new Promise(r => setTimeout(r, 90)); if (me !== asked) return;
    const found = await TV.load('/feed/search?q=' + encodeURIComponent(low)).catch(() => []);
    if (me !== asked) return;
    items = [...found, ...PAGES().filter(p => p.name.toLowerCase().includes(low))]; paint();
  }
  TV.find = () => { if (!box) build(); opener = document.activeElement; input.value = ''; ask(); if (!box.open) box.showModal(); input.focus(); };
  document.addEventListener('click', e => { if (e.target.closest && e.target.closest('.find')) TV.find(); });
  document.addEventListener('keydown', e => {
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) || e.target.isContentEditable;
    if ((e.key === '/' && !typing && !e.ctrlKey && !e.metaKey) || (e.key.toLowerCase() === 'k' && (e.ctrlKey || e.metaKey))) { e.preventDefault(); TV.find(); }
  });
  /* the menu sheet on phones closes itself after a choice */
  document.addEventListener('click', e => {
    const b = e.target.closest && e.target.closest('.menu-button'), nav = document.getElementById('menu'); if (!nav) return;
    const open = b ? nav.dataset.open !== 'true' : false;
    if (b || e.target.closest('#menu a') || nav.dataset.open === 'true') { nav.dataset.open = String(open); const m = nav.querySelector('.menu-button'); if (m) m.setAttribute('aria-expanded', String(open)); }
  });
})();
