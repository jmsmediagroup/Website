// After-work decompression planner. Runs entirely in the browser; nothing is sent anywhere.
// The reader's collapse window, what drains them during the day, a timed buffer for the
// first stretch at home, a short script for the people they live with, a week tracker,
// and a two-page printable plan.
(function () {
  const form = document.getElementById('dp-form');
  if (!form) return;

  const STORE = 'decompression-planner';
  const SIGNS = [
    'Sitting down "for a minute" and not getting up again',
    'Unable to start anything, even eating or changing clothes',
    'Hard to talk, or answering in single words',
    'Snapping at people over very little',
    'Crying without a clear reason',
    'Questions feel impossible, especially choices',
    'Needing quiet, low light and no one touching me',
    'Scrolling for hours because it asks nothing of me',
  ];
  const DRAINS = [
    { group: 'Masking', items: ['Keeping my face and tone right', 'Small talk', 'Hiding stims or fidgeting', 'Laughing at the right moments', 'Working out when to speak'] },
    { group: 'Noise and senses', items: ['Background noise or open-plan chatter', 'Bright or flickering lights', 'Smells, heat or uncomfortable clothes', 'Being touched or crowded'] },
    { group: 'People', items: ['Meetings', 'Phone or video calls', 'Customers, patients or the public', 'Colleagues dropping by'] },
    { group: 'Decisions and interruptions', items: ['Lots of small decisions', 'Being interrupted', 'Juggling several tasks at once', 'Unclear or changing instructions'] },
    { group: 'The commute', items: ['Crowded trains or buses', 'Driving in traffic', 'Delays and changes to the route'] },
  ];
  const IDEAS_LOW = ['Sit in the car before going in', 'Walk round the block', 'Shower', 'Lie on the floor', 'Something to eat', 'A familiar show or music', 'Lie down in a dark room'];
  const IDEAS_SENSE = ['Headphones on', 'Change into soft clothes', 'Lights low', 'Weighted blanket', 'Stim freely', 'A quiet room with the door shut'];
  const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
  const LOADS = [['', 'Choose'], ['light', 'Light'], ['normal', 'Normal'], ['heavy', 'Heavy']];
  const EVENINGS = [['', 'Choose'], ['fine', 'Fine'], ['rough', 'Rough'], ['lost', 'Lost to it']];

  const field = (id) => document.getElementById(id);
  const rowsEl = field('dp-rows');
  const sheet = field('dp-sheet');
  const TEXTS = ['home', 'start', 'length', 'drain-other', 'way', 'one', 'dinner', 'script'];

  const blank = () => ({ signs: [], drains: [], steps: [], week: DAYS.map(() => ({ load: '', buffer: false, evening: '' })),
    home: '', start: '', length: '', 'drain-other': '', way: '', one: '', dinner: '', script: '' });
  let state = blank();

  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  };
  const mins = (v) => {
    const n = parseInt(v, 10);
    return isFinite(n) && n > 0 ? Math.min(n, 600) : 0;
  };
  const save = () => {
    try { localStorage.setItem(STORE, JSON.stringify(state)); } catch (e) { /* unavailable */ }
  };
  const steps = () => state.steps.filter(s => (s.name || '').trim());
  const total = () => state.steps.reduce((n, s) => n + mins(s.minutes), 0);

  function checkList(list, items, key) {
    items.forEach(text => {
      const li = el('li');
      const label = el('label');
      const box = el('input');
      box.type = 'checkbox';
      box.checked = state[key].includes(text);
      box.addEventListener('change', () => {
        state[key] = state[key].filter(t => t !== text);
        if (box.checked) state[key].push(text);
        update();
      });
      label.append(box, el('span', '', text));
      li.appendChild(label);
      list.appendChild(li);
    });
  }

  function renderChecks() {
    const signs = field('dp-signs');
    signs.replaceChildren();
    checkList(signs, SIGNS, 'signs');
    const drains = field('dp-drains');
    drains.replaceChildren();
    DRAINS.forEach(g => {
      drains.appendChild(el('p', 'rp-group', g.group));
      const ul = el('ul', 'rp-checks');
      checkList(ul, g.items, 'drains');
      drains.appendChild(ul);
    });
  }

  function addStep(name) {
    const empty = state.steps.findIndex(s => !(s.name || '').trim() && !mins(s.minutes));
    if (empty >= 0) state.steps[empty].name = name;
    else state.steps.push({ name, minutes: '' });
    renderRows();
    const idx = empty >= 0 ? empty : state.steps.length - 1;
    rowsEl.querySelectorAll('.rp-num')[idx].focus();
    update();
  }

  function renderIdeas() {
    [['dp-ideas-low', IDEAS_LOW], ['dp-ideas-sense', IDEAS_SENSE]].forEach(([id, ideas]) => {
      const box = field(id);
      box.replaceChildren();
      ideas.forEach(idea => {
        const b = el('button', '', '+ ' + idea);
        b.type = 'button';
        b.addEventListener('click', () => addStep(idea));
        box.appendChild(b);
      });
    });
  }

  function renderRows() {
    rowsEl.replaceChildren();
    if (!state.steps.length) state.steps.push({ name: '', minutes: '' });
    state.steps.forEach((s, i) => {
      const row = el('div', 'rp-row is-pair');
      const name = el('input');
      name.type = 'text';
      name.value = s.name || '';
      name.placeholder = i ? 'Another step' : 'First thing when I walk in';
      name.setAttribute('aria-label', 'Buffer step ' + (i + 1));
      name.addEventListener('input', () => { s.name = name.value; update(); });
      const m = el('input', 'rp-num');
      m.type = 'number';
      m.min = '0';
      m.max = '600';
      m.step = '5';
      m.inputMode = 'numeric';
      m.value = s.minutes;
      m.placeholder = 'Minutes';
      m.setAttribute('aria-label', 'Minutes for step ' + (i + 1));
      m.addEventListener('input', () => { s.minutes = m.value; update(); });
      const remove = el('button', 'sub-remove', '×');
      remove.type = 'button';
      remove.setAttribute('aria-label', 'Remove');
      remove.addEventListener('click', () => { state.steps.splice(i, 1); renderRows(); update(); });
      row.append(name, m, remove);
      rowsEl.appendChild(row);
    });
  }

  function select(options, value, label, onChange) {
    const s = el('select');
    s.setAttribute('aria-label', label);
    options.forEach(([v, text]) => {
      const o = el('option', '', text);
      o.value = v;
      if (v === value) o.selected = true;
      s.appendChild(o);
    });
    s.addEventListener('change', () => onChange(s.value));
    return s;
  }

  function renderWeek() {
    const week = field('dp-week');
    week.replaceChildren();
    state.week.forEach((d, i) => {
      const row = el('div', 'rp-week');
      row.appendChild(el('span', 'rp-day', DAYS[i]));
      row.appendChild(select(LOADS, d.load, DAYS[i] + ': the day was', v => { d.load = v; update(); }));
      const label = el('label');
      const box = el('input');
      box.type = 'checkbox';
      box.checked = !!d.buffer;
      box.addEventListener('change', () => { d.buffer = box.checked; update(); });
      label.append(box, el('span', '', 'Had my buffer'));
      row.appendChild(label);
      row.appendChild(select(EVENINGS, d.evening, DAYS[i] + ': the evening', v => { d.evening = v; update(); }));
      week.appendChild(row);
    });
  }

  function clock(minutesAfter) {
    if (!state.home || !minutesAfter) return '';
    const [h, m] = state.home.split(':').map(Number);
    if (!isFinite(h) || !isFinite(m)) return '';
    const t = (h * 60 + m + minutesAfter) % (24 * 60);
    return String(Math.floor(t / 60)).padStart(2, '0') + ':' + String(t % 60).padStart(2, '0');
  }

  function starter() {
    const n = total();
    const time = n ? 'about ' + n + ' minutes' : 'some time';
    return 'When I get home I need ' + time + ' on my own before I can talk or answer questions. '
      + 'It is not about you. By the end of the day I have run out of words. '
      + 'After that I will come and find you. If I go quiet or snap before then, give me some space and we can talk later.';
  }

  function verdict(n) {
    if (!n) return 'Add what you will do in the first stretch at home, with rough minutes, to see your buffer.';
    const back = clock(n);
    const when = back ? ' If you get in at ' + state.home + ', that takes you to about ' + back + '.' : '';
    return 'A ' + n + '-minute buffer before anything is asked of you.' + when
      + ' Keep it the same each day if you can, so it needs no deciding.';
  }

  function weekNote() {
    const logged = state.week.filter(d => d.evening);
    if (logged.length < 3) return 'Log at least three evenings to compare the ones with a buffer and the ones without.';
    const fine = (list) => list.filter(d => d.evening === 'fine').length;
    const withB = logged.filter(d => d.buffer);
    const without = logged.filter(d => !d.buffer);
    return 'Evenings that went fine: ' + fine(withB) + ' of ' + withB.length + ' with a buffer, '
      + fine(without) + ' of ' + without.length + ' without.';
  }

  function renderTop() {
    const top = field('dp-top');
    top.replaceChildren();
    top.appendChild(el('p', 'calc-top-tip', weekNote()));
    const heavy = state.week.filter(d => d.load === 'heavy' && d.evening === 'lost').length;
    if (heavy) top.appendChild(el('p', 'calc-top-tip', 'Evenings lost after a heavy day: ' + heavy + '. Those are the days to plan a lighter evening for in advance.'));
  }

  function block(parent, title, items, empty) {
    const b = el('div', 'sheet-block');
    b.appendChild(el('h2', '', title));
    if (items.length) {
      const ul = el('ul', 'rp-sheet-list');
      items.forEach(t => ul.appendChild(el('li', '', t)));
      b.appendChild(ul);
    } else {
      b.appendChild(el('p', 'sheet-sub', empty));
    }
    parent.appendChild(b);
    return b;
  }

  function renderSheet() {
    sheet.replaceChildren();
    const p1 = el('div', 'rp-sheet-page');
    p1.appendChild(el('h1', '', 'My after-work plan'));
    const when = [state.home && 'Home at ' + state.home, state.start && 'Starts: ' + state.start.toLowerCase(),
      state.length && 'Lasts: ' + state.length.toLowerCase()].filter(Boolean).join('.   ');
    p1.appendChild(el('p', 'sheet-sub', when || 'Home at ______   Starts ______________   Lasts ______________'));
    const cols = el('div', 'sheet-cols');
    block(cols, 'What it looks like for me', state.signs, '____________________');
    const drains = state.drains.slice();
    if ((state['drain-other'] || '').trim()) drains.push(state['drain-other'].trim());
    block(cols, 'What drains me', drains, '____________________');
    p1.appendChild(cols);
    const n = total();
    const stepList = steps().map(s => s.name.trim() + (mins(s.minutes) ? ' (' + mins(s.minutes) + ' min)' : ''));
    const buf = block(p1, 'My buffer when I get home' + (n ? ', ' + n + ' minutes' : ''), stepList,
      '1. ____________________   2. ____________________   3. ____________________');
    if ((state.way || '').trim()) buf.appendChild(el('p', 'sheet-sub', 'On the way home: ' + state.way.trim()));
    const eve = el('div', 'sheet-block');
    eve.appendChild(el('h2', '', 'The rest of the evening'));
    eve.appendChild(el('p', '', 'The one thing tonight: ' + ((state.one || '').trim() || '____________________')));
    eve.appendChild(el('p', '', 'Fallback dinner: ' + ((state.dinner || '').trim() || '____________________')));
    p1.appendChild(eve);
    const say = el('div', 'sheet-block');
    say.appendChild(el('h2', '', 'What I tell the people at home'));
    say.appendChild(el('p', 'rp-sheet-script', (state.script || '').trim() || starter()));
    p1.appendChild(say);
    sheet.appendChild(p1);

    const p2 = el('div', 'rp-sheet-page');
    p2.appendChild(el('h1', '', 'My decompression week'));
    p2.appendChild(el('p', 'sheet-sub', 'Week of ____________. One line a day, before bed.'));
    const table = el('table', 'sheet-table');
    const head = el('tr');
    ['Day', 'Light, normal or heavy', 'Had my buffer', 'The evening', 'Notes'].forEach(h => head.appendChild(el('th', '', h)));
    table.appendChild(head);
    const label = (list, v) => (list.find(([k]) => k === v) || ['', ''])[1];
    state.week.forEach((d, i) => {
      const tr = el('tr');
      tr.append(el('td', '', DAYS[i]), el('td', '', d.load ? label(LOADS, d.load) : ' '),
        el('td', '', d.buffer ? 'Yes' : ' '), el('td', '', d.evening ? label(EVENINGS, d.evening) : ' '), el('td', '', ' '));
      table.appendChild(tr);
    });
    p2.appendChild(table);
    p2.appendChild(el('p', 'sheet-sub', 'If every evening is lost, or weekends stop helping, the load may be too high overall. That is worth talking to a doctor about.'));
    sheet.appendChild(p2);
  }

  function update() {
    TEXTS.forEach(k => { state[k] = field('dp-' + k).value; });
    const n = total();
    field('dp-total').textContent = n;
    field('dp-drain-count').textContent = state.drains.length + ((state['drain-other'] || '').trim() ? 1 : 0);
    field('dp-week-count').textContent = state.week.filter(d => d.buffer).length + ' of 7';
    field('dp-verdict').textContent = verdict(n);
    renderTop();
    renderSheet();
    save();
  }

  TEXTS.forEach(k => field('dp-' + k).addEventListener(k === 'start' || k === 'length' ? 'change' : 'input', update));
  field('dp-add').addEventListener('click', () => {
    state.steps.push({ name: '', minutes: '' });
    renderRows();
    const inputs = rowsEl.querySelectorAll('input[type="text"]');
    inputs[inputs.length - 1].focus();
  });
  field('dp-write').addEventListener('click', () => {
    const box = field('dp-script');
    if (box.value.trim() && !window.confirm('Replace what you have written with a starting point?')) return;
    box.value = starter();
    update();
    box.focus();
  });
  field('dp-newweek').addEventListener('click', () => {
    if (state.week.some(d => d.load || d.buffer || d.evening) && !window.confirm('Clear this week\'s log and start a new week?')) return;
    state.week = DAYS.map(() => ({ load: '', buffer: false, evening: '' }));
    renderWeek();
    update();
  });
  field('dp-print').addEventListener('click', () => { update(); window.print(); });
  field('dp-reset').addEventListener('click', () => {
    if (!window.confirm('Clear your whole plan?')) return;
    state = blank();
    TEXTS.forEach(k => { field('dp-' + k).value = ''; });
    renderAll();
  });

  function renderAll() {
    renderChecks();
    renderIdeas();
    renderRows();
    renderWeek();
    update();
  }

  try {
    const saved = JSON.parse(localStorage.getItem(STORE) || 'null');
    if (saved && Array.isArray(saved.steps) && Array.isArray(saved.week)) state = Object.assign(blank(), saved);
  } catch (e) { /* ignore */ }
  TEXTS.forEach(k => { field('dp-' + k).value = state[k] || ''; });
  renderAll();
})();
