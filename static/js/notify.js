(() => {
  const KEY_SOUND = 'kur_sound', KEY_SEEN = 'kur_seen';
  let soundOn = localStorage.getItem(KEY_SOUND) !== 'off';
  let ctx = null;

  // Səs brauzer qaydasına görə istifadəçinin ilk toxunuşundan sonra işləyir
  const unlock = () => {
    try {
      ctx = ctx || new (window.AudioContext || window.webkitAudioContext)();
      if (ctx.state === 'suspended') ctx.resume();
    } catch (e) { ctx = null; }
  };
  ['pointerdown', 'keydown', 'touchstart'].forEach(ev => document.addEventListener(ev, unlock, { passive: true }));

  const TONES = {
    step: [[880, 0]],
    info: [[660, 0], [880, 0.14]],
    success: [[523, 0], [659, 0.12], [784, 0.24]],
    warning: [[330, 0], [262, 0.16]],
    certificate: [[523, 0], [659, 0.12], [784, 0.24], [1047, 0.4]]
  };
  const play = kind => {
    if (!soundOn || !ctx || ctx.state !== 'running') return;
    const t0 = ctx.currentTime + 0.02;
    (TONES[kind] || TONES.info).forEach(([f, d]) => {
      const o = ctx.createOscillator(), g = ctx.createGain();
      o.type = 'sine';
      o.frequency.value = f;
      g.gain.setValueAtTime(0.0001, t0 + d);
      g.gain.exponentialRampToValueAtTime(0.22, t0 + d + 0.02);
      g.gain.exponentialRampToValueAtTime(0.0001, t0 + d + 0.28);
      o.connect(g);
      g.connect(ctx.destination);
      o.start(t0 + d);
      o.stop(t0 + d + 0.3);
    });
  };

  const ICON = { info: 'fa-circle-info', step: 'fa-circle-check', success: 'fa-trophy', warning: 'fa-triangle-exclamation', certificate: 'fa-award' };
  const stack = document.createElement('div');
  stack.className = 'toast-stack';
  stack.setAttribute('aria-live', 'polite');
  document.body.appendChild(stack);

  const push = ({ kind = 'info', title = 'Bildiriş', text = '', ms = 4500, sound = true } = {}) => {
    while (stack.children.length >= 3) stack.firstElementChild.remove();
    const el = document.createElement('div');
    el.className = `nt nt-${kind}`;
    el.setAttribute('role', 'status');
    el.innerHTML = `<span class="nt-ic"><i class="fa-solid ${ICON[kind] || ICON.info}"></i></span>
      <div class="nt-body"><b></b><span></span></div>
      <button class="nt-x" type="button" aria-label="Bağla"><i class="fa-solid fa-xmark"></i></button>`;
    el.querySelector('.nt-body b').textContent = title;
    el.querySelector('.nt-body span').textContent = text;
    const close = () => { el.classList.remove('show'); setTimeout(() => el.remove(), 320); };
    el.querySelector('.nt-x').addEventListener('click', close);
    stack.appendChild(el);
    requestAnimationFrame(() => requestAnimationFrame(() => el.classList.add('show')));
    setTimeout(close, ms);
    if (sound) play(kind);
  };

  // Serverdən gələn flash mesajları bildiriş kimi göstərilir
  document.querySelectorAll('template.srv-flash').forEach((t, i) =>
    setTimeout(() => push({ kind: 'info', title: 'Məlumat', text: t.textContent.trim() }), 200 + i * 400));

  const $ = id => document.getElementById(id);
  const bell = $('bellBtn'), panel = $('bellPanel'), list = $('bellList'), dot = $('bellDot'), sndBtn = $('sndBtn');
  if (!bell) { window.Notify = { push, play }; return; }

  const paintSound = () => {
    sndBtn.innerHTML = `<i class="fa-solid ${soundOn ? 'fa-volume-high' : 'fa-volume-xmark'}"></i>`;
    sndBtn.setAttribute('aria-pressed', String(soundOn));
  };
  sndBtn.addEventListener('click', () => {
    soundOn = !soundOn;
    localStorage.setItem(KEY_SOUND, soundOn ? 'on' : 'off');
    paintSound();
    push({ kind: 'info', title: soundOn ? 'Səs aktivdir' : 'Səs söndürüldü',
           text: soundOn ? 'Yeni bildirişlər səslə gələcək.' : 'Bildirişlər səssiz gələcək.', ms: 2400 });
  });
  paintSound();

  const render = items => {
    list.innerHTML = '';
    if (!items.length) { list.innerHTML = '<li class="bp-empty">Hələ bildiriş yoxdur</li>'; return; }
    items.forEach(n => {
      const li = document.createElement('li');
      li.className = 'bp-item' + (n.read ? '' : ' unread');
      li.innerHTML = `<span class="nt-ic nt-${n.kind}"><i class="fa-solid ${ICON[n.kind] || ICON.info}"></i></span><div><b></b><p></p><small></small></div>`;
      li.querySelector('b').textContent = n.title;
      li.querySelector('p').textContent = n.body;
      li.querySelector('small').textContent = n.time;
      list.appendChild(li);
    });
  };

  const osNotify = n => {
    if ('Notification' in window && Notification.permission === 'granted' && document.hidden)
      new Notification(n.title, { body: n.body });
  };

  let seen = Number(localStorage.getItem(KEY_SEEN)) || null;
  const poll = async () => {
    try {
      const r = await fetch('/api/notifications', { credentials: 'same-origin', cache: 'no-store' });
      if (!r.ok) return;
      const d = await r.json();
      dot.hidden = d.unread === 0;
      dot.textContent = d.unread > 9 ? '9+' : String(d.unread);
      render(d.items);
      if (seen !== null) {
        d.items.filter(n => n.id > seen && !n.read).reverse().forEach(n => {
          push({ kind: n.kind, title: n.title, text: n.body, ms: 6000 });
          osNotify(n);
        });
      }
      const newest = d.items.length ? d.items[0].id : 0;
      if (newest > (seen || 0)) { seen = newest; localStorage.setItem(KEY_SEEN, String(seen)); }
    } catch (e) { /* növbəti cəhdi gözləyirik */ }
  };

  const closePanel = () => { panel.hidden = true; bell.setAttribute('aria-expanded', 'false'); };
  const markRead = () => fetch('/api/notifications/read', { method: 'POST', credentials: 'same-origin' }).then(poll).catch(() => {});
  bell.addEventListener('click', e => {
    e.stopPropagation();
    const open = panel.hidden;
    panel.hidden = !open;
    bell.setAttribute('aria-expanded', String(open));
    if (open) poll();
  });
  $('markAll').addEventListener('click', markRead);
  document.addEventListener('click', e => { if (!panel.contains(e.target) && !bell.contains(e.target)) closePanel(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') closePanel(); });

  const osBtn = $('osBtn');
  if ('Notification' in window) {
    const paintOs = () => { osBtn.hidden = Notification.permission === 'granted'; };
    osBtn.addEventListener('click', () => Notification.requestPermission().then(paintOs));
    paintOs();
  } else {
    osBtn.hidden = true;
  }

  poll();
  setInterval(poll, 20000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) poll(); });
  window.Notify = { push, play };
})();
