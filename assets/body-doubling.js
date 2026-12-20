// Body doubling timer. Runs entirely in the browser; nothing is sent anywhere.
// A session plan (start time, length, breaks, tasks) that fits in the link's hash, so two
// people who open the same link count down to the same moment. Every time is worked out
// from the fixed start time, so both screens agree and a background tab stays on time.
(function () {
  const stage = document.getElementById('bd-stage');
  if (!stage) return;

  const STORE = 'body-doubling';
  const PLACEHOLDERS = [
    "I'm going to open the three letters from the bank",
    "I'm going to clear the kitchen worktop",
    "I'm going to write the first paragraph of the report",
  ];

  const field = (id) => document.getElementById(id);
  const wedge = field('bd-wedge');
  const readout = field('bd-readout');
  const phaseEl = field('bd-phase');
  const whenEl = field('bd-when');
  const startBtn = field('bd-start');
  const stopBtn = field('bd-stop');
  const tasksEl = field('bd-tasks');
  const sheet = field('bd-sheet');
  const baseTitle = document.title;

  const blank = () => ({ start: null, len: 60, breaks: true, focus: 25, brk: 5, tasks: ['', ''],
    marks: [], done: '', ended: false, sound: true });
  let state = blank();
  let lastPart = null;
  let frame = 0;
  let audio = null;

  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  };
  const save = () => {
    try { localStorage.setItem(STORE, JSON.stringify(state)); } catch (e) { /* unavailable */ }
  };
  const clamp = (n, lo, hi, dflt) => {
    n = Math.round(Number(n));
    return isFinite(n) && n > 0 ? Math.min(hi, Math.max(lo, n)) : dflt;
  };
  const named = () => state.tasks.map(t => (t || '').trim()).filter(Boolean);
  const hhmm = (ms) => new Date(ms).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  const clock = (ms) => {
    const s = Math.max(0, Math.ceil(ms / 1000));
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    const sec = String(s % 60).padStart(2, '0');
    return h ? h + ':' + String(m).padStart(2, '0') + ':' + sec : m + ':' + sec;
  };
  const mins = (n) => n + ' min';

  // ------------------------------------------------------------ the plan

  // Work blocks and breaks that fill the session. It never ends on a break: a leftover
  // too short for another break and block is added to the last work block.
  function parts() {
    const len = state.len * 60000;
    const out = [];
    if (!state.breaks || state.focus >= state.len) return [{ kind: 'work', from: 0, to: len }];
    const f = state.focus * 60000;
    const b = state.brk * 60000;
    let t = 0;
    while (t < len) {
      const to = Math.min(len, t + f);
      out.push({ kind: 'work', from: t, to });
      t = to;
      if (t >= len) break;
      if (len - t <= b) { out[out.length - 1].to = len; break; }
      out.push({ kind: 'break', from: t, to: t + b });
      t += b;
    }
    const last = out[out.length - 1];
    if (last.kind === 'break') { out.pop(); out[out.length - 1].to = len; }
    return out;
  }

  function planText() {
    const p = parts();
    const blocks = p.filter(x => x.kind === 'work').length;
    if (blocks === 1) return mins(state.len) + ' of work, no breaks.';
    return mins(state.len) + ' in all: ' + blocks + ' work blocks with ' + (blocks - 1)
      + (blocks === 2 ? ' break' : ' breaks') + ' of ' + mins(state.brk) + '.';
  }

  // ------------------------------------------------------------ the link

  function linkHash() {
    const q = new URLSearchParams();
    if (state.start) q.set('at', String(Math.round(state.start / 1000)));
    q.set('len', state.len);
    if (state.breaks) { q.set('work', state.focus); q.set('break', state.brk); }
    named().forEach(t => q.append('task', t));
    return '#' + q.toString();
  }

  function fromHash() {
    if (!location.hash || location.hash.length < 2) return false;
    // The page keeps its own plan in the address too, so a reload must not wipe the check-out.
    if (location.hash === linkHash()) return false;
    const q = new URLSearchParams(location.hash.slice(1));
    if (!q.has('len')) return false;
    state.len = clamp(q.get('len'), 5, 240, 60);
    state.breaks = q.has('work');
    state.focus = clamp(q.get('work'), 5, 120, 25);
    state.brk = clamp(q.get('break'), 1, 30, 5);
    const at = Number(q.get('at'));
    state.start = at > 0 ? at * 1000 : null;
    const tasks = q.getAll('task').map(t => t.slice(0, 200)).slice(0, 12);
    state.tasks = tasks.length ? tasks : ['', ''];
    state.marks = [];
    state.done = '';
    state.ended = false;
    return true;
  }

  function updateLink() {
    const url = location.origin + location.pathname + linkHash();
    field('bd-link').value = url;
    try { history.replaceState(null, '', linkHash()); } catch (e) { /* file:// or sandbox */ }
  }

  // ------------------------------------------------------------ drawing

  function drawTicks() {
    const g = field('bd-ticks');
    for (let i = 0; i < 12; i++) {
      const a = (i / 12) * 2 * Math.PI;
      const line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
      line.setAttribute('x1', 100 + 84 * Math.sin(a));
      line.setAttribute('y1', 100 - 84 * Math.cos(a));
      line.setAttribute('x2', 100 + 93 * Math.sin(a));
      line.setAttribute('y2', 100 - 93 * Math.cos(a));
      line.setAttribute('class', 'vt-tick vt-tick-major');
      g.appendChild(line);
    }
  }

  function wedgePath(fraction) {
    if (fraction <= 0) return '';
    if (fraction >= 0.9999) return 'M100,100 m-90,0 a90,90 0 1,0 180,0 a90,90 0 1,0 -180,0';
    const a = fraction * 2 * Math.PI;
    const x = 100 - 90 * Math.sin(a);
    const y = 100 - 90 * Math.cos(a);
    return 'M100,100 L100,10 A90,90 0 ' + (fraction > 0.5 ? 1 : 0) + ',0 ' + x.toFixed(3) + ',' + y.toFixed(3) + ' Z';
  }

  // Where the session is right now, worked out from the start time alone.
  function where(now) {
    const p = parts();
    const end = state.len * 60000;
    if (!state.start) return { mode: 'idle', p };
    const t = now - state.start;
    if (state.ended || t >= end) return { mode: 'over', p };
    if (t < 0) return { mode: 'waiting', p, left: -t };
    const i = p.findIndex(x => t < x.to);
    return { mode: 'running', p, i, part: p[i], left: p[i].to - t, total: end - t };
  }

  function draw() {
    const now = Date.now();
    const w = where(now);
    const work = w.p.filter(x => x.kind === 'work');
    let fraction = 1;
    let colour = '#1b5279';
    startBtn.hidden = w.mode === 'running' || w.mode === 'waiting';
    stopBtn.hidden = !startBtn.hidden;
    if (w.mode === 'idle') {
      phaseEl.textContent = 'Ready when you are';
      readout.textContent = clock(state.len * 60000);
      whenEl.textContent = planText();
      startBtn.textContent = 'Start now';
    } else if (w.mode === 'waiting') {
      phaseEl.textContent = 'Starts at ' + hhmm(state.start);
      readout.textContent = clock(w.left);
      whenEl.textContent = 'Counting down to the start. ' + planText();
    } else if (w.mode === 'running') {
      const n = work.indexOf(w.part) + 1;
      const isBreak = w.part.kind === 'break';
      phaseEl.textContent = isBreak ? 'Break' : (work.length > 1 ? 'Work block ' + n + ' of ' + work.length : 'Working');
      readout.textContent = clock(w.left);
      fraction = w.left / (w.part.to - w.part.from);
      colour = isBreak ? '#2f6b4f' : '#1b5279';
      whenEl.textContent = 'Ends at ' + hhmm(state.start + state.len * 60000) + ', ' + clock(w.total) + ' left in all.';
    } else {
      phaseEl.textContent = 'Session over';
      readout.textContent = '0:00';
      fraction = 0;
      whenEl.textContent = 'Time to check out: what did you each get done?';
      startBtn.textContent = 'Start again';
    }
    wedge.setAttribute('d', wedgePath(fraction));
    wedge.style.fill = colour;
    document.title = w.mode === 'running' ? clock(w.left) + (w.part.kind === 'break' ? ' break' : ' left') + ' · ' + baseTitle
      : w.mode === 'over' && lastPart !== null ? 'Session over · ' + baseTitle : baseTitle;

    const key = w.mode === 'running' ? 'r' + w.i : w.mode;
    if (lastPart !== null && key !== lastPart && (w.mode === 'running' || w.mode === 'over')) chime();
    lastPart = key;
    return w.mode;
  }

  function loop() {
    const mode = draw();
    cancelAnimationFrame(frame);
    if (mode === 'running' || mode === 'waiting') frame = requestAnimationFrame(loop);
  }
  // Background tabs pause animation frames, so a slow interval keeps the title and chimes on time.
  setInterval(() => { if (document.hidden && state.start) draw(); }, 1000);

  function chime() {
    if (!state.sound) return;
    try {
      audio = audio || new (window.AudioContext || window.webkitAudioContext)();
      [0, 0.35, 0.7].forEach((t, i) => {
        const o = audio.createOscillator();
        const g = audio.createGain();
        o.frequency.value = [660, 880, 660][i];
        g.gain.setValueAtTime(0.0001, audio.currentTime + t);
        g.gain.exponentialRampToValueAtTime(0.3, audio.currentTime + t + 0.02);
        g.gain.exponentialRampToValueAtTime(0.0001, audio.currentTime + t + 0.3);
        o.connect(g).connect(audio.destination);
        o.start(audio.currentTime + t);
        o.stop(audio.currentTime + t + 0.32);
      });
    } catch (e) { /* no audio */ }
  }
  function unlockAudio() {
    if (!state.sound) return;
    try {
      audio = audio || new (window.AudioContext || window.webkitAudioContext)();
      if (audio.state === 'suspended') audio.resume();
    } catch (e) { /* none */ }
  }

  // ------------------------------------------------------------ tasks, check-out, sheet

  function renderTasks() {
    tasksEl.replaceChildren();
    if (!state.tasks.length) state.tasks.push('');
    state.tasks.forEach((t, i) => {
      const row = el('div', 'dm-row');
      const input = el('input');
      input.type = 'text';
      input.value = t;
      input.maxLength = 200;
      input.placeholder = PLACEHOLDERS[i % PLACEHOLDERS.length];
      input.setAttribute('aria-label', 'Task ' + (i + 1));
      input.addEventListener('input', () => { state.tasks[i] = input.value; changed(); });
      input.addEventListener('keydown', (e) => {
        if (e.key !== 'Enter') return;
        e.preventDefault();
        state.tasks.splice(i + 1, 0, '');
        renderTasks();
        tasksEl.querySelectorAll('input')[i + 1].focus();
      });
      const remove = el('button', 'sub-remove', '×');
      remove.type = 'button';
      remove.setAttribute('aria-label', 'Remove task ' + (i + 1));
      remove.addEventListener('click', () => { state.tasks.splice(i, 1); state.marks.splice(i, 1); renderTasks(); changed(); });
      row.append(input, remove);
      tasksEl.appendChild(row);
    });
  }

  function renderLive() {
    const live = field('bd-live');
    live.replaceChildren();
    named().forEach(t => live.appendChild(el('li', '', t)));
  }

  function renderCheckout() {
    const box = field('bd-checkout');
    box.replaceChildren();
    const list = state.tasks.map((t, i) => [(t || '').trim(), i]).filter(([t]) => t);
    if (!list.length) {
      box.appendChild(el('p', 'calc-blurb', 'Your tasks will appear here once you write them in the check-in.'));
      return;
    }
    list.forEach(([t, i]) => {
      const row = el('div', 'bd-out-row');
      row.appendChild(el('span', 'bd-out-task', t));
      const pick = el('div', 'sub-choice');
      [['done', 'Done'], ['some', 'Some of it'], ['not', 'Not this time']].forEach(([v, label]) => {
        const b = el('button', 'sub-pick', label);
        b.type = 'button';
        b.dataset.value = v;
        b.setAttribute('aria-pressed', String(state.marks[i] === v));
        b.addEventListener('click', () => {
          state.marks[i] = state.marks[i] === v ? '' : v;
          renderCheckout();
          renderSheet();
          save();
        });
        pick.appendChild(b);
      });
      row.appendChild(pick);
      box.appendChild(row);
    });
  }

  function renderSheet() {
    sheet.replaceChildren();
    sheet.appendChild(el('h1', '', 'Body doubling session'));
    const when = state.start
      ? new Date(state.start).toLocaleDateString([], { weekday: 'long', day: 'numeric', month: 'long' }) + ', ' + hhmm(state.start)
      : 'Date: ____________   Start: ________';
    sheet.appendChild(el('p', 'sheet-sub', when + '. ' + planText()));
    if (state.breaks && parts().length > 1) {
      const ol = el('ol', 'sheet-steps');
      parts().forEach(x => {
        const span = state.start ? hhmm(state.start + x.from) + ' to ' + hhmm(state.start + x.to) + ': ' : '';
        ol.appendChild(el('li', '', span + (x.kind === 'break' ? 'break, ' : 'work, ') + mins(Math.round((x.to - x.from) / 60000))));
      });
      sheet.appendChild(ol);
    }
    const table = el('table', 'sheet-table');
    const head = el('tr');
    ['Check in: I\'m going to...', 'Done', 'Some', 'Not this time'].forEach(h => head.appendChild(el('th', '', h)));
    table.appendChild(head);
    const marks = { done: 1, some: 2, not: 3 };
    let rows = 0;
    state.tasks.forEach((t, i) => {
      if (!(t || '').trim()) return;
      const tr = el('tr');
      tr.appendChild(el('td', '', t.trim()));
      for (let c = 1; c <= 3; c++) tr.appendChild(el('td', 'bd-sheet-mark', marks[state.marks[i]] === c ? 'X' : ' '));
      table.appendChild(tr);
      rows++;
    });
    for (; rows < 6; rows++) {
      const tr = el('tr');
      for (let c = 0; c < 4; c++) tr.appendChild(el('td', c ? 'bd-sheet-mark' : '', ' '));
      table.appendChild(tr);
    }
    sheet.appendChild(table);
    const notes = el('div', 'sheet-notes');
    notes.appendChild(el('p', 'sheet-pattern', 'Check out: I got done...'));
    if ((state.done || '').trim()) notes.appendChild(el('p', '', state.done.trim()));
    for (let i = 0; i < 4; i++) notes.appendChild(el('div', 'sheet-line'));
    sheet.appendChild(notes);
    sheet.appendChild(el('p', 'sheet-sub', 'Say the task out loud at the start. Keep the talking short while you work. Report back at the end, even briefly.'));
  }

  // ------------------------------------------------------------ wiring

  function changed() {
    field('bd-plan').textContent = planText();
    renderLive();
    renderCheckout();
    renderSheet();
    updateLink();
    save();
    loop();
  }

  function fill() {
    field('bd-len').value = state.len;
    field('bd-presets').querySelectorAll('button').forEach(b =>
      b.setAttribute('aria-pressed', String(Number(b.dataset.min) === state.len)));
    field('bd-breaks').checked = state.breaks;
    field('bd-break-set').hidden = !state.breaks;
    field('bd-focus').value = String(state.focus);
    field('bd-brk').value = String(state.brk);
    field('bd-sound').checked = state.sound;
    field('bd-done').value = state.done || '';
    if (state.start) {
      const d = new Date(state.start);
      field('bd-at').value = String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0');
    }
    renderTasks();
    lastPart = null;
    changed();
  }

  function setLength(min) {
    state.len = clamp(min, 5, 240, 60);
    fill();
  }

  // Keep a select's chosen value even when it isn't one of the listed options (from a shared link).
  function ensureOption(select, value) {
    if (![...select.options].some(o => o.value === String(value))) {
      const o = el('option', '', mins(value));
      o.value = String(value);
      select.appendChild(o);
    }
  }

  field('bd-presets').addEventListener('click', (e) => {
    const b = e.target.closest('button[data-min]');
    if (b) setLength(Number(b.dataset.min));
  });
  field('bd-len').addEventListener('change', (e) => setLength(e.target.value));
  field('bd-breaks').addEventListener('change', (e) => { state.breaks = e.target.checked; fill(); });
  field('bd-focus').addEventListener('change', (e) => { state.focus = Number(e.target.value); changed(); });
  field('bd-brk').addEventListener('change', (e) => { state.brk = Number(e.target.value); changed(); });
  field('bd-sound').addEventListener('change', (e) => { state.sound = e.target.checked; save(); });
  field('bd-done').addEventListener('input', (e) => { state.done = e.target.value; renderSheet(); save(); });
  field('bd-add').addEventListener('click', () => {
    state.tasks.push('');
    renderTasks();
    const inputs = tasksEl.querySelectorAll('input');
    inputs[inputs.length - 1].focus();
  });

  startBtn.addEventListener('click', () => {
    unlockAudio();
    state.start = Math.round(Date.now() / 1000) * 1000;
    state.ended = false;
    state.marks = [];
    lastPart = null;
    field('bd-note').textContent = 'Started. If your body double opens the link now, they join the same countdown.';
    fill();
  });
  stopBtn.addEventListener('click', () => {
    state.ended = true;
    changed();
    field('bd-out-title').scrollIntoView({ behavior: 'smooth', block: 'start' });
  });
  field('bd-schedule').addEventListener('click', () => {
    const v = field('bd-at').value;
    if (!/^\d{2}:\d{2}$/.test(v)) { field('bd-note').textContent = 'Pick a start time first.'; return; }
    unlockAudio();
    const [h, m] = v.split(':').map(Number);
    const d = new Date();
    d.setHours(h, m, 0, 0);
    // A time earlier than now means the same time tomorrow.
    if (d.getTime() < Date.now() - 60000) d.setDate(d.getDate() + 1);
    state.start = d.getTime();
    state.ended = false;
    state.marks = [];
    lastPart = null;
    field('bd-note').textContent = 'Starts at ' + hhmm(state.start) + ' your time. Send the link: it shows the same moment in their time zone.';
    fill();
  });
  field('bd-copy').addEventListener('click', () => {
    const input = field('bd-link');
    const done = () => { field('bd-note').textContent = 'Link copied. Paste it into a message to your body double.'; };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(input.value).then(done, () => { input.select(); document.execCommand('copy'); done(); });
    } else {
      input.select();
      document.execCommand('copy');
      done();
    }
  });
  field('bd-full').addEventListener('click', () => {
    if (document.fullscreenElement) document.exitFullscreen();
    else if (stage.requestFullscreen) stage.requestFullscreen();
    else if (stage.webkitRequestFullscreen) stage.webkitRequestFullscreen();
  });
  field('bd-print').addEventListener('click', () => { renderSheet(); window.print(); });
  field('bd-reset').addEventListener('click', () => {
    if (!window.confirm('Clear the plan, the tasks and the check-out?')) return;
    state = blank();
    field('bd-at').value = '';
    field('bd-note').textContent = '';
    fill();
  });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) loop(); });

  // ------------------------------------------------------------ init

  try {
    const saved = JSON.parse(localStorage.getItem(STORE) || 'null');
    if (saved && Array.isArray(saved.tasks)) state = Object.assign(blank(), saved);
  } catch (e) { /* ignore */ }
  if (fromHash()) {
    field('bd-note').textContent = state.start
      ? 'You opened a shared session. It ' + (state.start > Date.now() ? 'starts' : 'started') + ' at ' + hhmm(state.start) + ' your time.'
      : 'You opened a shared session plan. Press Start now together, or set a start time and send the link back.';
  }
  ensureOption(field('bd-focus'), state.focus);
  ensureOption(field('bd-brk'), state.brk);
  drawTicks();
  fill();
})();
