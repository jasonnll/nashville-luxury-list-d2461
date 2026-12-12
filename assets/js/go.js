/* Standalone ad landing pages (/go/...).
 * - Step-by-step form: an easy tap question first, contact details last. Without JavaScript every step shows
 *   and the form posts normally to Netlify.
 * - Sends the form to Netlify Forms (same as the rest of the site), so netlify/functions/submission-created.mts
 *   routes the lead to the "NLL lead routing" workflow: Master Lead Log, Mailchimp, Compass CRM, Slack, email alert.
 * - Reports GA4 "generate_lead" only after Netlify accepts the post; /assets/js/ads-conversions.js turns that into
 *   the Google Ads conversion. "form_step" events show where visitors stop.
 * - First-touch source and Google Ads click IDs are added to the form by /assets/js/signals.js.
 * - Property tax calculator (relocation page) and a phone-only sticky button back to the form. */
(function (w, d) {
  'use strict';
  d.documentElement.classList.add('js');
  function track(name, params) { try { if (typeof w.gtag === 'function') w.gtag('event', name, params || {}); } catch (e) {} }
  var encode = function (data) {
    return Object.keys(data).map(function (k) { return encodeURIComponent(k) + '=' + encodeURIComponent(data[k]); }).join('&');
  };

  d.querySelectorAll('form[data-go-form]').forEach(function (form) {
    var steps = [].slice.call(form.querySelectorAll('.go-step'));
    var bar = form.querySelector('.go-progress');
    var label = bar && bar.querySelector('span');
    var name = form.getAttribute('name') || '';
    var cur = 0;

    function show(i, focus) {
      cur = Math.max(0, Math.min(i, steps.length - 1));
      steps.forEach(function (s, k) { s.classList.toggle('on', k === cur); });
      if (bar) {
        bar.style.setProperty('--pct', Math.round(((cur + 1) / steps.length) * 100) + '%');
        if (label) label.textContent = 'Step ' + (cur + 1) + ' of ' + steps.length;
      }
      if (cur === steps.length - 1) ready();
      if (focus) {
        var f = steps[cur].querySelector('input:not([type=hidden]):not([type=radio]):not([type=checkbox]), select');
        if (f) setTimeout(function () { f.focus({ preventScroll: true }); }, 60);
      }
    }
    // Contact step: confirm what they picked, so it feels like delivery, not a sign-up
    function ready() {
      var box = form.querySelector('[data-ready]');
      if (!box) return;
      var pick = function (n) { return [].slice.call(form.querySelectorAll('input[name="' + n + '"]:checked')).map(function (x) { return x.value; }); };
      var esc = function (t) { return String(t).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); };
      var areas = pick('areas').filter(function (a) { return !/not sure|open to/i.test(a); }).join(' / ');
      var html;
      if (name === 'relocation-guide') {
        html = '&#10003; Your <b>' + esc(areas || 'Nashville') + '</b> relocation kit is ready: the 25-page Playbook plus the area guides.';
      } else {
        var price = pick('price_range')[0];
        html = '&#10003; Got it: <b>' + esc(price || '$1.5M+') + '</b>' + (areas ? ' in <b>' + esc(areas) + '</b>' : '') + '. Jason sends matches, including private and coming-soon homes, before they hit Zillow.';
      }
      box.innerHTML = html;
      box.hidden = false;
    }
    function valid(i) {
      var ok = true;
      steps[i].querySelectorAll('input, select').forEach(function (el) {
        if (ok && !el.checkValidity()) { el.reportValidity(); ok = false; track('form_invalid', { form_name: name, step: i + 1, field: el.name }); }
      });
      return ok;
    }
    function next() {
      if (!valid(cur)) return;
      track('form_step', { form_name: name, step: cur + 1, page: location.pathname });
      show(cur + 1, true);
    }
    show(0, false);
    // Back from a plain (fallback) post: show the thank-you state
    if (/[?&]sent=1/.test(location.search)) {
      var c0 = form.closest('.go-card'), ok0 = c0 && c0.querySelector('.go-success');
      if (ok0) { form.hidden = true; var h0 = c0.querySelector('.go-card-head'); if (h0) h0.hidden = true; ok0.hidden = false; }
      track('generate_lead', { form_name: name, page: location.pathname, method: 'fallback' });
    }

    // A tap on a single-choice answer moves straight to the next step
    form.querySelectorAll('.go-step[data-auto] input[type=radio]').forEach(function (r) {
      r.addEventListener('change', function () { setTimeout(next, 180); });
    });
    form.querySelectorAll('[data-next]').forEach(function (b) { b.addEventListener('click', next); });
    form.querySelectorAll('[data-back]').forEach(function (b) { b.addEventListener('click', function () { show(cur - 1, false); }); });

    form.addEventListener('submit', function (e) {
      e.preventDefault();
      if (cur < steps.length - 1) { next(); return; }
      for (var i = 0; i < steps.length; i++) { if (!valid(i)) { show(i, false); return; } }
      var btn = form.querySelector('[type="submit"]');
      var text = btn.textContent;
      btn.textContent = 'Sending…';
      btn.disabled = true;
      var fd = new FormData(form), data = {};
      fd.forEach(function (v, k) { data[k] = data[k] ? data[k] + ', ' + v : v; });
      data['form-name'] = name;
      var err = form.querySelector('.go-err');
      if (err) err.hidden = true;
      track('form_send', { form_name: name, page: location.pathname });
      var body = encode(data), done = false;
      // If the background post fails or hangs, post the form the plain way so the lead is never lost.
      var fallback = function (why) {
        if (done) return; done = true;
        track('form_error', { form_name: name, page: location.pathname, reason: String(why).slice(0, 80) });
        try { sessionStorage.setItem('nll_last_form', name); } catch (x) {}
        HTMLFormElement.prototype.submit.call(form);
      };
      var timer = setTimeout(function () { fallback('timeout'); }, 12000);
      fetch('/', { method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body: body })
        .then(function (r) {
          if (!r.ok) throw new Error('status ' + r.status);
          if (done) return; done = true; clearTimeout(timer);
          track('generate_lead', { form_name: name, page: location.pathname });
          var card = form.closest('.go-card');
          var ok = card && card.querySelector('.go-success');
          if (ok) {
            form.hidden = true;
            var head = card.querySelector('.go-card-head');
            if (head) head.hidden = true;
            ok.hidden = false;
            ok.focus({ preventScroll: true });
            card.scrollIntoView({ behavior: 'smooth', block: 'start' });
          }
        })
        .catch(function (e) { clearTimeout(timer); if (err) err.hidden = false; fallback(e && e.message || 'network'); })
        .then(function () { btn.textContent = text; btn.disabled = false; });
    });
  });

  d.querySelectorAll('a[data-go-download]').forEach(function (a) {
    a.addEventListener('click', function () { track('file_download', { file_name: a.getAttribute('data-go-download') }); });
  });

  // Property tax calculator: Tennessee assesses homes at 25% of appraised value, then applies the local rate per $100.
  var calc = d.querySelector('[data-go-calc]');
  if (calc) {
    var range = calc.querySelector('input[type=range]');
    var out = calc.querySelector('.go-price');
    var rows = [].slice.call(calc.querySelectorAll('.go-bar-row'));
    var save = calc.querySelector('[data-save]');
    var from = calc.querySelector('select[data-from]');
    var incomeOut = calc.querySelector('[data-income]');
    var used = false;
    var money = function (n) { return '$' + Math.round(n).toLocaleString('en-US'); };
    var update = function () {
      var price = +range.value;
      out.textContent = '$' + (price / 1e6).toFixed(2).replace(/\.?0+$/, '') + 'M';
      var taxes = rows.map(function (r) { return price * 0.25 * (+r.getAttribute('data-rate')) / 100; });
      var max = Math.max.apply(null, taxes), min = Math.min.apply(null, taxes);
      rows.forEach(function (r, i) {
        r.querySelector('.amt').textContent = money(taxes[i]) + '/yr';
        r.style.setProperty('--w', Math.max(6, (taxes[i] / max) * 100) + '%');
      });
      if (save) save.textContent = money(max - min) + ' a year';
    };
    var showIncome = function () {
      if (!from || !incomeOut) return;
      var o = from.options[from.selectedIndex];
      incomeOut.innerHTML = o.value ? 'Top state income tax rate in ' + o.text + ': <b>' + o.value + '</b>. In Tennessee: <b>0%</b> on wages and investment income.' : '';
    };
    var firstUse = function () { if (!used) { used = true; track('calculator_use', { tool: 'property_tax', page: location.pathname }); } };
    range.addEventListener('input', function () { update(); firstUse(); });
    if (from) from.addEventListener('change', function () { showIncome(); firstUse(); });
    update(); showIncome();
  }

  var sticky = d.querySelector('.go-sticky');
  var card = d.getElementById('get');
  if (sticky && card && 'IntersectionObserver' in w) {
    var past = false, visible = true;
    var upd = function () { sticky.classList.toggle('show', past && !visible); };
    new IntersectionObserver(function (es) {
      var r = es[0];
      visible = r.isIntersecting;
      past = !visible && r.boundingClientRect.top < 0;
      upd();
    }).observe(card);
  }
})(window, document);
