// Monthly bill tracker. Runs entirely in the browser; nothing is sent anywhere.
// Bills are listed once with a due day; each month keeps its own record of what
// was paid. Autopay bills count as paid once their day has passed. Prints a
// twelve-month grid for the year on screen.
(function () {
  const form = document.getElementById('bt-form');
  if (!form) return;

  const field = (id) => document.getElementById(id);
  const billsEl = field('bt-bills');
  const monthEl = field('bt-month');
  const currency = field('bt-currency');
  const sheet = field('bt-sheet');
  const out = {
    due: field('bt-due'), total: field('bt-total'), paid: field('bt-paid'),
    summary: field('bt-summary'), label: field('bt-label'), monthName: field('bt-month-name'),
  };
  const STORE = 'bill-tracker';
  const COMMON = [['Rent or mortgage', 1], ['Electricity', 15], ['Water', 20], ['Phone', 10], ['Internet', 12], ['Insurance', 5]];
  const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];

  const now = new Date();
  let view = { y: now.getFullYear(), m: now.getMonth() };
  let bills = [];
  let paid = {};
  let nextId = 1;

  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  };
  const key = (y, m) => y + '-' + String(m + 1).padStart(2, '0');
  const daysIn = (y, m) => new Date(y, m + 1, 0).getDate();
  const dueDay = (b, y, m) => Math.min(Math.max(1, Math.round(b.day) || 1), daysIn(y, m));
  const named = () => bills.filter(b => b.name.trim());
  const ordinal = (n) => n + ([, 'st', 'nd', 'rd'][(n % 100 >> 3 ^ 1) && n % 10] || 'th');
  const money = (v) => {
    try {
      return new Intl.NumberFormat(undefined, { style: 'currency', currency: currency.value, maximumFractionDigits: 2 }).format(v);
    } catch (e) { return v.toFixed(2); }
  };

  // Where the given month sits relative to today: -1 past, 0 current, 1 future.
  const when = (y, m) => (y * 12 + m) - (now.getFullYear() * 12 + now.getMonth());
  function isPaid(b, y, m) {
    const rec = paid[key(y, m)] || {};
    if (b.id in rec) return rec[b.id];
    if (!b.auto) return false;
    const rel = when(y, m);
    return rel < 0 || (rel === 0 && dueDay(b, y, m) <= now.getDate());
  }
  function isLate(b, y, m) {
    if (isPaid(b, y, m)) return false;
    const rel = when(y, m);
    return rel < 0 || (rel === 0 && dueDay(b, y, m) < now.getDate());
  }

  const save = () => {
    try {
      localStorage.setItem(STORE, JSON.stringify({ bills: bills, paid: paid, currency: currency.value }));
    } catch (e) { /* unavailable */ }
  };

  // ------------------------------------------------------------ bills

  function addBill(name, day) {
    bills.push({ id: 'b' + (nextId++), name: name || '', amount: '', day: day || 1, auto: false });
  }

  function input(type, value, label, cls) {
    const i = el('input', cls);
    i.type = type;
    i.value = value;
    i.setAttribute('aria-label', label);
    return i;
  }

  function renderBills() {
    billsEl.replaceChildren();
    if (!bills.length) {
      billsEl.appendChild(el('p', 'calc-blurb', 'No bills yet. Add them one at a time, or start with the common ones and change them.'));
      return;
    }
    bills.forEach((b) => {
      const row = el('div', 'bt-row');
      const name = input('text', b.name, 'Bill name');
      name.placeholder = 'For example: phone';
      name.addEventListener('input', () => { b.name = name.value; update(); });
      const amt = input('number', b.amount, 'Amount', 'bt-amt');
      amt.min = '0'; amt.step = '0.01'; amt.inputMode = 'decimal'; amt.placeholder = '0';
      amt.addEventListener('input', () => { b.amount = amt.value; update(); });
      const day = input('number', b.day, 'Due day of the month');
      day.min = '1'; day.max = '31'; day.inputMode = 'numeric';
      day.addEventListener('input', () => { b.day = Number(day.value) || 1; update(); });
      const autoWrap = el('label', 'bt-auto');
      const auto = input('checkbox', '', 'On autopay');
      auto.checked = !!b.auto;
      auto.addEventListener('change', () => { b.auto = auto.checked; update(); });
      autoWrap.appendChild(auto);
      const remove = el('button', 'sub-remove', '×');
      remove.type = 'button';
      remove.setAttribute('aria-label', 'Remove ' + (b.name || 'bill'));
      remove.addEventListener('click', () => {
        bills = bills.filter(x => x !== b);
        renderBills();
        update();
      });
      row.append(name, amt, day, autoWrap, remove);
      billsEl.appendChild(row);
    });
  }

  // ------------------------------------------------------------ month

  function renderMonth() {
    const { y, m } = view;
    out.monthName.textContent = MONTHS[m] + ' ' + y;
    monthEl.replaceChildren();
    const list = named().slice().sort((a, b) => dueDay(a, y, m) - dueDay(b, y, m));
    if (!list.length) {
      monthEl.appendChild(el('li', 'calc-blurb', 'Your bills for the month appear here.'));
      return;
    }
    list.forEach(b => {
      const li = el('li');
      const p = isPaid(b, y, m);
      li.className = p ? 'is-paid' : isLate(b, y, m) ? 'is-late' : '';
      const label = el('label');
      const box = input('checkbox', '', 'Paid: ' + b.name);
      box.checked = p;
      box.addEventListener('change', () => {
        const k = key(y, m);
        paid[k] = paid[k] || {};
        paid[k][b.id] = box.checked;
        update();
      });
      const day = dueDay(b, y, m);
      const tag = p ? (b.auto && !((paid[key(y, m)] || {})[b.id]) ? 'autopay' : 'paid')
        : isLate(b, y, m) ? 'overdue, was due the ' + ordinal(day) : 'due the ' + ordinal(day);
      label.append(box, el('span', 'bt-name', b.name), el('span', 'bt-when', tag),
        el('span', 'bt-when', Number(b.amount) ? money(Number(b.amount)) : ''));
      li.appendChild(label);
      monthEl.appendChild(li);
    });
  }

  function renderSummary() {
    const { y, m } = view;
    const list = named();
    const amount = (b) => Number(b.amount) || 0;
    const total = list.reduce((s, b) => s + amount(b), 0);
    const paidSum = list.filter(b => isPaid(b, y, m)).reduce((s, b) => s + amount(b), 0);
    out.label.textContent = when(y, m) === 0 ? 'This month' : MONTHS[m] + ' ' + y;
    out.total.textContent = money(total);
    out.paid.textContent = money(paidSum);
    out.due.textContent = money(total - paidSum);
    out.summary.replaceChildren();
    if (!list.length) {
      out.summary.appendChild(el('p', 'calc-empty', 'Add your bills to see what is due.'));
      return;
    }
    const open = list.filter(b => !isPaid(b, y, m)).sort((a, b) => dueDay(a, y, m) - dueDay(b, y, m));
    const late = open.filter(b => isLate(b, y, m));
    if (!open.length) {
      out.summary.appendChild(el('p', 'calc-top-tip', 'Everything for ' + MONTHS[m] + ' is paid.'));
      return;
    }
    if (late.length) {
      out.summary.appendChild(el('p', 'calc-top-tip',
        late.length + (late.length === 1 ? ' bill is' : ' bills are') + ' past the due day. If you pay one late, it can be worth calling to ask whether they will waive the fee.'));
    }
    const ul = el('ul', 'calc-top-list');
    open.slice(0, 5).forEach(b => {
      const li = el('li');
      const head = el('div', 'calc-top-head');
      head.append(el('span', '', b.name), el('span', 'calc-top-sum', 'the ' + ordinal(dueDay(b, y, m))));
      li.appendChild(head);
      ul.appendChild(li);
    });
    out.summary.appendChild(ul);
    const manual = list.filter(b => !b.auto).length;
    if (manual) {
      const tip = el('p', 'calc-top-tip', manual + ' of your bills depend on you remembering. Each one you move to autopay is one less thing to track.');
      out.summary.appendChild(tip);
    }
  }

  // ------------------------------------------------------------ print

  function renderSheet() {
    const y = view.y;
    sheet.replaceChildren();
    sheet.appendChild(el('h1', '', 'Bill tracker ' + y));
    sheet.appendChild(el('p', 'sheet-sub', 'Tick each box when that bill is paid. A means autopay.'));
    const table = el('table', 'bt-sheet-table');
    const head = el('tr');
    head.appendChild(el('th', '', 'Bill (due day)'));
    MONTHS.forEach(n => head.appendChild(el('th', '', n.slice(0, 3))));
    table.appendChild(head);
    const list = named().slice().sort((a, b) => a.day - b.day);
    const rows = list.length ? list : Array.from({ length: 10 }, () => null);
    rows.forEach(b => {
      const tr = el('tr');
      tr.appendChild(el('td', '', b ? b.name + ' (' + ordinal(Math.round(b.day) || 1) + ')' + (Number(b.amount) ? ' ' + money(Number(b.amount)) : '') + (b.auto ? ' A' : '') : ''));
      MONTHS.forEach((_, m) => {
        const marked = b && (paid[key(y, m)] || {})[b.id];
        tr.appendChild(el('td', '', marked ? '✓' : ''));
      });
      table.appendChild(tr);
    });
    for (let i = 0; i < 3 && list.length; i++) {
      const tr = el('tr');
      for (let c = 0; c < 13; c++) tr.appendChild(el('td', '', ''));
      table.appendChild(tr);
    }
    sheet.appendChild(table);
  }

  function update() {
    renderMonth();
    renderSummary();
    renderSheet();
    save();
  }

  // ------------------------------------------------------------ events

  field('bt-add').addEventListener('click', () => {
    addBill();
    renderBills();
    const inputs = billsEl.querySelectorAll('.bt-row input[type="text"]');
    inputs[inputs.length - 1].focus();
  });
  field('bt-common').addEventListener('click', () => {
    const have = new Set(bills.map(b => b.name.trim().toLowerCase()));
    COMMON.forEach(([n, d]) => { if (!have.has(n.toLowerCase())) addBill(n, d); });
    renderBills();
    update();
  });
  field('bt-prev').addEventListener('click', () => { view = view.m ? { y: view.y, m: view.m - 1 } : { y: view.y - 1, m: 11 }; update(); });
  field('bt-next').addEventListener('click', () => { view = view.m < 11 ? { y: view.y, m: view.m + 1 } : { y: view.y + 1, m: 0 }; update(); });
  currency.addEventListener('change', update);
  field('bt-print').addEventListener('click', () => { renderSheet(); window.print(); });
  field('bt-reset').addEventListener('click', () => {
    if (!window.confirm('Clear all your bills and ticks?')) return;
    bills = [];
    paid = {};
    renderBills();
    update();
  });

  // ------------------------------------------------------------ init

  try {
    const saved = JSON.parse(localStorage.getItem(STORE) || '{}');
    bills = Array.isArray(saved.bills) ? saved.bills : [];
    paid = saved.paid || {};
    if (saved.currency) currency.value = saved.currency;
  } catch (e) { /* fresh start */ }
  bills.forEach(b => { const n = Number(String(b.id).slice(1)); if (n >= nextId) nextId = n + 1; });
  renderBills();
  update();
})();
