// Autistic burnout recovery planner. Runs entirely in the browser; nothing is sent anywhere.
// Signs the reader notices (from published descriptions), what to drop, a minimum day,
// what restores them, who can help, a week-by-week return the reader sets themselves,
// when to get help, and a two-page printable plan. No score and no timeline.
(function () {
  const form = document.getElementById('br-form');
  if (!form) return;

  const STORE = 'burnout-recovery-planner';
  const SIGNS = [
    ['Exhaustion that sleep or a weekend off doesn\'t fix', 'Raymaker et al. 2020; Higgins et al. 2021'],
    ['Losing skills I had, such as cooking, washing, planning or remembering things', 'Raymaker et al. 2020'],
    ['Speech getting harder, or going for a while', 'National Autistic Society'],
    ['Less tolerance for noise, light, touch or crowds', 'Raymaker et al. 2020'],
    ['More meltdowns or shutdowns', 'Raymaker et al. 2020; National Autistic Society'],
    ['Pulling back from people, plans and messages', 'Higgins et al. 2021'],
    ['Trouble thinking, planning or starting things', 'Higgins et al. 2021'],
    ['Autistic traits showing more, and masking no longer working', 'Higgins et al. 2021; Raymaker et al. 2020'],
    ['Avoiding things I used to enjoy', 'Raymaker et al. 2020'],
    ['Headaches or physical pain', 'National Autistic Society'],
  ];
  const HELP = [
    'Not improving after a few months with a lighter load',
    'Struggling to eat, wash or look after myself',
    'Low mood, hopelessness or losing interest in everything',
    'Thoughts of harming myself or ending my life',
  ];
  const URGENT = HELP[3];
  const ACTIONS = [['drop', 'Drop it'], ['reduce', 'Do less'], ['postpone', 'Put it off'], ['handover', 'Hand it over']];
  const STATUS = [['', 'Not started'], ['ok', 'Going OK'], ['much', 'Too much, step back']];
  const MINIMUM = ['Eat something, even the same thing every day', 'Drink water', 'Take any prescribed medication',
    'Time somewhere quiet', 'Go to bed at a regular time'];
  const IDEAS = ['Time with my special interest', 'Stimming without hiding it', 'A quiet, dim room', 'Time outside',
    'Time alone', 'Someone who accepts me as I am', 'A familiar show, book or game'];
  const DROP_HINTS = ['Evening plans with friends', 'Extra shifts or overtime', 'Group chats', 'Cooking from scratch', 'Family visits'];
  const STEP_HINTS = ['Stay with the minimum day', 'Add one short walk', 'Reply to messages once a day', 'One hour of something I used to do'];

  const field = (id) => document.getElementById(id);
  const sheet = field('br-sheet');
  const TEXTS = ['signs-other', 'contact'];

  const blank = () => ({ signs: [], help: [], drop: [], min: MINIMUM.map(t => ({ text: t, done: false })),
    restore: [], people: [], steps: [{ add: '', status: '' }, { add: '', status: '' }, { add: '', status: '' }],
    'signs-other': '', contact: '' });
  let state = blank();

  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  };
  const filled = (v) => (v || '').trim();
  const save = () => {
    try { localStorage.setItem(STORE, JSON.stringify(state)); } catch (e) { /* unavailable */ }
  };

  function checkList(listId, items, key) {
    const list = field(listId);
    list.replaceChildren();
    items.forEach(item => {
      const [text, src] = Array.isArray(item) ? item : [item, ''];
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
      const span = el('span', '', text);
      if (src) span.appendChild(el('span', 'rp-src', src));
      label.append(box, span);
      li.appendChild(label);
      list.appendChild(li);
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

  function textInput(value, placeholder, label, onInput) {
    const i = el('input');
    i.type = 'text';
    i.value = value || '';
    i.placeholder = placeholder;
    i.setAttribute('aria-label', label);
    i.addEventListener('input', () => onInput(i.value));
    return i;
  }

  function removeButton(list, i, rerender) {
    const b = el('button', 'sub-remove', '×');
    b.type = 'button';
    b.setAttribute('aria-label', 'Remove');
    b.addEventListener('click', () => { list.splice(i, 1); rerender(); update(); });
    return b;
  }

  // Each editable list: its container, a blank item, and how one row is drawn.
  const LISTS = {
    drop: { box: 'br-drop', blank: () => ({ text: '', action: 'drop' }), row: (it, i, list, again) => {
      const row = el('div', 'rp-row is-pair');
      row.append(textInput(it.text, DROP_HINTS[i % DROP_HINTS.length], 'Thing ' + (i + 1), v => { it.text = v; update(); }),
        select(ACTIONS, it.action, 'What to do with thing ' + (i + 1), v => { it.action = v; update(); }),
        removeButton(list, i, again));
      return row;
    } },
    min: { box: 'br-min', blank: () => ({ text: '', done: false }), row: (it, i, list, again) => {
      const row = el('div', 'rp-row is-check');
      const box = el('input');
      box.type = 'checkbox';
      box.checked = !!it.done;
      box.setAttribute('aria-label', 'Done today');
      box.addEventListener('change', () => { it.done = box.checked; update(); });
      row.append(box, textInput(it.text, 'A basic', 'Basic ' + (i + 1), v => { it.text = v; update(); }),
        removeButton(list, i, again));
      return row;
    } },
    restore: { box: 'br-restore', blank: () => ({ text: '' }), row: (it, i, list, again) => {
      const row = el('div', 'rp-row is-single');
      row.append(textInput(it.text, IDEAS[i % IDEAS.length], 'Restores me ' + (i + 1), v => { it.text = v; update(); }),
        removeButton(list, i, again));
      return row;
    } },
    people: { box: 'br-people', blank: () => ({ who: '', what: '' }), row: (it, i, list, again) => {
      const row = el('div', 'rp-row is-wide is-pair');
      row.append(textInput(it.who, 'Who', 'Person ' + (i + 1), v => { it.who = v; update(); }),
        textInput(it.what, 'What they could take on', 'What person ' + (i + 1) + ' could take on', v => { it.what = v; update(); }),
        removeButton(list, i, again));
      return row;
    } },
    steps: { box: 'br-steps', blank: () => ({ add: '', status: '' }), row: (it, i, list, again) => {
      const row = el('div', 'rp-step');
      row.append(el('span', 'rp-step-n', 'Week ' + (i + 1)),
        textInput(it.add, STEP_HINTS[Math.min(i, STEP_HINTS.length - 1)], 'Week ' + (i + 1) + ': what I add back', v => { it.add = v; update(); }),
        select(STATUS, it.status, 'Week ' + (i + 1) + ': how it went', v => { it.status = v; update(); }),
        removeButton(list, i, again));
      return row;
    } },
  };

  function renderList(key) {
    const spec = LISTS[key];
    const box = field(spec.box);
    const list = state[key];
    box.replaceChildren();
    if (!list.length) list.push(spec.blank());
    const again = () => renderList(key);
    list.forEach((it, i) => box.appendChild(spec.row(it, i, list, again)));
  }

  function addTo(key, preset) {
    const spec = LISTS[key];
    const item = Object.assign(spec.blank(), preset || {});
    const list = state[key];
    const last = list[list.length - 1];
    if (preset && last && !filled(last.text)) list[list.length - 1] = item;
    else list.push(item);
    renderList(key);
    const inputs = field(spec.box).querySelectorAll('input[type="text"]');
    inputs[inputs.length - 1].focus();
    update();
  }

  function renderIdeas() {
    const box = field('br-ideas');
    box.replaceChildren();
    IDEAS.forEach(idea => {
      const b = el('button', '', '+ ' + idea);
      b.type = 'button';
      b.addEventListener('click', () => addTo('restore', { text: idea }));
      box.appendChild(b);
    });
  }

  const off = () => state.drop.filter(d => filled(d.text));
  const restores = () => state.restore.filter(r => filled(r.text));
  const steps = () => state.steps.filter(s => filled(s.add));

  function verdict() {
    if (!off().length) return 'Start by listing what you are doing at the moment. Time off and lower expectations are among the things autistic adults in research said helped them recover.';
    const back = state.steps.filter(s => s.status === 'much').length;
    if (back) return 'You marked ' + back + (back === 1 ? ' week' : ' weeks') + ' as too much. Going back a step is part of the plan.';
    if (!restores().length) return 'Add something that restores you, and put it in the day on purpose.';
    return 'Keep the minimum day as the floor, and add back one thing at a time.';
  }

  function renderAlert() {
    const alert = field('br-alert');
    alert.replaceChildren();
    if (state.help.includes(URGENT)) {
      alert.append('If you are thinking about ending your life, get help now: call or text 988 in the US, or ');
      const a = el('a', '', 'see the crisis lines for other countries');
      a.href = '/resources/#crisis';
      alert.append(a, '.');
    } else if (state.help.length) {
      alert.append('You ticked a sign that needs a doctor. Book an appointment with your GP or doctor now, and take this plan with you.');
    }
  }

  function block(parent, title, items, empty, ordered) {
    const b = el('div', 'sheet-block');
    b.appendChild(el('h2', '', title));
    if (items.length) {
      const ul = el(ordered ? 'ol' : 'ul', 'rp-sheet-list');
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
    const label = (list, v) => (list.find(([k]) => k === v) || ['', ''])[1];
    const p1 = el('div', 'rp-sheet-page');
    p1.appendChild(el('h1', '', 'My burnout recovery plan'));
    p1.appendChild(el('p', 'sheet-sub', 'Date: ____________. A planning aid, not a diagnosis.'));
    const cols = el('div', 'sheet-cols');
    const signs = state.signs.slice();
    if (filled(state['signs-other'])) signs.push(filled(state['signs-other']));
    block(cols, 'Signs I\'m noticing', signs, '____________________');
    block(cols, 'Dropping or reducing', off().map(d => filled(d.text) + ': ' + label(ACTIONS, d.action).toLowerCase()), '____________________');
    p1.appendChild(cols);
    const min = el('div', 'sheet-block');
    min.appendChild(el('h2', '', 'My minimum day'));
    const tasks = el('ul', 'sheet-tasks');
    state.min.filter(m => filled(m.text)).forEach(m => {
      const li = el('li', 'sheet-task');
      li.append(el('span', 'sheet-box'), el('span', '', filled(m.text)));
      tasks.appendChild(li);
    });
    min.appendChild(tasks);
    p1.appendChild(min);
    const cols2 = el('div', 'sheet-cols');
    block(cols2, 'What restores me', restores().map(r => filled(r.text)), '____________________');
    block(cols2, 'Who can take something on', state.people.filter(p => filled(p.who))
      .map(p => filled(p.who) + (filled(p.what) ? ': ' + filled(p.what) : '')), '____________________');
    p1.appendChild(cols2);
    sheet.appendChild(p1);

    const p2 = el('div', 'rp-sheet-page');
    p2.appendChild(el('h1', '', 'A slow return'));
    p2.appendChild(el('p', 'sheet-sub', 'One small thing added back each week. Move on only when the week before felt manageable; step back if the signs return.'));
    const table = el('table', 'sheet-table');
    const head = el('tr');
    ['Week', 'What I add back', 'How it went'].forEach(h => head.appendChild(el('th', '', h)));
    table.appendChild(head);
    const rows = state.steps.length;
    for (let i = 0; i < Math.max(rows + 2, 8); i++) {
      const s = state.steps[i] || {};
      const tr = el('tr');
      tr.append(el('td', '', String(i + 1)), el('td', '', filled(s.add) || ' '), el('td', '', s.status ? label(STATUS, s.status) : ' '));
      table.appendChild(tr);
    }
    p2.appendChild(table);
    const help = el('div', 'sheet-block');
    help.appendChild(el('h2', '', 'When I get help'));
    const helpList = el('ul', 'sheet-tasks');
    HELP.forEach(h => {
      const li = el('li', 'sheet-task');
      const box = el('span', 'sheet-box', state.help.includes(h) ? 'x' : '');
      box.style.cssText = 'font-size:8pt;line-height:10px;text-align:center';
      li.append(box, el('span', '', h));
      helpList.appendChild(li);
    });
    help.appendChild(helpList);
    p2.appendChild(help);
    help.appendChild(el('p', '', 'Who I will contact: ' + (filled(state.contact) || '____________________')));
    help.appendChild(el('p', 'sheet-sub', 'If you are thinking about ending your life, call or text 988 in the US, or find a crisis line where you live at jmstruijk.com/resources/#crisis.'));
    sheet.appendChild(p2);
  }

  function update() {
    TEXTS.forEach(k => { state[k] = field('br-' + k).value; });
    field('br-off').textContent = off().length;
    field('br-restore-count').textContent = restores().length;
    const n = steps().length;
    field('br-week-count').textContent = n + (n === 1 ? ' week' : ' weeks');
    field('br-verdict').textContent = verdict();
    renderAlert();
    renderSheet();
    save();
  }

  TEXTS.forEach(k => field('br-' + k).addEventListener('input', update));
  [['br-drop-add', 'drop'], ['br-min-add', 'min'], ['br-restore-add', 'restore'], ['br-people-add', 'people'], ['br-step-add', 'steps']]
    .forEach(([id, key]) => field(id).addEventListener('click', () => addTo(key)));
  field('br-print').addEventListener('click', () => { update(); window.print(); });
  field('br-reset').addEventListener('click', () => {
    if (!window.confirm('Clear your whole plan?')) return;
    state = blank();
    TEXTS.forEach(k => { field('br-' + k).value = ''; });
    renderAll();
  });

  function renderAll() {
    checkList('br-signs', SIGNS, 'signs');
    checkList('br-help', HELP, 'help');
    renderIdeas();
    Object.keys(LISTS).forEach(renderList);
    update();
  }

  try {
    const saved = JSON.parse(localStorage.getItem(STORE) || 'null');
    if (saved && Array.isArray(saved.steps)) state = Object.assign(blank(), saved);
  } catch (e) { /* ignore */ }
  TEXTS.forEach(k => { field('br-' + k).value = state[k] || ''; });
  renderAll();
})();
