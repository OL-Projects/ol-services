// Verifies the DEPLOYED quote form: the tender line must reach the composed message,
// the empty-tender path must not emit a dangling label, and the page must throw nothing.
// Usage: node test-lp-form.js [url]   default = the live page
const puppeteer = require('puppeteer-core');

const URL_ = process.env.LP_URL || 'https://services.olcontrol.com/lp.html';
const TENDER = '5P468-26-0300/A';

const assert = (cond, msg) => { if (!cond) { console.error('FAIL: ' + msg); process.exitCode = 1; } else console.log('ok  ' + msg); };

(async () => {
  const browser = await puppeteer.launch({
    headless: 'new',
    executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    args: ['--no-sandbox']
  });
  const page = await browser.newPage();
  const errs = [];
  page.on('pageerror', e => errs.push(e.message));
  page.on('console', m => { if (m.type() === 'error') errs.push(m.text()); });

  await page.goto(URL_, { waitUntil: 'domcontentloaded', timeout: 45000 });

  const body = () => page.evaluate(() => {
    const href = document.getElementById('q-preview').getAttribute('href') || '';
    return decodeURIComponent((href.split('body=')[1] || '').replace(/\+/g, ' '));
  });

  const hasTender = await page.$('#q-tender') !== null;
  assert(hasTender, 'public-tender field is on the live page');
  assert(await page.$eval('body', b => /Aucun document confidentiel demandé/.test(b.innerText)),
    'page states no confidential document is needed');

  await page.select('#q-service', 'full');
  await page.type('#q-detail', 'Toiture, édifice 4 étages.');
  if (hasTender) {
    await page.type('#q-tender', TENDER);
    await page.type('#q-name', 'Vérification');
    const withTender = await body();
    assert(withTender.includes('Appel d\'offres public : ' + TENDER), 'tender reaches the composed message');
    assert(withTender.includes('Référence : OL-FULL'), 'service reference still composed');

    await page.evaluate(() => { const t = document.getElementById('q-tender'); t.value = ''; t.dispatchEvent(new Event('input', { bubbles: true })); });
    const without = await body();
    assert(!/Appel d'offres public/.test(without), 'empty tender emits no dangling label');
  }

  assert(errs.length === 0, 'no console or page errors' + (errs.length ? ': ' + errs.join(' | ') : ''));

  await browser.close();
  console.log(process.exitCode ? 'RESULT: FAILED' : 'RESULT: PASSED');
})().catch(e => { console.error('ERR ' + e.message); process.exit(1); });
