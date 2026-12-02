// Query-string prefill for the home quote form (index.html / en/index.html).
//
// WHY: outside agents and builder directories cannot submit a JavaScript form. They can link.
// With this block, a link like  https://services.olcontrol.com/nouveau-client.html?d=...
// lands on the home page with the work description already typed in, so a stranger (or an
// agent reading a directory listing) needs one click, not a filled form.
//
// Contract: reads ?d= (detail, <= 1500 chars) and ?s= (one of the offer keys).
// Never throws; if anything is missing it does nothing and the page behaves exactly as before.
(function () {
  'use strict';
  var MAXD = 1500;
  var KEYS = ['first', 'full', 'micro', 'audit', 'automation', 'other'];
  try {
    var q = new URLSearchParams(window.location.search);
    var d = (q.get('d') || '').trim().slice(0, MAXD);
    var s = (q.get('s') || '').trim();
    if (!d && !s) return;
    var detailEl = document.getElementById('q-detail');
    var serviceEl = document.getElementById('q-service');
    var form = document.getElementById('quote');
    if (detailEl && d) detailEl.value = d;
    if (serviceEl && KEYS.indexOf(s) >= 0) serviceEl.value = s;
    if (form) form.scrollIntoView({ behavior: 'smooth', block: 'center' });
    if (detailEl) detailEl.dispatchEvent(new Event('input', { bubbles: true }));
    if (serviceEl) serviceEl.dispatchEvent(new Event('change', { bubbles: true }));
    if (document.title.indexOf('·') < 0) document.title = document.title + ' · demande préremplie';
  } catch (e) { /* no-op: never break the page */ }
})();
