(() => {
  const box = document.getElementById('player');
  if (!box) return;

  const setState = (icon, text) => {
    box.innerHTML = `<div class="ph"><i class="fa-solid ${icon} fa-2x"></i><span></span></div>`;
    box.querySelector('span').textContent = text;
  };
  setState('fa-circle-notch fa-spin', 'Yüklənir…');

  fetch(box.dataset.src, { cache: 'no-store', credentials: 'same-origin' })
    .then(r => (r.ok ? r.json() : Promise.reject(r.status)))
    .then(d => {
      const src = d.src + '&origin=' + encodeURIComponent(location.origin);
      box.innerHTML = `<iframe src="${src}" allow="autoplay; encrypted-media; picture-in-picture" referrerpolicy="strict-origin-when-cross-origin" title="Dərs videosu"></iframe>
        <button class="play-cover paused" type="button" aria-label="Oynat / dayandır"><i class="fa-solid fa-play"></i></button>`;
      const frame = box.querySelector('iframe');
      const cover = box.querySelector('.play-cover');
      const send = f => frame.contentWindow.postMessage(JSON.stringify({ event: 'command', func: f, args: [] }), '*');
      let on = false;
      cover.addEventListener('click', () => {
        on = !on;
        send(on ? 'playVideo' : 'pauseVideo');
        cover.classList.toggle('paused', !on);
      });
    })
    .catch(() => setState('fa-triangle-exclamation', 'Video yüklənmədi. Səhifəni yeniləyin.'));
})();
