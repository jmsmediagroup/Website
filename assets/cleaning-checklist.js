// ADHD Cleaning Checklist. Runs entirely in the browser; nothing is sent anywhere.
// Rooms and tasks come from content/cleaning.yaml via #cln-data. Daily tasks go on
// every cleaning day, on top of the session (they happen at their own time of day);
// weekly tasks are spread over the chosen days so no day's bigger jobs go past the
// reader's session length (what does not fit goes on an "if there is time" list). A bad week keeps only the tasks with a minimum version, ignores the time
// limit, and shows the minimum version in place of the steps.
(function () {
  const form = document.getElementById('cln-form');
  const dataEl = document.getElementById('cln-data');
  if (!form || !dataEl) return;

  const ROOMS = JSON.parse(dataEl.textContent);
  const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
  const FREQ = { daily: 'Every cleaning day', weekly: 'Once a week', monthly: 'Once a month' };
  const STORE = 'adhd-cleaning-checklist';
  const field = (id) => document.getElementById(id);
  const week = field('cln-week');
  const sheet = field('cln-sheet');
  const minutes = field('cln-minutes');
  const out = {
    done: field('cln-done'), days: field('cln-daycount'), load: field('cln-load'),
    summary: field('cln-summary'), note: field('cln-mode-note'),
  };
  // Task order in the data file, used to keep each day in a sensible order.
  const ORDER = {};
  ROOMS.forEach((r, ri) => r.tasks.forEach((t, ti) => { ORDER[t.id] = ri * 100 + ti; }));

  let done = {};
  let printMode = 'week';
  let plan = null;

  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  };
  const checked = (name) => Array.from(form.querySelectorAll('input[name="' + name + '"]:checked')).map(i => i.value);
  const mode = () => (form.querySelector('input[name="mode"]:checked') || {}).value || 'normal';
  const freqLabel = (t) => (t.freq === 'weekly' && t.times === 2 ? 'Twice a week' : FREQ[t.freq]);

  const load = () => {
    try { return JSON.parse(localStorage.getItem(STORE) || '{}'); } catch (e) { return {}; }
  };
  const save = () => {
    try {
      localStorage.setItem(STORE, JSON.stringify({
        rooms: checked('room'), days: checked('day'), minutes: minutes.value, mode: mode(), done: done,
      }));
    } catch (e) { /* unavailable */ }
  };

  function build() {
    const bad = mode() === 'bad';
    const budget = Number(minutes.value) || 20;
    const rooms = ROOMS.filter(r => checked('room').includes(r.id));
    let tasks = [];
    rooms.forEach(r => r.tasks.forEach(t => tasks.push(Object.assign({ room: r.name }, t))));
    if (bad) tasks = tasks.filter(t => t.min);
    const cost = (t) => (bad ? Math.max(2, Math.round(t.minutes / 2)) : t.minutes);
    const days = checked('day').map(Number).sort((a, b) => a - b).map(d => ({ day: d, items: [], load: 0 }));
    const extra = [];
    const monthly = bad ? [] : tasks.filter(t => t.freq === 'monthly');
    if (!days.length) return { days, extra: [], monthly, bad, budget };

    const place = (d, t, key) => { d.items.push({ t: t, key: key }); if (t.freq !== 'daily') d.load += cost(t); };
    tasks.filter(t => t.freq === 'daily').forEach(t => days.forEach(d => place(d, t, t.id + '@' + d.day)));

    const weekly = [];
    tasks.filter(t => t.freq === 'weekly').forEach(t => {
      const copies = bad ? 1 : Math.min(t.times || 1, days.length);
      for (let c = 0; c < copies; c++) weekly.push({ t: t, copy: c });
    });
    // Biggest jobs first, so the small ones fill the gaps.
    weekly.sort((a, b) => cost(b.t) - cost(a.t) || a.copy - b.copy || ORDER[a.t.id] - ORDER[b.t.id]);
    weekly.forEach(({ t, copy }) => {
      const held = days.filter(d => d.items.some(i => i.t.id === t.id)).map(d => d.day);
      const gap = (d) => (held.length ? Math.min.apply(null, held.map(h => Math.abs(h - d.day))) : 7);
      const options = days.filter(d => !held.includes(d.day) && (bad || d.load + cost(t) <= budget));
      // A second copy (rubbish, laundry) goes at least two days from the first where it can.
      const spaced = options.filter(d => gap(d) >= 2);
      const pool = (spaced.length ? spaced : options).sort((a, b) => a.load - b.load || a.day - b.day);
      if (pool.length) place(pool[0], t, t.id + '#' + copy);
      else if (copy === 0) extra.push(t);
    });
    days.forEach(d => d.items.sort((a, b) =>
      (a.t.freq === 'daily' ? 1 : 0) - (b.t.freq === 'daily' ? 1 : 0) || ORDER[a.t.id] - ORDER[b.t.id]));
    return { days, extra, monthly, bad, budget };
  }

  function stepsList(t, cls) {
    const ol = el('ol', cls);
    t.steps.forEach(s => ol.appendChild(el('li', null, s)));
    return ol;
  }

  function taskRow(t, key, bad) {
    const li = el('li', 'cln-item');
    const label = el('label', 'cln-check');
    const box = document.createElement('input');
    box.type = 'checkbox';
    box.checked = !!(key && done[key]);
    if (key) {
      box.addEventListener('change', () => {
        if (box.checked) done[key] = 1; else delete done[key];
        li.classList.toggle('is-done', box.checked);
        renderSummary();
        save();
      });
    } else {
      box.disabled = true;
      box.hidden = true;
    }
    li.classList.toggle('is-done', box.checked);
    label.appendChild(box);
    label.appendChild(el('span', 'cln-task-name', t.name));
    label.appendChild(el('span', 'cln-room-tag', t.room));
    li.appendChild(label);
    if (bad) {
      li.appendChild(el('p', 'cln-min', t.min));
    } else {
      const det = el('details', 'cln-more');
      det.appendChild(el('summary', null, 'Steps'));
      det.appendChild(stepsList(t, 'cln-steps'));
      li.appendChild(det);
    }
    return li;
  }

  function renderWeek() {
    plan = build();
    week.replaceChildren();
    out.note.textContent = plan.bad
      ? 'Only what keeps the place usable, each job cut to its minimum. The time limit is off this week.'
      : 'The weekly jobs are spread so each day stays inside your time. The daily ones sit underneath, for whenever in the day suits.';
    if (!plan.days.length || !checked('room').length) {
      week.appendChild(el('p', 'calc-blurb', 'Pick at least one room and one day.'));
      return;
    }
    plan.days.forEach(d => {
      const box = el('section', 'cln-day');
      const h = el('h3', 'cln-day-h', DAYS[d.day]);
      h.appendChild(el('span', 'cln-day-load', d.load ? 'about ' + d.load + ' min' : 'no bigger jobs'));
      box.appendChild(h);
      const bigger = d.items.filter(i => i.t.freq !== 'daily');
      const daily = d.items.filter(i => i.t.freq === 'daily');
      const ul = el('ul', 'cln-list');
      bigger.forEach(i => ul.appendChild(taskRow(i.t, i.key, plan.bad)));
      if (!d.items.length) ul.appendChild(el('li', 'cln-rest', 'A day off.'));
      box.appendChild(ul);
      if (daily.length) {
        box.appendChild(el('p', 'cln-sublabel', 'Every day'));
        const dl = el('ul', 'cln-list');
        daily.forEach(i => dl.appendChild(taskRow(i.t, i.key, plan.bad)));
        box.appendChild(dl);
      }
      week.appendChild(box);
    });
    const group = (title, blurb, tasks, prefix) => {
      if (!tasks.length) return;
      const box = el('section', 'cln-day cln-extra');
      box.appendChild(el('h3', 'cln-day-h', title));
      box.appendChild(el('p', 'calc-blurb', blurb));
      const ul = el('ul', 'cln-list');
      tasks.forEach(t => ul.appendChild(taskRow(t, t.id + prefix, false)));
      box.appendChild(ul);
      week.appendChild(box);
    };
    group('If there is time', 'These did not fit inside your sessions. Do one when a day goes well, or add a day.', plan.extra, '#extra');
    group('Once a month', 'One of these a week is plenty. Any day will do.', plan.monthly, '#month');
  }

  function scheduledKeys() {
    if (!plan) return [];
    const keys = [];
    plan.days.forEach(d => d.items.forEach(i => keys.push(i.key)));
    return keys;
  }

  function renderSummary() {
    const keys = scheduledKeys();
    const ticked = keys.filter(k => done[k]).length;
    out.done.textContent = ticked + ' of ' + keys.length;
    out.days.textContent = plan ? String(plan.days.length) : '0';
    const busiest = plan && plan.days.length ? Math.max.apply(null, plan.days.map(d => d.load)) : 0;
    out.load.textContent = busiest + ' min';
    out.summary.replaceChildren();
    if (!keys.length) {
      out.summary.appendChild(el('p', 'calc-empty', 'Pick your rooms and days to see your week.'));
      return;
    }
    let text;
    if (plan.bad) text = 'Minimum version. Getting through this list is the whole job this week.';
    else if (ticked === keys.length) text = "Everything on this week's list is done. Press New week when the next one starts.";
    else if (plan.extra.length) text = plan.extra.length + (plan.extra.length === 1 ? ' task did' : ' tasks did') + ' not fit your sessions. They are under "If there is time".';
    else text = 'Everything fits inside your sessions. Missed tasks come round again next week.';
    out.summary.appendChild(el('p', 'sub-nudge', text));
  }

  function filterRooms() {
    const picked = checked('room');
    document.querySelectorAll('.cln-room').forEach(sec => { sec.hidden = !picked.includes(sec.dataset.room); });
  }

  // ------------------------------------------------------------ printing

  function sheetTask(t, withSteps, minOnly) {
    const li = el('li', 'sheet-task');
    li.appendChild(el('span', 'sheet-box'));
    const body = el('div');
    const head = el('div', 'sheet-task-head');
    head.appendChild(el('strong', null, t.name));
    head.appendChild(el('span', 'sheet-meta', t.room + (withSteps ? ', ' + freqLabel(t).toLowerCase()
      : t.freq === 'daily' ? ', every day' : '')));
    body.appendChild(head);
    if (minOnly) body.appendChild(el('p', 'sheet-steps', t.min));
    else if (withSteps) body.appendChild(stepsList(t, 'sheet-steps'));
    else if (t.freq !== 'daily') body.appendChild(el('p', 'sheet-steps', t.steps.join(' ')));
    li.appendChild(body);
    return li;
  }

  function buildSheet() {
    sheet.replaceChildren();
    const url = 'jmstruijk.com/tools/adhd-cleaning-checklist/';
    if (printMode === 'list') {
      sheet.appendChild(el('h1', null, 'My cleaning checklist'));
      sheet.appendChild(el('p', 'sheet-sub', 'Every task for my rooms, in small steps. ' + url));
      const grid = el('div', 'sheet-cols');
      ROOMS.filter(r => checked('room').includes(r.id)).forEach(r => {
        const sec = el('section', 'sheet-block');
        sec.appendChild(el('h2', null, r.name));
        const ul = el('ul', 'sheet-tasks');
        r.tasks.forEach(t => ul.appendChild(sheetTask(Object.assign({ room: r.name }, t), true, false)));
        sec.appendChild(ul);
        grid.appendChild(sec);
      });
      sheet.appendChild(grid);
      return;
    }
    if (!plan) plan = build();
    sheet.appendChild(el('h1', null, plan.bad ? 'My cleaning week: minimum version' : 'My cleaning week'));
    sheet.appendChild(el('p', 'sheet-sub', (plan.bad ? 'For a bad week. ' : 'Up to ' + plan.budget + ' minutes of bigger jobs a day. ') +
      'Week of ______________. ' + url));
    const grid = el('div', 'sheet-cols');
    plan.days.forEach(d => {
      const sec = el('section', 'sheet-block');
      sec.appendChild(el('h2', null, DAYS[d.day]));
      const ul = el('ul', 'sheet-tasks');
      d.items.forEach(i => ul.appendChild(sheetTask(i.t, false, plan.bad)));
      if (!d.items.length) ul.appendChild(el('li', 'sheet-steps', 'A day off.'));
      sec.appendChild(ul);
      grid.appendChild(sec);
    });
    const listBlock = (title, tasks) => {
      if (!tasks.length) return;
      const sec = el('section', 'sheet-block');
      sec.appendChild(el('h2', null, title));
      const ul = el('ul', 'sheet-tasks');
      tasks.forEach(t => ul.appendChild(sheetTask(t, false, false)));
      sec.appendChild(ul);
      grid.appendChild(sec);
    };
    listBlock('If there is time', plan.extra);
    listBlock('Once a month', plan.monthly);
    if (!plan.bad) {
      const mins = [];
      ROOMS.filter(r => checked('room').includes(r.id)).forEach(r => r.tasks.forEach(t => {
        if (t.min) mins.push(Object.assign({ room: r.name }, t));
      }));
      if (mins.length) {
        const sec = el('section', 'sheet-block sheet-min');
        sec.appendChild(el('h2', null, 'For a bad week, only this'));
        const ul = el('ul', 'sheet-tasks');
        mins.forEach(t => ul.appendChild(sheetTask(t, false, true)));
        sec.appendChild(ul);
        grid.appendChild(sec);
      }
    }
    sheet.appendChild(grid);
  }

  function printAs(kind) {
    printMode = kind;
    buildSheet();
    window.print();
    printMode = 'week';
  }

  // ------------------------------------------------------------ wiring

  function update() {
    filterRooms();
    renderWeek();
    renderSummary();
    save();
  }

  field('cln-print-week').addEventListener('click', () => printAs('week'));
  field('cln-print-list').addEventListener('click', () => printAs('list'));
  // Ctrl+P or the browser menu prints the schedule.
  window.addEventListener('beforeprint', buildSheet);

  field('cln-new-week').addEventListener('click', () => {
    done = {};
    update();
  });

  const reset = field('cln-reset');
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
    try { localStorage.removeItem(STORE); } catch (e) { /* unavailable */ }
    done = {};
    form.reset();
    update();
  });

  form.addEventListener('change', (e) => {
    if (e.target.closest('#cln-week')) return; // ticks save themselves
    update();
  });
  form.addEventListener('submit', (e) => e.preventDefault());

  const saved = load();
  const setChecks = (name, values) => {
    if (!Array.isArray(values)) return;
    form.querySelectorAll('input[name="' + name + '"]').forEach(i => { i.checked = values.includes(i.value); });
  };
  setChecks('room', saved.rooms);
  setChecks('day', saved.days);
  if (saved.minutes) minutes.value = saved.minutes;
  if (saved.mode) {
    const m = form.querySelector('input[name="mode"][value="' + saved.mode + '"]');
    if (m) m.checked = true;
  }
  done = saved.done && typeof saved.done === 'object' ? saved.done : {};
  update();
})();
