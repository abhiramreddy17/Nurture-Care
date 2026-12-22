(async () => {
  const panels = Object.fromEntries($$('[data-panel]').map(p => [p.dataset.panel, p]));
  tabs();
  const fail = (el, e) => render(el, html`<div class="msg err">${e.message}</div>`);
  const table = (heads, rows) => rows.length ? html`<div class="card scroll"><table class="tbl"><thead><tr>${heads.map(h => html`<th>${h}</th>`)}</tr></thead><tbody>${rows}</tbody></table></div>` : empty('Nothing to show yet.');
  const views = { overview, doctors, patients, specializations, appointments, reports, announcements };
  document.addEventListener('tab', e => { history.replaceState(null, '', '#' + e.detail); views[e.detail](); });

  async function overview() {
    try {
      const s = await api('/api/admin/stats');
      const box = (n, l) => html`<div class="card stat"><b>${n}</b><span class="muted">${l}</span></div>`;
      render(panels.overview, html`<div class="stats">${box(s.patients, 'Patients')}${box(s.doctors, 'Approved doctors')}${box(s.pending_doctors, 'Doctors awaiting review')}
        ${box(s.appointments, 'Appointments')}${box(s.upcoming, 'Upcoming confirmed')}</div>`);
    } catch (e) { fail(panels.overview, e); }
  }
  async function doctors() {
    const el = panels.doctors;
    try {
      const list = await api('/api/admin/doctors');
      render(el, html`<div class="actions" style="margin-bottom:1rem"><button class="btn" id="adddoc">Add doctor</button></div>${table(['Doctor', 'Specialty', 'Registration no.', 'Fee', 'Verification', 'Account', ''],
        list.map(d => html`<tr><td><b>${d.full_name}</b><div class="small muted">${d.email}</div></td><td>${d.specialization}</td><td>${d.license_number}</td><td>${rupees(d.consultation_fee)}</td><td>${pill(d.verification_status)}</td><td>${pill(d.account_status)}</td>
          <td class="actions">${d.verification_status !== 'approved' ? html`<button class="btn sm" data-d="${d.doctor_id}" data-set="verification_status:approved">Approve</button>` : ''}
          ${d.verification_status === 'pending' ? html`<button class="btn sm danger" data-d="${d.doctor_id}" data-set="verification_status:rejected">Reject</button>` : ''}
          <button class="btn sm alt" data-d="${d.doctor_id}" data-set="account_status:${d.account_status === 'active' ? 'inactive' : 'active'}">${d.account_status === 'active' ? 'Deactivate' : 'Activate'}</button></td></tr>`)) }`);
    } catch (e) { fail(el, e); }
  }
  panels.doctors.addEventListener('click', async e => {
    const b = e.target.closest('[data-set]');
    if (e.target.id === 'adddoc') return openAdd();
    if (!b) return;
    const [k, v] = b.dataset.set.split(':');
    try { await api(`/api/doctors/${b.dataset.d}`, { method: 'PUT', body: { [k]: v } }); toast('Updated.'); doctors(); } catch (err) { toast(err.message, true); }
  });
  const dlg = $('#add-doctor');
  async function openAdd() {
    const specs = await api('/api/specializations');
    $('#ad-spec').replaceChildren(...specs.map(s => Object.assign(document.createElement('option'), { value: s.specialization_id, textContent: s.name })));
    showMsg($('#ad-msg'), ''); dlg.showModal();
  }
  $('#ad-cancel').addEventListener('click', () => dlg.close());
  $('#add-doctor-form').addEventListener('submit', async e => {
    e.preventDefault();
    try { await api('/api/doctors', { method: 'POST', body: { full_name: $('#ad-name').value, email: $('#ad-email').value, password: $('#ad-pw').value, specialization_id: $('#ad-spec').value, license_number: $('#ad-lic').value, consultation_fee: $('#ad-fee').value } });
      dlg.close(); toast('Doctor added.'); doctors(); } catch (err) { showMsg($('#ad-msg'), err.message); }
  });
  async function patients() {
    try {
      const list = await api('/api/admin/patients');
      render(panels.patients, table(['Patient', 'City', 'Joined', 'Status', ''], list.map(p => html`<tr><td><b>${p.full_name}</b><div class="small muted">${p.email}</div></td><td>${p.city || ''}</td><td>${String(p.created_at).slice(0, 10)}</td><td>${pill(p.account_status)}</td>
        <td><button class="btn sm alt" data-p="${p.patient_id}" data-to="${p.account_status === 'active' ? 'inactive' : 'active'}">${p.account_status === 'active' ? 'Deactivate' : 'Activate'}</button></td></tr>`)));
    } catch (e) { fail(panels.patients, e); }
  }
  panels.patients.addEventListener('click', async e => {
    const b = e.target.closest('[data-p]'); if (!b) return;
    try { await api(`/api/admin/patients/${b.dataset.p}`, { method: 'PUT', body: { account_status: b.dataset.to } }); patients(); } catch (err) { toast(err.message, true); }
  });
  async function specializations() {
    const el = panels.specializations;
    try {
      const list = await api('/api/admin/specializations');
      render(el, html`<form class="card row" id="sf" style="margin-bottom:1rem;align-items:end"><div><label for="sn">New specialty</label><input id="sn" required></div><div><label for="sd">Description</label><input id="sd"></div><button class="btn" type="submit">Add</button></form>
        ${table(['Specialty', 'Description', 'Status', ''], list.map(s => html`<tr><td><b>${s.name}</b></td><td>${s.description}</td><td>${pill(s.status)}</td><td><button class="btn sm alt" data-s="${s.specialization_id}" data-to="${s.status === 'active' ? 'inactive' : 'active'}">${s.status === 'active' ? 'Deactivate' : 'Activate'}</button></td></tr>`))}`);
      $('#sf').addEventListener('submit', async e => { e.preventDefault();
        try { await api('/api/admin/specializations', { method: 'POST', body: { name: $('#sn').value, description: $('#sd').value } }); specializations(); } catch (err) { toast(err.message, true); } });
      el.onclick = async e => { const b = e.target.closest('[data-s]'); if (!b) return;
        try { await api(`/api/admin/specializations/${b.dataset.s}`, { method: 'PUT', body: { status: b.dataset.to } }); specializations(); } catch (err) { toast(err.message, true); } };
    } catch (e) { fail(el, e); }
  }
  async function appointments() {
    try {
      const list = await api('/api/admin/appointments');
      render(panels.appointments, table(['Date', 'Time', 'Patient', 'Doctor', 'Fee', 'Status'], list.map(a => html`<tr><td>${String(a.appointment_date).slice(0, 10)}</td><td>${fmtTime(String(a.start_time))}</td><td>${a.patient_name}</td><td>${a.doctor_name}</td><td>${rupees(a.consultation_fee)}</td><td>${pill(a.booking_status)}</td></tr>`)));
    } catch (e) { fail(panels.appointments, e); }
  }
  function reports() {
    const to = new Date(), from = new Date(); from.setDate(1);
    render(panels.reports, html`<form class="card row" id="rf" style="margin-bottom:1rem;align-items:end"><div><label for="rfrom">From</label><input id="rfrom" type="date" value="${iso(from)}"></div><div><label for="rto">To</label><input id="rto" type="date" value="${iso(to)}"></div><button class="btn" type="submit">Run report</button></form><div id="rout"></div>`);
    const run = async e => {
      e?.preventDefault();
      try {
        const r = await api(`/api/admin/reports?from=${$('#rfrom').value}&to=${$('#rto').value}`);
        render($('#rout'), html`<div class="grid"><div>${table(['Status', 'Appointments'], r.by_status.map(s => html`<tr><td>${pill(s.booking_status)}</td><td>${s.count}</td></tr>`))}</div>
          <div>${table(['Doctor', 'Appointments'], r.by_doctor.map(s => html`<tr><td>${s.doctor}</td><td>${s.appointments}</td></tr>`))}</div></div>`);
      } catch (err) { render($('#rout'), html`<div class="msg err">${err.message}</div>`); }
    };
    $('#rf').addEventListener('submit', run); run();
  }
  async function announcements() {
    const el = panels.announcements;
    try {
      const list = await api('/api/announcements');
      render(el, html`<form class="card" id="af" style="margin-bottom:1rem"><div class="field"><label for="at">Title</label><input id="at" required></div><div class="field"><label for="ab">Message</label><textarea id="ab"></textarea></div><button class="btn" type="submit">Publish announcement</button></form>
        ${list.length ? html`<div class="stack">${list.map(a => html`<div class="card"><b>${a.title}</b><p class="muted">${a.body}</p><button class="btn sm danger" data-a="${a.announcement_id}">Remove</button></div>`)}</div>` : empty('No active announcements.')}`);
      $('#af').addEventListener('submit', async e => { e.preventDefault();
        try { await api('/api/admin/announcements', { method: 'POST', body: { title: $('#at').value, body: $('#ab').value } }); announcements(); } catch (err) { toast(err.message, true); } });
      el.onclick = async e => { const b = e.target.closest('[data-a]'); if (!b) return;
        try { await api(`/api/admin/announcements/${b.dataset.a}`, { method: 'DELETE' }); announcements(); } catch (err) { toast(err.message, true); } };
    } catch (e) { fail(el, e); }
  }
})();
