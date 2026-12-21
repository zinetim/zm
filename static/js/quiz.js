(() => {
  const form = document.getElementById('quiz');
  if (!form) return;
  const steps = Array.from(form.querySelectorAll('.step'));
  const total = steps.length;
  const intro = form.querySelector('[data-screen="intro"]');
  const bar = form.querySelector('[data-bar]');
  if (!total) { form.querySelector('[data-start]').disabled = true; return; }

  const say = o => window.Notify && window.Notify.push(o);
  let cur = -1;
  const answered = s => !!s.querySelector('input:checked');
  const answeredCount = () => steps.filter(answered).length;

  const show = i => {
    cur = i;
    intro.hidden = i !== -1;
    steps.forEach((s, k) => { s.hidden = k !== i; });
    bar.style.width = (Math.max(0, i) / total * 100) + '%';
    window.scrollTo({ top: 0, behavior: 'smooth' });
    if (i === 0) say({ kind: 'info', title: 'Macəra başladı', text: `${total} mərhələ sizi gözləyir.` });
  };

  const next = () => {
    if (!answered(steps[cur])) return say({ kind: 'warning', title: 'Cavab seçilməyib', text: 'Davam etmək üçün bir variant seçin.' });
    if (cur < total - 1) show(cur + 1);
  };

  form.querySelector('[data-start]').addEventListener('click', () => show(0));
  form.querySelectorAll('[data-next]').forEach(b => b.addEventListener('click', next));
  form.querySelectorAll('[data-prev]').forEach(b => b.addEventListener('click', () => show(Math.max(0, cur - 1))));

  // Hər cavab qeyd olunanda ayrıca bildiriş və irəliləmə göstərilir
  form.addEventListener('change', e => {
    if (e.target.type !== 'radio' || cur < 0) return;
    const at = cur, n = at + 1;
    const done = answeredCount(), left = total - done;
    say({
      kind: 'step',
      title: `Mərhələ ${n}/${total} qeyd edildi`,
      text: left ? `İrəliləyiş ${Math.round(done / total * 100)}% · qalıb ${left} mərhələ` : 'Hamısı cavablandı. Bitirmək üçün basın!',
      ms: 2600
    });
    if (n === Math.floor(total / 2) && n < total) say({ kind: 'success', title: 'Yarısı bitdi!', text: 'Əla gedirsiniz, ritmi saxlayın.' });
    if (at < total - 1) setTimeout(() => { if (cur === at && answered(steps[at])) show(at + 1); }, 420);
  });

  form.addEventListener('submit', e => {
    const miss = steps.findIndex(s => !answered(s));
    if (miss !== -1) {
      e.preventDefault();
      show(miss);
      say({ kind: 'warning', title: 'Cavabsız mərhələ var', text: `Mərhələ ${miss + 1} hələ cavablandırılmayıb.` });
      return;
    }
    say({ kind: 'success', title: 'Təbriklər!', text: 'Nəticəniz hesablanır…', ms: 2200 });
    const b = form.querySelector('[data-submit]');
    if (b) { b.disabled = true; b.innerHTML = '<i class="fa-solid fa-circle-notch fa-spin"></i> Hesablanır…'; }
  });

  show(-1);
})();
