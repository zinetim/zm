(() => {
  const box = document.getElementById('player');
  if (!box) return;

  const showState = (icon, text) => {
    box.innerHTML = `<div class="ph"><i class="fa-solid ${icon} fa-2x"></i><span>${text}</span></div>`;
  };
  showState('fa-circle-notch fa-spin', 'Video yüklənir…');

  fetch(box.dataset.src, { cache: 'no-store', credentials: 'same-origin' })
    .then(r => (r.ok ? r.json() : Promise.reject(new Error(r.status))))
    .then(d => {
      const f = document.createElement('iframe');
      f.src = d.src;
      f.allow = 'encrypted-media; picture-in-picture';
      f.allowFullscreen = true;
      f.referrerPolicy = 'strict-origin-when-cross-origin';
      box.innerHTML = '';
      box.appendChild(f);
    })
    .catch(() => showState('fa-triangle-exclamation', 'Video yüklənmədi. Səhifəni yeniləyin.'));
})();
