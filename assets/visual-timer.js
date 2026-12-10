// Visual timer. Runs entirely in the browser; nothing is sent anywhere.
// A disc shrinks as time runs out. The end time is fixed when the timer starts,
// so a throttled background tab still finishes on time. Optional focus/break cycles.
(function () {
  const root = document.getElementById('vt');
  if (!root) return;

  const field = (id) => document.getElementById(id);
  const wedge = field('vt-wedge');
  const ticks = field('vt-ticks');
  const readout = field('vt-readout');
  const phaseEl = field('vt-phase');
  const startBtn = field('vt-start');
  const minutesIn = field('vt-minutes');
  const presets = field('vt-presets');
  const opt = {
    sound: field('vt-sound'), numbers: field('vt-numbers'), hour: field('vt-hour'),
    pomo: field('vt-pomo'), colour: field('vt-colour'),
  };
  const STORE = 'visual-timer';
  const BREAK_MIN = 5;
  const baseTitle = document.title;

  let focusMin = 5;
  let phase = 'focus';       // or 'break'
  let total = focusMin * 60000;
  let remaining = total;
  let endAt = 0;
  let running = false;
  let frame = 0;
  let audio = null;

  const save = () => {
    try {
      localStorage.setItem(STORE, JSON.stringify({
        minutes: focusMin, sound: opt.sound.checked, numbers: opt.numbers.checked,
        hour: opt.hour.checked, pomo: opt.pomo.checked, colour: opt.colour.value,
      }));
    } catch (e) { /* unavailable */ }
  };
  const load = () => {
    try { return JSON.parse(localStorage.getItem(STORE) || '{}'); } catch (e) { return {}; }
  };

  // ------------------------------------------------------------ drawing

  function drawTicks() {
    ticks.replaceChildren();
    const hour = opt.hour.checked;
    const count = hour ? 60 : 12;
    for (let i = 0; i < count; i++) {
      const major = hour ? i % 5 === 0 : true;
      const a = (i / count) * 2 * Math.PI;
      const r1 = major ? 84 : 89;
      const line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
      line.setAttribute('x1', 100 + r1 * Math.sin(a));
      line.setAttribute('y1', 100 - r1 * Math.cos(a));
      line.setAttribute('x2', 100 + 93 * Math.sin(a));
      line.setAttribute('y2', 100 - 93 * Math.cos(a));
      line.setAttribute('class', major ? 'vt-tick vt-tick-major' : 'vt-tick');
      ticks.appendChild(line);
    }
  }

  function wedgePath(fraction) {
    if (fraction <= 0) return '';
    if (fraction >= 0.9999) return 'M100,100 m-90,0 a90,90 0 1,0 180,0 a90,90 0 1,0 -180,0';
    // The coloured part runs anticlockwise from 12 o'clock, so it shrinks toward the top.
    const a = fraction * 2 * Math.PI;
    const x = 100 - 90 * Math.sin(a);
    const y = 100 - 90 * Math.cos(a);
    const large = fraction > 0.5 ? 1 : 0;
    return 'M100,100 L100,10 A90,90 0 ' + large + ',0 ' + x.toFixed(3) + ',' + y.toFixed(3) + ' Z';
  }

  const clock = (ms) => {
    const s = Math.ceil(ms / 1000);
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    const sec = String(s % 60).padStart(2, '0');
    return h ? h + ':' + String(m).padStart(2, '0') + ':' + sec : m + ':' + sec;
  };

  function draw() {
    const scale = opt.hour.checked ? Math.max(total, 3600000) : total;
    wedge.setAttribute('d', wedgePath(remaining / scale));
    wedge.style.fill = phase === 'break' ? '#2f6b4f' : opt.colour.value;
    readout.textContent = clock(remaining);
    readout.hidden = !opt.numbers.checked;
    phaseEl.textContent = opt.pomo.checked ? (phase === 'break' ? 'Break' : 'Focus') : '';
    document.title = running ? clock(remaining) + ' left · ' + baseTitle : baseTitle;
  }

  // ------------------------------------------------------------ sound

  function chime() {
    if (!opt.sound.checked) return;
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

  // ------------------------------------------------------------ running

  function tick() {
    remaining = Math.max(0, endAt - Date.now());
    draw();
    if (remaining <= 0) {
      finish();
      return;
    }
    frame = requestAnimationFrame(tick);
  }

  // Background tabs pause animation frames, so a slow interval keeps the title and the end on time.
  setInterval(() => { if (running && document.hidden) tick(); }, 1000);

  function finish() {
    running = false;
    cancelAnimationFrame(frame);
    chime();
    if (opt.pomo.checked) {
      phase = phase === 'focus' ? 'break' : 'focus';
      setLength(phase === 'break' ? BREAK_MIN : focusMin);
      start();
      return;
    }
    startBtn.textContent = 'Start again';
    phaseEl.textContent = 'Time is up';
    document.title = 'Time is up · ' + baseTitle;
  }

  function start() {
    if (audio && audio.state === 'suspended') audio.resume();
    if (remaining <= 0) remaining = total;
    endAt = Date.now() + remaining;
    running = true;
    startBtn.textContent = 'Pause';
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(tick);
  }

  function pause() {
    running = false;
    cancelAnimationFrame(frame);
    remaining = Math.max(0, endAt - Date.now());
    startBtn.textContent = 'Resume';
    draw();
  }

  function setLength(min) {
    total = min * 60000;
    remaining = total;
  }

  function reset() {
    running = false;
    cancelAnimationFrame(frame);
    phase = 'focus';
    setLength(focusMin);
    startBtn.textContent = 'Start';
    draw();
  }

  function choose(min) {
    focusMin = Math.min(180, Math.max(1, Math.round(min) || 5));
    minutesIn.value = focusMin;
    presets.querySelectorAll('button').forEach(b =>
      b.setAttribute('aria-pressed', String(Number(b.dataset.min) === focusMin)));
    save();
    reset();
  }

  // ------------------------------------------------------------ events

  startBtn.addEventListener('click', () => {
    if (!audio && opt.sound.checked) {
      try { audio = new (window.AudioContext || window.webkitAudioContext)(); } catch (e) { /* none */ }
    }
    running ? pause() : start();
  });
  field('vt-reset').addEventListener('click', reset);
  field('vt-full').addEventListener('click', () => {
    const stage = field('vt-stage');
    if (document.fullscreenElement) document.exitFullscreen();
    else if (stage.requestFullscreen) stage.requestFullscreen();
    else if (stage.webkitRequestFullscreen) stage.webkitRequestFullscreen();
  });
  presets.addEventListener('click', (e) => {
    const b = e.target.closest('button[data-min]');
    if (b) choose(Number(b.dataset.min));
  });
  minutesIn.addEventListener('change', () => choose(Number(minutesIn.value)));
  Object.values(opt).forEach(o => o.addEventListener('change', () => {
    save();
    if (o === opt.hour) drawTicks();
    if (o === opt.pomo && !opt.pomo.checked && phase === 'break') reset();
    draw();
  }));
  document.addEventListener('keydown', (e) => {
    if (e.code !== 'Space' || /INPUT|SELECT|TEXTAREA|BUTTON/.test(e.target.tagName)) return;
    e.preventDefault();
    startBtn.click();
  });

  // ------------------------------------------------------------ init

  const saved = load();
  ['sound', 'numbers', 'hour', 'pomo'].forEach(k => { if (typeof saved[k] === 'boolean') opt[k].checked = saved[k]; });
  if (saved.colour) opt.colour.value = saved.colour;
  const fromUrl = Number(new URLSearchParams(location.search).get('m'));
  drawTicks();
  choose(fromUrl || saved.minutes || 5);
})();
