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
