// AuDHD routine planner. Runs entirely in the browser; nothing is sent anywhere.
// The Menu Routine from The Late-Diagnosed AuDHD Workbook: each part of the day has a fixed frame
// (when, where, what order) and up to three options that can change inside it.
(function () {
  const form = document.getElementById('ar-form');
  if (!form) return;

  const STORE = 'audhd-routine-planner';
  const SLOTS = ['Morning', 'Start of work', 'Midday', 'End of work', 'Evening', 'Bedtime'];
  const EXAMPLE = [
    ['7:30, kitchen table, coffee first', 'Oatmeal', 'Toast and eggs', 'Yogurt and fruit'],
    ['Same desk, same three steps: water, list, first task', 'Quiet playlist', 'Upbeat playlist', 'No sound'],
    ['12:30, away from the screen', 'Walk the usual route with a podcast', 'Lunch outside', 'Lunch and a puzzle'],
    ['Write down where I stopped, close the laptop', 'Shower', 'Ten minutes of loud music', 'Lie down in the dark'],
    ['After dinner, on the couch', 'Current hobby', 'A series I know', 'Call a friend'],
    ['10:30, lights low, same order every night', 'Audiobook', 'Paper book', 'Stretching'],
  ];

  const field = (id) => document.getElementById(id);
  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  };
  const blank = () => ({ slots: SLOTS.map(name => ({ name: name, frame: '', options: ['', '', ''] })),
                         newWhat: '', newWhen: '', picks: {} });
  let state = blank();

  const save = () => {
    try { localStorage.setItem(STORE, JSON.stringify(state)); } catch (e) { /* unavailable */ }
  };
  const filled = (s) => s.options.map(o => o.trim()).filter(Boolean);

  function text(value, label, placeholder, onInput) {
    const input = el('input', 'ti-input');
    input.type = 'text';
    input.value = value;
    input.placeholder = placeholder;
    input.setAttribute('aria-label', label);
    input.addEventListener('input', () => { onInput(input.value); save(); renderDay(); });
    return input;
  }

  function renderForm() {
    const wrap = field('ar-slots');
    wrap.replaceChildren();
    state.slots.forEach((s, i) => {
      const set = el('fieldset', 'calc-cat ar-slot');
      set.appendChild(el('legend', '', SLOTS[i]));
      set.appendChild(el('p', 'ti-label', 'Stays the same (when, where, order)'));
      set.appendChild(text(s.frame, SLOTS[i] + ': what stays the same', 'For example: ' + EXAMPLE[i][0], v => { s.frame = v; }));
      set.appendChild(el('p', 'ti-label', 'Can change (up to three)'));
      const opts = el('div', 'ar-options');
      s.options.forEach((o, n) => {
        opts.appendChild(text(o, SLOTS[i] + ': option ' + (n + 1), EXAMPLE[i][n + 1], v => { s.options[n] = v; }));
      });
      set.appendChild(opts);
      wrap.appendChild(set);
    });
    field('ar-new-what').value = state.newWhat;
    field('ar-new-when').value = state.newWhen;
  }

  function pick() {
    state.slots.forEach((s, i) => {
      const o = filled(s);
      if (!o.length) { delete state.picks[i]; return; }
      // Avoid the option picked last time, so the content changes while the frame stays.
      const fresh = o.filter(x => x !== state.picks[i]);
      const from = fresh.length ? fresh : o;
      state.picks[i] = from[Math.floor(Math.random() * from.length)];
    });
    save();
    renderDay();
  }

  function renderDay() {
    const list = field('ar-day');
    list.replaceChildren();
    let any = false;
    state.slots.forEach((s, i) => {
      const o = filled(s);
      if (!s.frame.trim() && !o.length) return;
      any = true;
      const li = el('li');
      li.appendChild(el('strong', '', SLOTS[i]));
      if (s.frame.trim()) li.appendChild(el('span', '', s.frame.trim()));
      if (o.length) {
        const chosen = o.includes(state.picks[i]) ? state.picks[i] : o[0];
        const b = el('button', 'ar-pick', chosen);
        b.type = 'button';
        b.title = 'Change this one';
        b.setAttribute('aria-label', SLOTS[i] + ': ' + chosen + '. Press to change.');
        b.addEventListener('click', () => {
          state.picks[i] = o[(o.indexOf(chosen) + 1) % o.length];
          save();
          renderDay();
        });
        li.appendChild(b);
      }
      list.appendChild(li);
    });
    field('ar-empty').hidden = any;
    field('ar-new-out').textContent = state.newWhat.trim()
      ? 'New thing this week: ' + state.newWhat.trim() + (state.newWhen.trim() ? ', ' + state.newWhen.trim() : '') + '.' : '';
  }

  function sheet(empty) {
    const s = field('ar-sheet');
    s.replaceChildren();
    s.appendChild(el('h1', '', 'My routine: same frame, new content'));
    s.appendChild(el('p', 'sheet-sub', 'Keep the first column fixed. Pick one option per part of the day. If a slot gets boring, swap an option and keep the frame.'));
    const table = el('table', 'sheet-table ar-sheet-table');
    const head = el('tr');
    ['Part of the day', 'Stays the same', 'Option 1', 'Option 2', 'Option 3'].forEach(h => head.appendChild(el('th', '', h)));
    table.appendChild(head);
    state.slots.forEach((slot, i) => {
      const tr = el('tr');
      tr.appendChild(el('td', '', SLOTS[i]));
      tr.appendChild(el('td', '', empty ? '' : slot.frame));
      slot.options.forEach(o => tr.appendChild(el('td', '', empty ? '' : o)));
      table.appendChild(tr);
    });
    s.appendChild(table);
    const extra = el('div', 'sheet-block');
    extra.appendChild(el('h2', '', 'One planned new thing this week'));
    extra.appendChild(el('p', '', 'What: ' + (empty || !state.newWhat ? '______________________________' : state.newWhat)));
    extra.appendChild(el('p', '', 'When: ' + (empty || !state.newWhen ? '______________________________' : state.newWhen)));
    s.appendChild(extra);
    const tr = el('div', 'sheet-block');
    tr.appendChild(el('h2', '', 'Switching from one part to the next'));
    tr.appendChild(el('p', '', 'Two warnings: one about 15 minutes before, one at the switch. A small bridge in between: ______________________________'));
    s.appendChild(tr);
  }

  field('ar-new-what').addEventListener('input', (e) => { state.newWhat = e.target.value; save(); renderDay(); });
  field('ar-new-when').addEventListener('input', (e) => { state.newWhen = e.target.value; save(); renderDay(); });
  field('ar-pick').addEventListener('click', pick);
  field('ar-example').addEventListener('click', () => {
    const used = state.slots.some(s => s.frame.trim() || filled(s).length);
    if (used && !window.confirm('Replace what you have written with the example?')) return;
    state.slots.forEach((s, i) => { s.frame = EXAMPLE[i][0]; s.options = EXAMPLE[i].slice(1); });
    state.picks = {};
    save();
    renderForm();
    renderDay();
  });
  field('ar-print').addEventListener('click', () => { sheet(false); window.print(); });
  field('ar-print-blank').addEventListener('click', () => { sheet(true); window.print(); });
  field('ar-reset').addEventListener('click', () => {
    if (!window.confirm('Clear the whole routine?')) return;
    try { localStorage.removeItem(STORE); } catch (e) { /* unavailable */ }
    state = blank();
    renderForm();
    renderDay();
  });

  try {
    const saved = JSON.parse(localStorage.getItem(STORE) || 'null');
    if (saved && Array.isArray(saved.slots) && saved.slots.length === SLOTS.length) state = Object.assign(blank(), saved);
  } catch (e) { /* ignore */ }
  sheet(false);
  renderForm();
  renderDay();
})();
