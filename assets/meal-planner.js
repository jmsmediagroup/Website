// ADHD Meal Planner. Runs entirely in the browser; nothing is sent anywhere.
// A short list of meals the reader already eats is put on a rotation across the
// week (optionally cooking once and eating twice, with one backup night), and the
// grocery list is built from whatever ends up in the week.
(function () {
  const form = document.getElementById('meal-form');
  if (!form) return;

  const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
  const SLOTS = [['breakfast', 'Breakfast'], ['lunch', 'Lunch'], ['dinner', 'Dinner']];
  const SPECIAL = { left: 'Leftovers', backup: 'Backup meal', out: 'Eating out or takeaway', free: 'Free choice' };
  const STORE = 'adhd-meal-planner';
  const EXAMPLES = [
    ['Pasta with pesto and peas', 'pasta, pesto, frozen peas, parmesan', 'dinner'],
    ['Rice bowl with a fried egg', 'rice, eggs, frozen mixed vegetables, soy sauce', 'dinner'],
    ['Baked potato with beans and cheese', 'potatoes, baked beans, cheese', 'dinner'],
    ['Chicken wraps', 'tortilla wraps, cooked chicken, lettuce, salsa', 'any'],
    ['Soup and bread', 'soup, bread', 'any'],
    ['Overnight oats', 'oats, milk, yoghurt, frozen berries', 'breakfast'],
  ];

  const field = (id) => document.getElementById(id);
  const list = field('meal-list');
  const weekEl = field('meal-week');
  const grocery = field('meal-grocery');
  const sheet = field('meal-sheet');
  const backupName = field('meal-backup-name');
  const backupIng = field('meal-backup-ing');
  const staples = field('meal-staples');
  const twice = field('meal-twice');
  const backupNight = field('meal-backup-night');
  const out = {
    planned: field('meal-planned'), distinct: field('meal-distinct'), tobuy: field('meal-tobuy'),
    summary: field('meal-summary'),
  };

  let meals = [];
  let week = {};
  let have = {};
  let nextId = 1;

  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  };
  const slots = () => SLOTS.filter(([id]) => form.querySelector('input[name="slot"][value="' + id + '"]').checked);
  const parse = (text) => String(text || '').split(/[,;\n]/).map(s => s.trim()).filter(Boolean);
  const named = () => meals.filter(m => m.name.trim());
  const mealById = (id) => meals.find(m => m.id === id);

  const save = () => {
    try {
      localStorage.setItem(STORE, JSON.stringify({
        meals: meals, week: week, have: have, slots: slots().map(s => s[0]),
        backup: { name: backupName.value, ing: backupIng.value }, staples: staples.value,
        twice: twice.checked, backupNight: backupNight.checked,
      }));
    } catch (e) { /* unavailable */ }
  };

  // ------------------------------------------------------------ meals

  function addMeal(name, ing, slot) {
    meals.push({ id: 'm' + (nextId++), name: name || '', ing: ing || '', slot: slot || 'any' });
  }

  function renderMeals() {
    list.replaceChildren();
    if (!meals.length) {
      list.appendChild(el('p', 'calc-blurb', 'No meals yet. Add the ones you already make, or start with the examples and change them.'));
      return;
    }
    meals.forEach((m, n) => {
      const row = el('div', 'meal-row');
      const name = el('input');
      name.type = 'text';
      name.value = m.name;
      name.placeholder = 'Meal';
      name.setAttribute('aria-label', 'Meal ' + (n + 1));
      name.addEventListener('input', () => { m.name = name.value; refresh(); });
      const ing = el('input');
      ing.type = 'text';
      ing.value = m.ing;
      ing.placeholder = 'Ingredients, separated by commas';
      ing.setAttribute('aria-label', 'Ingredients for meal ' + (n + 1));
      ing.addEventListener('input', () => { m.ing = ing.value; refresh(); });
      const slot = el('select', 'imp-select');
      slot.setAttribute('aria-label', 'When you eat meal ' + (n + 1));
      [['any', 'Any meal']].concat(SLOTS).forEach(([v, label]) => {
        const o = el('option', null, label);
        o.value = v;
        slot.appendChild(o);
      });
      slot.value = m.slot;
      slot.addEventListener('change', () => { m.slot = slot.value; refresh(); });
      const remove = el('button', 'sub-remove', '×');
      remove.type = 'button';
      remove.setAttribute('aria-label', 'Remove ' + (m.name || 'this meal'));
      remove.addEventListener('click', () => {
        meals = meals.filter(x => x !== m);
        renderMeals();
        refresh();
      });
      row.append(name, ing, slot, remove);
      list.appendChild(row);
    });
  }

  // ------------------------------------------------------------ the week

  function fill() {
    const chosen = slots().map(s => s[0]);
    const backupSlot = chosen.includes('dinner') ? 'dinner' : chosen[chosen.length - 1];
    week = {};
    chosen.forEach((slot, si) => {
      const pool = named().filter(m => m.slot === 'any' || m.slot === slot);
      let i = si; // lunch and dinner start at different meals
      let prev = '';
      DAYS.forEach((_, d) => {
        let value;
        if (slot === backupSlot && backupNight.checked && d === 4) value = 'backup';
        else if (twice.checked && slot !== 'breakfast' && prev.startsWith('m:')) value = 'left';
        else if (pool.length) value = 'm:' + pool[i++ % pool.length].id;
        else value = 'free';
        week[d + '-' + slot] = value;
        prev = value;
      });
    });
    refresh();
  }

  function label(value) {
    if (!value) return '';
    if (value.startsWith('m:')) {
      const m = mealById(value.slice(2));
      return m && m.name.trim() ? m.name.trim() : '';
    }
    if (value === 'backup' && backupName.value.trim()) return 'Backup: ' + backupName.value.trim();
    return SPECIAL[value] || '';
  }

  function renderWeek() {
    weekEl.replaceChildren();
    const chosen = slots();
    if (!chosen.length) {
      weekEl.appendChild(el('p', 'calc-blurb', 'Pick at least one meal of the day to plan.'));
      return;
    }
    weekEl.style.setProperty('--meal-cols', chosen.length);
    const head = el('div', 'meal-day meal-head');
    head.appendChild(el('span'));
    chosen.forEach(([, name]) => head.appendChild(el('span', null, name)));
    weekEl.appendChild(head);
    DAYS.forEach((day, d) => {
      const row = el('div', 'meal-day');
      row.appendChild(el('span', 'meal-dayname', day));
      chosen.forEach(([slot, slotName]) => {
        const key = d + '-' + slot;
        const wrap = el('label', 'meal-cell');
        wrap.appendChild(el('span', 'meal-cell-label', slotName));
        const sel = el('select', 'imp-select');
        sel.setAttribute('aria-label', day + ' ' + slotName.toLowerCase());
        const opt = (v, text) => { const o = el('option', null, text); o.value = v; sel.appendChild(o); };
        opt('', 'Not planned');
        named().filter(m => m.slot === 'any' || m.slot === slot || week[key] === 'm:' + m.id)
          .forEach(m => opt('m:' + m.id, m.name.trim()));
        Object.keys(SPECIAL).forEach(k => opt(k, k === 'backup' && backupName.value.trim()
          ? 'Backup: ' + backupName.value.trim() : SPECIAL[k]));
        sel.value = label(week[key]) ? week[key] : '';
        sel.addEventListener('change', () => { week[key] = sel.value; refreshLists(); save(); });
        wrap.appendChild(sel);
        row.appendChild(wrap);
      });
      weekEl.appendChild(row);
    });
  }

  // ------------------------------------------------------------ grocery list

  function buildList() {
    const items = new Map();
    const add = (name, why) => {
      const key = name.toLowerCase();
      if (!items.has(key)) items.set(key, { name: name, count: 0, why: '' });
      const item = items.get(key);
      if (why === 'meal') item.count += 1;
      else if (!item.why && !item.count) item.why = why;
    };
    const chosen = slots().map(s => s[0]);
    DAYS.forEach((_, d) => chosen.forEach(slot => {
      const v = week[d + '-' + slot] || '';
      if (v.startsWith('m:')) {
        const m = mealById(v.slice(2));
        if (m && m.name.trim()) parse(m.ing).forEach(i => add(i, 'meal'));
      } else if (v === 'backup') {
        parse(backupIng.value).forEach(i => add(i, 'meal'));
      }
    }));
    parse(backupIng.value).forEach(i => add(i, 'for the backup meal'));
    parse(staples.value).forEach(i => add(i, 'every week'));
    return Array.from(items.entries()).map(([key, v]) => Object.assign({ key: key }, v))
      .sort((a, b) => a.name.localeCompare(b.name));
  }

  const itemNote = (item) => (item.count ? item.count + (item.count === 1 ? ' meal' : ' meals') : item.why);

  function renderGrocery(items) {
    grocery.replaceChildren();
    if (!items.length) {
      grocery.appendChild(el('p', 'calc-blurb', 'Your list appears here once the week has meals in it.'));
      return;
    }
    grocery.appendChild(el('p', 'calc-blurb', 'Tick what you already have. Everything else is the shop.'));
    const ul = el('ul', 'meal-grocery');
    items.forEach(item => {
      const li = el('li', have[item.key] ? 'is-have' : '');
      const lab = el('label');
      const box = el('input');
      box.type = 'checkbox';
      box.checked = !!have[item.key];
      box.addEventListener('change', () => {
        if (box.checked) have[item.key] = 1; else delete have[item.key];
        li.classList.toggle('is-have', box.checked);
        renderTotals(items);
        save();
      });
      lab.append(box, el('span', 'meal-item', item.name), el('span', 'meal-why', itemNote(item)));
      li.appendChild(lab);
      ul.appendChild(li);
    });
    grocery.appendChild(ul);
  }

  function renderTotals(items) {
    const chosen = slots().map(s => s[0]);
    const values = [];
    DAYS.forEach((_, d) => chosen.forEach(slot => { const v = week[d + '-' + slot]; if (label(v)) values.push(v); }));
    const uses = {};
    values.filter(v => v.startsWith('m:')).forEach(v => { uses[v] = (uses[v] || 0) + 1; });
    out.planned.textContent = String(values.filter(v => v !== 'free').length);
    out.distinct.textContent = String(Object.keys(uses).length);
    out.tobuy.textContent = String(items.filter(i => !have[i.key]).length);
    out.summary.replaceChildren();
    if (!values.length) {
      out.summary.appendChild(el('p', 'calc-empty', named().length
        ? 'Press Fill the week to put your meals on a rotation.'
        : 'Add a few meals you already eat, then press Fill the week.'));
      return;
    }
    out.summary.appendChild(el('div', 'calc-label', 'How often each comes round'));
    const ul = el('ul', 'sub-summary-list');
    Object.entries(uses).sort((a, b) => b[1] - a[1]).forEach(([v, n]) => {
      ul.appendChild(el('li', null, label(v) + ': ' + n + (n === 1 ? ' time' : ' times')));
    });
    const left = values.filter(v => v === 'left').length;
    if (left) ul.appendChild(el('li', null, 'Leftovers: ' + left + (left === 1 ? ' time' : ' times')));
    out.summary.appendChild(ul);
  }

  function refreshLists() {
    const items = buildList();
    renderGrocery(items);
    renderTotals(items);
  }

  function refresh() {
    renderWeek();
    refreshLists();
    save();
  }

  // ------------------------------------------------------------ printing

  function buildSheet() {
    sheet.replaceChildren();
    sheet.appendChild(el('h1', null, 'My week of meals'));
    sheet.appendChild(el('p', 'sheet-sub', 'Week of ______________. jmstruijk.com/tools/adhd-meal-planner/'));
    const chosen = slots();
    if (chosen.length) {
      const table = el('table', 'sheet-table');
      const head = el('tr');
      head.appendChild(el('th', null, ''));
      chosen.forEach(([, name]) => head.appendChild(el('th', null, name)));
      const thead = el('thead');
      thead.appendChild(head);
      table.appendChild(thead);
      const tbody = el('tbody');
      DAYS.forEach((day, d) => {
        const tr = el('tr');
        tr.appendChild(el('th', null, day));
        chosen.forEach(([slot]) => tr.appendChild(el('td', null, label(week[d + '-' + slot]))));
        tbody.appendChild(tr);
      });
      table.appendChild(tbody);
      sheet.appendChild(table);
    }
    const items = buildList().filter(i => !have[i.key]);
    const sec = el('section', 'sheet-block');
    sec.appendChild(el('h2', null, 'Grocery list'));
    const ul = el('ul', 'sheet-tasks sheet-grocery');
    items.forEach(i => {
      const li = el('li', 'sheet-task');
      li.appendChild(el('span', 'sheet-box'));
      const body = el('div');
      body.append(el('strong', null, i.name), el('span', 'sheet-meta', ' ' + itemNote(i)));
      li.appendChild(body);
      ul.appendChild(li);
    });
    if (!items.length) ul.appendChild(el('li', 'sheet-steps', 'Nothing to buy.'));
    sec.appendChild(ul);
    sheet.appendChild(sec);
  }

  // ------------------------------------------------------------ wiring

  field('meal-add').addEventListener('click', () => {
    addMeal();
    renderMeals();
    refresh();
    const inputs = list.querySelectorAll('.meal-row input[type="text"]');
    if (inputs.length) inputs[inputs.length - 2].focus();
  });
  field('meal-examples').addEventListener('click', () => {
    const have = new Set(meals.map(m => m.name.trim().toLowerCase()));
    EXAMPLES.forEach(([n, i, s]) => { if (!have.has(n.toLowerCase())) addMeal(n, i, s); });
    meals = meals.filter(m => m.name.trim() || m.ing.trim());
    if (!backupName.value.trim()) { backupName.value = 'Toast and eggs'; backupIng.value = 'bread, eggs'; }
    renderMeals();
    refresh();
  });
  field('meal-fill').addEventListener('click', fill);
  [backupName, backupIng].forEach(i => i.addEventListener('input', refresh));
  staples.addEventListener('input', () => { refreshLists(); save(); });
  form.addEventListener('change', (e) => {
    if (e.target.name === 'slot' || e.target === twice || e.target === backupNight) refresh();
  });
  form.addEventListener('submit', (e) => e.preventDefault());
  field('meal-print').addEventListener('click', () => { buildSheet(); window.print(); });
  window.addEventListener('beforeprint', buildSheet);

  const reset = field('meal-reset');
  let armed = null;
  reset.addEventListener('click', () => {
    if (!armed) {
      reset.textContent = 'Tap again to clear';
      armed = setTimeout(() => { reset.textContent = 'Clear'; armed = null; }, 3000);
      return;
    }
    clearTimeout(armed);
    armed = null;
    reset.textContent = 'Clear';
    form.reset();
    meals = [];
    week = {};
    have = {};
    try { localStorage.removeItem(STORE); } catch (e) { /* unavailable */ }
    renderMeals();
    refresh();
  });

  let saved = {};
  try { saved = JSON.parse(localStorage.getItem(STORE) || '{}'); } catch (e) { saved = {}; }
  if (Array.isArray(saved.meals)) {
    saved.meals.forEach(m => {
      if (!m || typeof m !== 'object') return;
      meals.push({ id: String(m.id), name: String(m.name || ''), ing: String(m.ing || ''), slot: m.slot || 'any' });
      const n = parseInt(String(m.id).slice(1), 10);
      if (n >= nextId) nextId = n + 1;
    });
  }
  week = saved.week && typeof saved.week === 'object' ? saved.week : {};
  have = saved.have && typeof saved.have === 'object' ? saved.have : {};
  if (Array.isArray(saved.slots)) {
    form.querySelectorAll('input[name="slot"]').forEach(i => { i.checked = saved.slots.includes(i.value); });
  }
  if (saved.backup) { backupName.value = saved.backup.name || ''; backupIng.value = saved.backup.ing || ''; }
  if (typeof saved.staples === 'string') staples.value = saved.staples;
  if (typeof saved.twice === 'boolean') twice.checked = saved.twice;
  if (typeof saved.backupNight === 'boolean') backupNight.checked = saved.backupNight;
  if (!meals.length) { addMeal(); addMeal(); addMeal(); }
  renderMeals();
  refresh();
})();
