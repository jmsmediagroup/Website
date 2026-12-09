// Sensory Checklist for Adults. Runs entirely in the browser; nothing is sent anywhere.
// A self-reflection tool, not a test: answers are counted per sense only to describe
// where things tend to be too much (over-responsive), where the reader looks for more
// (seeking) and what they tend to miss (under-responsive). There is no score.
(function () {
  const form = document.getElementById('sen-form');
  const dataEl = document.getElementById('sen-data');
  if (!form || !dataEl) return;

  const SENSES = JSON.parse(dataEl.textContent);
  const STORE = 'adhd-sensory-checklist';
  const field = (id) => document.getElementById(id);
  const sheet = field('sen-sheet');
  const out = {
    answered: field('sen-answered'), bothers: field('sen-bothers'), seeks: field('sen-seeks'),
    low: field('sen-low'), summary: field('sen-summary'),
  };
  const TOTAL = SENSES.reduce((n, s) => n + s.items.length, 0);
  const PATTERN = {
    bothers: 'over-responsive: things here tend to bother you',
    seeks: 'seeking: you look for more of this',
    low: 'under-responsive: you tend not to notice',
  };

  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  };
  const answer = (id) => {
    const c = form.querySelector('input[name="' + id + '"]:checked');
    return c ? c.value : '';
  };
  const note = (senseId) => {
    const t = form.querySelector('textarea[data-sense="' + senseId + '"]');
    return t ? t.value.trim() : '';
  };

  const save = () => {
    const answers = {};
    const notes = {};
    SENSES.forEach(s => {
      s.items.forEach(i => { const a = answer(i.id); if (a) answers[i.id] = a; });
      const n = note(s.id);
      if (n) notes[s.id] = n;
    });
    try { localStorage.setItem(STORE, JSON.stringify({ answers: answers, notes: notes })); } catch (e) { /* unavailable */ }
  };

  function tally(sense) {
    const t = { bothers: [], seeks: [], low: [], fine: [] };
    sense.items.forEach(i => { const a = answer(i.id); if (a) t[a].push(i.text); });
    return t;
  }

  // One plain line per sense. Two patterns close in size are reported together,
  // because many people both avoid and seek within the same sense.
  function pattern(t) {
    const ranked = ['bothers', 'seeks', 'low'].map(k => [k, t[k].length]).filter(x => x[1] > 0)
      .sort((a, b) => b[1] - a[1]);
    if (!ranked.length) return t.fine.length ? 'Mostly fine' : '';
    const [top, second] = ranked;
    if (second && second[1] >= 2 && second[1] >= top[1] - 1) {
      return 'Mixed: ' + PATTERN[top[0]].split(':')[0] + ' and ' + PATTERN[second[0]].split(':')[0];
    }
    const text = PATTERN[top[0]];
    return text.charAt(0).toUpperCase() + text.slice(1);
  }

  function counts(t) {
    const bits = [];
    if (t.bothers.length) bits.push(t.bothers.length + ' bother you');
    if (t.seeks.length) bits.push(t.seeks.length + ' you seek');
    if (t.low.length) bits.push(t.low.length + ' you hardly notice');
    return bits.join(', ');
  }

  function update() {
    let answered = 0;
    const totals = { bothers: 0, seeks: 0, low: 0 };
    const rows = [];
    SENSES.forEach(s => {
      const t = tally(s);
      answered += t.bothers.length + t.seeks.length + t.low.length + t.fine.length;
      Object.keys(totals).forEach(k => { totals[k] += t[k].length; });
      const p = pattern(t);
      if (p) rows.push([s.name, p, counts(t)]);
    });
    out.answered.textContent = answered + ' of ' + TOTAL;
    out.bothers.textContent = String(totals.bothers);
    out.seeks.textContent = String(totals.seeks);
    out.low.textContent = String(totals.low);

    out.summary.replaceChildren();
    if (!rows.length) {
      out.summary.appendChild(el('p', 'calc-empty', 'Your patterns show here, sense by sense, as you answer.'));
      return;
    }
    const ul = el('ul', 'calc-top-list');
    rows.forEach(([name, p, c]) => {
      const li = el('li');
      li.appendChild(el('div', 'calc-top-head', name));
      li.appendChild(el('p', 'calc-top-tip', p + (c ? ' (' + c + ').' : '.')));
      ul.appendChild(li);
    });
    out.summary.appendChild(ul);
    out.summary.appendChild(el('p', 'sub-nudge', 'A description of your answers, not a diagnosis.'));
  }

  function buildSheet() {
    sheet.replaceChildren();
    sheet.appendChild(el('h1', null, 'My sensory map'));
    let today = '';
    try { today = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'long', year: 'numeric' }).format(new Date()); }
    catch (e) { today = new Date().toDateString(); }
    sheet.appendChild(el('p', 'sheet-sub', 'Filled in on ' + today + ' with the sensory checklist at ' +
      'jmstruijk.com/tools/sensory-checklist/. A self-reflection, not a diagnosis.'));
    const grid = el('div', 'sheet-cols');
    let any = false;
    SENSES.forEach(s => {
      const t = tally(s);
      const n = note(s.id);
      if (!t.bothers.length && !t.seeks.length && !t.low.length && !t.fine.length && !n) return;
      any = true;
      const sec = el('section', 'sheet-block');
      sec.appendChild(el('h2', null, s.name));
      const p = pattern(t);
      if (p) sec.appendChild(el('p', 'sheet-pattern', p));
      const dl = el('dl', 'sheet-dl');
      [['Bothers me', t.bothers], ['I seek', t.seeks], ['Hardly notice', t.low]].forEach(([label, list]) => {
        if (!list.length) return;
        dl.appendChild(el('dt', null, label));
        dl.appendChild(el('dd', null, list.join('; ')));
      });
      if (n) {
        dl.appendChild(el('dt', null, 'What helps'));
        dl.appendChild(el('dd', null, n));
      }
      sec.appendChild(dl);
      grid.appendChild(sec);
    });
    if (!any) grid.appendChild(el('p', 'sheet-steps', 'Nothing marked yet.'));
    sheet.appendChild(grid);
    const notes = el('section', 'sheet-block sheet-notes');
    notes.appendChild(el('h2', null, 'Notes and questions'));
    for (let i = 0; i < 4; i++) notes.appendChild(el('div', 'sheet-line'));
    sheet.appendChild(notes);
  }

  // Older browsers without :has() still show which option is picked.
  function markPicked() {
    form.querySelectorAll('.sen-opt').forEach(l => {
      const input = l.querySelector('input');
      l.classList.toggle('is-picked', input.checked);
    });
  }

  form.addEventListener('change', () => { markPicked(); update(); save(); });
  form.addEventListener('input', (e) => { if (e.target.tagName === 'TEXTAREA') save(); });
  form.addEventListener('submit', (e) => e.preventDefault());
  field('sen-print').addEventListener('click', () => { buildSheet(); window.print(); });
  window.addEventListener('beforeprint', buildSheet);

  const reset = field('sen-reset');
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
    try { localStorage.removeItem(STORE); } catch (e) { /* unavailable */ }
    markPicked();
    update();
  });

  let saved = {};
  try { saved = JSON.parse(localStorage.getItem(STORE) || '{}'); } catch (e) { saved = {}; }
  Object.entries(saved.answers || {}).forEach(([id, value]) => {
    const input = form.querySelector('input[name="' + CSS.escape(id) + '"][value="' + CSS.escape(value) + '"]');
    if (input) input.checked = true;
  });
  Object.entries(saved.notes || {}).forEach(([id, text]) => {
    const t = form.querySelector('textarea[data-sense="' + CSS.escape(id) + '"]');
    if (t) t.value = text;
  });
  markPicked();
  update();
})();
