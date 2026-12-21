(() => {
  const body = document.body;

  // Ekran görüntüsü və kopyalama qarşısını almaq üçün yüngül qorunma
  const hide = (ms = 1800) => {
    body.classList.add('blank');
    setTimeout(() => body.classList.remove('blank'), ms);
  };
  document.addEventListener('contextmenu', e => e.preventDefault());
  document.addEventListener('copy', e => e.preventDefault());
  document.addEventListener('dragstart', e => e.preventDefault());
  document.addEventListener('keydown', e => {
    const k = e.key.toLowerCase();
    if (e.key === 'PrintScreen' || (e.ctrlKey && ['s', 'p', 'u'].includes(k)) || (e.metaKey && e.shiftKey)) {
      e.preventDefault();
      hide();
    }
  });
  document.addEventListener('visibilitychange', () => body.classList.toggle('blank', document.hidden));

  // Mobil menyu
  document.querySelectorAll('[data-toggle-side]').forEach(btn =>
    btn.addEventListener('click', () => document.querySelector('.side')?.classList.toggle('open')));

  // Bildirişlər bir neçə saniyədən sonra yumşaq şəkildə itir
  document.querySelectorAll('.flash').forEach(el => setTimeout(() => {
    el.style.transition = 'opacity .5s, transform .5s';
    el.style.opacity = '0';
    el.style.transform = 'translateY(-6px)';
    setTimeout(() => el.remove(), 500);
  }, 4500));
})();
