(async () => {
  const panels = Object.fromEntries($$('[data-panel]').map(p => [p.dataset.panel, p]));
  const me = await api('/api/me'); $('#hello').textContent = `Hello, ${me.name.split(' ')[0]}`;
  tabs();
  const loaders = { appointments: apptList, prescriptions: rx, notifications: notes, profile };
  const loaded = {};
  document.addEventListener('tab', e => { if (!loaded[e.detail]) { loaded[e.detail] = 1; loaders[e.detail](); } history.replaceState(null, '', '#' + e.detail); });
  const fail = (el, e) => render(el, html`<div class="msg err">${e.message}</div>`);

  async function apptList() {
    const el = panels.appointments;
    try {
      const list = await api('/api/appointments');
      if (!list.length) return render(el, empty('No appointments yet. Find a doctor to book your first visit.'));
      render(el, html`<div class="stack">${list.map(a => {
        const d = parseDay(a.appointment_date), open = a.booking_status === 'confirmed';
        return html`<article class="card appt"><div class="when"><b>${d.getDate()}</b><span class="small">${d.toLocaleDateString('en-IN', { month: 'short' })}</span></div>
          <div><b>${a.doctor_name}</b> <span class="muted small">${a.specialization}</span><br>
            <span class="small">${fmtTime(String(a.start_time))} · ${a.appointment_type === 'online' ? 'Online' : 'At clinic'} · ${rupees(a.consultation_fee)} at clinic</span><br>${pill(a.booking_status)}</div>
          <div class="actions">
            ${open ? html`<button class="btn sm danger" data-cancel="${a.appointment_id}">Cancel</button>` : ''}
            ${a.booking_status === 'completed' && !a.has_feedback ? html`<button class="btn sm alt" data-review="${a.appointment_id}">Rate visit</button>` : ''}
          </div></article>`;
      })}</div>`);
    } catch (e) { fail(el, e); }
  }
  panels.appointments.addEventListener('click', async e => {
    const c = e.target.closest('[data-cancel]'), r = e.target.closest('[data-review]');
    if (c && confirm('Cancel this appointment? The slot will be released for other patients.')) {
      try { const x = await api(`/api/appointments/${c.dataset.cancel}`, { method: 'PUT', body: { booking_status: 'cancelled' } });
        toast('Appointment cancelled.'); apptList(); } catch (err) { toast(err.message, true); }
    }
    if (r) { review.dataset.id = r.dataset.review; review.showModal(); }
  });
  const review = $('#review');
  $('#review-cancel').addEventListener('click', () => review.close());
  $('#review-form').addEventListener('submit', async e => {
    e.preventDefault();
    try { await api('/api/feedback', { method: 'POST', body: { appointment_id: +review.dataset.id, rating: $('#rating').value, comments: $('#comments').value } });
      review.close(); toast('Thanks for your feedback.'); apptList(); } catch (err) { showMsg($('#review-msg'), err.message); }
  });

  async function rx() {
    try {
      const list = await api('/api/prescriptions');
      if (!list.length) return render(panels.prescriptions, empty('Prescriptions from your doctors will appear here.'));
      const byAppt = list.reduce((m, r) => ((m[r.appointment_id] ||= []).push(r), m), {});
      render(panels.prescriptions, html`<div class="stack">${Object.values(byAppt).map(g => html`<article class="card"><h3>${g[0].doctor_name} · ${fmtDate(g[0].appointment_date)}</h3>
        ${g[0].diagnosis ? html`<p><b>Diagnosis:</b> ${g[0].diagnosis}</p>` : ''}
        <table class="tbl"><thead><tr><th>Medicine</th><th>Dose</th><th>How often</th><th>For</th></tr></thead><tbody>${g.map(m => html`<tr><td>${m.medicine_name}${m.instructions ? html`<div class="small muted">${m.instructions}</div>` : ''}</td><td>${m.dosage}</td><td>${m.frequency}</td><td>${m.duration}</td></tr>`)}</tbody></table></article>`)}</div>`);
    } catch (e) { fail(panels.prescriptions, e); }
  }
  async function notes() {
    try {
      const list = await api('/api/notifications');
      render(panels.notifications, list.length ? html`<div class="stack">${list.map(n => html`<div class="card"><b>${n.title}</b> ${n.is_read ? '' : pill('pending')}<br><span class="muted">${n.message}</span><div class="small muted">${n.created_at}</div></div>`)}</div>` : empty('No notifications.'));
      if (list.some(n => !n.is_read)) api('/api/notifications/read', { method: 'POST' });
    } catch (e) { fail(panels.notifications, e); }
  }
  async function profile() {
    const el = panels.profile;
    try {
      const p = await api('/api/patient/profile');
      const f = (id, label, type = 'text') => html`<div class="field"><label for="p-${id}">${label}</label><input id="p-${id}" type="${type}" value="${p[id] ? String(p[id]).slice(0, 255) : ''}"></div>`;
      render(el, html`<form class="card" id="pf" style="max-width:640px"><div class="msg" id="pmsg"></div>
        <div class="row">${f('full_name', 'Full name')}${f('phone', 'Phone', 'tel')}</div>
        <div class="row">${f('date_of_birth', 'Date of birth', 'date')}${f('gender', 'Gender')}${f('blood_group', 'Blood group')}</div>
        ${f('address', 'Address')}<div class="row">${f('city', 'City')}${f('state', 'State')}${f('pincode', 'Pincode')}</div>
        <p class="small muted">Email: ${p.email}</p><button class="btn" type="submit">Save profile</button></form>`);
      $('#pf').addEventListener('submit', async e => {
        e.preventDefault();
        const body = {}; for (const k of ['full_name', 'phone', 'date_of_birth', 'gender', 'blood_group', 'address', 'city', 'state', 'pincode']) body[k] = $('#p-' + k).value;
        try { await api('/api/patient/profile', { method: 'PUT', body }); showMsg($('#pmsg'), 'Profile saved.', true); } catch (err) { showMsg($('#pmsg'), err.message); }
      });
    } catch (e) { fail(el, e); }
  }
})();
