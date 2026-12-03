import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { writeFile } from 'node:fs/promises';
import { request } from 'node:http';
import { setTimeout as delay } from 'node:timers/promises';
import { chromium } from 'file:///A:/aptlantis.net/node_modules/.pnpm/playwright@1.61.1/node_modules/playwright/index.mjs';

const base = 'http://127.0.0.1:4335';
const root = 'E:/PUBLISHING/Logos-Themes/.private/visual-preview-dist';
const server = spawn('python.exe', ['-B', '-m', 'http.server', '4335', '--bind', '127.0.0.1',
  '--directory', root], { stdio: 'ignore', windowsHide: true });
let browser;
const checks = {};
const errors = [];

function ready() {
  return new Promise(resolve => {
    const probe = request(base, { method: 'HEAD', timeout: 1000 }, response => {
      response.resume();
      resolve(response.statusCode === 200);
    });
    probe.on('error', () => resolve(false));
    probe.on('timeout', () => probe.destroy());
    probe.end();
  });
}

async function visit(page, route) {
  console.log('Checking ' + route);
  const response = await page.goto(base + route, { waitUntil: 'domcontentloaded' });
  assert.equal(response?.status(), 200, route);
  checks[route] = { title: await page.title(), status: response.status() };
  assert.ok(checks[route].title.trim(), route);
}

try {
  for (let attempt = 0; attempt < 60; attempt += 1) {
    assert.equal(server.exitCode, null, 'Preview port is already in use or the server failed');
    if (await ready()) break;
    await delay(250);
  }
  browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  page.setDefaultTimeout(15000);
  page.setDefaultNavigationTimeout(20000);
  page.on('pageerror', error => errors.push(error.message));
  await visit(page, '/');
  assert.ok(await page.locator('main').count());
  await visit(page, '/themes/');
  const detail = '/themes/apt-ada/';
  assert.ok(await page.locator('a[href="' + detail + '"]').count());
  await visit(page, detail);
  const preview = page.locator('main img[src^="/themes/screenshots/"]').first();
  const imageSource = await preview.getAttribute('src');
  assert.ok((await preview.getAttribute('alt'))?.trim());
  const imageResponse = await page.request.get(new URL(imageSource, base).href);
  assert.equal(imageResponse.status(), 200);
  assert.match(imageResponse.headers()['content-type'], /^image\//);
  checks.themeImage = true;

  await visit(page, '/themes/accessibility/');
  const audit = '/themes/accessibility/apt-ada/siyuan/';
  await visit(page, audit);
  const download = await page.locator('a[href$=".json"]').filter({ visible: true }).first().getAttribute('href');
  assert.ok(download);
  const data = await page.request.get(new URL(download, base).href);
  assert.equal(data.status(), 200);
  assert.equal(typeof await data.json(), 'object');
  checks.auditDownload = true;

  await visit(page, '/');
  const search = page.getByRole('button', { name: /search/i }).filter({ visible: true }).first();
  await search.click();
  const query = page.locator('.pagefind-ui__search-input');
  await query.fill('Ada');
  await page.locator('.pagefind-ui__result-link').first().waitFor({ timeout: 20000 });
  assert.match(await page.locator('.pagefind-ui__result-link').first().innerText(), /\S/);
  checks.pagefind = true;

  await page.setViewportSize({ width: 390, height: 844 });
  await visit(page, detail);
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
  checks.mobileNoDocumentOverflow = true;
  const artifact = { status: 'verified', root, checks, pageErrors: [...new Set(errors)] };
  await writeFile(new URL('./browser-check.json', import.meta.url), JSON.stringify(artifact, null, 2) + '\n');
  console.log(JSON.stringify(artifact, null, 2));
} finally {
  if (browser) await browser.close();
  server.kill();
}
