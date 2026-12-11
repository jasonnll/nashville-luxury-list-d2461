/* Standalone ad landing pages (/go/...).
 * - Sends the form to Netlify Forms (same as the rest of the site), so netlify/functions/submission-created.mts
 *   routes the lead to the "NLL lead routing" workflow: Master Lead Log, Mailchimp, Compass CRM, Slack, email alert.
 * - Reports the lead as GA4 "generate_lead"; /assets/js/ads-conversions.js turns that into the Google Ads conversion.
 * - First-touch source and Google Ads click IDs are added to the form by /assets/js/signals.js.
 * - A phone-only sticky button scrolls back to the form while the form is off screen. */
(function (w, d) {
  'use strict';
  var encode = function (data) {
    return Object.keys(data).map(function (k) { return encodeURIComponent(k) + '=' + encodeURIComponent(data[k]); }).join('&');
  };
  function track(name, params) { try { if (typeof w.gtag === 'function') w.gtag('event', name, params || {}); } catch (e) {} }

  d.querySelectorAll('form[data-go-form]').forEach(function (form) {
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      if (!form.checkValidity()) { form.reportValidity(); return; }
      var btn = form.querySelector('[type="submit"]');
      var label = btn.textContent;
      btn.textContent = 'Sending…';
      btn.disabled = true;
      var data = {};
      new FormData(form).forEach(function (v, k) { data[k] = v; });
      data['form-name'] = form.getAttribute('name');
      var done = function () {
        track('generate_lead', { form_name: form.getAttribute('name') || '', page: location.pathname });
        var card = form.closest('.go-card');
        var ok = card && card.querySelector('.go-success');
        if (ok) { form.hidden = true; ok.hidden = false; ok.focus && ok.focus(); }
        btn.textContent = label; btn.disabled = false;
      };
      fetch('/', { method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body: encode(data) })
        .then(function (r) {
          if (r.ok) return done();
          throw new Error('status ' + r.status);
        })
        .catch(function () {
          // Keep the visitor's answers and let them try again instead of showing a false "sent"
          btn.textContent = label; btn.disabled = false;
          var err = form.querySelector('.go-err');
          if (err) err.hidden = false;
        });
    });
  });

  d.querySelectorAll('a[data-go-download]').forEach(function (a) {
    a.addEventListener('click', function () { track('file_download', { file_name: a.getAttribute('data-go-download') }); });
  });

  var sticky = d.querySelector('.go-sticky');
  var card = d.getElementById('get');
  if (sticky && card && 'IntersectionObserver' in w) {
    var past = false, visible = true;
    var update = function () { sticky.classList.toggle('show', past && !visible); };
    new IntersectionObserver(function (es) {
      var r = es[0];
      visible = r.isIntersecting;
      past = !visible && r.boundingClientRect.top < 0;
      update();
    }).observe(card);
  }
})(window, document);
