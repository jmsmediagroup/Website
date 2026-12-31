// What can I eat right now? Runs entirely in the browser; nothing is sent anywhere.
// Food Funnel order from The ADHD Eating Reset: something you know you like (your own five foods),
// then the easiest thing that fits, one suggestion at a time. No nutrition claims, no counting.
(function () {
  const form = document.getElementById('we-form');
  if (!form) return;

  const STORE = 'what-can-i-eat';
  const STATES = [['rescue', 'Shaky, foggy or past hungry'], ['choose', 'Hungry, but I can\'t choose'], ['low', 'Not hungry, but I should eat']];
  const EFFORTS = [['0', 'Nothing: open and eat'], ['1', 'About five minutes'], ['2', 'About fifteen minutes']];
  const FEELS = [['cold', 'Cold'], ['warm', 'Warm'], ['crunchy', 'Crunchy'], ['soft', 'Soft'], ['salty', 'Salty'], ['sweet', 'Sweet'], ['plain', 'Plain']];
  const AVOIDS = [['meat', 'Meat and fish'], ['egg', 'Eggs'], ['dairy', 'Dairy'], ['gluten', 'Bread, pasta and other gluten'], ['nuts', 'Nuts and peanuts']];
  // [food, effort, feels, contains]
  const FOODS = [
    ['Cheese and crackers', 0, 'cold crunchy salty', 'dairy gluten'],
    ['A banana', 0, 'cold soft sweet', ''],
    ['An apple with peanut butter', 0, 'cold crunchy sweet', 'nuts'],
    ['A yogurt', 0, 'cold soft sweet', 'dairy'],
    ['Cereal with milk', 0, 'cold crunchy sweet', 'dairy gluten'],
    ['Bread with peanut butter', 0, 'cold soft plain', 'gluten nuts'],
    ['Bread with cheese', 0, 'cold soft salty plain', 'gluten dairy'],
    ['A handful of nuts', 0, 'cold crunchy salty', 'nuts'],
    ['Hummus with carrots or crackers', 0, 'cold crunchy salty', 'gluten'],
    ['Leftovers, cold from the fridge', 0, 'cold', ''],
    ['A granola or cereal bar', 0, 'crunchy sweet', 'gluten nuts'],
    ['Rice cakes, plain or with whatever is there', 0, 'cold crunchy plain', ''],
    ['Tuna from the can with crackers', 0, 'cold salty', 'meat gluten'],
    ['Olives and whatever else is in the jar', 0, 'cold salty', ''],
    ['A glass of milk and a cookie', 0, 'cold sweet', 'dairy gluten'],
    ['Applesauce or a fruit pouch', 0, 'cold soft sweet', ''],
    ['Toast with butter', 1, 'warm crunchy plain', 'gluten dairy'],
    ['Beans on toast', 1, 'warm soft salty', 'gluten'],
    ['Microwave rice with soy sauce', 1, 'warm soft salty plain', 'gluten'],
    ['Canned or carton soup', 1, 'warm soft salty', 'gluten dairy'],
    ['Instant noodles', 1, 'warm soft salty', 'gluten'],
    ['Instant oatmeal', 1, 'warm soft sweet plain', 'gluten'],
    ['Scrambled eggs', 1, 'warm soft salty', 'egg dairy'],
    ['A cheese wrap, folded in a pan', 1, 'warm soft salty', 'gluten dairy'],
    ['A sandwich with two things in it', 1, 'cold soft', 'gluten'],
    ['Leftovers, warmed up', 1, 'warm', ''],
    ['A smoothie from frozen fruit', 1, 'cold soft sweet', ''],
    ['A microwave potato with salt and oil', 1, 'warm soft salty plain', ''],
    ['A frozen burrito', 1, 'warm salty', 'gluten meat dairy'],
    ['Edamame or peas from the freezer', 1, 'warm salty', ''],
    ['Pasta with whatever sauce is open', 2, 'warm soft salty', 'gluten'],
    ['Pasta with butter and cheese', 2, 'warm soft salty plain', 'gluten dairy'],
    ['Frozen cheese pizza', 2, 'warm crunchy salty', 'gluten dairy'],
    ['Fish sticks or nuggets', 2, 'warm crunchy salty', 'meat gluten'],
    ['Rice with a fried egg', 2, 'warm soft salty', 'egg'],
    ['Oven fries', 2, 'warm crunchy salty', ''],
    ['Ravioli or tortellini from the packet', 2, 'warm soft salty', 'gluten dairy egg'],
    ['Frozen vegetables and rice in one pan', 2, 'warm soft', ''],
    ['An omelet with anything in it', 2, 'warm soft salty', 'egg'],
    ['Pancakes from a mix', 2, 'warm soft sweet', 'gluten egg dairy'],
  ];

  const field = (id) => document.getElementById(id);
  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  };
  const blank = () => ({ now: 'choose', effort: '0', feels: [], avoid: [], five: ['', '', '', '', ''] });
  let state = blank();
  let seen = [];
  let current = null;
  let timer = null;

  const save = () => {
    try { localStorage.setItem(STORE, JSON.stringify(state)); } catch (e) { /* unavailable */ }
  };

  function pills(wrapId, list, key, single) {
    const wrap = field(wrapId);
    wrap.replaceChildren();
    list.forEach(([id, label]) => {
      const lab = el('label', 'ti-pill');
      const box = el('input');
      box.type = single ? 'radio' : 'checkbox';
      if (single) box.name = wrapId;
      box.value = id;
      box.checked = single ? state[key] === id : state[key].includes(id);
      box.addEventListener('change', () => {
        if (single) state[key] = id;
        else {
          state[key] = state[key].filter(x => x !== id);
          if (box.checked) state[key].push(id);
        }
        seen = [];
        save();
        suggest();
      });
      lab.append(box, el('span', '', label));
      wrap.appendChild(lab);
    });
  }

  const mine = () => state.five.map(s => s.trim()).filter(Boolean);

  function pool() {
    // Past hungry means no preparation, whatever the effort setting says.
    const max = state.now === 'rescue' ? 0 : Number(state.effort);
    const ok = FOODS.filter(f => f[1] <= max && !state.avoid.some(a => f[3].split(' ').includes(a)));
    const fits = ok.filter(f => state.feels.every(x => f[2].split(' ').includes(x)));
    const some = ok.filter(f => state.feels.some(x => f[2].split(' ').includes(x)));
    const chosen = !state.feels.length ? ok : fits.length ? fits : some.length ? some : ok;
    return chosen.map(f => f[0]);
  }

  function suggest() {
    const own = mine().filter(x => !seen.includes(x));
    let options = own;
    let from = 'From your own five';
    if (!own.length) {
      options = pool().filter(x => !seen.includes(x));
      from = 'Something easy';
    }
    if (!options.length) {
      seen = [];
      current = null;
      field('we-from').textContent = 'That was everything';
      field('we-food').textContent = mine()[0] || 'Order or buy something you have had before';
      field('we-note').textContent = 'You have seen the whole list. Take this one, or have whatever you ate last time you were stuck.';
      return;
    }
    current = options[Math.floor(Math.random() * options.length)];
    field('we-from').textContent = from;
    field('we-food').textContent = current;
    field('we-note').textContent = state.now === 'rescue'
      ? 'Or the first edible thing you see. It does not have to be a meal.'
      : state.now === 'low' ? 'A few bites count. You can stop there.' : 'Good enough is enough. You can have something else later.';
  }

  function stopTimer(msg) {
    if (timer) clearInterval(timer);
    timer = null;
    field('we-timer').textContent = 'I\'m eating: start 10 minutes';
    field('we-timer-out').textContent = msg || '';
  }

  function startTimer() {
    if (timer) { stopTimer(''); return; }
    const end = Date.now() + 600000;
    field('we-timer').textContent = 'Stop the timer';
    const show = () => {
      const left = Math.max(0, Math.round((end - Date.now()) / 1000));
      field('we-timer-out').textContent = Math.floor(left / 60) + ':' + String(left % 60).padStart(2, '0') + ' left. Eat, sit down, decide nothing yet.';
      if (!left) stopTimer('Ten minutes. Still hungry? Have more, or a proper meal. Fine now? Carry on.');
    };
    show();
    timer = setInterval(show, 1000);
  }

  function fives() {
    const wrap = field('we-five');
    wrap.replaceChildren();
    state.five.forEach((v, i) => {
      const input = el('input', 'ti-input');
      input.type = 'text';
      input.value = v;
      input.placeholder = ['For example: toast and eggs', 'Second', 'Third', 'Fourth', 'Fifth'][i];
      input.setAttribute('aria-label', 'Food ' + (i + 1) + ' that is usually fine');
      input.addEventListener('input', () => { state.five[i] = input.value; save(); });
      input.addEventListener('change', () => { seen = []; suggest(); });
      wrap.appendChild(input);
    });
  }

  function sheet(empty) {
    const s = field('we-sheet');
    s.replaceChildren();
    s.appendChild(el('h1', '', 'Food for when I can\'t decide'));
    s.appendChild(el('p', 'sheet-sub', 'Put this on the fridge. Pick one, start, and stop deciding.'));
    const list = el('div', 'sheet-block');
    list.appendChild(el('h2', '', 'Five foods that are usually fine'));
    state.five.forEach((v, i) => {
      list.appendChild(el('p', 'we-sheet-food', (i + 1) + '. ' + (empty ? '' : v)));
      list.appendChild(el('div', 'sheet-line'));
    });
    s.appendChild(list);
    const ask = el('div', 'sheet-block');
    ask.appendChild(el('h2', '', 'Still stuck? Two minutes, three questions'));
    ['Is there something I know I like?', 'What is the easiest food here?', 'What have I ordered or bought before?']
      .forEach((q, i) => ask.appendChild(el('p', '', (i + 1) + '. ' + q)));
    ask.appendChild(el('p', '', 'Take the first answer you get.'));
    s.appendChild(ask);
    const res = el('div', 'sheet-block');
    res.appendChild(el('h2', '', 'Too hungry to think'));
    res.appendChild(el('p', '', 'Stop what you are doing. Go to the kitchen. Eat the first edible thing. Wait ten minutes, then decide what is next.'));
    res.appendChild(el('p', '', 'If you have diabetes and feel shaky, follow your plan for low blood sugar first.'));
    s.appendChild(res);
  }

  function fill() {
    pills('we-now', STATES, 'now', true);
    pills('we-effort', EFFORTS, 'effort', true);
    pills('we-feels', FEELS, 'feels', false);
    pills('we-avoid', AVOIDS, 'avoid', false);
    fives();
    suggest();
  }

  field('we-next').addEventListener('click', () => { if (current) seen.push(current); suggest(); });
  field('we-timer').addEventListener('click', startTimer);
  field('we-print').addEventListener('click', () => { sheet(false); window.print(); });
  field('we-print-blank').addEventListener('click', () => { sheet(true); window.print(); });
  field('we-reset').addEventListener('click', () => {
    if (!window.confirm('Clear your foods and choices?')) return;
    stopTimer('');
    try { localStorage.removeItem(STORE); } catch (e) { /* unavailable */ }
    state = blank();
    seen = [];
    fill();
  });

  try {
    const saved = JSON.parse(localStorage.getItem(STORE) || 'null');
    if (saved && typeof saved === 'object') {
      state = Object.assign(blank(), saved);
      if (!Array.isArray(state.five) || state.five.length !== 5) state.five = blank().five;
      ['feels', 'avoid'].forEach(k => { if (!Array.isArray(state[k])) state[k] = []; });
    }
  } catch (e) { /* ignore */ }
  sheet(false);
  fill();
})();
