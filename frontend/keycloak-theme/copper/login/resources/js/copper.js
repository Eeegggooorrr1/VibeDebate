document.querySelectorAll('form').forEach((form) => {
  form.addEventListener('submit', () => {
    if (!form.checkValidity()) return;
    form.querySelectorAll('button[type="submit"]').forEach((button) => {
      button.disabled = true;
      button.setAttribute('aria-busy', 'true');
    });
  });
});

const agreement = document.getElementById('termsAccepted');
const agreementError = document.getElementById('agreement-error');

if (agreement && agreementError) {
  agreement.addEventListener('change', () => {
    agreementError.hidden = agreement.checked;
    agreement.setAttribute('aria-invalid', String(!agreement.checked));
    if (agreement.checked) agreement.removeAttribute('aria-describedby');
    else agreement.setAttribute('aria-describedby', agreementError.id);
  });
}
