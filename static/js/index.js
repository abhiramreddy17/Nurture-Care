(async () => {
  const spec = $('#spec');
  try {
    const specs = await api('/api/specializations');
    spec.append(...specs.map(s => Object.assign(document.createElement('option'), { value: s.specialization_id, textContent: s.name })));
  } catch (_) { /* search still works by name */ }
  $('#search').addEventListener('submit', e => {
    e.preventDefault();
    const p = new URLSearchParams();
    if ($('#q').value.trim()) p.set('q', $('#q').value.trim());
    if (spec.value) p.set('specialization_id', spec.value);
    location.href = '/doctors' + (p.toString() ? '?' + p : '');
  });
  try {
    const news = await api('/api/announcements');
    if (news.length) {
      $('#news-section').hidden = false;
      render($('#news'), html`${news.map(n => html`<article class="card"><h3>${n.title}</h3><p class="muted">${n.body}</p></article>`)}`);
    }
  } catch (_) { /* announcements are optional */ }
})();
