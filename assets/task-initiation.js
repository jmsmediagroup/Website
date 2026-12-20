// ADHD task initiation worksheet. Runs entirely in the browser; nothing is sent anywhere.
// Name the task, say what makes it hard to start, shrink it to a first step, pick a
// start trigger and a support, then note how it went. Prints as a one-page worksheet.
(function () {
  const form = document.getElementById('ti-form');
  if (!form) return;

  const STORE = 'task-initiation-worksheet';
  const REASONS = [
    ['boring', 'Boring', 'Add some interest from outside: music, a podcast for mechanical jobs, a different place, or racing a timer.'],
    ['unclear', 'Unclear where to start', 'Write the first physical action, and what counts as done. A task with no finish line feels endless.'],
    ['big', 'Too big', 'Commit to the first step only. If you stop after it, the task is still started.'],
    ['fear', 'Scared of doing it wrong', 'Aim for a rough first version on purpose. You can fix it once it exists.'],
    ['switch', 'Hard to stop what I am doing', 'Note where you are in the current thing, so you can come back to it, then stand up before you start.'],
    ['choices', 'Too many choices', 'Take the first option on the list and start with that one. You can change course once you are moving.'],
    ['loaded', 'Bad feelings attached to it', 'Make the step even smaller, and think about doing it with someone else in the room or on a call.'],
    ['tired', 'No energy for it', 'Shrink the step further, or pick a start time when you usually have more in the tank.'],
  ];
  const SUPPORTS = [
    ['timer', 'A short timer'],
    ['double', 'A body double (in person or on a call)'],
    ['music', 'Music or a podcast'],
    ['place', 'A different place'],
    ['phone', 'Phone in another room'],
    ['reward', 'Something nice afterwards'],
  ];
  const OUTCOMES = [['yes', 'I started'], ['partly', 'Partly'], ['no', 'Not yet']];

  const field = (id) => document.getElementById(id);
  const sheet = field('ti-sheet');
  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  };
  const blank = () => ({ task: '', reasons: [], otherReason: '', step: '', done: '', time: '', after: '',
                         supports: [], otherSupport: '', outcome: '', note: '' });
  let state = blank();
  let timer = null;

  const save = () => {
    try { localStorage.setItem(STORE, JSON.stringify(state)); } catch (e) { /* unavailable */ }
  };
  const t = (k) => (state[k] || '').trim();

  function checks(wrapId, list, key) {
    const wrap = field(wrapId);
    wrap.replaceChildren();
    list.forEach(([id, label]) => {
      const lab = el('label', 'ti-pill');
      const box = el('input');
      box.type = 'checkbox';
      box.value = id;
      box.checked = state[key].includes(id);
      box.addEventListener('change', () => {
        state[key] = state[key].filter(x => x !== id);
        if (box.checked) state[key].push(id);
        update();
      });
      lab.append(box, el('span', '', label));
      wrap.appendChild(lab);
    });
  }

  function outcomes() {
    const wrap = field('ti-outcome');
    wrap.replaceChildren();
    OUTCOMES.forEach(([id, label]) => {
      const lab = el('label', 'ti-pill');
      const r = el('input');
      r.type = 'radio';
      r.name = 'ti-outcome';
      r.value = id;
      r.checked = state.outcome === id;
      r.addEventListener('change', () => { state.outcome = id; update(); });
      lab.append(r, el('span', '', label));
      wrap.appendChild(lab);
    });
  }

  function timeText() {
    if (!state.time) return '';
    const [h, m] = state.time.split(':').map(Number);
    return new Date(2000, 0, 1, h, m).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
  }

  function trigger() {
    if (t('after')) return 'Right after ' + t('after').replace(/^(right )?after /i, '');
    if (state.time) return 'At ' + timeText();
    return 'Today';
  }

  function plan() {
    const step = t('step').replace(/^i will /i, '').replace(/[.]+$/, '');
    if (!step) return 'Write a first step to see your start plan.';
    return trigger() + ', I will ' + step + '.';
  }

  function supportList() {
    const names = SUPPORTS.filter(([id]) => state.supports.includes(id)).map(([, l]) => l);
    if (t('otherSupport')) names.push(t('otherSupport'));
    return names;
  }

  function renderTips() {
    const wrap = field('ti-tips');
    wrap.replaceChildren();
    REASONS.filter(([id]) => state.reasons.includes(id)).forEach(([, label, tip]) => {
      const p = el('p', 'ti-tip');
      p.append(el('strong', '', label + ': '), document.createTextNode(tip));
      wrap.appendChild(p);
    });
  }

  function renderSummary() {
    field('ti-task-out').textContent = t('task') || 'Name the task to start.';
    field('ti-plan').textContent = plan();
    const sup = supportList();
    field('ti-support-out').textContent = sup.length ? 'With: ' + sup.join(', ') + '.' : '';
    field('ti-done-out').textContent = t('done') ? 'Done for today means: ' + t('done') + '.' : '';
  }

  // ------------------------------------------------------------- print sheet
  function lineBox(text, n) {
    const box = el('div', 'ti-sheet-answer');
    if (text) box.appendChild(el('p', '', text));
    else for (let i = 0; i < (n || 1); i++) box.appendChild(el('div', 'sheet-line'));
    return box;
  }

  function q(num, title, child) {
    const b = el('div', 'sheet-block ti-sheet-q');
    b.appendChild(el('h2', '', num + '. ' + title));
    b.appendChild(child);
    return b;
  }

  function tickList(list, chosen, extra) {
    const ul = el('ul', 'ti-sheet-ticks');
    list.forEach(([id, label]) => {
      const li = el('li');
      li.append(el('span', 'sheet-box' + (chosen.includes(id) ? ' is-ticked' : '')), el('span', '', label));
      ul.appendChild(li);
    });
    const li = el('li');
    li.append(el('span', 'sheet-box' + (extra ? ' is-ticked' : '')), el('span', '', 'Other: ' + (extra || '______________')));
    ul.appendChild(li);
    return ul;
  }

  function renderSheet(empty) {
    const s = empty ? blank() : state;
    const v = (k) => (s[k] || '').trim();
    sheet.replaceChildren();
    sheet.appendChild(el('h1', '', 'Task initiation worksheet'));
    sheet.appendChild(el('p', 'sheet-sub', 'Date: ______________'));
    sheet.appendChild(el('p', 'sheet-sub', 'One sheet per stuck task. Keep the first step small enough that it feels a bit silly.'));
    sheet.appendChild(q(1, 'The task I want to start', lineBox(v('task'))));
    sheet.appendChild(q(2, 'What makes it hard to start', tickList(REASONS, s.reasons, v('otherReason'))));
    const shrink = el('div');
    shrink.appendChild(el('p', 'ti-sheet-label', 'First step, under two minutes:'));
    shrink.appendChild(lineBox(v('step')));
    shrink.appendChild(el('p', 'ti-sheet-label', 'Done for today means:'));
    shrink.appendChild(lineBox(v('done')));
    sheet.appendChild(q(3, 'Shrink it', shrink));
    const when = el('div');
    when.appendChild(el('p', 'ti-sheet-label', 'At (time): ' + (empty || !s.time ? '__________' : timeText())));
    when.appendChild(el('p', 'ti-sheet-label', 'Or right after: ' + (v('after') || '______________________________')));
    if (!empty && v('step')) when.appendChild(el('p', 'ti-sheet-plan', plan()));
    else when.appendChild(el('p', 'ti-sheet-plan', 'At / right after ______________________, I will ______________________________.'));
    sheet.appendChild(q(4, 'When I will start', when));
    sheet.appendChild(q(5, 'What will help', tickList(SUPPORTS, s.supports, v('otherSupport'))));
    const after = el('div');
    const out = el('ul', 'ti-sheet-ticks ti-sheet-inline');
    OUTCOMES.forEach(([id, label]) => {
      const li = el('li');
      li.append(el('span', 'sheet-box' + (s.outcome === id ? ' is-ticked' : '')), el('span', '', label));
      out.appendChild(li);
    });
    after.appendChild(out);
    after.appendChild(el('p', 'ti-sheet-label', 'What helped, or what got in the way:'));
    after.appendChild(lineBox(v('note'), 4));
    sheet.appendChild(q(6, 'Afterwards', after));
  }

  // ------------------------------------------------------------- timer
  function stopTimer(msg) {
    if (timer) clearInterval(timer);
    timer = null;
    field('ti-timer').textContent = 'Start a 2-minute timer';
    field('ti-timer-out').textContent = msg || '';
  }
  function startTimer() {
    if (timer) { stopTimer(''); return; }
    const end = Date.now() + 120000;
    field('ti-timer').textContent = 'Stop the timer';
    const show = () => {
      const left = Math.max(0, Math.round((end - Date.now()) / 1000));
      field('ti-timer-out').textContent = Math.floor(left / 60) + ':' + String(left % 60).padStart(2, '0') + ' left. Only the first step.';
      if (!left) stopTimer('Two minutes done. Carry on if you like, or stop: either way, it is started.');
    };
    show();
    timer = setInterval(show, 1000);
  }

  // ------------------------------------------------------------- bind
  function update() {
    renderTips();
    renderSummary();
    renderSheet(false);
    save();
  }

  const TEXT = { 'ti-task': 'task', 'ti-other-reason': 'otherReason', 'ti-step': 'step', 'ti-done': 'done',
                 'ti-time': 'time', 'ti-after': 'after', 'ti-other-support': 'otherSupport', 'ti-note': 'note' };
  function fill() {
    Object.entries(TEXT).forEach(([id, key]) => { field(id).value = state[key] || ''; });
    checks('ti-reasons', REASONS, 'reasons');
    checks('ti-supports', SUPPORTS, 'supports');
    outcomes();
    update();
  }
  Object.entries(TEXT).forEach(([id, key]) => {
    field(id).addEventListener('input', (e) => { state[key] = e.target.value; update(); });
  });

  field('ti-timer').addEventListener('click', startTimer);
  field('ti-print').addEventListener('click', () => { renderSheet(false); window.print(); });
  field('ti-print-blank').addEventListener('click', () => { renderSheet(true); window.print(); });
  window.addEventListener('afterprint', () => renderSheet(false));
  field('ti-reset').addEventListener('click', () => {
    if (!window.confirm('Clear this worksheet and start a new one?')) return;
    stopTimer('');
    state = blank();
    fill();
  });

  try {
    const saved = JSON.parse(localStorage.getItem(STORE) || 'null');
    if (saved && typeof saved === 'object') {
      state = Object.assign(blank(), saved);
      if (!Array.isArray(state.reasons)) state.reasons = [];
      if (!Array.isArray(state.supports)) state.supports = [];
    }
  } catch (e) { /* ignore */ }
  fill();
})();
