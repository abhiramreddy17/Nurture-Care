(async () => {
  const panels = Object.fromEntries($$('[data-panel]').map(p => [p.dataset.panel, p]));
  const me = await api('/api/me'); $('#hello').textContent = `Welcome, ${me.name}`;
  if (me.verification_status !== 'approved') {
    const b = $('#verify-banner'); b.hidden = false; b.className = 'msg err';
    b.textContent = me.verification_status === 'rejected' ? 'Your profile was not approved. Update your registration number or contact support.' : 'Your profile is waiting for admin verification. You will appear in search once it is approved.';
  }
  tabs();
  const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
  const loaded = {}; let all = [];
  document.addEventListener('tab', async e => {
    history.replaceState(null, '', '#' + e.detail);
    if (['upcoming', 'past'].includes(e.detail)) { await loadAppts(); }
    else if (!loaded[e.detail]) { loaded[e.detail] = 1; ({ availability, notifications: notes, profile })[e.detail](); }
  });
  const fail = (el, e) => render(el, html`<div class="msg err">${e.message}</div>`);

  async function loadAppts() {
    try { all = await api('/api/appointments'); } catch (e) { return fail(panels.upcoming, e); }
    const today = iso(new Date());
    const up = all.filter(a => a.booking_status === 'confirmed' && String(a.appointment_date).slice(0, 10) >= today).reverse();
    const past = all.filter(a => !up.includes(a));
    render(panels.upcoming, up.length ? html`<div class="stack">${up.map(card)}</div>` : empty('No upcoming appointments.'));
    render(panels.past, past.length ? html`<div class="stack">${past.map(card)}</div>` : empty('No past appointments.'));
  }
  const card = a => {
    const d = parseDay(a.appointment_date);
    return html`<article class="card"><div class="appt"><div class="when"><b>${d.getDate()}</b><span class="small">${d.toLocaleDateString('en-IN', { month: 'short' })}</span></div>
      <div><b>${a.patient_name}</b><br><span class="small">${fmtTime(String(a.start_time))} · ${a.appointment_type === 'online' ? 'Online' : 'At clinic'}</span><br>${pill(a.booking_status)}
        ${a.patient_phone ? html`<div class="small">Phone: ${a.patient_phone}</div>` : ''}
        <div class="small" style="margin-top:.3rem">Reason: ${a.reason}</div></div>
      <div class="actions">
        ${a.booking_status === 'confirmed' ? html`<button class="btn sm" data-act="completed" data-id="${a.appointment_id}">Mark completed</button><button class="btn sm alt" data-act="no_show" data-id="${a.appointment_id}">No-show</button>` : ''}
        ${a.booking_status === 'confirmed' ? html`<button class="btn sm danger" data-act="rejected" data-id="${a.appointment_id}">Cancel visit</button>` : ''}
        ${a.booking_status === 'completed' ? html`<button class="btn sm gold" data-rx="${a.appointment_id}">${a.has_prescription ? 'Add to prescription' : 'Write prescription'}</button>` : ''}
      </div></div>
      ${['confirmed', 'completed'].includes(a.booking_status) ? html`<div class="field" style="margin:1rem 0 0"><label for="n${a.appointment_id}">Consultation notes (private)</label>
        <textarea id="n${a.appointment_id}" style="min-height:60px">${a.doctor_notes || ''}</textarea><button class="btn sm alt" style="margin-top:.4rem" data-notes="${a.appointment_id}">Save notes</button></div>` : ''}</article>`;
  };
  document.querySelector('.wrap').addEventListener('click', async e => {
    const act = e.target.closest('[data-act]'), nt = e.target.closest('[data-notes]'), r = e.target.closest('[data-rx]');
    try {
      if (act) {
        if (act.dataset.act === 'rejected' && !confirm('Cancel this visit? The patient will be notified.')) return;
        await api(`/api/appointments/${act.dataset.id}`, { method: 'PUT', body: { booking_status: act.dataset.act } }); toast('Updated.'); loadAppts();
      }
      if (nt) { await api(`/api/appointments/${nt.dataset.notes}`, { method: 'PUT', body: { doctor_notes: $('#n' + nt.dataset.notes).value } }); toast('Notes saved.'); }
      if (r) openRx(r.dataset.rx);
    } catch (err) { toast(err.message, true); }
  });

  const rx = $('#rx'), meds = $('#meds'); let rxId;
  const medRow = () => { const d = document.createElement('div'); d.className = 'card stack'; d.style.marginBottom = '.8rem';
    d.innerHTML = String(html`<div class="field"><label>Medicine</label><input data-k="name"></div><div class="row"><div><label>Dosage</label><input data-k="dosage" placeholder="500 mg"></div><div><label>Frequency</label><input data-k="frequency" placeholder="Twice a day"></div><div><label>Duration</label><input data-k="duration" placeholder="5 days"></div></div><div class="field"><label>Instructions</label><input data-k="instructions"></div>`); return d; };
  function openRx(id) { rxId = id; meds.replaceChildren(medRow()); $('#diagnosis').value = ''; showMsg($('#rx-msg'), ''); rx.showModal(); }
  $('#add-med').addEventListener('click', () => meds.append(medRow()));
  $('#rx-cancel').addEventListener('click', () => rx.close());
  $('#rx-form').addEventListener('submit', async e => {
    e.preventDefault();
    const medicines = [...meds.children].map(c => Object.fromEntries($$('[data-k]', c).map(i => [i.dataset.k, i.value]))).filter(m => m.name.trim());
    try { await api('/api/prescriptions', { method: 'POST', body: { appointment_id: +rxId, diagnosis: $('#diagnosis').value, medicines } }); rx.close(); toast('Prescription saved.'); loadAppts(); }
    catch (err) { showMsg($('#rx-msg'), err.message); }
  });

  async function availability() {
    const el = panels.availability; let rows = [];
    try { rows = (await api('/api/doctors/me/availability')).map(r => ({ ...r, start_time: String(r.start_time).slice(0, 5), end_time: String(r.end_time).slice(0, 5) })); } catch (e) { return fail(el, e); }
    const draw = () => {
      render(el, html`<form class="card" id="av" style="max-width:760px"><p class="muted">Add the hours you see patients. Slots are created automatically from each block.</p><div class="msg" id="avmsg"></div>
        ${rows.map((r, i) => html`<div class="row" style="grid-template-columns:1.3fr 1fr 1fr 1fr auto;align-items:end;margin-bottom:.6rem">
          <div><label>Day</label><select data-i="${i}" data-k="day_of_week">${DAYS.map(d => html`<option ${d === r.day_of_week ? raw('selected') : ''}>${d}</option>`)}</select></div>
          <div><label>From</label><input type="time" data-i="${i}" data-k="start_time" value="${r.start_time}"></div>
          <div><label>To</label><input type="time" data-i="${i}" data-k="end_time" value="${r.end_time}"></div>
          <div><label>Slot (min)</label><input type="number" min="10" max="120" step="5" data-i="${i}" data-k="slot_duration_minutes" value="${r.slot_duration_minutes}"></div>
          <button type="button" class="btn sm danger" data-del="${i}">Remove</button></div>`)}
        <div class="actions"><button type="button" class="btn alt" id="addrow">Add hours</button><button class="btn" type="submit">Save availability</button></div></form>`);
    };
    draw();
    el.addEventListener('input', e => { const i = e.target.dataset.i; if (i !== undefined) rows[i][e.target.dataset.k] = e.target.value; });
    el.addEventListener('click', e => {
      if (e.target.id === 'addrow') { rows.push({ day_of_week: 'Monday', start_time: '10:00', end_time: '13:00', slot_duration_minutes: 30 }); draw(); }
      const del = e.target.closest('[data-del]'); if (del) { rows.splice(+del.dataset.del, 1); draw(); }
    });
    el.addEventListener('submit', async e => {
      e.preventDefault();
      try { await api('/api/doctors/me/availability', { method: 'PUT', body: { schedule: rows } }); showMsg($('#avmsg'), 'Availability saved.', true); } catch (err) { showMsg($('#avmsg'), err.message); }
    });
  }
  async function notes() {
    try { const l = await api('/api/notifications');
      render(panels.notifications, l.length ? html`<div class="stack">${l.map(n => html`<div class="card"><b>${n.title}</b><br><span class="muted">${n.message}</span><div class="small muted">${n.created_at}</div></div>`)}</div>` : empty('No notifications.'));
      if (l.some(n => !n.is_read)) api('/api/notifications/read', { method: 'POST' }); } catch (e) { fail(panels.notifications, e); }
  }
  async function profile() {
    const el = panels.profile;
    try {
      const p = await api('/api/doctors/me');
      const f = (k, label, type = 'text') => html`<div class="field"><label for="d-${k}">${label}</label><input id="d-${k}" type="${type}" value="${p[k] ?? ''}"></div>`;
      render(el, html`<form class="card" id="df" style="max-width:640px"><div class="msg" id="dmsg"></div>
        <div class="row">${f('full_name', 'Full name')}${f('phone', 'Phone', 'tel')}</div>
        <div class="row">${f('qualification', 'Qualification')}${f('experience_years', 'Years of experience', 'number')}${f('consultation_fee', 'Consultation fee (₹)', 'number')}</div>
        ${f('license_number', 'Medical registration number')}<p class="hint" style="margin-top:-.6rem">Changing this sends your profile back for verification.</p>
        <div class="field"><label for="d-clinic_address">Clinic address</label><textarea id="d-clinic_address">${p.clinic_address || ''}</textarea></div>
        <button class="btn" type="submit">Save profile</button></form>`);
      $('#df').addEventListener('submit', async e => {
        e.preventDefault(); const body = {};
        for (const k of ['full_name', 'phone', 'qualification', 'experience_years', 'consultation_fee', 'license_number', 'clinic_address']) body[k] = $('#d-' + k).value;
        try { await api(`/api/doctors/${me.id}`, { method: 'PUT', body }); showMsg($('#dmsg'), 'Profile saved.', true); } catch (err) { showMsg($('#dmsg'), err.message); }
      });
    } catch (e) { fail(el, e); }
  }
})();
