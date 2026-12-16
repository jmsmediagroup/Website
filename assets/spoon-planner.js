// Spoon theory planner. Runs entirely in the browser; nothing is sent anywhere.
// A daily spoon budget, a list of activities that use or give back spoons, the
// balance, and a printable one-page spoon worksheet.
(function () {
  const form = document.getElementById('sp-form');
  if (!form) return;

  const STORE = 'spoon-planner';
  const EXAMPLE = [
    ['Get up, shower and dress', 2, 'uses'],
    ['Commute', 2, 'uses'],
    ['Meetings', 3, 'uses'],
    ['Lunch somewhere quiet', 1, 'gives'],
    ['Focused work', 2, 'uses'],
    ['Phone call I have been putting off', 2, 'uses'],
    ['Supermarket', 2, 'uses'],
    ['Cook dinner', 1, 'uses'],
    ['Time alone with headphones', 1, 'gives'],
  ];
  const PLACEHOLDERS = ['Get up and shower', 'Commute', 'Meetings', 'Phone call', 'Supermarket', 'Cook dinner'];

  const field = (id) => document.getElementById(id);
  const rowsEl = field('sp-rows');
  const budgetEl = field('sp-budget');
  const sheet = field('sp-sheet');

  let state = { budget: 12, items: [] };

  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  };
  const num = (v) => {
    const n = parseFloat(v);
    return isFinite(n) && n > 0 ? Math.round(n * 2) / 2 : 0;
  };
  const fmt = (n) => (Math.round(n * 2) / 2).toString();
  const save = () => {
    try { localStorage.setItem(STORE, JSON.stringify(state)); } catch (e) { /* unavailable */ }
  };
  const named = () => state.items.filter(it => (it.name || '').trim() || num(it.spoons));

  function renderRows() {
    rowsEl.replaceChildren();
    if (!state.items.length) state.items.push({ name: '', spoons: '', kind: 'uses' });
    state.items.forEach((it, i) => {
      const row = el('div', 'sp-row' + (it.kind === 'gives' ? ' is-gives' : ''));
      const name = el('input');
      name.type = 'text';
      name.value = it.name || '';
      name.placeholder = PLACEHOLDERS[i % PLACEHOLDERS.length];
      name.setAttribute('aria-label', 'Activity ' + (i + 1));
      name.addEventListener('input', () => { it.name = name.value; update(); });
      name.addEventListener('keydown', (e) => {
        if (e.key !== 'Enter') return;
        e.preventDefault();
        state.items.splice(i + 1, 0, { name: '', spoons: '', kind: 'uses' });
        renderRows();
        rowsEl.querySelectorAll('input[type="text"]')[i + 1].focus();
      });
      const cost = el('input');
      cost.type = 'number';
      cost.min = '0';
      cost.max = '20';
      cost.step = '0.5';
      cost.inputMode = 'decimal';
      cost.value = it.spoons;
      cost.placeholder = '1';
      cost.setAttribute('aria-label', 'Spoons for activity ' + (i + 1));
      cost.addEventListener('input', () => { it.spoons = cost.value; update(); });
      const kind = el('select');
      kind.setAttribute('aria-label', 'Uses or gives back spoons, activity ' + (i + 1));
      [['uses', 'Uses spoons'], ['gives', 'Gives back']].forEach(([v, label]) => {
        const o = el('option', '', label);
        o.value = v;
        if (it.kind === v) o.selected = true;
        kind.appendChild(o);
      });
      kind.addEventListener('change', () => {
        it.kind = kind.value;
        row.classList.toggle('is-gives', it.kind === 'gives');
        update();
      });
      const remove = el('button', 'sub-remove', '×');
      remove.type = 'button';
      remove.setAttribute('aria-label', 'Remove');
      remove.addEventListener('click', () => { state.items.splice(i, 1); renderRows(); update(); });
      row.append(name, cost, kind, remove);
      rowsEl.appendChild(row);
    });
  }

  function totals() {
    const budget = num(state.budget) || 0;
    let used = 0;
    let gives = 0;
    state.items.forEach(it => {
      if (it.kind === 'gives') gives += num(it.spoons);
      else used += num(it.spoons);
    });
    return { budget, used, gives, left: budget - used + gives };
  }

  function verdict(t) {
    if (!t.used && !t.gives) return 'Add what today involves to see whether it fits.';
    if (t.left < 0) {
      return 'Over by ' + fmt(-t.left) + '. Something has to move: drop it, make it smaller or put it on '
        + 'another day. Otherwise the shortfall usually comes out of tomorrow.';
    }
    if (t.left === 0) return 'Exactly at your limit, with nothing spare for surprises. One thing moved would give you a buffer.';
    if (t.left <= 2) return 'It fits, just. Keep the spare ' + (t.left === 1 ? 'spoon' : 'spoons') + ' for whatever the day throws at you.';
    return 'It fits, with ' + fmt(t.left) + ' spare.';
  }

  function renderDots(t) {
    const dots = field('sp-dots');
    dots.replaceChildren();
    const cap = 40;
    const left = Math.max(0, Math.floor(t.left));
    const total = Math.min(cap, Math.max(Math.ceil(t.budget), left));
    for (let i = 0; i < total; i++) dots.appendChild(el('span', 'sp-dot' + (i < left ? ' is-left' : '')));
    const over = Math.min(cap, Math.ceil(Math.max(0, -t.left)));
    for (let i = 0; i < over; i++) dots.appendChild(el('span', 'sp-dot is-over'));
  }

  function renderTop() {
    const top = field('sp-top');
    top.replaceChildren();
    const costly = state.items
      .filter(it => it.kind !== 'gives' && num(it.spoons) && (it.name || '').trim())
      .sort((a, b) => num(b.spoons) - num(a.spoons))
      .slice(0, 3);
    if (!costly.length) return;
    top.appendChild(el('p', 'calc-top-tip', 'Costing the most today:'));
    const ul = el('ul', 'calc-top-list');
    costly.forEach(it => {
      const li = el('li');
      const head = el('div', 'calc-top-head');
      head.append(el('span', '', it.name.trim()), el('span', 'calc-top-sum', fmt(num(it.spoons))));
      li.appendChild(head);
      ul.appendChild(li);
    });
    top.appendChild(ul);
  }

  function renderSheet(t) {
    sheet.replaceChildren();
    sheet.appendChild(el('h1', '', 'My spoon plan'));
    sheet.appendChild(el('p', 'sheet-sub', 'Date: ____________    Spoons today: ' + fmt(t.budget)));
    const table = el('table', 'sp-sheet-table');
    const head = el('tr');
    ['Activity', 'Spoons', 'Done'].forEach(h => head.appendChild(el('th', '', h)));
    table.appendChild(head);
    const rows = named();
    rows.forEach(it => {
      const tr = el('tr');
      const sign = it.kind === 'gives' ? '+' : '-';
      tr.append(el('td', '', (it.name || '').trim() || ' '),
                el('td', '', num(it.spoons) ? sign + fmt(num(it.spoons)) : ' '), el('td', '', ' '));
      table.appendChild(tr);
    });
    for (let i = rows.length; i < Math.max(12, rows.length + 4); i++) {
      const tr = el('tr');
      tr.append(el('td', '', ' '), el('td', '', ' '), el('td', '', ' '));
      table.appendChild(tr);
    }
    sheet.appendChild(table);
    sheet.appendChild(el('p', 'sp-sheet-sum', 'Uses ' + fmt(t.used) + ', gives back ' + fmt(t.gives)
      + ', left ' + fmt(t.left) + ' of ' + fmt(t.budget)));
    sheet.appendChild(el('p', 'sheet-sub', 'If the plan is over, drop something, shrink it or move it. Anything over comes out of tomorrow.'));
  }

  function update() {
    state.budget = budgetEl.value;
    const t = totals();
    field('sp-left').textContent = fmt(t.left);
    field('sp-of').textContent = ' of ' + fmt(t.budget);
    field('sp-used').textContent = fmt(t.used);
    field('sp-gives').textContent = fmt(t.gives);
    field('sp-verdict').textContent = verdict(t);
    renderDots(t);
    renderTop();
    renderSheet(t);
    save();
  }

  budgetEl.addEventListener('input', update);
  field('sp-add').addEventListener('click', () => {
    state.items.push({ name: '', spoons: '', kind: 'uses' });
    renderRows();
    const inputs = rowsEl.querySelectorAll('input[type="text"]');
    inputs[inputs.length - 1].focus();
  });
  field('sp-examples').addEventListener('click', () => {
    if (named().length && !window.confirm('Replace your list with the example day?')) return;
    state.items = EXAMPLE.map(([name, spoons, kind]) => ({ name, spoons: String(spoons), kind }));
    renderRows();
    update();
  });
  field('sp-print').addEventListener('click', () => { update(); window.print(); });
  field('sp-reset').addEventListener('click', () => {
    if (!window.confirm('Clear your whole plan?')) return;
    state = { budget: 12, items: [] };
    budgetEl.value = 12;
    renderRows();
    update();
  });

  try {
    const saved = JSON.parse(localStorage.getItem(STORE) || 'null');
    if (saved && Array.isArray(saved.items)) state = saved;
  } catch (e) { /* ignore */ }
  budgetEl.value = state.budget || 12;
  renderRows();
  update();
})();
