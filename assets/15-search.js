/* Find any player or page from anywhere: press / or Ctrl+K. */
(function () {
  'use strict';
  /* items: what the list shows, always for the text in the box. state: "waiting" for the answer, "failed" or "". eager: Enter came before the answer. */
  const TV = window.TV; let box, input, list, items = [], on = 0, asked = 0, opener, state = '', eager = false;
  const SAY = { waiting: 'Searching…', failed: 'Search did not answer. Press Enter to try again.', '': 'No player or page has this name.' };
  const PAGES = () => [...document.querySelectorAll('#menu .links a')].map(a => ({ page: true, name: a.querySelector('b').textContent, about: a.querySelector('span').textContent, href: a.getAttribute('href') }));

  function build() {
    box = TV.el('dialog', 'finder'); box.setAttribute('aria-label', 'Find a player or page');
    input = TV.el('input'); input.type = 'text'; input.placeholder = 'Find a player or page'; input.setAttribute('role', 'combobox');
    input.setAttribute('aria-label', 'Find a player or page'); input.setAttribute('aria-controls', 'finder-list'); input.setAttribute('aria-expanded', 'true'); input.autocomplete = 'off'; input.spellcheck = false;
    list = TV.el('ul'); list.id = 'finder-list'; list.setAttribute('role', 'listbox');
    const close = TV.el('button', 'finder-close', '×'); close.type = 'button'; close.setAttribute('aria-label', 'Close'); close.onclick = () => box.close();
    box.append(input, close, list, TV.el('p', 'finder-keys', 'Arrow keys choose, Enter opens, Esc closes.')); document.body.append(box);
    input.addEventListener('input', ask);
    input.addEventListener('keydown', e => {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); on = (on + (e.key === 'ArrowDown' ? 1 : -1) + items.length) % (items.length || 1); paint(); }
      if (e.key !== 'Enter' || e.isComposing) return;
      e.preventDefault();
      if (state === 'failed') ask(); else if (state && !on) eager = true; else if (items[on]) open(items[on]);
    });
    box.addEventListener('click', e => { if (e.target === box) box.close(); });
    box.addEventListener('close', () => { if (opener && opener.isConnected) opener.focus(); });
  }
  const plain = text => text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const open = it => {
    asked++; box.close();
    if (!it.page) TV.store.set('recent', [it, ...TV.store.get('recent', []).filter(r => r.id !== it.id)].slice(0, 6));
    TV.go(it.page ? it.href : `/player/${it.id}`);
  };
  const paint = () => {
    list.replaceChildren(...items.map((it, i) => {
      const li = TV.el('li'); li.id = 'finder-' + i; li.setAttribute('role', 'option'); li.setAttribute('aria-selected', String(i === on));
      if (it.page) li.append(TV.el('span', 'finder-page')); else { const f = new Image(24, 24); f.src = TV.flag(it.ioc); f.alt = ''; li.append(f); }
      li.append(TV.el('span', 'finder-name', it.name));
      li.append(TV.el('span', 'finder-more', it.page ? it.about : `${it.tour === 'M' ? 'Men' : 'Women'}, ${it.from || '?'}–${it.to || '?'}`));
      li.addEventListener('pointermove', () => { if (on !== i) { on = i; paint(); } }); li.addEventListener('click', () => open(it));
      return li;
    }));
    if (!items.length || state === 'failed') list.append(TV.el('li', 'finder-none', SAY[state]));
    input.removeAttribute('aria-activedescendant');
    if (items[on]) { input.setAttribute('aria-activedescendant', 'finder-' + on); list.children[on].scrollIntoView({ block: 'nearest' }); }
  };
  async function ask() {
    const q = input.value.trim(), me = ++asked, low = q.toLowerCase(), pages = PAGES().filter(p => p.name.toLowerCase().includes(low)); on = 0; eager = false;
    if (q.length < 2) { state = ''; items = q ? pages : [...TV.store.get('recent', []), ...pages]; return paint(); }
    /* until the answer is here, only the players of the old list who also fit the new text stay */
    state = 'waiting'; items = [...items.filter(it => !it.page && low.split(/[\s-]+/).every(w => plain(it.name).includes(plain(w)))), ...pages]; paint();
    await new Promise(r => setTimeout(r, 90)); if (me !== asked) return;
    const found = await TV.load('/feed/search?q=' + encodeURIComponent(low)).catch(() => null);
    if (me !== asked) return;
    const chosen = on && items[on];
    state = found ? '' : 'failed'; if (found) items = [...found, ...pages];
    on = chosen ? Math.max(0, items.findIndex(it => it.id === chosen.id && it.href === chosen.href)) : 0; paint();
    if (eager && found && items[0]) open(items[0]);
    eager = false;
  }
  TV.find = () => { if (!box) build(); opener = document.activeElement; input.value = ''; ask(); if (!box.open) box.showModal(); input.focus(); };
  document.addEventListener('click', e => { if (e.target.closest && e.target.closest('.find')) TV.find(); });
  document.addEventListener('keydown', e => {
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) || e.target.isContentEditable;
    if ((e.key === '/' && !typing && !e.ctrlKey && !e.metaKey) || (e.key.toLowerCase() === 'k' && (e.ctrlKey || e.metaKey))) { e.preventDefault(); TV.find(); }
  });
})();
