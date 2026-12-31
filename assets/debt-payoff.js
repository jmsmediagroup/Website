// ADHD Debt Payoff planner. Runs entirely in the browser; nothing is sent anywhere.
// Gives the same answers as the downloadable spreadsheet (make_debt_xlsx.py): each month
// interest is added and rounded to the cent, every debt gets its minimum, and what is left of
// the monthly total goes to the first debt in the order that still has a balance.
(function () {
  const cents = (n) => Math.round((n + Number.EPSILON) * 100) / 100;
  const LIMIT = 600; // months

  function order(debts, method) {
    const list = debts.map((d, i) => ({ ...d, i })).filter(d => d.balance > 0);
    return list.sort((a, b) => (method === 'high' ? b.rate - a.rate : a.balance - b.balance) || a.i - b.i);
  }

  // keepTotal: a cleared debt's minimum rolls on to the next one. Without it, only minimums are paid.
  function simulate(debts, extra, method, keepTotal) {
    const list = order(debts, method).map(d => ({ name: d.name, left: d.balance, rate: d.rate / 1200, min: d.min, month: 0 }));
    const total = list.reduce((s, d) => s + d.min, 0) + extra;
    let interest = 0;
    let month = 0;
    while (list.some(d => d.left > 0) && month < LIMIT) {
      month += 1;
      let paid = 0;
      list.forEach(d => {
        const owed = cents(d.left * (1 + d.rate));
        interest += owed - d.left;
        d.pay = Math.min(owed, d.min);
        d.owed = owed;
        paid += d.pay;
      });
      let pool = keepTotal ? total - paid : 0;
      list.forEach(d => {
        const more = Math.max(0, Math.min(d.owed - d.pay, pool));
        pool -= more;
        const before = d.left;
        d.left = cents(d.owed - d.pay - more);
        if (before > 0 && d.left === 0) d.month = month;
      });
    }
    const done = list.every(d => d.left === 0);
    return { list, total, done, months: done ? month : null, interest: cents(interest) };
  }

  if (typeof module !== 'undefined' && module.exports) { module.exports = { simulate, order }; return; }

  const form = document.getElementById('debt-form');
  if (!form) return;
  const field = (id) => document.getElementById(id);
  const rows = field('debt-rows');
  const currency = field('debt-currency');
  const extraInput = field('debt-extra');
  const method = field('debt-method');
  const summary = field('debt-summary');
  const STORE = 'adhd-debt-payoff';

  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  };
  const num = (input) => {
    const n = parseFloat(String(input.value).replace(/[^0-9.]/g, ''));
    return Number.isFinite(n) && n > 0 ? n : 0;
  };
  const money = (value) => {
    try {
      return new Intl.NumberFormat(undefined, { style: 'currency', currency: currency.value, maximumFractionDigits: 0 }).format(value);
    } catch (e) { return value.toFixed(0); }
  };
  const span = (months) => {
    const y = Math.floor(months / 12);
    const m = months % 12;
    const parts = [];
    if (y) parts.push(y + (y === 1 ? ' year' : ' years'));
    if (m) parts.push(m + (m === 1 ? ' month' : ' months'));
    return parts.join(' ');
  };
  const monthName = (n) => {
    const now = new Date();
    return new Date(now.getFullYear(), now.getMonth() + n, 1).toLocaleDateString(undefined, { month: 'long', year: 'numeric' });
  };

  const COLUMNS = [
    ['name', 'What is it?', 'Debt name', 'text'], ['balance', 'Balance', 'Balance', 'decimal'],
    ['rate', '%', 'Interest percent a year', 'decimal'], ['min', 'Minimum', 'Minimum payment a month', 'decimal'],
  ];

  function addDebt(saved) {
    const row = el('div', 'bud-row debt-row');
    COLUMNS.forEach(([key, placeholder, label, mode]) => {
      const input = el('input', 'debt-' + key);
      input.type = 'text';
      if (mode === 'decimal') input.inputMode = 'decimal';
      input.placeholder = placeholder;
      input.setAttribute('aria-label', label);
      input.value = (saved && saved[key]) || '';
      row.appendChild(input);
    });
    const remove = el('button', 'sub-remove', '×');
    remove.type = 'button';
    remove.setAttribute('aria-label', 'Remove this debt');
    remove.addEventListener('click', () => { row.remove(); update(); });
    row.appendChild(remove);
    rows.appendChild(row);
    return row;
  }

  const read = () => Array.from(rows.querySelectorAll('.debt-row')).map((row, i) => {
    const get = (k) => row.querySelector('.debt-' + k);
    return { name: get('name').value.trim() || 'Debt ' + (i + 1), balance: num(get('balance')), rate: num(get('rate')), min: num(get('min')) };
  });

  function update() {
    const debts = read().filter(d => d.balance > 0);
    const extra = num(extraInput);
    const plan = simulate(debts, extra, method.value, true);
    const owed = debts.reduce((s, d) => s + d.balance, 0);
    field('debt-owed').textContent = money(owed);
    field('debt-monthly').textContent = money(plan.total);
    summary.replaceChildren();
    const free = field('debt-free');

    if (!debts.length) {
      free.textContent = 'Not yet';
      summary.appendChild(el('p', 'calc-empty', 'Enter a balance, a rate and a minimum payment to see your plan.'));
    } else if (!plan.done) {
      free.textContent = 'No end date';
      summary.appendChild(el('p', 'calc-empty', plan.total
        ? 'At this monthly total the debts last more than fifty years, or keep growing, because the interest takes most of the payment. Check the figures. If they are right, a free debt adviser can help.'
        : 'Add the minimum payment for each debt.'));
      const a = el('a', 'calc-top-link', 'Free debt advice by country');
      a.href = '/resources/#money';
      summary.appendChild(a);
    } else {
      free.textContent = monthName(plan.months);
      const facts = el('ul', 'sub-summary-list');
      facts.appendChild(el('li', null, 'That is ' + span(plan.months) + ' from now, with ' + money(plan.interest) + ' in interest.'));
      const floor = simulate(debts, 0, method.value, false);
      if (floor.done && floor.months > plan.months) {
        facts.appendChild(el('li', null, span(floor.months - plan.months) + ' sooner than paying each minimum on its own, and '
          + money(floor.interest - plan.interest) + ' less interest.'));
      } else if (!floor.done) {
        facts.appendChild(el('li', null, 'On the minimums alone, at least one of these debts would not clear.'));
      }
      summary.append(facts, el('div', 'calc-label debt-order-label', 'Pay the extra in this order'));
      const list = el('ol', 'debt-order');
      plan.list.forEach(d => {
        const li = el('li');
        li.append(el('strong', null, d.name), el('span', null, 'cleared ' + monthName(d.month)));
        list.appendChild(li);
      });
      summary.appendChild(list);
    }

    const saved = Array.from(rows.querySelectorAll('.debt-row')).map(row =>
      Object.fromEntries(COLUMNS.map(([k]) => [k, row.querySelector('.debt-' + k).value])));
    try {
      localStorage.setItem(STORE, JSON.stringify({ currency: currency.value, extra: extraInput.value, method: method.value, debts: saved }));
    } catch (e) { /* unavailable */ }
  }

  let saved = {};
  try { saved = JSON.parse(localStorage.getItem(STORE) || '{}'); } catch (e) { /* unavailable */ }
  if (saved.currency) currency.value = saved.currency;
  if (saved.method) method.value = saved.method;
  if (saved.extra) extraInput.value = saved.extra;
  if (saved.debts && saved.debts.length) saved.debts.forEach(addDebt);
  else for (let i = 0; i < 3; i++) addDebt();

  field('debt-add').addEventListener('click', () => { addDebt().querySelector('input').focus(); update(); });
  field('debt-reset').addEventListener('click', () => {
    rows.replaceChildren();
    extraInput.value = '';
    for (let i = 0; i < 3; i++) addDebt();
    update();
  });
  field('debt-print').addEventListener('click', () => window.print());
  form.addEventListener('input', update);
  form.addEventListener('submit', (e) => e.preventDefault());
  update();
})();
