(() => {
  const body = document.body;
  const isAdmin = body.classList.contains('is-admin');

  // Topbar scroll effekti
  const topbar = document.querySelector('.top');
  if (topbar) {
    const onScroll = () => topbar.classList.toggle('scrolled', window.scrollY > 10);
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
  }

  // İstifadəçi hissəsində yüngül kopyalama / ekran görüntüsü qorunması
  if (!isAdmin) {
    const hide = (ms = 1600) => {
      body.classList.add('blank');
      setTimeout(() => body.classList.remove('blank'), ms);
    };
    document.addEventListener('contextmenu', e => {
      if (!['INPUT', 'TEXTAREA'].includes(e.target.tagName)) e.preventDefault();
    });
    document.addEventListener('copy', e => {
      if (!['INPUT', 'TEXTAREA'].includes(e.target.tagName)) e.preventDefault();
    });
    document.addEventListener('dragstart', e => e.preventDefault());
    document.addEventListener('keydown', e => {
      const k = (e.key || '').toLowerCase();
      if (e.key === 'PrintScreen' || (e.ctrlKey && ['s', 'p', 'u'].includes(k)) || (e.metaKey && e.shiftKey)) {
        e.preventDefault();
        hide();
      }
    });
    document.addEventListener('visibilitychange', () => body.classList.toggle('blank', document.hidden));
  }

  // Mobil admin menyu (drawer + backdrop)
  const side = document.querySelector('.side');
  const backdrop = document.querySelector('.side-backdrop');
  const closeSide = () => {
    side?.classList.remove('open');
    backdrop?.classList.remove('open');
  };
  document.querySelectorAll('[data-toggle-side]').forEach(btn =>
    btn.addEventListener('click', () => {
      side?.classList.toggle('open');
      backdrop?.classList.toggle('open');
    })
  );
  backdrop?.addEventListener('click', closeSide);
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape') closeSide();
  });

  // Şifrə göstər/gizlət düyməsi
  document.querySelectorAll('[data-pw-toggle]').forEach(btn => {
    btn.addEventListener('click', () => {
      const input = btn.parentElement.querySelector('input');
      if (!input) return;
      const show = input.type === 'password';
      input.type = show ? 'text' : 'password';
      btn.innerHTML = `<i class="fa-solid ${show ? 'fa-eye-slash' : 'fa-eye'}"></i>`;
      btn.setAttribute('aria-label', show ? 'Şifrəni gizlət' : 'Şifrəni göstər');
    });
  });

  // Kart / siyahı filtrləri və axtarış
  document.querySelectorAll('[data-filter-group]').forEach(group => {
    const target = document.querySelector(group.dataset.filterGroup);
    if (!target) return;
    const items = Array.from(target.querySelectorAll('[data-filter-item]'));
    const emptyEl = target.querySelector('[data-filter-empty]');
    const searchInput = group.querySelector('[data-filter-search]');
    const pills = Array.from(group.querySelectorAll('[data-filter-value]'));
    let activeFilter = 'all';

    const apply = () => {
      const q = (searchInput?.value || '').trim().toLowerCase();
      let shown = 0;
      items.forEach(el => {
        const type = el.dataset.filterType || 'all';
        const text = (el.dataset.filterText || el.textContent || '').toLowerCase();
        const okType = activeFilter === 'all' || type === activeFilter;
        const okText = !q || text.includes(q);
        el.hidden = !(okType && okText);
        if (!el.hidden) shown++;
      });
      if (emptyEl) emptyEl.hidden = shown > 0;
    };

    pills.forEach(pill => {
      pill.addEventListener('click', () => {
        activeFilter = pill.dataset.filterValue;
        pills.forEach(p => p.classList.toggle('on', p === pill));
        apply();
      });
    });
    searchInput?.addEventListener('input', apply);
  });

  // Cədvəl axtarışı (admin siyahıları)
  document.querySelectorAll('[data-table-search]').forEach(input => {
    const table = document.querySelector(input.dataset.tableSearch);
    if (!table) return;
    const rows = Array.from(table.querySelectorAll('tbody tr'));
    input.addEventListener('input', () => {
      const q = input.value.trim().toLowerCase();
      rows.forEach(tr => {
        if (tr.dataset.empty) return;
        tr.hidden = !!q && !tr.textContent.toLowerCase().includes(q);
      });
    });
  });

  // Flash mesajlar yumşaq itir (login səhifəsi üçün)
  document.querySelectorAll('.flash').forEach(el => setTimeout(() => {
    el.style.transition = 'opacity .45s, transform .45s';
    el.style.opacity = '0';
    el.style.transform = 'translateY(-6px)';
    setTimeout(() => el.remove(), 450);
  }, 4500));
})();
