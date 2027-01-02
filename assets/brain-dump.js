// Brain dump template. Runs entirely in the browser; nothing is sent anywhere.
// Two steps kept apart on purpose: empty your head first, sort afterwards, with room for three things today.
(function () {
  const form = document.getElementById('bd-form');
  if (!form) return;

  const STORE = 'brain-dump';
  const MAX_TODAY = 3;
  const PLACES = [['', 'Not sorted yet'], ['today', 'Today'], ['later', 'Later'], ['thought', 'Only a thought'], ['drop', 'Let it go']];
  const NUDGES = [
    'What are you afraid you\'ll forget?',
    'Who are you meant to reply to?',
    'What is waiting by the door, on the table or on the floor?',
    'What has a date on it in the next two weeks?',
    'What bill, form or appointment keeps coming back to you?',
    'What did you promise someone?',
    'What do you need to buy?',
    'What are you waiting for from somebody else?',
    'What is half finished?',
    'What is broken, empty or running out?',
    'What idea do you want to keep?',
    'What are you worried about, even if there is nothing to do?',
    'What would you be relieved to have done?',
    'What about your body: food, sleep, medicine, a doctor?',
  ];

  const field = (id) => document.getElementById(id);
  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  };
  const blank = () => ({ text: '', items: [] });
  let state = blank();
  let nudge = -1;
  let timer = null;

  const save = () => {
    try { localStorage.setItem(STORE, JSON.stringify(state)); } catch (e) { /* unavailable */ }
  };
  const inPlace = (p) => state.items.filter(i => i.place === p);

  function say(msg) { field('bd-say').textContent = msg || ''; }

  // Lines become items. A bullet or number typed in front of a line is taken off.
  function addLines() {
    const lines = state.text.split('\n')
      .map(s => s.replace(/^\s*(?:[-*\u2022]|\d{1,2}[.)])\s+/, '').trim()).filter(Boolean);
    if (!lines.length) {
      say('Write something above first, one thing per line.');
      field('bd-text').focus();
      return;
    }
    lines.forEach(t => state.items.push({ t, place: '', step: '', done: false }));
    state.text = '';
    field('bd-text').value = '';
    stopTimer('');
    save();
    draw();
    say(lines.length === 1 ? 'One thing added to the list below.' : lines.length + ' things added to the list below.');
    field('bd-sort').scrollIntoView({ block: 'start' });
  }

  function row(item) {
    const li = el('li', 'bd-item' + (item.place ? ' is-' + item.place : ''));
    li.appendChild(el('span', 'bd-item-text', item.t));
    const sel = el('select');
    sel.setAttribute('aria-label', 'Where does this go: ' + item.t);
    PLACES.forEach(([v, label]) => {
      const o = el('option', '', label);
      o.value = v;
      sel.appendChild(o);
    });
    sel.value = item.place;
    sel.addEventListener('change', () => {
      if (sel.value === 'today' && inPlace('today').length >= MAX_TODAY) {
        sel.value = item.place;
        say('You already have three things for today. Move one of them to Later first.');
        return;
      }
      item.place = sel.value;
      li.className = 'bd-item' + (item.place ? ' is-' + item.place : '');
      say('');
      save();
      drawToday();
      drawSide();
    });
    const rm = el('button', 'sub-remove', '\u00d7');
    rm.type = 'button';
    rm.setAttribute('aria-label', 'Remove: ' + item.t);
    rm.addEventListener('click', () => {
      state.items = state.items.filter(i => i !== item);
      save();
      draw();
    });
    li.append(sel, rm);
    return li;
  }

  function drawList() {
    const list = field('bd-list');
    list.replaceChildren();
    state.items.forEach(i => list.appendChild(row(i)));
    field('bd-list-empty').hidden = state.items.length > 0;
  }

  function drawToday() {
    const wrap = field('bd-today');
    wrap.replaceChildren();
    const today = inPlace('today');
    field('bd-today-empty').hidden = today.length > 0;
    today.forEach(item => {
      const lab = el('label', 'bd-step');
      lab.appendChild(el('span', '', item.t));
      const input = el('input', 'ti-input');
      input.type = 'text';
      input.value = item.step;
      input.placeholder = 'For example: after lunch, find the letter';
      input.addEventListener('input', () => { item.step = input.value; save(); });
      input.addEventListener('change', drawSide);
      lab.appendChild(input);
      wrap.appendChild(lab);
    });
  }

  function drawSide() {
    const box = field('bd-three');
    box.replaceChildren();
    const today = inPlace('today');
    today.forEach(item => {
      const li = el('li');
      const lab = el('label');
      const c = el('input');
      c.type = 'checkbox';
      c.checked = item.done;
      const txt = el('span', item.done ? 'is-done' : '', item.t);
      c.addEventListener('change', () => { item.done = c.checked; txt.className = item.done ? 'is-done' : ''; save(); });
      lab.append(c, txt);
      li.appendChild(lab);
      if (item.step.trim()) li.appendChild(el('small', '', item.step.trim()));
      box.appendChild(li);
    });
    field('bd-three-empty').hidden = today.length > 0;
    const n = inPlace('').length;
    const bits = [];
    if (n) bits.push(n + ' not sorted yet');
    [['later', 'for later'], ['thought', 'only a thought'], ['drop', 'let go']].forEach(([p, label]) => {
      const c = inPlace(p).length;
      if (c) bits.push(c + ' ' + label);
    });
    field('bd-count').textContent = bits.length ? bits.join(', ') + '.' : '';
  }

  function draw() { drawList(); drawToday(); drawSide(); }

  function stopTimer(msg) {
    if (timer) clearInterval(timer);
    timer = null;
    field('bd-timer').textContent = 'Start 5 minutes';
    field('bd-timer-out').textContent = msg || '';
  }

  function startTimer() {
    if (timer) { stopTimer(''); return; }
    const end = Date.now() + 300000;
    field('bd-timer').textContent = 'Stop the timer';
    field('bd-text').focus();
    const show = () => {
      const left = Math.max(0, Math.round((end - Date.now()) / 1000));
      field('bd-timer-out').textContent = Math.floor(left / 60) + ':' + String(left % 60).padStart(2, '0') + ' left. Keep writing, don\'t sort yet.';
      if (!left) stopTimer('Five minutes. Finish the line you are on, then add it all to the list.');
    };
    show();
    timer = setInterval(show, 1000);
  }

  function lines(wrap, count) {
    for (let i = 0; i < count; i++) wrap.appendChild(el('div', 'sheet-line'));
  }

  function block(title, note) {
    const b = el('div', 'sheet-block');
    b.appendChild(el('h2', '', title));
    if (note) b.appendChild(el('p', 'sheet-meta', note));
    return b;
  }

  function sheet(empty) {
    const s = field('bd-sheet');
    s.replaceChildren();
    s.appendChild(el('h1', '', 'Brain dump'));
    s.appendChild(el('p', 'sheet-sub', empty
      ? 'Write down whatever is in your head, one thing per line. Sort it afterwards.'
      : 'Printed ' + new Date().toLocaleDateString('en-US', { year: 'numeric', month: 'long', day: 'numeric' })));
    const dump = block('Everything in my head', empty ? 'Tasks, worries, ideas, things to buy. No order needed.' : '');
    if (empty) {
      const cols = el('div', 'bd-sheet-cols');
      [0, 1].forEach(() => { const c = el('div'); lines(c, 13); cols.appendChild(c); });
      dump.appendChild(cols);
      s.appendChild(dump);
    } else if (inPlace('').length || state.text.trim()) {
      const ul = el('ul', 'bd-sheet-list');
      inPlace('').forEach(i => ul.appendChild(el('li', '', i.t)));
      state.text.split('\n').map(t => t.trim()).filter(Boolean).forEach(t => ul.appendChild(el('li', '', t)));
      dump.firstChild.textContent = 'Not sorted yet';
      dump.appendChild(ul);
      s.appendChild(dump);
    }
    const today = block('Today, three things at most', empty ? 'Beside each one: the first small step, and when.' : '');
    const picked = empty ? [] : inPlace('today');
    for (let i = 0; i < MAX_TODAY; i++) {
      const r = el('div', 'bd-sheet-today');
      r.appendChild(el('span', 'sheet-box'));
      r.appendChild(el('span', 'bd-sheet-cell', picked[i] ? picked[i].t : ''));
      r.appendChild(el('span', 'bd-sheet-cell', picked[i] ? picked[i].step : ''));
      today.appendChild(r);
    }
    s.appendChild(today);
    const cols = el('div', 'bd-sheet-cols');
    [['Later', 'later'], ['Only a thought', 'thought']].forEach(([title, p]) => {
      const b = block(title, empty && p === 'thought' ? 'Nothing to do about it. It can stay on the paper.' : '');
      const list = empty ? [] : inPlace(p);
      if (list.length) {
        const ul = el('ul', 'bd-sheet-list');
        list.forEach(i => ul.appendChild(el('li', '', i.t)));
        b.appendChild(ul);
      } else lines(b, empty ? 6 : 3);
      cols.appendChild(b);
    });
    s.appendChild(cols);
    s.appendChild(el('p', 'sheet-meta', 'Cross out whatever you can let go. Free from jmstruijk.com/tools/brain-dump-template/'));
  }

  function asText() {
    const out = [];
    const part = (title, list) => { if (list.length) out.push(title, ...list, ''); };
    part('TODAY', inPlace('today').map(i => '- ' + i.t + (i.step.trim() ? ' (' + i.step.trim() + ')' : '')));
    part('NOT SORTED', inPlace('').map(i => '- ' + i.t));
    part('LATER', inPlace('later').map(i => '- ' + i.t));
    part('ONLY A THOUGHT', inPlace('thought').map(i => '- ' + i.t));
    return out.join('\n').trim();
  }

  field('bd-text').addEventListener('input', () => { state.text = field('bd-text').value; save(); });
  field('bd-add').addEventListener('click', addLines);
  field('bd-nudge').addEventListener('click', () => {
    nudge = (nudge + 1) % NUDGES.length;
    field('bd-nudge-out').textContent = NUDGES[nudge];
    field('bd-text').focus();
  });
  field('bd-timer').addEventListener('click', startTimer);
  field('bd-print').addEventListener('click', () => { sheet(false); window.print(); });
  field('bd-print-blank').addEventListener('click', () => { sheet(true); window.print(); });
  field('bd-copy').addEventListener('click', () => {
    const text = asText();
    const out = field('bd-copied');
    if (!text) { out.textContent = 'Nothing to copy yet.'; return; }
    const ok = () => { out.textContent = 'Copied. Paste it into your notes or a message.'; };
    const no = () => { out.textContent = 'Your browser blocked copying. Print works too.'; };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(ok, no);
    else no();
  });
  field('bd-reset').addEventListener('click', () => {
    if (!window.confirm('Clear everything you wrote here?')) return;
    stopTimer('');
    try { localStorage.removeItem(STORE); } catch (e) { /* unavailable */ }
    state = blank();
    field('bd-text').value = '';
    field('bd-copied').textContent = '';
    say('');
    draw();
  });
  form.addEventListener('submit', (e) => e.preventDefault());

  try {
    const saved = JSON.parse(localStorage.getItem(STORE) || 'null');
    if (saved && typeof saved === 'object') {
      state.text = typeof saved.text === 'string' ? saved.text : '';
      const places = PLACES.map(p => p[0]);
      state.items = (Array.isArray(saved.items) ? saved.items : [])
        .filter(i => i && typeof i.t === 'string')
        .map(i => ({ t: i.t, place: places.includes(i.place) ? i.place : '', step: String(i.step || ''), done: !!i.done }));
    }
  } catch (e) { /* ignore */ }
  field('bd-text').value = state.text;
  sheet(true);
  draw();
})();
