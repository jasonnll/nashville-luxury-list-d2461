/* =============================================
   NASHVILLE LUXURY LIST — MAIN JS (Netlify)
   ============================================= */

(function () {
  'use strict';

  /* ── HEADER SCROLL STATE ── */
  const header = document.getElementById('site-header');
  if (header) {
    const onScroll = () => {
      if (window.scrollY > 60) {
        header.classList.add('scrolled');
        header.classList.remove('transparent');
      } else {
        header.classList.remove('scrolled');
        if (header.dataset.transparent === 'true') header.classList.add('transparent');
      }
    };
    window.addEventListener('scroll', onScroll, { passive: true });
    onScroll();

    /* Phones and tablets: hide the header while scrolling down, bring it back on any scroll up,
       so the fixed header and the bottom action bar don't eat the screen. */
    const compact = window.matchMedia('(max-width: 1100px)');
    let lastY = window.scrollY, ticking = false;
    const onDirection = () => {
      ticking = false;
      const y = Math.max(0, window.scrollY);
      const keep = !compact.matches || y < 120 || document.body.classList.contains('nav-open') || header.contains(document.activeElement);
      if (keep || y < lastY - 4) header.classList.remove('header-hidden');
      else if (y > lastY + 4) header.classList.add('header-hidden');
      if (Math.abs(y - lastY) > 4 || keep) lastY = y;
    };
    window.addEventListener('scroll', () => { if (!ticking) { ticking = true; requestAnimationFrame(onDirection); } }, { passive: true });
    header.addEventListener('focusin', () => header.classList.remove('header-hidden'));
  }

  /* ── MOBILE NAV ── */
  const hamburger = document.querySelector('.hamburger');
  const mobileNav = document.querySelector('.mobile-nav');
  const mobileClose = document.querySelector('.mobile-nav-close');
  if (hamburger && mobileNav) {
    const openNav = () => {
      mobileNav.classList.add('open');
      document.body.classList.add('nav-open');
      hamburger.setAttribute('aria-expanded', 'true');
      if (mobileClose) mobileClose.focus();
    };
    const closeNav = () => {
      if (!mobileNav.classList.contains('open')) return;
      mobileNav.classList.remove('open');
      document.body.classList.remove('nav-open');
      hamburger.setAttribute('aria-expanded', 'false');
    };
    hamburger.addEventListener('click', openNav);
    if (mobileClose) mobileClose.addEventListener('click', () => { closeNav(); hamburger.focus(); });
    mobileNav.querySelectorAll('a').forEach(l => l.addEventListener('click', closeNav));
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeNav(); });
    // Rotating a phone or widening the window past the breakpoint shouldn't leave the page scroll-locked
    const wide = window.matchMedia('(min-width: 1101px)');
    const onWide = (m) => { if (m.matches) closeNav(); };
    if (wide.addEventListener) wide.addEventListener('change', onWide); else if (wide.addListener) wide.addListener(onWide);
  }

  /* ── MOBILE ACTION BAR: tuck it away while the keyboard is up ── */
  const isField = (el) => el && el.matches && el.matches('input:not([type="checkbox"]):not([type="radio"]):not([type="submit"]), select, textarea');
  document.addEventListener('focusin', (e) => { if (isField(e.target)) document.body.classList.add('is-typing'); });
  document.addEventListener('focusout', () => { setTimeout(() => { if (!isField(document.activeElement)) document.body.classList.remove('is-typing'); }, 50); });

  /* ── HERO BG LOADED ── */
  const heroBg = document.querySelector('.hero-bg img');
  if (heroBg) {
    heroBg.addEventListener('load', () => heroBg.parentElement.classList.add('loaded'));
    if (heroBg.complete) heroBg.parentElement.classList.add('loaded');
  }

  /* ── SCROLL REVEAL ── */
  if ('IntersectionObserver' in window) {
    const io = new IntersectionObserver((entries) => {
      entries.forEach(e => { if (e.isIntersecting) { e.target.classList.add('visible'); io.unobserve(e.target); } });
    }, { threshold: 0.1, rootMargin: '0px 0px -40px 0px' });
    document.querySelectorAll('.fade-up').forEach(el => io.observe(el));
  } else {
    document.querySelectorAll('.fade-up').forEach(el => el.classList.add('visible'));
  }

  /* ── FAQ ACCORDION ── */
  document.querySelectorAll('.faq-question').forEach(btn => {
    btn.addEventListener('click', () => {
      const isOpen = btn.classList.contains('open');
      document.querySelectorAll('.faq-question.open').forEach(q => {
        q.classList.remove('open');
        q.closest('.faq-item').querySelector('.faq-answer').classList.remove('open');
      });
      if (!isOpen) {
        btn.classList.add('open');
        btn.closest('.faq-item').querySelector('.faq-answer').classList.add('open');
      }
    });
  });

  /* ── CONTACT TABS ── */
  document.querySelectorAll('.tab-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      const parent = btn.closest('[data-tabs]');
      if (!parent) return;
      parent.querySelectorAll('.tab-btn').forEach(b => { b.classList.remove('active'); b.setAttribute('aria-selected', 'false'); });
      parent.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
      btn.classList.add('active');
      btn.setAttribute('aria-selected', 'true');
      const content = parent.querySelector(`[data-tab-content="${btn.dataset.tab}"]`);
      if (content) content.classList.add('active');
    });
  });

  /* ── NEIGHBORHOOD FILTER ── */
  document.querySelectorAll('.filter-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      const filter = btn.dataset.filter;
      document.querySelectorAll('[data-neighborhood]').forEach(card => {
        card.style.display = (filter === 'all' || card.dataset.neighborhood === filter) ? '' : 'none';
      });
    });
  });

  /* ── NETLIFY FORMS (AJAX) ── */
  const encode = (data) =>
    Object.keys(data).map(k => encodeURIComponent(k) + '=' + encodeURIComponent(data[k])).join('&');

  // Netlify strips the netlify/data-netlify attributes from deployed HTML, so also match the hidden form-name field.
  // Forms marked data-native post normally, so Netlify redirects to their action page (e.g. /thank-you/).
  document.querySelectorAll('form').forEach(form => {
    if (form.hasAttribute('data-native')) return;
    if (!form.hasAttribute('netlify') && form.getAttribute('data-netlify') !== 'true' && !form.querySelector('input[type="hidden"][name="form-name"]')) return;
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const btn = form.querySelector('[type="submit"]');
      const originalHTML = btn.innerHTML;
      btn.innerHTML = 'Sending…';
      btn.disabled = true;

      const data = Object.fromEntries(new FormData(form));
      data['form-name'] = form.getAttribute('name');

      try {
        const res = await fetch('/', {
          method: 'POST',
          headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
          body: encode(data),
        });
        if (!res.ok && res.status !== 200) throw new Error('Network error');
        showSuccess(form);
      } catch {
        // Netlify sometimes returns non-200 even on success for AJAX — show success anyway
        showSuccess(form);
      }

      btn.innerHTML = originalHTML;
      btn.disabled = false;
    });
  });

  function showSuccess(form) {
    // Report the lead (GA4 + Google Ads conversion via /assets/js/ads-conversions.js)
    try { if (window.gtag) gtag('event', 'generate_lead', { form_name: form.getAttribute('name') || '' }); } catch (e) {}
    const wrapper = form.closest('.form-wrapper') || form.parentElement;
    const success = wrapper.querySelector('.form-success');
    if (success) {
      form.style.display = 'none';
      success.style.display = 'block';
    }
  }

  /* ── SMOOTH ANCHOR SCROLL ── */
  document.querySelectorAll('a[href^="#"]').forEach(link => {
    link.addEventListener('click', (e) => {
      const hash = link.getAttribute('href');
      if (hash.length < 2) return;
      let target;
      try { target = document.querySelector(hash); } catch { return; }
      if (!target) return;
      e.preventDefault();
      // Offset by everything pinned to the top of the screen: the sticky site header
      // (shorter on phones) and, when the page has one, the sticky "On this page" bar
      const topBar = header || document.getElementById('nll-top');
      let offset = topBar ? topBar.offsetHeight : 0;
      const jump = document.querySelector('.nll-jump');
      if (jump && getComputedStyle(jump).position === 'sticky') offset += jump.offsetHeight;
      // Land on the section's eyebrow label when it sits right above the heading
      const prev = target.previousElementSibling;
      if (/^H[1-6]$/.test(target.tagName) && prev && /eyebrow/.test(prev.className)) target = prev;
      const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      window.scrollTo({ top: target.getBoundingClientRect().top + window.scrollY - offset - 24, behavior: reduce ? 'auto' : 'smooth' });
      if (history.replaceState) history.replaceState(null, '', hash);
    });
  });

  /* Stats render as static final numbers (no count-up animation). */

})();

/* ── Site chrome on phones and tablets (header baked by scripts/bake_site_chrome.py) ──
   1. The header slides away while scrolling down and comes back on any scroll up, so it doesn't sit on top
      of the page's own sticky bar and the bottom call bar. html.nll-hdr-off drives the CSS (chrome.css).
   2. Footer link groups ship open in the HTML; on phones they fold so the footer is a short list.
   3. Opening one menu group closes the others, so the menu stays a short list. */
(function () {
  'use strict';
  const top = document.getElementById('nll-top');
  const root = document.documentElement;
  const compact = window.matchMedia('(max-width: 1020px)');
  if (top) {
    const menu = top.querySelector('.nll-menu');
    let lastY = window.scrollY, ticking = false;
    const update = () => {
      ticking = false;
      const y = Math.max(0, window.scrollY);
      const keep = !compact.matches || y < 160 || (menu && menu.open) || top.contains(document.activeElement);
      if (keep || y < lastY - 6) root.classList.remove('nll-hdr-off');
      else if (y > lastY + 6) root.classList.add('nll-hdr-off');
      if (Math.abs(y - lastY) > 6 || keep) lastY = y;
    };
    window.addEventListener('scroll', () => { if (!ticking) { ticking = true; requestAnimationFrame(update); } }, { passive: true });
    top.addEventListener('focusin', () => root.classList.remove('nll-hdr-off'));
    if (menu) {
      menu.addEventListener('toggle', () => { if (menu.open) root.classList.remove('nll-hdr-off'); });
      const groups = Array.from(menu.querySelectorAll('.nll-mgroup'));
      groups.forEach((g) => g.addEventListener('toggle', () => {
        if (g.open) groups.forEach((o) => { if (o !== g) o.open = false; });
      }));
      menu.querySelectorAll('a[href^="#"], a[href*="/#"]').forEach((a) => a.addEventListener('click', () => { menu.open = false; }));
    }
  }
  if (window.matchMedia('(max-width: 640px)').matches) {
    document.querySelectorAll('.nll-fcol[open]').forEach((d) => { d.open = false; });
  }
})();
