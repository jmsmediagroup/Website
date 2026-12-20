// Executive Function Checklist for Adults. Runs entirely in the browser; nothing is sent anywhere.
// A self-reflection tool, not a test: answers are counted per area only to show where the
// reader's "often hard" marks cluster. There is no score, no cut-off and no result.
(function () {
  const form = document.getElementById('ef-form');
  const dataEl = document.getElementById('ef-data');
  if (!form || !dataEl) return;

  const AREAS = JSON.parse(dataEl.textContent);
  const STORE = 'executive-function-checklist';
  const CONTEXT = [['worse', 'It gets worse when'], ['better', 'It gets better when']];
  const field = (id) => document.getElementById(id);
  const sheet = field('ef-sheet');
  const out = {
    answered: field('ef-answered'), often: field('ef-often'), sometimes: field('ef-sometimes'),
    rarely: field('ef-rarely'), summary: field('ef-summary'),
  };
  const TOTAL = AREAS.reduce((n, a) => n + a.items.length, 0);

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
  const note = (id) => {
    const t = form.querySelector('textarea[data-area="' + id + '"]');
    return t ? t.value.trim() : '';
  };
  const noteIds = () => AREAS.map(a => a.id).concat(CONTEXT.map(c => c[0]));

  const save = () => {
    const answers = {};
    const notes = {};
    AREAS.forEach(a => a.items.forEach(i => { const v = answer(i.id); if (v) answers[i.id] = v; }));
    noteIds().forEach(id => { const n = note(id); if (n) notes[id] = n; });
    try { localStorage.setItem(STORE, JSON.stringify({ answers: answers, notes: notes })); } catch (e) { /* unavailable */ }
  };

  function tally(area) {
    const t = { often: [], sometimes: [], rarely: [] };
    area.items.forEach(i => { const v = answer(i.id); if (v) t[v].push(i.text); });
    return t;
  }

  // A plain description of one area, never a rating of the person.
  function pattern(t) {
    const n = t.often.length + t.sometimes.length + t.rarely.length;
    if (!n) return '';
    if (t.often.length && t.often.length >= t.sometimes.length + t.rarely.length) return 'Mostly hard';
    if (t.often.length || t.sometimes.length > t.rarely.length) return 'Hard at times';
    return 'Mostly manageable';
  }

  function counts(t) {
    const bits = [];
    if (t.often.length) bits.push(t.often.length + ' often hard');
    if (t.sometimes.length) bits.push(t.sometimes.length + ' sometimes');
    if (t.rarely.length) bits.push(t.rarely.length + ' rarely hard');
    return bits.join(', ');
  }

  function ranked() {
    return AREAS.map(a => ({ area: a, t: tally(a) }))
      .filter(x => x.t.often.length + x.t.sometimes.length + x.t.rarely.length)
      .sort((x, y) => (y.t.often.length - x.t.often.length) || (y.t.sometimes.length - x.t.sometimes.length));
  }

  function update() {
    const totals = { often: 0, sometimes: 0, rarely: 0 };
    AREAS.forEach(a => {
      const t = tally(a);
      Object.keys(totals).forEach(k => { totals[k] += t[k].length; });
    });
    out.answered.textContent = (totals.often + totals.sometimes + totals.rarely) + ' of ' + TOTAL;
    out.often.textContent = String(totals.often);
    out.sometimes.textContent = String(totals.sometimes);
    out.rarely.textContent = String(totals.rarely);

    out.summary.replaceChildren();
    const rows = ranked();
    if (!rows.length) {
      out.summary.appendChild(el('p', 'calc-empty', 'Where things are hardest shows here, area by area, as you answer.'));
      return;
    }
    const ul = el('ul', 'calc-top-list');
    rows.forEach(({ area, t }) => {
      const li = el('li');
      li.appendChild(el('div', 'calc-top-head', area.name));
      li.appendChild(el('p', 'calc-top-tip', pattern(t) + ' (' + counts(t) + ').'));
      ul.appendChild(li);
    });
    out.summary.appendChild(ul);
    out.summary.appendChild(el('p', 'sub-nudge', 'A description of your answers, not a test result or a diagnosis.'));
  }

  function buildSheet() {
    sheet.replaceChildren();
    sheet.appendChild(el('h1', null, 'My executive function map'));
    let today = '';
    try { today = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'long', year: 'numeric' }).format(new Date()); }
    catch (e) { today = new Date().toDateString(); }
    sheet.appendChild(el('p', 'sheet-sub', 'Filled in on ' + today + ' with the executive function checklist at ' +
      'jmstruijk.com/tools/executive-function-checklist/. A self-reflection, not a test or a diagnosis.'));
    const grid = el('div', 'ef-sheet-grid');
    let any = false;
    const order = ranked().map(x => x.area);
    AREAS.forEach(a => { if (order.indexOf(a) < 0 && note(a.id)) order.push(a); });
    order.forEach(a => {
      const t = tally(a);
      const n = note(a.id);
      any = true;
      const sec = el('section', 'sheet-block');
      sec.appendChild(el('h2', null, a.name));
      const p = pattern(t);
      if (p) sec.appendChild(el('p', 'sheet-pattern', p));
      const dl = el('dl', 'sheet-dl');
      [['Often hard', t.often], ['Sometimes hard', t.sometimes]].forEach(([label, list]) => {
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
    const context = CONTEXT.filter(([id]) => note(id));
    if (context.length) {
      const sec = el('section', 'sheet-block');
      sec.appendChild(el('h2', null, 'Worse and better'));
      const dl = el('dl', 'sheet-dl');
      context.forEach(([id, label]) => {
        dl.appendChild(el('dt', null, label));
        dl.appendChild(el('dd', null, note(id)));
      });
      sec.appendChild(dl);
      sheet.appendChild(sec);
    }
    const notes = el('section', 'sheet-block sheet-notes');
    notes.appendChild(el('h2', null, 'Questions for my appointment'));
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
  field('ef-print').addEventListener('click', () => { buildSheet(); window.print(); });
  window.addEventListener('beforeprint', buildSheet);

  const reset = field('ef-reset');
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
    const t = form.querySelector('textarea[data-area="' + CSS.escape(id) + '"]');
    if (t) t.value = text;
  });
  markPicked();
  update();
})();
