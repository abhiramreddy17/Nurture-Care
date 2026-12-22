(async () => {
  const root = $('#root'), id = root.dataset.doctor;
  let d;
  try { d = await api(`/api/doctors/${id}`); } catch (e) { return render(root, html`${empty('This doctor profile is not available.')}`); }
  document.title = `${d.full_name} | Nurture Care`;
  render(root, html`<div class="profile">
    <div class="stack">
      <div class="avatar" style="width:84px;height:84px;font-size:2rem" aria-hidden="true">${initials(d.full_name)}</div>
      <div><h1 style="font-size:2.2rem;margin-bottom:.2rem">${d.full_name}</h1><div class="muted">${d.specialization} · ${d.qualification || ''}</div></div>
      <div class="card stack">
        <div><b>${rupees(d.consultation_fee)}</b> <span class="muted">consultation fee</span></div>
        <div>${d.experience_years} years of experience</div>
        ${d.avg_rating ? html`<div class="stars">★ ${d.avg_rating} <span class="muted small">(${d.review_count} reviews)</span></div>` : ''}
        ${d.clinic_address ? html`<div><div class="small muted">Clinic</div>${d.clinic_address}</div>` : ''}
      </div>
      ${d.reviews.length ? html`<div><h3>Patient reviews</h3>${d.reviews.map(r => html`<p><span class="stars">${'★'.repeat(r.rating)}</span> <b>${r.patient}</b><br>${r.comments || ''}</p>`)}</div>` : ''}
    </div>
    <div class="card"><h2>Pick a time</h2><div id="picker"></div>
      <p class="muted small" style="margin-top:1rem">Choose a free time to continue. You'll confirm your details on the next step and your booking is confirmed instantly.</p></div>
  </div>`);
  slotPicker($('#picker'), id, (date, time) => { location.href = `/book/${id}?date=${date}&time=${time}`; });
})();
