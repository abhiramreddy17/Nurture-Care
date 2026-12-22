(async () => {
  const root = $('#root'), id = root.dataset.doctor, q = new URLSearchParams(location.search);
  let d; try { d = await api(`/api/doctors/${id}`); } catch (_) { return render(root, empty('This doctor is not available for booking.')); }
  let pick = q.get('date') && q.get('time') ? { date: q.get('date'), time: q.get('time') } : null;
  render(root, html`<div class="profile">
    <div class="card stack"><h1 style="font-size:1.9rem">Book with ${d.full_name}</h1>
      <div class="muted">${d.specialization}</div>
      <div><span class="muted">Consultation fee</span> <b>${rupees(d.consultation_fee)}</b> <span class="muted small">(paid at the clinic)</span></div>
      <h3>Choose or change the time</h3><div id="picker"></div></div>
    <form class="card" id="form" novalidate><h2>Confirm your details</h2>
      <div class="msg" id="msg" role="alert"></div>
      <div class="field"><label>Selected time</label><div id="chosen" class="msg ok" style="margin:0" aria-live="polite"></div></div>
      <div class="seg" role="radiogroup" aria-label="Visit type"><label><input type="radio" name="atype" value="offline" checked><span>At the clinic</span></label><label><input type="radio" name="atype" value="online"><span>Online</span></label></div>
      <div class="field"><label for="reason">Reason for visit</label><textarea id="reason" maxlength="500" required></textarea><div class="hint">Keep it brief. Share only what the doctor needs to prepare.</div></div>
      <button class="btn gold" style="width:100%" type="submit">Confirm booking</button></form></div>`);
  const show = () => { const c = $('#chosen'); c.className = 'msg ' + (pick ? 'ok' : 'err'); c.style.margin = '0'; c.textContent = pick ? `${fmtDate(pick.date)} at ${fmtTime(pick.time)}` : 'Pick a free time on the left.'; };
  show();
  slotPicker($('#picker'), id, (date, time) => { pick = { date, time }; show(); }, pick || {});
  $('#form').addEventListener('submit', async e => {
    e.preventDefault(); const msg = $('#msg'), btn = e.submitter; showMsg(msg, '');
    if (!pick) return showMsg(msg, 'Choose a date and a free time first.');
    btn.disabled = true;
    try {
      const r = await api('/api/appointments', { method: 'POST', body: { doctor_id: +id, appointment_date: pick.date, start_time: pick.time, reason: $('#reason').value, appointment_type: $('input[name=atype]:checked').value } });
      const a = await api(`/api/appointments/${r.appointment_id}`);
      render(root, html`<div class="card narrow" style="text-align:center"><h1 style="font-size:2rem">Booking confirmed</h1>
        <p style="margin-inline:auto">${pill(a.booking_status)}</p>
        <div class="stack" style="text-align:left;margin:1rem 0">
          <div><span class="muted">Booking no.</span> <b>#${a.appointment_id}</b></div>
          <div><span class="muted">Doctor</span> <b>${a.doctor_name}</b> (${a.specialization})</div>
          <div><span class="muted">When</span> <b>${fmtDate(a.appointment_date)} at ${fmtTime(String(a.start_time))}</b></div>
          <div><span class="muted">Visit</span> <b>${a.appointment_type === 'online' ? 'Online' : 'At the clinic'}</b></div>
          <div><span class="muted">Fee</span> <b>${rupees(a.consultation_fee)}</b> <span class="muted small">payable at the clinic</span></div></div>
        <a class="btn" href="/patient#appointments">View my appointments</a></div>`);
    } catch (err) { showMsg(msg, err.message); btn.disabled = false; }
  });
})();
