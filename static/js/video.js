(() => {
  const box = document.getElementById('player');
  if (!box) return;

  const setState = (icon, text) => {
    box.innerHTML = `<div class="ph"><i class="fa-solid ${icon} fa-2x"></i><span></span></div>`;
    box.querySelector('span').textContent = text;
  };
  setState('fa-circle-notch fa-spin', 'Video yüklənir…');

  fetch(box.dataset.src, { cache: 'no-store', credentials: 'same-origin' })
    .then(r => (r.ok ? r.json() : Promise.reject(r.status)))
    .then(d => {
      // YouTube pleyer idarəetmələrini (irəli/geri, səs, tam ekran) aktiv saxla
      let src = d.src
        .replace('controls=0', 'controls=1')
        .replace('disablekb=1', 'disablekb=0');
      const sep = src.includes('?') ? '&' : '?';
      src += `${sep}origin=${encodeURIComponent(location.origin)}`;

      const iframe = document.createElement('iframe');
      iframe.src = src;
      iframe.title = 'Dərs videosu';
      iframe.allow = 'accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; fullscreen';
      iframe.allowFullscreen = true;
      iframe.referrerPolicy = 'strict-origin-when-cross-origin';

      box.innerHTML = '';
      box.appendChild(iframe);
    })
    .catch(() => setState('fa-triangle-exclamation', 'Video yüklənmədi. Səhifəni yeniləyin.'));
})();
