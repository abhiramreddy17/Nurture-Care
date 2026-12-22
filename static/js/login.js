$('#form').addEventListener('submit', async e => {
  e.preventDefault();
  const msg = $('#msg'), btn = e.submitter; btn.disabled = true; showMsg(msg, '');
  try {
    const role = $('input[name=role]:checked').value;
    const r = await api('/api/login', { method: 'POST', body: { role, email: $('#email').value, password: $('#password').value } });
    const next = safeNext(new URLSearchParams(location.search).get('next'));
    location.href = next || dashboardFor(r.role);
  } catch (err) { showMsg(msg, err.message); btn.disabled = false; csrfToken = null; }
});
