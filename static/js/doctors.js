(async () => {
  const q = $('#q'), spec = $('#spec'), list = $('#list'), count = $('#count');
  const params = new URLSearchParams(location.search);
  q.value = params.get('q') || '';
  const specs = await api('/api/specializations').catch(() => []);
  spec.append(...specs.map(s => Object.assign(document.createElement('option'), { value: s.specialization_id, textContent: s.name })));
  spec.value = params.get('specialization_id') || '';

  async function load() {
    const p = new URLSearchParams();
    if (q.value.trim()) p.set('q', q.value.trim());
    if (spec.value) p.set('specialization_id', spec.value);
    try {
      const docs = await api('/api/doctors?' + p);
      count.textContent = `${docs.length} doctor${docs.length === 1 ? '' : 's'} found`;
      render(list, docs.length ? html`${docs.map(d => html`
        <a class="card doc" href="/doctors/${d.doctor_id}">
          <div style="display:flex;gap:.9rem;align-items:center"><div class="avatar" aria-hidden="true">${initials(d.full_name)}</div>
            <div><h3 style="margin:0">${d.full_name}</h3><div class="muted small">${d.specialization}</div></div></div>
          <div class="small muted">${d.qualification || ''} ${d.experience_years ? '· ' + d.experience_years + ' yrs experience' : ''}</div>
          <div class="meta"><span><b>${rupees(d.consultation_fee)}</b> <span class="muted small">per visit</span></span>
            ${d.avg_rating ? html`<span class="stars" title="${d.review_count} reviews">★ ${d.avg_rating}</span>` : html`<span class="muted small">New</span>`}</div>
        </a>`)}` : empty('No doctors match your search. Try a different name or specialty.'));
    } catch (e) { render(list, html`<div class="msg err">${e.message}</div>`); }
  }
  let t; const soon = () => { clearTimeout(t); t = setTimeout(load, 250); };
  q.addEventListener('input', soon); spec.addEventListener('change', load);
  $('#filters').addEventListener('submit', e => e.preventDefault());
  load();
})();
