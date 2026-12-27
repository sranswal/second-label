import { chromium } from 'playwright-core';
import { createServer } from 'node:http';
import { readFileSync, readdirSync } from 'node:fs';
import { join, extname } from 'node:path';
import assert from 'node:assert/strict';

const root = process.argv[2] || '../publish/public-site';
assert.deepEqual(readdirSync(root).sort(), [
  '_headers',
  'assets',
  'cohorts.json',
  'index.html',
  'mark.svg',
]);
const assets = readdirSync(join(root, 'assets'));
const allowed = new Set([
  '/cohorts.json',
  '/index.html',
  '/mark.svg',
  ...assets.map((f) => '/assets/' + f),
]);
for (const name of assets) assert.match(name, /^[\w-]+\.(woff2|js|css)$/);
const payload = JSON.parse(readFileSync(join(root, 'cohorts.json')));
assert.deepEqual(Object.keys(payload).sort(), ['cells', 'checks']);
assert.equal(payload.checks.length, 11);
for (const c of payload.checks) {
  assert.deepEqual(Object.keys(c).sort(), ['change', 'expected', 'passed', 'title']);
  assert.equal(c.passed, true);
}
const fields = ['study', 'diabetes', 'metformin', 'hypertension', 'obesity'];
let total = 0;
for (const c of payload.cells) {
  assert.deepEqual(Object.keys(c).sort(), ['count', 'filters']);
  assert(c.filters.every((k) => fields.includes(k)));
  assert(Number.isSafeInteger(c.count) && c.count >= 10);
  total += c.count;
}
assert.equal(total, 3539);
const types = {
  '.html': 'text/html',
  '.json': 'application/json',
  '.woff2': 'font/woff2',
  '.css': 'text/css',
  '.js': 'text/javascript',
  '.svg': 'image/svg+xml',
};
const policy = readFileSync(join(root, '_headers'), 'utf8').match(
  /Content-Security-Policy: (.*)/,
)[1];
const server = createServer((req, res) => {
  const url = req.url === '/' ? '/index.html' : req.url;
  if (req.method !== 'GET' || !allowed.has(url)) return res.writeHead(404).end();
  res.writeHead(200, { 'Content-Type': types[extname(url)], 'Content-Security-Policy': policy });
  res.end(readFileSync(join(root, url)));
});
await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
const origin = 'http://127.0.0.1:' + server.address().port;
let browser;
try {
  browser = await chromium.launch({
    channel: process.env.CHROME_CHANNEL || 'chrome',
    headless: true,
  });
  const page = await browser.newPage();
  page.setDefaultTimeout(5000);
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  page.on('console', (m) => {
    if (m.type() === 'error') errors.push(m.text());
  });
  await page.route('**/*', (route) => {
    const url = new URL(route.request().url());
    if (
      url.origin !== origin ||
      (!allowed.has(url.pathname) && url.pathname !== '/') ||
      url.search ||
      route.request().method() !== 'GET'
    ) {
      errors.push(url.href);
      return route.abort();
    }
    return route.continue();
  });
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(origin);
    await page.getByText('Explore cohorts').click();
    const count = page.locator('.output strong');
    assert.equal(await count.innerText(), '66');
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({ path: '../data/public-' + width + '.png' });
    const ask = page.getByRole('textbox', { name: 'Ask Second Label' });
    await ask.fill('How many patients have diabetes without metformin?');
    await ask.press('Enter');
    assert.equal(await count.innerText(), '167');
    await ask.fill('diabetes and private-input');
    await ask.press('Enter');
    await page.getByRole('alert').waitFor();
    await page.getByRole('button', { name: 'Diabetes and hypertension' }).click();
    assert.equal(await count.innerText(), '230');
    await page.getByRole('button', { name: 'Any (OR)' }).click();
    assert.equal(await count.innerText(), '1,278');
    await page.getByRole('button', { name: 'Metformin follow-up' }).click();
    await page.getByRole('group', { name: 'Type 2 diabetes' }).getByText('Exclude').click();
    await page.locator('.output').getByText('Count withheld').waitFor();
    assert.equal(await count.count(), 0);
    await page.getByText('Wrong unit').click();
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  }
  assert.deepEqual(errors, []);
  console.log(
    'Public browser checks passed. Only static GETs, two viewports, counts and suppression verified.',
  );
} finally {
  await browser?.close();
  server.close();
}
