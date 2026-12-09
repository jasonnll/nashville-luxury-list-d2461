/* Nashville Luxury List: lead follow-up helpers (loaded on every page by partials.js).

   1. First touch: remembers where a visitor first came from (UTM, referrer or direct) and the page they landed on,
      and adds both to every form they send, so each lead in the Master Lead Log carries its source. Google Ads
      click IDs (gclid, gbraid, wbraid) from the latest ad click ride along too, for offline conversion imports.
   2. Identity: after someone sends any form with their email (or arrives from a Friday List email, which carries
      Mailchimp's mc_eid), the browser remembers them. Nothing is stored for anyone else.
   3. Behavior signals, for known subscribers only: using the home value or net proceeds tool, viewing the same
      listing three times, or reading two relocation pages. Each sends one "hot-signal" form (at most once a week per
      signal) that netlify/functions/submission-created.mts passes to the lead Zap, which alerts Jason in Slack.
   Everything lives in this browser's localStorage; see /privacy-policy/. */
(function () {
  'use strict';
  var LS = window.localStorage;
  function get(k, d) { try { var v = LS.getItem(k); return v ? JSON.parse(v) : d; } catch (e) { return d; } }
  function set(k, v) { try { LS.setItem(k, JSON.stringify(v)); } catch (e) {} }
  var path = location.pathname;
  var q = new URLSearchParams(location.search);

  // ── 1. First touch ──────────────────────────────────────────────────────────
  var ft = get('nll_ft', null);
  if (!ft) {
    var src = q.get('utm_source');
    var ref = '';
    try { ref = document.referrer ? new URL(document.referrer).hostname.replace(/^www\./, '') : ''; } catch (e) {}
    if (ref && /nashvilleluxurylist\.com$/.test(ref)) ref = '';
    var label = src ? [src, q.get('utm_medium'), q.get('utm_campaign')].filter(Boolean).join(' / ')
      : q.get('gclid') ? 'google / cpc' : q.get('fbclid') ? 'facebook / social' : ref ? ref + ' / referral' : 'direct';
    ft = { s: label.slice(0, 120), l: path.slice(0, 120), t: new Date().toISOString().slice(0, 10) };
    set('nll_ft', ft);
  }
  if (q.get('mc_eid')) set('nll_mc', q.get('mc_eid').slice(0, 40));

  // Google Ads click IDs: kept for 90 days (Google's conversion window) and sent with every form, so a lead in
  // Compass can later be reported back to Google Ads as an appointment, contract or closing (offline conversions).
  var CLICK_KEYS = ['gclid', 'gbraid', 'wbraid'];
  var clk = get('nll_click', null);
  if (clk && Date.now() - (clk.at || 0) > 90 * 864e5) clk = null;
  CLICK_KEYS.forEach(function (k) {
    var v = q.get(k);
    if (v) { clk = { at: Date.now() }; clk[k] = v.slice(0, 200); }
  });
  if (clk) set('nll_click', clk);

  function stamp(form) {
    if (!form || form.nodeName !== 'FORM' || !form.querySelector('input[name="form-name"]')) return;
    var fields = [['first_touch', ft.s + ' (' + ft.t + ')'], ['landing_page', ft.l]];
    if (clk) CLICK_KEYS.forEach(function (k) { if (clk[k]) fields.push([k, clk[k]]); });
    fields.forEach(function (p) {
      var el = form.querySelector('input[name="' + p[0] + '"]');
      if (!el) { el = document.createElement('input'); el.type = 'hidden'; el.name = p[0]; form.appendChild(el); }
      if (!el.value) el.value = p[1];
    });
  }
  function stampAll() { document.querySelectorAll('form').forEach(stamp); }
  stampAll();
  new MutationObserver(function () { stampAll(); }).observe(document.body, { childList: true, subtree: true });

  // ── 2. Identity ─────────────────────────────────────────────────────────────
  // Capture phase, so the hidden fields are set before main.js reads the form.
  document.addEventListener('submit', function (e) {
    var f = e.target;
    stamp(f);
    var em = f && f.querySelector && f.querySelector('input[type="email"], input[name="email"]');
    if (em && /@/.test(em.value)) set('nll_id', em.value.trim().toLowerCase().slice(0, 120));
  }, true);

  // ── 3. Behavior signals ─────────────────────────────────────────────────────
  var WEEK = 7 * 864e5;
  var st = get('nll_sig', { v: {}, r: [], sent: {} });
  st.v = st.v || {}; st.r = st.r || []; st.sent = st.sent || {};

  function send(signal, detail) {
    var who = get('nll_id', ''), mc = get('nll_mc', '');
    if (!who && !mc) return;
    var key = signal + '|' + detail;
    if (st.sent[key] && Date.now() - st.sent[key] < WEEK) return;
    st.sent[key] = Date.now(); set('nll_sig', st);
    var body = new URLSearchParams({
      'form-name': 'hot-signal', email: who, mc_eid: mc, signal: signal, detail: detail.slice(0, 200),
      page: location.href.slice(0, 300), first_touch: ft.s, landing_page: ft.l,
    });
    try { fetch('/', { method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body: body.toString(), keepalive: true }); } catch (e) {}
  }

  // Listings: Jason's own listing pages, and IDX property pages under /search/.
  var listingKey = /^\/\d+[a-z0-9-]*\.html$/i.test(path) || /^\/\d+-[a-z0-9-]+\/$/i.test(path) ? path
    : /^\/search\//.test(path) && /(listing|property|mls|idx)/i.test(location.search + location.hash) ? path + location.search + location.hash : '';
  if (listingKey) {
    st.v[listingKey] = (st.v[listingKey] || 0) + 1;
    set('nll_sig', st);
    if (st.v[listingKey] >= 3) send('repeat-listing-view', document.title + ' (' + st.v[listingKey] + ' views)');
  }

  // Relocation research: two different relocation pages.
  if (/^\/(relocation|guides|playbook)\//.test(path) || /relocat/.test(path)) {
    if (st.r.indexOf(path) < 0) { st.r.push(path); st.r = st.r.slice(-10); set('nll_sig', st); }
    if (st.r.length >= 2) send('relocation-research', st.r.slice(-3).join(', '));
  }

  // Seller tools: any use of the home value estimate or net proceeds calculator.
  if (/^\/sellers\/(home-value-estimate|net-proceeds)\//.test(path)) {
    var used = false;
    document.addEventListener('change', function (e) {
      if (used || !e.target.closest || !e.target.closest('form')) return;
      used = true;
      send(/net-proceeds/.test(path) ? 'net-proceeds-tool' : 'home-value-tool', document.title);
    });
  }

  // Seller page: reading the pricing section of /sellers/ for a known subscriber.
  if (path === '/sellers/' && 'IntersectionObserver' in window) {
    var target = document.getElementById('pricing-read');
    if (target) {
      var timer = null;
      new IntersectionObserver(function (es) {
        if (es[0].isIntersecting) timer = setTimeout(function () { send('seller-page-pricing', 'Spent 20s+ at the pricing read form on /sellers/'); }, 20000);
        else clearTimeout(timer);
      }, { threshold: 0.5 }).observe(target);
    }
  }
})();
