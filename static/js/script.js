/* Shared helpers for every page. No inline scripts (CSP), so each page loads its own file. */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];

// html`...` escapes every interpolated value; wrap trusted markup in raw().
class Raw { constructor(v) { this.v = v; } toString() { return this.v; } }
const raw = v => new Raw(v);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const part = v => v instanceof Raw ? v.v : Array.isArray(v) ? v.map(part).join('') : esc(v);
const html = (s, ...v) => new Raw(s.reduce((o, x, i) => o + x + (i < v.length ? part(v[i]) : ''), ''));

let csrfToken = null;
async function api(path, { method = 'GET', body, retried } = {}) {
  const opts = { method, headers: {}, credentials: 'same-origin' };
  if (method !== 'GET') {
    if (!csrfToken) csrfToken = (await (await fetch('/api/csrf', { credentials: 'same-origin' })).json()).token;
    opts.headers['Content-Type'] = 'application/json';
    opts.headers['X-CSRF-Token'] = csrfToken;
    opts.body = JSON.stringify(body || {});
  }
  const res = await fetch(path, opts);
  let data = null;
  try { data = await res.json(); } catch (_) { /* empty body */ }
  if (res.status === 403 && !retried && data?.error?.includes('session expired')) {
    csrfToken = null; return api(path, { method, body, retried: true });
  }
  if (!res.ok) { const e = new Error(data?.error || 'Something went wrong. Please try again.'); e.status = res.status; throw e; }
  return data;
}

const rupees = n => '₹' + Number(n || 0).toLocaleString('en-IN', { maximumFractionDigits: 2 });
const parseDay = d => new Date(String(d).slice(0, 10) + 'T00:00:00');
const fmtDate = d => parseDay(d).toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' });
const fmtTime = t => { const [h, m] = String(t).split(':').map(Number); return `${h % 12 || 12}:${String(m).padStart(2, '0')} ${h < 12 ? 'AM' : 'PM'}`; };
const iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const initials = n => String(n).replace(/^Dr\.?\s*/i, '').split(' ').map(w => w[0]).slice(0, 2).join('').toUpperCase();
const pill = s => html`<span class="pill ${s}">${String(s).replace('_', ' ')}</span>`;

function toast(message, isErr) {
  const t = document.createElement('div');
  t.className = 'toast' + (isErr ? ' err' : ''); t.setAttribute('role', 'status'); t.textContent = message;
  document.body.append(t); setTimeout(() => t.remove(), 4000);
}
const showMsg = (el, text, ok) => { el.className = 'msg ' + (ok ? 'ok' : 'err'); el.textContent = text || ''; };
const render = (el, markup) => { el.innerHTML = String(markup); };
const empty = text => html`<div class="empty">${text}</div>`;

// Only follow same-site relative paths after login.
const safeNext = n => (n && n.startsWith('/') && !n.startsWith('//')) ? n : null;
const dashboardFor = role => ({ patient: '/patient', doctor: '/doctor', admin: '/admin' }[role]);

async function initNav() {
  const me = await api('/api/me').catch(() => ({ authenticated: false }));
  const here = location.pathname;
  const link = (href, label) => html`<li><a href="${href}" ${here === href ? raw('aria-current="page"') : ''}>${label}</a></li>`;
  const items = [link('/doctors', 'Find doctors'), link('/about', 'About'), link('/contact', 'Contact')];
  if (me.authenticated) {
    items.push(link(dashboardFor(me.role), 'My dashboard'));
    items.push(html`<li><button class="linklike" id="logout">Log out</button></li>`);
  } else {
    items.push(link('/login', 'Log in'), html`<li><a class="btn sm gold" href="/register">Sign up</a></li>`);
  }
  render($('#nav-list'), html`${items}`);
  $('#logout')?.addEventListener('click', async () => { await api('/api/logout', { method: 'POST' }); csrfToken = null; location.href = '/'; });
  return me;
}

function tabs(root = document) {
  const btns = $$('[role=tab]', root);
  const select = id => {
    btns.forEach(b => b.setAttribute('aria-selected', b.dataset.tab === id));
    $$('[data-panel]', root).forEach(p => p.hidden = p.dataset.panel !== id);
    document.dispatchEvent(new CustomEvent('tab', { detail: id }));
  };
  btns.forEach(b => b.addEventListener('click', () => select(b.dataset.tab)));
  select(location.hash.slice(1) && btns.some(b => b.dataset.tab === location.hash.slice(1)) ? location.hash.slice(1) : btns[0].dataset.tab);
}

/* Date strip + time chips. onPick(date, slot) fires when a free slot is chosen. */
async function slotPicker(box, doctorId, onPick, initial = {}) {
  const days = Array.from({ length: 14 }, (_, i) => { const d = new Date(); d.setDate(d.getDate() + i); return d; });
  let chosenDate = initial.date || iso(days[0]);
  render(box, html`<div class="dates" role="group" aria-label="Choose a date">${days.map(d => html`
    <button type="button" class="date" data-d="${iso(d)}"><span>${d.toLocaleDateString('en-IN', { weekday: 'short' })}</span><b>${d.getDate()}</b><span>${d.toLocaleDateString('en-IN', { month: 'short' })}</span></button>`)}</div>
    <div class="slots" aria-live="polite"></div>`);
  const slotsEl = $('.slots', box);
  async function load(date) {
    chosenDate = date;
    $$('.date', box).forEach(b => b.setAttribute('aria-pressed', b.dataset.d === date));
    render(slotsEl, html`<span class="muted small">Loading times…</span>`);
    try {
      const slots = await api(`/api/doctors/${doctorId}/slots?date=${date}`);
      if (!slots.length) return render(slotsEl, html`<span class="muted">No clinic hours on this day. Try another date.</span>`);
      if (!slots.some(s => s.available)) return render(slotsEl, html`<span class="muted">Fully booked. Try another date.</span>`);
      render(slotsEl, html`${slots.map(s => html`<button type="button" class="slot" data-t="${s.start_time}" ${s.available ? '' : raw('disabled')} aria-pressed="${s.start_time === initial.time && date === initial.date}">${fmtTime(s.start_time)}</button>`)}`);
    } catch (e) { render(slotsEl, html`<span class="msg err">${e.message}</span>`); }
  }
  box.addEventListener('click', e => {
    const d = e.target.closest('.date'), s = e.target.closest('.slot');
    if (d) { initial = {}; load(d.dataset.d); }
    if (s) { $$('.slot', box).forEach(x => x.setAttribute('aria-pressed', x === s)); onPick(chosenDate, s.dataset.t); }
  });
  await load(chosenDate);
}

document.addEventListener('DOMContentLoaded', initNav);
