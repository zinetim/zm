(() => {
  const form = document.getElementById('quiz');
  if (!form) return;
  const steps = Array.from(form.querySelectorAll('.step'));
  const total = steps.length;
  const intro = form.querySelector('[data-screen="intro"]');
  const bar = form.querySelector('[data-bar]');
  if (!total) { form.querySelector('[data-start]').disabled = true; return; }
  let cur = -1;

  const toast = (icon, text) => {
    const t = document.createElement('div');
    t.className = 'toast';
    t.setAttribute('role', 'status');
    t.innerHTML = `<i class="fa-solid ${icon}"></i><span></span>`;
    t.querySelector('span').textContent = text;
    document.body.appendChild(t);
    requestAnimationFrame(() => t.classList.add('show'));
    setTimeout(() => { t.classList.remove('show'); setTimeout(() => t.remove(), 400); }, 2600);
  };

  const answered = s => !!s.querySelector('input:checked');

  const show = i => {
    cur = i;
    intro.hidden = i !== -1;
    steps.forEach((s, k) => { s.hidden = k !== i; });
    bar.style.width = (Math.max(0, i) / total * 100) + '%';
    window.scrollTo({ top: 0, behavior: 'smooth' });
    if (i === 0) toast('fa-flag', 'Macəra başlayır. Hazırsınız?');
    if (i > 0 && i === Math.floor(total / 2)) toast('fa-fire', 'Yarısı bitdi — ritmi saxlayın!');
    if (i > 0 && i === total - 1) toast('fa-bolt', 'Son mərhələ! Siz bunu bacarırsınız.');
  };

  const next = () => {
    if (!answered(steps[cur])) return toast('fa-circle-exclamation', 'Davam etmək üçün bir variant seçin.');
    if (cur < total - 1) show(cur + 1);
  };

  form.querySelector('[data-start]').addEventListener('click', () => show(0));
  form.querySelectorAll('[data-next]').forEach(b => b.addEventListener('click', next));
  form.querySelectorAll('[data-prev]').forEach(b => b.addEventListener('click', () => show(Math.max(0, cur - 1))));

  // Variant seçildikdə qısa gözləyib növbəti mərhələyə keçir
  form.addEventListener('change', e => {
    if (e.target.type !== 'radio' || cur < 0 || cur >= total - 1) return;
    setTimeout(() => { if (cur >= 0 && cur < total - 1 && answered(steps[cur])) show(cur + 1); }, 380);
  });

  form.addEventListener('submit', e => {
    const miss = steps.findIndex(s => !answered(s));
    if (miss !== -1) {
      e.preventDefault();
      show(miss);
      toast('fa-circle-exclamation', 'Bütün mərhələləri cavablandırın, sonra bitirin.');
      return;
    }
    const b = form.querySelector('[data-submit]');
    if (b) { b.disabled = true; b.innerHTML = '<i class="fa-solid fa-circle-notch fa-spin"></i> Nəticə hesablanır…'; }
  });

  show(-1);
})();
