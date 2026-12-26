import { chromium } from 'playwright-core';
import assert from 'node:assert/strict';
const browser = await chromium.launch({
  channel: 'chrome',
  headless: true,
  args: ['--enable-unsafe-swiftshader'],
});
try {
  const page = await browser.newPage({ viewport: { width: 1360, height: 850 } });
  const errors = [];
  page.on('pageerror', (e) => {
    errors.push(e);
    console.error(e);
  });
  page.setDefaultTimeout(12000);
  await page.goto('http://127.0.0.1:' + (process.env.PORT || 4173) + '/oracle.html');
  await page.waitForSelector('.tag');
  const click = (selector) => page.locator(selector).click();
  const wait = (s, text) => page.locator(s).filter({ hasText: text }).first().waitFor();
  const shot = async (name) => {
    if (process.env.SHOTS) await page.screenshot({ path: 'traces/' + name + '.png' });
  };
  await page.waitForTimeout(600);
  await shot('orbit');
  await click('#save');
  await page.fill('input', 'Origin');
  await click('form button:first-of-type');
  await click('#ack');
  await click('#shift');
  await wait('#digest', 'Red cube moved');
  await wait('#marks', 'Moved');
  await click('.mark button:first-child');
  await click('#move');
  await wait('#phase', 'Idle');
  await click('#run');
  await wait('#holding', 'Holding');
  await click('[data-id="B"]');
  await click('#place');
  await wait('#phase', 'Idle');
  await shot('placed');
  await wait('#events', 'Verified: Red cube is in Bin B');
  await click('[data-id="blue"]');
  await click('[data-id="A"]');
  await click('#run');
  await wait('#phase', 'Approaching');
  await click('#stop');
  await wait('#phase', 'Stopped');
  await click('#reset');
  await wait('#phase', 'Stopped');
  await click('#stop');
  await click('#views button:nth-child(2)');
  await shot('overhead');
  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(300);
  await shot('mobile');
  assert(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
  assert.deepEqual(errors, []);
  console.log('Workspace smoke passed');
} finally {
  await browser.close();
}
