# Checking lp.html before or after a deploy

`node tools/test-lp-form.js [url]` drives the real page in headless Chrome and asserts the
quote form's contract: the public-tender field exists, the "no confidential document" promise is
on the page, the tender line reaches the composed message, an empty tender emits no dangling
label, and the page logs no error.

- Default URL: the live page. Pass `LP_URL=file:///path/lp.html` for a local copy.
- Needs `puppeteer-core` and a local Chrome (`npm i puppeteer-core` once, in a scratch dir).
- Negative control: run it against the previous commit — it must fail. A check that cannot fail
  is not a check.
