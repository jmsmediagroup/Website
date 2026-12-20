// ADHD planner. Runs entirely in the browser; nothing is sent anywhere.
// A short daily page (doing now, top three, the day hour by hour, a brain dump),
// a weekly page (the week's three, fixed appointments, a reset), a live clock that
// shows the time left, and printable daily and weekly sheets.
(function () {
  const form = document.getElementById('pl-form');
  if (!form) return;

  const STORE = 'adhd-planner';
  const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
  const field = (id) => document.getElementById(id);
  const sheet = field('pl-sheet');

  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  };
  const pad = (n) => String(n).padStart(2, '0');
  const iso = (d) => d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate());
  const parseIso = (s) => {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s || '');
    return m ? new Date(+m[1], +m[2] - 1, +m[3]) : null;
  };
  const monday = (d) => {
    const m = new Date(d.getFullYear(), d.getMonth(), d.getDate());
    m.setDate(m.getDate() - ((m.getDay() + 6) % 7));
    return m;
  };
  const longDate = (d) => d.toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' });
  const shortDate = (d) => d.toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' });
  const clock = (d) => d.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
  const hourLabel = (h) => clock(new Date(2000, 0, 1, h % 24, 0));
  const span = (mins) => {
    const h = Math.floor(mins / 60);
    const m = Math.round(mins % 60);
    if (!h) return m + ' min';
    return h + ' h' + (m ? ' ' + m + ' min' : '');
  };
  const blankTop = () => [0, 1, 2].map(() => ({ t: '', done: false }));
  const newDay = () => ({ date: iso(new Date()), now: '', top: blankTop(), blocks: {} });
  const newWeek = () => ({ start: iso(monday(new Date())), top: blankTop(), days: DAYS.map(() => ''),
                           review: { worked: '', slipped: '', change: '' } });

  let state = { tab: 'day', hours: { start: 7, end: 22 }, dump: '', day: newDay(), week: newWeek() };

  const save = () => {
    try { localStorage.setItem(STORE, JSON.stringify(state)); } catch (e) { /* unavailable */ }
  };

  // ---------------------------------------------------------------- tabs
  function showTab(tab) {
    state.tab = tab;
    ['day', 'week'].forEach(t => {
      field('pl-' + t).hidden = t !== tab;
      field('pl-tab-' + t).setAttribute('aria-selected', t === tab ? 'true' : 'false');
    });
    renderSheet(tab, false);
    save();
  }

  // ---------------------------------------------------------------- top three (day and week)
  function renderTop(listEl, items, prefix) {
    listEl.replaceChildren();
    items.forEach((it, i) => {
      const row = el('div', 'pl-top-row' + (it.done ? ' is-done' : ''));
      const box = el('input');
      box.type = 'checkbox';
      box.checked = !!it.done;
      box.setAttribute('aria-label', 'Done: ' + prefix + ' ' + (i + 1));
      const text = el('input');
      text.type = 'text';
      text.value = it.t || '';
      text.placeholder = i === 0 ? 'The one that matters most' : (i === 1 ? 'Second' : 'Third');
      text.setAttribute('aria-label', prefix + ' ' + (i + 1));
      box.addEventListener('change', () => { it.done = box.checked; row.classList.toggle('is-done', it.done); update(); });
      text.addEventListener('input', () => { it.t = text.value; update(); });
      row.append(box, text);
      listEl.appendChild(row);
    });
  }

  // ---------------------------------------------------------------- hours
  function hourRange() {
    const start = Math.max(0, Math.min(23, parseInt(state.hours.start, 10) || 0));
    let end = Math.max(1, Math.min(24, parseInt(state.hours.end, 10) || 24));
    if (end <= start) end = Math.min(24, start + 1);
    const list = [];
    for (let h = start; h < end; h++) list.push(h);
    return { start, end, list };
  }

  function fillHourSelects() {
    const s = field('pl-start');
    const e = field('pl-end');
    s.replaceChildren();
    e.replaceChildren();
    for (let h = 0; h < 24; h++) {
      const o = el('option', '', hourLabel(h));
      o.value = h;
      s.appendChild(o);
    }
    for (let h = 1; h <= 24; h++) {
      const o = el('option', '', h === 24 ? 'Midnight' : hourLabel(h));
      o.value = h;
      e.appendChild(o);
    }
    s.value = state.hours.start;
    e.value = state.hours.end;
  }

  function renderHours() {
    const wrap = field('pl-hours');
    wrap.replaceChildren();
    hourRange().list.forEach(h => {
      const row = el('div', 'pl-hour');
      row.dataset.hour = h;
      const lab = el('label', 'pl-hour-time', hourLabel(h));
      const input = el('input');
      input.type = 'text';
      input.id = 'pl-h-' + h;
      lab.htmlFor = input.id;
      input.value = state.day.blocks[h] || '';
      input.addEventListener('input', () => {
        if (input.value) state.day.blocks[h] = input.value;
        else delete state.day.blocks[h];
        update();
      });
      const bar = el('span', 'pl-hour-bar');
      bar.setAttribute('aria-hidden', 'true');
      row.append(lab, input, bar);
      wrap.appendChild(row);
    });
  }

  // ---------------------------------------------------------------- week
  function renderWeekDays() {
    const wrap = field('pl-days');
    wrap.replaceChildren();
    const start = parseIso(state.week.start) || monday(new Date());
    const today = iso(new Date());
    DAYS.forEach((name, i) => {
      const d = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i);
      const row = el('div', 'pl-day' + (iso(d) === today ? ' is-today' : ''));
      const lab = el('label', 'pl-day-name', shortDate(d));
      const ta = el('textarea');
      ta.id = 'pl-d-' + i;
      ta.rows = 2;
      ta.placeholder = i === 0 ? 'Fixed things only: appointments, calls, travel, collections' : '';
      ta.value = state.week.days[i] || '';
      lab.htmlFor = ta.id;
      ta.addEventListener('input', () => { state.week.days[i] = ta.value; update(); });
      row.append(lab, ta);
      wrap.appendChild(row);
    });
  }

  // ---------------------------------------------------------------- live time panel
  function tick() {
    const now = new Date();
    const mins = now.getHours() * 60 + now.getMinutes() + now.getSeconds() / 60;
    const r = hourRange();
    field('pl-clock').textContent = clock(now);
    field('pl-today').textContent = longDate(now);

    document.querySelectorAll('.pl-hour').forEach(row => {
      const h = +row.dataset.hour;
      const isNow = h === now.getHours();
      row.classList.toggle('is-now', isNow);
      row.classList.toggle('is-past', h < now.getHours());
      row.querySelector('.pl-hour-bar').style.width = isNow ? Math.round((now.getMinutes() / 60) * 100) + '%' : '0';
    });

    const left = field('pl-left');
    const fill = field('pl-left-fill');
    const startM = r.start * 60;
    const endM = r.end * 60;
    if (mins < startM) {
      left.textContent = 'Your planned day starts at ' + hourLabel(r.start) + ', in ' + span(startM - mins) + '.';
      fill.style.width = '100%';
    } else if (mins >= endM) {
      left.textContent = 'Your planned day ended at ' + (r.end === 24 ? 'midnight' : hourLabel(r.end)) + '.';
      fill.style.width = '0';
    } else {
      left.textContent = span(endM - mins) + ' left of your planned day, until '
        + (r.end === 24 ? 'midnight' : hourLabel(r.end)) + '.';
      fill.style.width = Math.round(((endM - mins) / (endM - startM)) * 100) + '%';
    }

    const thisHour = (state.day.blocks[now.getHours()] || '').trim();
    field('pl-this').textContent = thisHour
      ? 'This hour: ' + thisHour + ', ' + span(60 - now.getMinutes() - now.getSeconds() / 60) + ' left of it.'
      : '';

    let next = '';
    for (let h = now.getHours() + 1; h < r.end; h++) {
      const t = (state.day.blocks[h] || '').trim();
      if (t) {
        next = 'Next: ' + t + ' at ' + hourLabel(h) + ', in ' + span(h * 60 - mins) + '.';
        break;
      }
    }
    field('pl-next').textContent = next;

    const stale = state.day.date !== iso(now);
    const note = field('pl-stale');
    note.hidden = !stale;
    if (stale) {
      const d = parseIso(state.day.date);
      field('pl-stale-text').textContent = 'This page is from ' + (d ? longDate(d) : 'an earlier day') + '.';
    }
  }

  // ---------------------------------------------------------------- summary
  function summary() {
    const doing = (state.day.now || '').trim();
    field('pl-doing-out').textContent = doing || 'Nothing written yet';
    field('pl-doing-out').classList.toggle('is-empty', !doing);
    const named = state.day.top.filter(it => (it.t || '').trim());
    const done = named.filter(it => it.done).length;
    field('pl-progress').textContent = named.length
      ? 'Top three: ' + done + ' of ' + named.length + ' done.'
      : 'Write today\'s top three to see them here.';
  }

  // ---------------------------------------------------------------- print sheets
  function lines(n, cls) {
    const wrap = el('div', cls || 'pl-sheet-lines');
    for (let i = 0; i < n; i++) wrap.appendChild(el('div', 'sheet-line'));
    return wrap;
  }

  function topList(items, blank) {
    const ol = el('ol', 'pl-sheet-top');
    items.forEach(it => {
      const li = el('li');
      li.append(el('span', 'sheet-box' + (!blank && it.done ? ' is-ticked' : '')),
                el('span', 'pl-sheet-fill', blank ? '' : (it.t || '').trim()));
      ol.appendChild(li);
    });
    return ol;
  }

  function block(title, child, cls) {
    const b = el('div', 'sheet-block ' + (cls || ''));
    b.appendChild(el('h2', '', title));
    if (child) b.appendChild(child);
    return b;
  }

  function daySheet(blank) {
    const wrap = el('div', 'pl-sheet-day');
    const d = parseIso(state.day.date);
    wrap.appendChild(el('h1', '', 'My day'));
    wrap.appendChild(el('p', 'sheet-sub', 'Date: ' + (blank || !d ? '______________________' : longDate(d))));
    wrap.appendChild(el('p', 'sheet-sub', 'Pick three things and give each one an hour. Everything else goes in the brain dump.'));
    const cols = el('div', 'pl-sheet-cols');

    const table = el('table', 'pl-sheet-hours');
    const r = blank ? { list: Array.from({ length: 16 }, (_, i) => 7 + i) } : hourRange();
    const rowHeight = Math.max(18, Math.min(46, Math.floor(740 / r.list.length))) + 'px';
    r.list.forEach(h => {
      const tr = el('tr');
      const td = el('td', '', blank ? '' : (state.day.blocks[h] || '').trim());
      td.style.height = rowHeight;
      tr.append(el('th', '', hourLabel(h)), td);
      table.appendChild(tr);
    });
    cols.appendChild(block('Hour by hour', table, 'pl-sheet-left'));

    const right = el('div', 'pl-sheet-right');
    const nowBox = el('div', 'pl-sheet-now', blank ? '' : (state.day.now || '').trim());
    right.appendChild(block('Doing now', nowBox));
    right.appendChild(block('Top three', topList(state.day.top, blank)));
    const dump = el('div', 'pl-sheet-dump');
    if (!blank && state.dump.trim()) dump.appendChild(el('p', 'pl-sheet-text', state.dump.trim()));
    right.appendChild(block('Brain dump', dump));
    cols.appendChild(right);
    wrap.appendChild(cols);
    return wrap;
  }

  function weekSheet(blank) {
    const wrap = el('div', 'pl-sheet-week');
    const start = parseIso(state.week.start);
    wrap.appendChild(el('h1', '', 'My week'));
    wrap.appendChild(el('p', 'sheet-sub', 'Week of: ' + (blank || !start ? '______________________' : longDate(start))));
    wrap.appendChild(el('p', 'sheet-sub', 'Only fixed things go in the days. Choose three things that matter, and review on the last day.'));
    wrap.appendChild(block('Three things that matter this week', topList(state.week.top, blank)));
    const table = el('table', 'pl-sheet-days');
    DAYS.forEach((name, i) => {
      const tr = el('tr');
      let label = name;
      if (!blank && start) label = shortDate(new Date(start.getFullYear(), start.getMonth(), start.getDate() + i));
      const td = el('td');
      if (!blank && (state.week.days[i] || '').trim()) td.appendChild(el('p', 'pl-sheet-text', state.week.days[i].trim()));
      tr.append(el('th', '', label), td);
      table.appendChild(tr);
    });
    wrap.appendChild(block('Fixed appointments', table));
    const rev = el('div', 'pl-sheet-review');
    [['worked', 'What worked'], ['slipped', 'What slipped (no blame)'], ['change', 'One change for next week']].forEach(([k, t]) => {
      const box = el('div', 'pl-sheet-rbox');
      box.appendChild(el('h3', '', t));
      if (!blank && (state.week.review[k] || '').trim()) box.appendChild(el('p', 'pl-sheet-text', state.week.review[k].trim()));
      rev.appendChild(box);
    });
    wrap.appendChild(block('Weekly reset', rev));
    return wrap;
  }

  function renderSheet(which, blank) {
    sheet.replaceChildren();
    if (which === 'day' || which === 'both') sheet.appendChild(daySheet(blank));
    if (which === 'week' || which === 'both') sheet.appendChild(weekSheet(blank));
  }

  function printSheet(which, blank) {
    renderSheet(which, blank);
    window.print();
  }
  window.addEventListener('afterprint', () => renderSheet(state.tab, false));

  // ---------------------------------------------------------------- update / bind
  function update() {
    summary();
    tick();
    renderSheet(state.tab, false);
    save();
  }

  function carryToDump(items, label) {
    const left = items.filter(it => !it.done && (it.t || '').trim()).map(it => '- ' + it.t.trim());
    if (!left.length) return;
    state.dump = (state.dump.trim() ? state.dump.trim() + '\n' : '') + label + '\n' + left.join('\n');
  }

  function renderAll() {
    field('pl-now').value = state.day.now || '';
    field('pl-dump').value = state.dump || '';
    renderTop(field('pl-top'), state.day.top, 'Top three, item');
    renderTop(field('pl-wtop'), state.week.top, 'This week, item');
    fillHourSelects();
    renderHours();
    field('pl-wstart').value = state.week.start;
    renderWeekDays();
    ['worked', 'slipped', 'change'].forEach(k => { field('pl-r-' + k).value = state.week.review[k] || ''; });
    showTab(state.tab === 'week' ? 'week' : 'day');
    update();
  }

  field('pl-tab-day').addEventListener('click', () => showTab('day'));
  field('pl-tab-week').addEventListener('click', () => showTab('week'));
  field('pl-now').addEventListener('input', (e) => { state.day.now = e.target.value; update(); });
  field('pl-dump').addEventListener('input', (e) => { state.dump = e.target.value; update(); });
  field('pl-start').addEventListener('change', (e) => { state.hours.start = +e.target.value; renderHours(); update(); });
  field('pl-end').addEventListener('change', (e) => { state.hours.end = +e.target.value; renderHours(); update(); });
  field('pl-wstart').addEventListener('change', (e) => {
    const d = parseIso(e.target.value);
    state.week.start = d ? iso(monday(d)) : iso(monday(new Date()));
    e.target.value = state.week.start;
    renderWeekDays();
    update();
  });
  ['worked', 'slipped', 'change'].forEach(k => {
    field('pl-r-' + k).addEventListener('input', (e) => { state.week.review[k] = e.target.value; update(); });
  });

  const startNewDay = () => {
    carryToDump(state.day.top, 'Not done from the top three:');
    state.day = newDay();
    renderAll();
  };
  field('pl-newday').addEventListener('click', startNewDay);
  field('pl-stale-new').addEventListener('click', startNewDay);
  field('pl-newweek').addEventListener('click', () => {
    if (!window.confirm('Start a new week? Unfinished items from this week\'s three move to the brain dump.')) return;
    carryToDump(state.week.top, 'Not done from last week\'s three:');
    state.week = newWeek();
    renderAll();
  });

  field('pl-print-day').addEventListener('click', () => printSheet('day', false));
  field('pl-print-week').addEventListener('click', () => printSheet('week', false));
  ['pl-print-blank', 'pl-print-blank-w'].forEach(id => field(id).addEventListener('click', () => printSheet('both', true)));
  field('pl-reset').addEventListener('click', () => {
    if (!window.confirm('Clear the whole planner, including the brain dump and the week?')) return;
    state = { tab: state.tab, hours: { start: 7, end: 22 }, dump: '', day: newDay(), week: newWeek() };
    renderAll();
  });

  try {
    const saved = JSON.parse(localStorage.getItem(STORE) || 'null');
    if (saved && saved.day && saved.week) {
      state = Object.assign(state, saved);
      if (!Array.isArray(state.day.top) || state.day.top.length !== 3) state.day.top = blankTop();
      if (!Array.isArray(state.week.top) || state.week.top.length !== 3) state.week.top = blankTop();
      if (!Array.isArray(state.week.days) || state.week.days.length !== 7) state.week.days = DAYS.map(() => '');
      state.week.review = Object.assign({ worked: '', slipped: '', change: '' }, state.week.review || {});
      state.day.blocks = state.day.blocks || {};
      state.hours = Object.assign({ start: 7, end: 22 }, state.hours || {});
      state.dump = state.dump || '';
    }
  } catch (e) { /* ignore */ }

  renderAll();
  setInterval(tick, 20000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) tick(); });
})();
