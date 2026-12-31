// Biweekly (paycheck) budget. Runs entirely in the browser; nothing is sent anywhere.
// Gives the same answers as the downloadable spreadsheet (make_paycheck_xlsx.py): a bill belongs to
// the paycheck that arrives on or before its due day, and when a later paycheck can't cover its own
// bills, the missing amount is kept back from the paychecks before it.
(function () {
  const DAY = 86400000;
  const AHEAD = 13; // paychecks looked at; the page shows the first six
  const utc = (y, m, d) => Date.UTC(y, m, d);
  const monthEnd = (y, m) => new Date(Date.UTC(y, m + 1, 0)).getUTCDate();
  const parts = (t) => { const d = new Date(t); return [d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate()]; };

  // Returns count + 1 paydays, starting with the paycheck you are living on today.
  function paydays(how, anchor, today, count) {
    const out = [];
    if (how === 'biweekly' || how === 'weekly') {
      const step = (how === 'weekly' ? 7 : 14) * DAY;
      let t = anchor;
      if (t < today) t += Math.floor((today - t) / step) * step;
      for (let i = 0; i <= count; i++) out.push(t + i * step);
      return out;
    }
    const [y, m] = parts(today);
    const all = [];
    for (let k = -1; all.length < count + 5; k++) {
      const first = utc(y, m + k, 1);
      const [yy, mm] = parts(first);
      if (how === 'first') all.push(first, utc(yy, mm, 15));
      else all.push(utc(yy, mm, 15), utc(yy, mm, monthEnd(yy, mm)));
    }
    let start = 0;
    while (all[start + 1] <= today) start++;
    return all.slice(start, start + count + 1);
  }

  function dueBetween(day, from, to) {
    const out = [];
    const [y, m] = parts(from);
    for (let k = 0; k < 3; k++) {
      const [yy, mm] = parts(utc(y, m + k, 1));
      const t = utc(yy, mm, Math.min(day, monthEnd(yy, mm)));
      if (t >= from && t < to) out.push(t);
    }
    return out;
  }

  function plan(pay, aside, bills, days) {
    const checks = [];
    for (let i = 0; i < days.length - 1; i++) {
      const due = [];
      bills.forEach(b => dueBetween(b.day, days[i], days[i + 1]).forEach(t => due.push({ name: b.name, cost: b.cost, date: t })));
      due.sort((a, b) => a.date - b.date);
      checks.push({ from: days[i], to: days[i + 1], due, bills: due.reduce((s, d) => s + d.cost, 0) });
    }
    let short = 0;
    for (let i = checks.length - 1; i >= 0; i--) {
      const c = checks[i];
      c.keep = short;
      short = Math.max(0, c.bills + aside + c.keep - pay);
      c.short = short;
      c.free = Math.max(0, pay - c.bills - aside - c.keep);
    }
    return checks;
  }

  // The first month from now on in which three paychecks land.
  function threeMonth(days) {
    const n = {};
    days.forEach(t => { const [y, m] = parts(t); const k = y * 12 + m; n[k] = (n[k] || 0) + 1; });
    const k = Object.keys(n).map(Number).sort((a, b) => a - b).find(x => n[x] === 3);
    return k === undefined ? null : utc(Math.floor(k / 12), k % 12, 1);
  }

  if (typeof module !== 'undefined' && module.exports) { module.exports = { paydays, plan, threeMonth, AHEAD }; return; }

  const form = document.getElementById('pay-form');
  if (!form) return;
  const field = (id) => document.getElementById(id);
  const rows = field('pay-bills');
  const STORE = 'adhd-paycheck-budget';
  const SHOW = 6;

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
  const money = (value, down) => {
    const v = down ? Math.floor(value) : value;
    try {
      return new Intl.NumberFormat(undefined, { style: 'currency', currency: field('pay-currency').value, maximumFractionDigits: 0 }).format(v);
    } catch (e) { return v.toFixed(0); }
  };
  const date = (t, opts) => new Date(t).toLocaleDateString(undefined, Object.assign({ timeZone: 'UTC' }, opts || { day: 'numeric', month: 'short' }));

  const COLUMNS = [['name', 'What is it?', 'Bill name'], ['cost', '0', 'Amount each month'], ['day', '1-31', 'Day of the month it is due']];

  function addBill(saved) {
    const row = el('div', 'bud-row pay-row');
    COLUMNS.forEach(([key, placeholder, label]) => {
      const input = el('input', 'pay-' + key);
      input.type = 'text';
      if (key !== 'name') input.inputMode = key === 'day' ? 'numeric' : 'decimal';
      input.placeholder = placeholder;
      input.setAttribute('aria-label', label);
      input.value = (saved && saved[key]) || '';
      row.appendChild(input);
    });
    const remove = el('button', 'sub-remove', '×');
    remove.type = 'button';
    remove.setAttribute('aria-label', 'Remove this bill');
    remove.addEventListener('click', () => { row.remove(); update(); });
    row.appendChild(remove);
    rows.appendChild(row);
    return row;
  }

  function card(c) {
    const box = el('section', 'pay-card');
    box.appendChild(el('h3', null, date(c.from, { weekday: 'short', day: 'numeric', month: 'short' })));
    const list = el('ul');
    const line = (name, value, cls) => {
      const li = el('li', cls);
      li.append(el('span', null, name), el('span', null, value));
      list.appendChild(li);
    };
    c.due.forEach(d => line(d.name + ', ' + date(d.date), money(d.cost)));
    if (!c.due.length) line('No bills from this one', '');
    if (c.keep > 0) line('Keep back for the next paycheck', money(c.keep), 'pay-keep');
    box.appendChild(list);
    box.appendChild(el('p', 'pay-left', c.short > 0 ? 'Needs ' + money(c.short) + ' from earlier pay' : money(c.free, true) + ' to spend'));
    return box;
  }

  function update() {
    const how = field('pay-how').value;
    const byDate = how === 'biweekly' || how === 'weekly';
    field('pay-date-row').hidden = !byDate;
    const now = new Date();
    const today = utc(now.getFullYear(), now.getMonth(), now.getDate());
    const typed = Date.parse(field('pay-date').value + 'T00:00:00Z');
    const pay = num(field('pay-amount'));
    const aside = num(field('pay-aside'));
    const all = Array.from(rows.querySelectorAll('.pay-row')).map((row, i) => ({
      name: row.querySelector('.pay-name').value.trim() || 'Bill ' + (i + 1),
      cost: num(row.querySelector('.pay-cost')), day: Math.min(31, Math.floor(num(row.querySelector('.pay-day')))),
    })).filter(b => b.cost);
    const bills = all.filter(b => b.day);
    const summary = field('pay-summary');
    const cards = field('pay-cards');
    summary.replaceChildren();
    cards.replaceChildren();
    const ready = pay && (!byDate || (Number.isFinite(typed) && typed > utc(2000, 0, 1)));
    field('pay-plan').hidden = !ready;

    if (!ready) {
      field('pay-free').textContent = money(0);
      field('pay-until').textContent = '';
      field('pay-week').textContent = money(0);
      field('pay-now').textContent = money(0);
      summary.appendChild(el('p', 'calc-empty', 'Enter your pay and a payday to see what this paycheck has to cover.'));
    } else {
      const days = paydays(how, typed, today, AHEAD);
      const checks = plan(pay, aside, bills, days);
      const first = checks[0];
      field('pay-free').textContent = money(first.free, true);
      field('pay-until').textContent = ' until ' + date(first.to);
      field('pay-week').textContent = money(first.free / ((first.to - first.from) / DAY / 7), true);
      field('pay-now').textContent = money(first.bills);
      const facts = el('ul', 'sub-summary-list');
      if (first.short > 0) {
        const out = checks.reduce((s, c) => s + c.bills + aside, 0);
        facts.appendChild(el('li', null, out > pay * checks.length
          ? 'Over the next ' + checks.length + ' paychecks, your bills and set-asides come to more than your pay. Something has to change: a bill, the amount you set aside, or what comes in.'
          : 'This paycheck is ' + money(first.short) + ' short for what it has to cover, so that has to come from money you already have. Moving a due date can fix it. Your pay does cover your bills over the next ' + checks.length + ' paychecks.'));
        const a = el('a', 'calc-top-link', 'Free money advice by country');
        a.href = '/resources/#money';
        summary.append(facts, a);
      } else {
        if (first.keep > 0) facts.appendChild(el('li', null, 'Keep ' + money(first.keep) + ' back. The next paycheck has more bills than it can cover.'));
        const next = first.due.find(d => d.date >= today);
        if (next) facts.appendChild(el('li', null, 'Next bill: ' + next.name + ', ' + money(next.cost) + ' on ' + date(next.date) + '.'));
        if (how === 'biweekly') {
          const t = threeMonth(paydays(how, typed, today, 26).filter(d => d >= utc(now.getFullYear(), now.getMonth() + 1, 1)));
          if (t) facts.appendChild(el('li', null, 'Your next month with three paychecks: ' + date(t, { month: 'long', year: 'numeric' }) + '.'));
        }
        summary.appendChild(facts);
      }
      if (all.length > bills.length) summary.appendChild(el('p', 'calc-empty', 'Bills without a due day are left out.'));
      checks.slice(0, SHOW).forEach(c => cards.appendChild(card(c)));
    }

    const saved = {
      currency: field('pay-currency').value, how, date: field('pay-date').value, amount: field('pay-amount').value,
      aside: field('pay-aside').value,
      bills: Array.from(rows.querySelectorAll('.pay-row')).map(row => Object.fromEntries(COLUMNS.map(([k]) => [k, row.querySelector('.pay-' + k).value]))),
    };
    try { localStorage.setItem(STORE, JSON.stringify(saved)); } catch (e) { /* unavailable */ }
  }

  let saved = {};
  try { saved = JSON.parse(localStorage.getItem(STORE) || '{}'); } catch (e) { /* unavailable */ }
  ['currency', 'how', 'date', 'amount', 'aside'].forEach(k => { if (saved[k]) field('pay-' + k).value = saved[k]; });
  const blank = () => ['Rent or mortgage', 'Energy', 'Phone'].forEach(name => addBill({ name }));
  if (saved.bills && saved.bills.length) saved.bills.forEach(addBill); else blank();

  field('pay-add').addEventListener('click', () => { addBill().querySelector('input').focus(); update(); });
  field('pay-reset').addEventListener('click', () => {
    rows.replaceChildren();
    ['date', 'amount', 'aside'].forEach(k => { field('pay-' + k).value = ''; });
    blank();
    update();
  });
  field('pay-print').addEventListener('click', () => window.print());
  form.addEventListener('input', update);
  form.addEventListener('submit', (e) => e.preventDefault());
  update();
})();
