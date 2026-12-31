// Email sign-up for the free toolkit. Posts straight from the browser to the public endpoint of
// MailerLite's embedded form "Lead Magnet" (the form's action), as MailerLite's own embed code does.
// That form adds the address to the JMStruijk Readers group with double opt-in; once confirmed,
// MailerLite's automation sends the toolkit email. (A Worker cannot do this: MailerLite answers 403.) On the toolkit page a successful sign-up
// also shows the download links that are marked data-after-signup.
document.querySelectorAll('form.signup-form').forEach((form) => {
  const button = form.querySelector('button');
  const input = form.querySelector('input[type="email"]');
  const label = button.textContent;
  let status = form.parentNode.querySelector('.form-status');
  if (!status) {
    status = document.createElement('p');
    status.className = 'form-status';
    form.insertAdjacentElement('afterend', status);
  }
  status.setAttribute('role', 'status');
  status.setAttribute('aria-live', 'polite');

  const say = (msg, ok) => {
    status.textContent = msg;
    status.classList.toggle('is-error', !ok);
  };

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const email = input.value.trim();
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      say('Please enter a valid email address.', false);
      input.focus();
      return;
    }
    button.disabled = true;
    button.textContent = 'Sending…';
    say('', true);
    try {
      const res = await fetch(form.action, {
        method: 'POST',
        headers: { Accept: 'application/json' },
        body: new URLSearchParams({ 'fields[email]': email, 'ml-submit': '1', anticsrf: 'true' }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok && data.success) {
        form.reset();
        say('Thank you. Check your inbox for an email asking you to confirm your address; the toolkit arrives once you click it. Look in your spam folder if it does not show up.', true);
        document.querySelectorAll('[data-after-signup]').forEach((el) => {
          el.hidden = false;
          if (!el.dataset.shown) { el.dataset.shown = '1'; el.focus({ preventScroll: false }); }
        });
      } else {
        say('That did not work. Please check the address and try again.', false);
      }
    } catch (err) {
      say('The connection failed. Please try again.', false);
    } finally {
      button.disabled = false;
      button.textContent = label;
    }
  });
});

// Share panel: copy buttons, the phone's own share sheet, and a GA event per share (no new data:
// the network name and the page path, which GA already records).
(() => {
  const panel = document.querySelector('.share');
  const track = (method) => { if (window.gtag) gtag('event', 'share', { method, content_type: 'page', item_id: location.pathname }); };
  if (panel) {
    const status = panel.querySelector('.share-status');
    const say = (msg) => { status.textContent = msg; setTimeout(() => { if (status.textContent === msg) status.textContent = ''; }, 4000); };
    const copy = async (text, field) => {
      try { await navigator.clipboard.writeText(text); return true; } catch (e) {}
      if (field) { field.select(); try { return document.execCommand('copy'); } catch (e) {} }
      return false;
    };
    panel.querySelectorAll('.share-copy').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const field = btn.dataset.copy ? panel.querySelector(btn.dataset.copy) : null;
        const text = field ? field.value : btn.dataset.copyText;
        const ok = await copy(text, field);
        say(ok ? 'Copied.' : 'Select the text and copy it by hand.');
        if (ok) track(field ? field.id.replace('share-', 'copy-') : 'copy-link');
      });
    });
    panel.querySelectorAll('.share-net').forEach((a) => a.addEventListener('click', () => track(a.dataset.net)));
    const native = panel.querySelector('.share-native');
    if (navigator.share) {
      native.hidden = false;
      native.addEventListener('click', async () => {
        try { await navigator.share({ title: document.title, url: location.origin + location.pathname }); track('native'); } catch (e) {}
      });
    }
  }
  // Inside someone else's page, every link leaves the iframe instead of loading the site inside it.
  if (document.body.classList.contains('is-embed')) {
    document.querySelectorAll('a[href]').forEach((a) => {
      if (!a.getAttribute('href').startsWith('#')) { a.target = '_blank'; a.rel = 'noopener'; }
    });
  }
})();

// Which page sends readers to Amazon: one GA event per click, with the page path and the book's Amazon number.
document.addEventListener('click', (e) => {
  const a = e.target.closest && e.target.closest('a[href*="amazon.com/"]');
  if (!a || !window.gtag) return;
  const asin = (a.href.match(/\/dp\/([A-Z0-9]{10})/) || [])[1] || 'author-page';
  gtag('event', 'amazon_click', { item_id: asin, content_type: 'book', transport_type: 'beacon' });
});
