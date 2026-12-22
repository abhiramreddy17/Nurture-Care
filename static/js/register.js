(async () => {
  const docFields = $('#doctor-fields'), msg = $('#msg');
  const specs = await api('/api/specializations').catch(() => []);
  $('#specialization_id').append(...specs.map(s => Object.assign(document.createElement('option'), { value: s.specialization_id, textContent: s.name })));
  $$('input[name=role]').forEach(r => r.addEventListener('change', () => { docFields.hidden = $('input[name=role]:checked').value !== 'doctor'; }));
  $('#form').addEventListener('submit', async e => {
    e.preventDefault(); const btn = e.submitter; btn.disabled = true; showMsg(msg, '');
    const role = $('input[name=role]:checked').value;
    const body = { role, full_name: $('#full_name').value, email: $('#email').value, phone: $('#phone').value, password: $('#password').value };
    if (role === 'doctor') for (const k of ['specialization_id', 'qualification', 'license_number', 'experience_years', 'consultation_fee', 'clinic_address']) body[k] = $('#' + k).value;
    try {
      const r = await api('/api/register', { method: 'POST', body });
      showMsg(msg, r.message, true);
      if (role === 'patient') setTimeout(() => location.href = '/login', 1200);
    } catch (err) { showMsg(msg, err.message); }
    btn.disabled = false;
  });
})();
