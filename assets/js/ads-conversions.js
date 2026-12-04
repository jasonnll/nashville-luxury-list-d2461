/* Google Ads lead conversions for Nashville Luxury List.
 * Every lead form already reports a GA4 "generate_lead" event. This script listens for
 * those events and sends the matching Google Ads conversion (once per type per page):
 *   seller / home valuation  -> Lead - Seller / Home Valuation ($100)
 *   relocation guide/playbook -> Lead - Relocation Guide ($25)
 *   everything else           -> Lead - Buyer / Contact ($75)
 *   newsletter / Friday List  -> Lead - Newsletter / Friday List ($10)
 * Taps on a phone number (tel: links) -> Lead - Phone Tap (website) ($75).
 * Forms that post to /thank-you/ remember their name in sessionStorage so the thank-you
 * page can tell which form was sent. */
(function (w, d) {
  if (w.__nllAds) return; w.__nllAds = 1;
  var ID = 'AW-18543435200';
  var LABEL = { seller: 'lYskCIOLpcUdEMC7mYpF', buyer: 'c4bkCIyOpcUdEMC7mYpF', relocation: 'tCZeCMX_78QdEMC7mYpF',
                newsletter: 'veyICMCvqsUdEMC7mYpF', phone: '9z_ECMOvqsUdEMC7mYpF' };
  var VALUE = { seller: 100, buyer: 75, relocation: 25, newsletter: 10, phone: 75 };
  var fired = {};

  function lastForm() { try { return sessionStorage.getItem('nll_last_form') || ''; } catch (e) { return ''; } }
  function classify(p) {
    var s = JSON.stringify(p || {});
    if (/\/thank-you\/?$/.test(location.pathname) && lastForm()) s = lastForm();
    s = s.toLowerCase();
    if (/newsletter|friday list|subscribe/.test(s)) return 'newsletter';
    if (/seller|valuation|estimate|home-value|sell|cma/.test(s)) return 'seller';
    if (/relocat|city-guide|playbook|moving/.test(s)) return 'relocation';
    return 'buyer';
  }
  function fire(kind) {
    if (!kind || fired[kind] || typeof w.gtag !== 'function') return;
    fired[kind] = 1;
    w.gtag('event', 'conversion', { send_to: ID + '/' + LABEL[kind], value: VALUE[kind], currency: 'USD' });
  }
  function onLead(p) { try { fire(classify(p)); } catch (e) {} }

  // Lead events queued before this script loaded (e.g. the thank-you page fires one in <head>).
  (w.dataLayer || []).forEach(function (a) { if (a && a[0] === 'event' && a[1] === 'generate_lead') onLead(a[2]); });

  // Lead events fired from now on.
  var g = w.gtag;
  if (typeof g === 'function') {
    w.gtag = function () {
      var r = g.apply(this, arguments);
      if (arguments[0] === 'event' && arguments[1] === 'generate_lead') onLead(arguments[2]);
      return r;
    };
  }

  // Taps or clicks on a phone number.
  d.addEventListener('click', function (e) {
    var a = e.target && e.target.closest ? e.target.closest('a[href^="tel:"]') : null;
    if (a) fire('phone');
  }, true);

  // Remember which form was submitted, for forms that redirect to /thank-you/.
  d.addEventListener('submit', function (e) {
    var f = e.target;
    if (f && f.getAttribute) { try { sessionStorage.setItem('nll_last_form', f.getAttribute('name') || f.id || ''); } catch (x) {} }
  }, true);
})(window, document);
