// Emotional regulation worksheet. Runs entirely in the browser; nothing is sent anywhere.
// One entry at a time (what happened, body signals, the feeling and its intensity at its
// peak and now, the urge and what was done, what helped, what to try next), a log of saved
// entries with the most common signals, feelings and helps, and a plan card for high moments.
// A self-reflection tool: it rates nothing and diagnoses nothing.
(function () {
  const form = document.getElementById('er-form');
  const dataEl = document.getElementById('er-data');
  if (!form || !dataEl) return;

  const DATA = JSON.parse(dataEl.textContent);
  const STORE = 'emotional-regulation-worksheet';
  const LOG_MAX = 100;
  const TEXT = ['er-when', 'er-what', 'er-body-other', 'er-feeling-other', 'er-urge', 'er-did',
    'er-helped-other', 'er-next'];
  const PLAN = [
    ['er-plan-signs', 'Signs I am getting close'],
    ['er-plan-first', 'The first thing I do'],
    ['er-plan-body', 'What calms my body'],
    ['er-plan-say', 'What I say to the people around me'],
    ['er-plan-wait', 'What waits until I am back down'],
  ];
  const GROUPS = [['body', 'Body signals'], ['feeling', 'Feelings'], ['helped', 'What helped']];
  const LIST = { body: DATA.body, feeling: DATA.feelings, helped: DATA.helped };

  const field = (id) => document.getElementById(id);
  const sheet = field('er-sheet');
  const peak = field('er-peak');
  const after = field('er-after');
  const line = field('er-line');

  let log = [];

  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  };
  const val = (id) => (field(id).value || '').trim();
  const ticked = (group) => Array.from(form.querySelectorAll('input[name="' + group + '"]:checked')).map(i => i.value);
  const labelOf = (group, id) => {
    const hit = LIST[group].find(x => x.id === id);
    return hit ? hit.label : id;
  };

  function current() {
    const entry = { peak: Number(peak.value), after: Number(after.value) };
    TEXT.forEach(id => { entry[id] = val(id); });
    GROUPS.forEach(([g]) => { entry[g] = ticked(g); });
    return entry;
  }
  function plan() {
    const p = { line: line.value };
    PLAN.forEach(([id]) => { p[id] = val(id); });
    return p;
  }
  const isEmpty = (e) => !TEXT.some(id => e[id]) && !GROUPS.some(([g]) => e[g].length) && !e.peak && !e.after;

  function save() {
    try { localStorage.setItem(STORE, JSON.stringify({ entry: current(), plan: plan(), log: log })); } catch (e) { /* unavailable */ }
  }

  function fillEntry(e) {
    TEXT.forEach(id => { field(id).value = e[id] || ''; });
    GROUPS.forEach(([g]) => {
      form.querySelectorAll('input[name="' + g + '"]').forEach(i => { i.checked = (e[g] || []).indexOf(i.value) >= 0; });
    });
    peak.value = String(e.peak || 0);
    after.value = String(e.after || 0);
  }

  function verdict(e) {
    if (!e.peak && !e.after) return 'Move the sliders to rate the feeling at its peak and now.';
    const drop = e.peak - e.after;
    if (drop > 0) return 'Down ' + drop + ' since the peak. Whatever you did in between is worth writing under what helped.';
    if (drop === 0) return 'About where it was at the peak. It may be too soon to fill this in; the sheet keeps until later.';
    return 'Higher now than at the peak you rated. If it is still climbing, the plan card comes first and the worksheet can wait.';
  }

  // The most common items across saved entries, with how many entries they appear in.
  function common(group) {
    const n = {};
    log.forEach(e => (e[group] || []).forEach(id => { n[id] = (n[id] || 0) + 1; }));
    return Object.keys(n).sort((a, b) => n[b] - n[a]).slice(0, 3).map(id => labelOf(group, id) + ' (' + n[id] + ')');
  }

  function shortDate(ts) {
    try { return new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' }).format(new Date(ts)); }
    catch (e) { return new Date(ts).toDateString(); }
  }

  function renderSummary() {
    const box = field('er-summary');
    box.replaceChildren();
    field('er-count').textContent = String(log.length);
    if (!log.length) {
      box.appendChild(el('p', 'calc-empty', 'Save a few entries and your most common body signals, feelings and helps show here.'));
      return;
    }
    const ul = el('ul', 'calc-top-list');
    GROUPS.forEach(([g, label]) => {
      const top = common(g);
      if (!top.length) return;
      const li = el('li');
      li.appendChild(el('div', 'calc-top-head', label));
      li.appendChild(el('p', 'calc-top-tip', top.join(', ')));
      ul.appendChild(li);
    });
    box.appendChild(ul);
    box.appendChild(el('p', 'calc-top-tip er-log-head', 'Recent entries'));
    const list = el('ul', 'er-log');
    log.slice(-5).reverse().forEach((e) => {
      const li = el('li');
      const feelings = (e.feeling || []).map(id => labelOf('feeling', id).toLowerCase()).join(', ');
      const text = (e['er-when'] || shortDate(e.saved)) + ': ' + (feelings || 'no feeling ticked') + ', ' + e.peak + ' to ' + e.after;
      li.appendChild(el('span', '', text));
      const remove = el('button', 'sub-remove', '×');
      remove.type = 'button';
      remove.setAttribute('aria-label', 'Remove this entry from the log');
      remove.addEventListener('click', () => {
        log.splice(log.indexOf(e), 1);
        renderSummary();
        save();
      });
      li.appendChild(remove);
      list.appendChild(li);
    });
    box.appendChild(list);
  }

  function update() {
    const e = current();
    field('er-peak-out').textContent = String(e.peak);
    field('er-after-out').textContent = String(e.after);
    field('er-change').textContent = e.peak + ' to ' + e.after;
    field('er-verdict').textContent = verdict(e);
    field('er-line-out').textContent = line.value + '+';
    save();
  }

  // ---- print sheet. Blank mode prints every option with a box and ruled lines to write on.
  function lines(n) {
    const wrap = el('div', 'er-lines');
    for (let i = 0; i < n; i++) wrap.appendChild(el('div', 'sheet-line'));
    return wrap;
  }
  function answer(label, text, n) {
    const block = el('div', 'er-sheet-field');
    block.appendChild(el('div', 'er-sheet-label', label));
    if (text) block.appendChild(el('p', 'er-sheet-text', text));
    else block.appendChild(lines(n));
    return block;
  }
  function options(group, chosen, other, blank) {
    const block = el('div', 'er-sheet-field');
    if (blank) {
      const grid = el('ul', 'er-sheet-opts');
      LIST[group].forEach(o => {
        const li = el('li');
        li.append(el('span', 'sheet-box'), el('span', '', o.label));
        grid.appendChild(li);
      });
      block.appendChild(grid);
      block.appendChild(lines(1));
      return block;
    }
    const names = chosen.map(id => labelOf(group, id));
    if (other) names.push(other);
    if (names.length) block.appendChild(el('p', 'er-sheet-text', names.join(', ')));
    else block.appendChild(lines(1));
    return block;
  }
  function section(title) {
    const sec = el('section', 'sheet-block');
    sec.appendChild(el('h2', null, title));
    return sec;
  }

  function buildSheet(blank) {
    const e = blank ? null : current();
    const p = plan();
    sheet.replaceChildren();
    sheet.appendChild(el('h1', null, 'My emotional regulation worksheet'));
    sheet.appendChild(el('p', 'sheet-sub', 'From jmstruijk.com/tools/emotional-regulation-worksheet/. Fill it in once you are calm. ' +
      'A self-reflection tool, not therapy or a diagnosis.'));

    let s = section('What happened');
    s.appendChild(answer('When', e && e['er-when'], 1));
    s.appendChild(answer('What happened, as a camera would have recorded it', e && e['er-what'], 3));
    sheet.appendChild(s);

    s = section('Body signals');
    s.appendChild(options('body', e ? e.body : [], e && e['er-body-other'], blank));
    sheet.appendChild(s);

    s = section('The feeling');
    s.appendChild(options('feeling', e ? e.feeling : [], e && e['er-feeling-other'], blank));
    const scale = el('p', 'er-sheet-scale');
    scale.textContent = blank
      ? 'How strong at its peak (0 to 10): ______     How strong now: ______'
      : 'How strong at its peak (0 to 10): ' + e.peak + '     How strong now: ' + e.after;
    s.appendChild(scale);
    sheet.appendChild(s);

    s = section('The urge and what I did');
    s.appendChild(answer('What I felt like doing', e && e['er-urge'], 2));
    s.appendChild(answer('What I actually did', e && e['er-did'], 2));
    sheet.appendChild(s);

    s = section('What helped');
    s.appendChild(options('helped', e ? e.helped : [], e && e['er-helped-other'], blank));
    sheet.appendChild(s);

    s = section('Next time');
    s.appendChild(answer('What I would try next time', e && e['er-next'], 2));
    sheet.appendChild(s);

    const card = el('section', 'sheet-block sheet-min er-sheet-card');
    card.appendChild(el('h2', null, 'When I am at ' + (blank ? '____' : p.line) + ' or more'));
    PLAN.forEach(([id, label]) => card.appendChild(answer(label, blank ? '' : p[id], 2)));
    sheet.appendChild(card);
  }

  // ---- events
  form.addEventListener('input', update);
  form.addEventListener('change', update);
  form.addEventListener('submit', (ev) => ev.preventDefault());

  const status = field('er-saved');
  field('er-save').addEventListener('click', () => {
    const e = current();
    if (isEmpty(e)) { status.textContent = 'Fill in something first, then save it.'; return; }
    e.saved = Date.now();
    log.push(e);
    if (log.length > LOG_MAX) log = log.slice(-LOG_MAX);
    fillEntry({});
    update();
    renderSummary();
    status.textContent = 'Saved to your log. The form is clear for next time.';
  });
  field('er-new').addEventListener('click', () => {
    if (!isEmpty(current()) && !window.confirm('Clear this entry without saving it?')) return;
    fillEntry({});
    status.textContent = '';
    update();
  });

  // Some browsers return from window.print() before printing, so the blank flag is
  // cleared on afterprint and not straight after the call.
  let blankPrint = false;
  field('er-print').addEventListener('click', () => { blankPrint = false; buildSheet(false); window.print(); });
  field('er-print-blank').addEventListener('click', () => { blankPrint = true; buildSheet(true); window.print(); });
  window.addEventListener('beforeprint', () => buildSheet(blankPrint));
  window.addEventListener('afterprint', () => { blankPrint = false; });

  const reset = field('er-reset');
  let armed = null;
  reset.addEventListener('click', () => {
    if (!armed) {
      reset.textContent = 'Tap again to clear all';
      armed = setTimeout(() => { reset.textContent = 'Clear'; armed = null; }, 3000);
      return;
    }
    clearTimeout(armed);
    armed = null;
    reset.textContent = 'Clear';
    form.reset();
    log = [];
    try { localStorage.removeItem(STORE); } catch (e) { /* unavailable */ }
    status.textContent = '';
    update();
    renderSummary();
  });

  // ---- restore
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem(STORE) || '{}') || {}; } catch (e) { saved = {}; }
  if (Array.isArray(saved.log)) log = saved.log.filter(e => e && typeof e === 'object');
  if (saved.entry) fillEntry(saved.entry);
  if (saved.plan) {
    if (['5', '6', '7', '8', '9'].indexOf(String(saved.plan.line)) >= 0) line.value = String(saved.plan.line);
    PLAN.forEach(([id]) => { field(id).value = saved.plan[id] || ''; });
  }
  update();
  renderSummary();
})();
