// Dopamine menu builder. Runs entirely in the browser; nothing is sent anywhere.
// Five courses of things the reader enjoys, a random pick per course for when
// choosing is the problem, and a printable one-page menu.
(function () {
  const form = document.getElementById('dm-form');
  if (!form) return;

  const COURSES = [
    { id: 'starters', name: 'Starters', blurb: 'Quick lifts that take five minutes or less.',
      examples: ['Step outside for two minutes', 'One song, loud', 'A glass of cold water', 'Stretch', 'Text a friend something funny'] },
    { id: 'mains', name: 'Mains', blurb: 'Longer things you are glad you did once they are over.',
      examples: ['A walk with a podcast', 'Cook something you like', 'An hour on a hobby project', 'Call someone', 'Exercise you actually enjoy'] },
    { id: 'sides', name: 'Sides', blurb: 'Things that make a boring task easier to get through.',
      examples: ['Music or a playlist', 'A podcast for chores', 'Body doubling on a call', 'Something to fidget with', 'Work somewhere new'] },
    { id: 'desserts', name: 'Desserts', blurb: 'Enjoyable but easy to overdo. Write the limit into the item.',
      examples: ['One episode, then stop', 'Twenty minutes of a game', 'Scrolling with a timer set'] },
    { id: 'specials', name: 'Specials', blurb: 'Bigger treats for now and then.',
      examples: ['A day trip', 'A concert or a film', 'A new book', 'A meal out'] },
  ];
  const STORE = 'dopamine-menu';

  const field = (id) => document.getElementById(id);
  const coursesEl = field('dm-courses');
  const picks = field('dm-picks');
  const result = field('dm-result');
  const count = field('dm-count');
  const sheet = field('dm-sheet');

  let menu = {};

  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  };
  const filled = (id) => (menu[id] || []).map(s => s.trim()).filter(Boolean);
  const save = () => {
    try { localStorage.setItem(STORE, JSON.stringify(menu)); } catch (e) { /* unavailable */ }
  };

  function renderCourses() {
    coursesEl.replaceChildren();
    COURSES.forEach(c => {
      const fs = el('fieldset', 'calc-cat');
      fs.appendChild(el('legend', '', c.name));
      fs.appendChild(el('p', 'calc-blurb', c.blurb));
      const items = menu[c.id] || (menu[c.id] = []);
      if (!items.length) items.push('');
      items.forEach((text, i) => {
        const row = el('div', 'dm-row');
        const input = el('input');
        input.type = 'text';
        input.value = text;
        input.placeholder = c.examples[i % c.examples.length];
        input.setAttribute('aria-label', c.name + ' item ' + (i + 1));
        input.addEventListener('input', () => { items[i] = input.value; update(); });
        input.addEventListener('keydown', (e) => {
          if (e.key !== 'Enter') return;
          e.preventDefault();
          items.splice(i + 1, 0, '');
          renderCourses();
          coursesEl.querySelectorAll('fieldset')[COURSES.indexOf(c)].querySelectorAll('input')[i + 1].focus();
        });
        const remove = el('button', 'sub-remove', '×');
        remove.type = 'button';
        remove.setAttribute('aria-label', 'Remove');
        remove.addEventListener('click', () => { items.splice(i, 1); renderCourses(); update(); });
        row.append(input, remove);
        fs.appendChild(row);
      });
      const add = el('button', 'dm-add', 'Add to ' + c.name.toLowerCase());
      add.type = 'button';
      add.addEventListener('click', () => {
        items.push('');
        renderCourses();
        const inputs = coursesEl.querySelectorAll('fieldset')[COURSES.indexOf(c)].querySelectorAll('input');
        inputs[inputs.length - 1].focus();
      });
      fs.appendChild(add);
      coursesEl.appendChild(fs);
    });
  }

  function renderPicks() {
    picks.replaceChildren();
    COURSES.forEach(c => {
      const b = el('button', '', c.name);
      b.type = 'button';
      b.addEventListener('click', () => {
        const options = filled(c.id);
        result.textContent = options.length
          ? options[Math.floor(Math.random() * options.length)]
          : 'Nothing in ' + c.name.toLowerCase() + ' yet.';
      });
      picks.appendChild(b);
    });
  }

  function renderSheet() {
    sheet.replaceChildren();
    sheet.appendChild(el('h1', '', 'My dopamine menu'));
    sheet.appendChild(el('p', 'sheet-sub', 'When you are bored, stuck or about to scroll: pick from here instead of deciding from scratch.'));
    COURSES.forEach(c => {
      const items = filled(c.id);
      const block = el('div', 'dm-sheet-course');
      block.appendChild(el('h2', '', c.name));
      block.appendChild(el('p', '', c.blurb));
      const ul = el('ul');
      (items.length ? items : ['', '', '']).forEach(t => ul.appendChild(el('li', '', t || ' ')));
      block.appendChild(ul);
      sheet.appendChild(block);
    });
  }

  function update() {
    count.textContent = COURSES.reduce((n, c) => n + filled(c.id).length, 0);
    renderSheet();
    save();
  }

  field('dm-examples').addEventListener('click', () => {
    COURSES.forEach(c => { if (!filled(c.id).length) menu[c.id] = c.examples.slice(); });
    renderCourses();
    update();
  });
  field('dm-print').addEventListener('click', () => { renderSheet(); window.print(); });
  field('dm-reset').addEventListener('click', () => {
    if (!window.confirm('Clear your whole menu?')) return;
    menu = {};
    result.textContent = '';
    renderCourses();
    update();
  });

  try { menu = JSON.parse(localStorage.getItem(STORE) || '{}') || {}; } catch (e) { menu = {}; }
  renderCourses();
  renderPicks();
  update();
})();
