// Nonverbal communication cards. Runs entirely in the browser; nothing is sent anywhere.
// A starter set of cards the reader edits, ticks and adds to, an emergency contact,
// a full-screen view for the phone, and a printable sheet of credit-card-sized cards.
(function () {
  const form = document.getElementById('cc-form');
  if (!form) return;

  const STORE = 'communication-cards';
  const MINE = 'My own cards';
  const BACK = "I'm autistic. Sometimes I can't speak, especially when I'm overwhelmed. "
    + 'Please give me time, keep questions short, and let me write or type my answers.';
  // [group, main line, smaller line, ticked at the start, yes/no style choice card]
  const STARTER = [
    ['When speech goes', "I can't talk right now. I'm OK.", 'Please give me some time.', true],
    ['When speech goes', "I'm autistic and overwhelmed.", "I can't speak right now. Please be patient and keep questions short.", true],
    ['When speech goes', 'I need a quiet space.', 'Can you help me find somewhere quieter?', true],
    ['When speech goes', 'Please text me instead.', 'I can reply by typing.', true],
    ['When speech goes', 'Give me 20 minutes.', 'Then check in with me again.', true],
    ['When speech goes', 'Yes / No / Not now', '', true, true],
    ['When speech goes', 'Please write it down.', 'Reading is easier for me than listening right now.', false],
    ['When speech goes', "Please don't touch me.", '', false],
    ['When speech goes', "I need to leave. I'm OK.", "I'll message you later.", false],
    ['At work', "I'm finding it hard to speak right now.", "I'll reply in writing. Please send it by email or chat.", false],
    ['At work', 'Can we continue this in writing?', '', false],
    ['At work', 'I need a short break.', 'Back in 15 minutes.', false],
    ['Shops and public places', "I can't speak at the moment.", 'I can point, nod or write.', false],
    ['Shops and public places', 'Could you show me the total on the screen?', '', false],
    ['Shops and public places', 'Too much noise. I need to step outside.', '', false],
    ['Medical appointments', "I'm autistic. Speaking is hard for me right now.", 'Please ask yes or no questions, or let me write or type my answers.', false],
    ['Medical appointments', 'Please tell me before you touch me.', '', false],
    ['Medical appointments', 'The lights and noise here are too much for me.', 'Is there somewhere quieter I can wait?', false],
    ['Medical appointments', 'I would like my support person with me.', '', false],
    ['Travel', "I'm lost and can't speak right now.", 'Please write down or show me the way.', false],
    ['Travel', 'My journey has changed and I need help.', 'Please write your answer down.', false],
    ['Travel', 'I need to get off at the next stop.', '', false],
  ];

  const field = (id) => document.getElementById(id);
  const groupsEl = field('cc-groups');
  const sheet = field('cc-sheet');
  const overlay = field('cc-show');
  const showCard = field('cc-show-card');

  let uid = 0;
  const starter = () => STARTER.map(([group, text, sub, on, choice]) =>
    ({ id: 'c' + (uid++), group, text, sub, on: !!on, choice: !!choice }));
  const blank = () => ({ cards: starter(), name: '', phone: '', contactAll: true, mode: 'flat', back: BACK });

  let state = blank();
  let showList = [];
  let showAt = 0;
  let wake = null;

  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  };
  const save = () => {
    try { localStorage.setItem(STORE, JSON.stringify(state)); } catch (e) { /* unavailable */ }
  };
  const clean = (s) => (s || '').trim();
  const contactLine = () => [clean(state.name), clean(state.phone)].filter(Boolean).join(', ');
  const chosen = () => state.cards.filter(c => c.on && clean(c.text));
  const options = (c) => c.text.split('/').map(clean).filter(Boolean);

  // The emergency contact is its own card, last in the set, whenever one is filled in.
  function deck() {
    const list = chosen().slice();
    if (contactLine()) {
      list.push({ id: 'contact', text: "If I can't speak, please contact:", sub: contactLine(), contact: true });
    }
    return list;
  }

  // ------------------------------------------------------------ the form

  function renderGroups() {
    groupsEl.replaceChildren();
    const groups = [];
    state.cards.forEach(c => { if (!groups.includes(c.group)) groups.push(c.group); });
    if (!groups.includes(MINE)) groups.push(MINE);
    groups.forEach(g => {
      const cards = state.cards.filter(c => c.group === g);
      if (g === MINE && !cards.length) return;
      const box = el('div', 'cc-group');
      box.appendChild(el('h3', 'cc-group-name', g));
      cards.forEach(c => box.appendChild(row(c)));
      groupsEl.appendChild(box);
    });
  }

  function row(c) {
    const r = el('div', 'cc-row' + (c.on ? ' is-on' : ''));
    const tick = el('input');
    tick.type = 'checkbox';
    tick.checked = c.on;
    tick.setAttribute('aria-label', 'Use this card');
    tick.addEventListener('change', () => { c.on = tick.checked; r.classList.toggle('is-on', c.on); update(); });
    const words = el('div', 'cc-words');
    const main = el('input', 'cc-main');
    main.type = 'text';
    main.value = c.text;
    main.placeholder = c.choice ? 'Yes / No / Not now' : 'What the card says';
    main.setAttribute('aria-label', 'Card text');
    main.addEventListener('input', () => { c.text = main.value; update(); });
    words.appendChild(main);
    if (c.choice) {
      words.appendChild(el('span', 'cc-hint', 'Separate the answers with a slash. Full screen shows them as buttons to tap.'));
    } else {
      const sub = el('input', 'cc-sub');
      sub.type = 'text';
      sub.value = c.sub || '';
      sub.placeholder = 'Smaller line (optional)';
      sub.setAttribute('aria-label', 'Smaller line');
      sub.addEventListener('input', () => { c.sub = sub.value; update(); });
      words.appendChild(sub);
    }
    const show = el('button', 'cc-show-one', 'Show');
    show.type = 'button';
    show.addEventListener('click', () => {
      if (!clean(c.text)) return;
      const list = deck();
      const at = list.indexOf(c);
      open(at >= 0 ? list : [c], Math.max(0, at));
    });
    const remove = el('button', 'sub-remove', '×');
    remove.type = 'button';
    remove.setAttribute('aria-label', 'Remove this card');
    remove.addEventListener('click', () => {
      state.cards.splice(state.cards.indexOf(c), 1);
      renderGroups();
      update();
    });
    r.append(tick, words, show, remove);
    return r;
  }

  // ------------------------------------------------------------ the side panel

  function renderQuick() {
    const list = deck();
    const quick = field('cc-quick');
    quick.replaceChildren();
    field('cc-count').textContent = list.length
      ? list.length + (list.length === 1 ? ' card' : ' cards') + ' in your set. Tap one to show it.'
      : 'Tick a card to add it to your set.';
    list.forEach((c, i) => {
      const li = el('li');
      const b = el('button', 'cc-quick-btn', c.contact ? 'Contact: ' + c.sub : c.text);
      b.type = 'button';
      b.addEventListener('click', () => open(list, i));
      li.appendChild(b);
      quick.appendChild(li);
    });
  }

  // ------------------------------------------------------------ full screen

  function fit(box) {
    // Largest text that still fits the card, found by stepping down.
    let size = Math.min(window.innerWidth / 3.5, window.innerHeight / 3);
    box.style.fontSize = size + 'px';
    while (size > 14 && (box.scrollHeight > box.clientHeight || box.scrollWidth > box.clientWidth)) {
      size *= 0.92;
      box.style.fontSize = size + 'px';
    }
  }

  function draw() {
    const c = showList[showAt];
    showCard.replaceChildren();
    if (!c) return;
    if (c.choice) {
      const tiles = el('div', 'cc-tiles');
      options(c).forEach(word => {
        const t = el('button', 'cc-tile', word);
        t.type = 'button';
        t.addEventListener('click', () => {
          showCard.replaceChildren(el('p', 'cc-big', word));
          showCard.firstChild.addEventListener('click', draw);
          fit(showCard);
        });
        tiles.appendChild(t);
      });
      showCard.appendChild(tiles);
      showCard.style.fontSize = '';
    } else {
      showCard.appendChild(el('p', 'cc-big', c.text));
      if (clean(c.sub)) showCard.appendChild(el('p', 'cc-small', c.sub));
      fit(showCard);
    }
    field('cc-pos').textContent = showList.length > 1 ? (showAt + 1) + ' of ' + showList.length : '';
    field('cc-prev').hidden = field('cc-next').hidden = showList.length < 2;
  }

  function open(list, at) {
    if (!list.length) return;
    showList = list;
    showAt = at || 0;
    overlay.hidden = false;
    document.body.classList.add('cc-open');
    if (overlay.requestFullscreen && !document.fullscreenElement) {
      overlay.requestFullscreen().catch(() => { /* the overlay still covers the page */ });
    }
    try {
      if (navigator.wakeLock) navigator.wakeLock.request('screen').then(l => { wake = l; }).catch(() => {});
    } catch (e) { /* no wake lock */ }
    draw();
    field('cc-close').focus();
  }

  function close() {
    overlay.hidden = true;
    document.body.classList.remove('cc-open');
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    if (wake) { wake.release().catch(() => {}); wake = null; }
    if (location.hash === '#show') history.replaceState(null, '', location.pathname + location.search);
  }

  const step = (d) => { showAt = (showAt + d + showList.length) % showList.length; draw(); };

  // ------------------------------------------------------------ print sheet

  function face(c, withContact) {
    const f = el('div', 'cc-face');
    if (c.choice) {
      const row = el('div', 'cc-print-choices');
      options(c).forEach(w => row.appendChild(el('span', '', w)));
      f.appendChild(row);
    } else {
      const len = c.text.length;
      f.appendChild(el('p', 'cc-print-main ' + (len <= 22 ? 'is-s' : len <= 44 ? 'is-m' : 'is-l'), c.text));
      if (clean(c.sub)) f.appendChild(el('p', 'cc-print-sub', c.sub));
    }
    if (withContact && !c.contact && contactLine()) f.appendChild(el('p', 'cc-print-contact', 'Contact: ' + contactLine()));
    return f;
  }

  function renderSheet() {
    sheet.replaceChildren();
    const list = deck();
    const fold = state.mode === 'fold';
    sheet.appendChild(el('h1', '', 'My communication cards'));
    sheet.appendChild(el('p', 'sheet-sub', fold
      ? 'Cut around the dashed outline, fold along the dotted line, and glue or laminate. Printed at 100% each card is 85.6 × 54 mm.'
      : 'Cut along the dashed lines. Printed at 100% each card is 85.6 × 54 mm, the size of a bank card.'));
    const grid = el('div', 'cc-sheet-grid' + (fold ? ' is-fold' : ''));
    list.forEach(c => {
      const piece = el('div', 'cc-piece');
      piece.appendChild(face(c, state.contactAll && !fold));
      if (fold) {
        const back = el('div', 'cc-face cc-face-back');
        if (clean(state.back)) back.appendChild(el('p', 'cc-print-sub', state.back));
        if (state.contactAll && contactLine() && !c.contact) back.appendChild(el('p', 'cc-print-contact', 'Contact: ' + contactLine()));
        piece.appendChild(back);
      }
      grid.appendChild(piece);
    });
    sheet.appendChild(grid);
  }

  // ------------------------------------------------------------ wiring

  function update() {
    renderQuick();
    renderSheet();
    save();
  }

  function fill() {
    field('cc-name').value = state.name || '';
    field('cc-phone').value = state.phone || '';
    field('cc-contact-all').checked = state.contactAll !== false;
    field('cc-back').value = state.back || '';
    form.querySelectorAll('input[name="cc-mode"]').forEach(r => { r.checked = r.value === state.mode; });
    field('cc-back').closest('label').hidden = state.mode !== 'fold';
    renderGroups();
    update();
  }

  field('cc-name').addEventListener('input', (e) => { state.name = e.target.value; update(); });
  field('cc-phone').addEventListener('input', (e) => { state.phone = e.target.value; update(); });
  field('cc-contact-all').addEventListener('change', (e) => { state.contactAll = e.target.checked; update(); });
  field('cc-back').addEventListener('input', (e) => { state.back = e.target.value; update(); });
  form.querySelectorAll('input[name="cc-mode"]').forEach(r => r.addEventListener('change', () => {
    state.mode = r.value;
    field('cc-back').closest('label').hidden = state.mode !== 'fold';
    update();
  }));
  field('cc-add').addEventListener('click', () => {
    state.cards.push({ id: 'c' + (uid++), group: MINE, text: '', sub: '', on: true, choice: false });
    renderGroups();
    update();
    const mains = groupsEl.querySelectorAll('.cc-main');
    mains[mains.length - 1].focus();
  });
  field('cc-starter').addEventListener('click', () => {
    if (!window.confirm('Go back to the starter cards? Your own cards and edits will be lost; the contact stays.')) return;
    state.cards = starter();
    fill();
  });
  field('cc-reset').addEventListener('click', () => {
    if (!window.confirm('Clear everything, including your own cards and the contact?')) return;
    state = blank();
    fill();
  });
  field('cc-show-btn').addEventListener('click', () => open(deck(), 0));
  field('cc-print').addEventListener('click', () => { update(); window.print(); });
  field('cc-prev').addEventListener('click', () => step(-1));
  field('cc-next').addEventListener('click', () => step(1));
  field('cc-close').addEventListener('click', close);
  field('cc-invert').addEventListener('click', () => {
    const dark = overlay.classList.toggle('is-dark');
    field('cc-invert').textContent = dark ? 'Light' : 'Dark';
  });
  document.addEventListener('keydown', (e) => {
    if (overlay.hidden) return;
    if (e.key === 'Escape') close();
    else if (e.key === 'ArrowRight') step(1);
    else if (e.key === 'ArrowLeft') step(-1);
  });
  document.addEventListener('fullscreenchange', () => {
    if (!document.fullscreenElement && !overlay.hidden) draw();
  });
  window.addEventListener('resize', () => { if (!overlay.hidden) draw(); });

  try {
    const saved = JSON.parse(localStorage.getItem(STORE) || 'null');
    if (saved && Array.isArray(saved.cards)) {
      state = Object.assign(blank(), saved);
      state.cards.forEach(c => { c.id = 'c' + (uid++); });
    }
  } catch (e) { /* ignore */ }
  fill();
  const fromHash = () => { if (location.hash === '#show' && deck().length && overlay.hidden) open(deck(), 0); };
  window.addEventListener('hashchange', fromHash);
  fromHash();
})();
