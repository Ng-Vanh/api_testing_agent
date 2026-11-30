import { test, expect } from '@playwright/test';
const profile = process.env.APITEST_E2E_PROFILE;

test('generated suite preview, live cases, coverage, filters and reload', async ({ page }) => {
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.goto('/');
  await page.getByLabel('Môi trường đích', { exact: true }).selectOption(profile);
  await page.getByRole('radio', { name: 'Tự sinh test case' }).check();
  await page.getByLabel('Phạm vi sinh ca').selectOption('createBooking');
  await page.getByLabel('Số ca tối đa').fill('5');
  await page.getByRole('button', { name: 'Xem trước mục tiêu' }).click();
  await expect(page.locator('.preview')).toContainText('mục tiêu runtime');
  await page.getByRole('button', { name: 'Bắt đầu kiểm thử' }).click();
  await expect(page.getByRole('heading', { name: 'Độ phủ runtime' })).toBeVisible();
  await expect(page.locator('.detail-heading')).toContainText('Hoàn tất', { timeout: 60000 });
  await expect(page.locator('.case-card')).not.toHaveCount(0);
  const reportResponse = await page.request.get(`/api/runs/${new URL(page.url()).searchParams.get('run')}/report`);
  const result = await reportResponse.json();
  expect(result.metrics.verdict_counts.ERROR).toBe(0);
  expect(result.traces.some(t => t.request.method === 'POST' && t.request.url.endsWith('/api/bookings'))).toBe(true);
  await page.getByLabel('Lọc kết luận').selectOption('UNKNOWN');
  await expect(page.locator('.suite-results')).toContainText('ca phù hợp');
  await page.getByLabel('Lọc kết luận').selectOption('');
  const before = page.url();
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Độ phủ runtime' })).toBeVisible();
  expect(page.url()).toBe(before);
  await page.locator('.coverage-targets > summary').click();
  await expect(page.locator('.target-list')).toContainText('createBooking');
  await page.screenshot({ path: 'test-results/m3-desktop.png', fullPage: true });
  await page.setViewportSize({ width: 320, height: 900 });
  const layout = await page.evaluate(() => ({
    width: innerWidth,
    scrollWidth: document.documentElement.scrollWidth,
    overflowing: [...document.querySelectorAll('main *')].filter(el => el.getBoundingClientRect().right > innerWidth + 1)
      .slice(0, 12).map(el => ({ tag: el.tagName, className: el.className, width: el.getBoundingClientRect().width })),
  }));
  expect(layout.scrollWidth, JSON.stringify(layout)).toBeLessThanOrEqual(layout.width);
  await page.screenshot({ path: 'test-results/m3-mobile.png', fullPage: true });
  expect(errors).toEqual([]);
});

test('contract violation shows defect and isolated replay confirms signature', async ({ page }) => {
  // Deliberately incompatible contract is a controlled validator fixture, not a claim of a real QAirline bug.
  const spec = { openapi: '3.0.0', info: { title: 'Injected contract violation', version: '1' }, paths: {
    '/api/airports': { get: { operationId: 'wrongAirportContract', responses: { '200': { description: 'test fixture', content: {
      'application/json': { schema: { type: 'object', required: ['airports'], properties: { airports: { type: 'integer' } } } }
    } } } } }
  } };
  await page.goto('/');
  await page.getByLabel('Môi trường đích', { exact: true }).selectOption(profile);
  await page.getByLabel('Tải lên JSON hoặc YAML').setInputFiles({ name: 'injected-contract.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(spec)) });
  await page.getByRole('radio', { name: 'Tự sinh test case' }).check();
  await page.getByLabel('Reset môi trường cô lập trước lượt chạy để cho phép replay lỗi').check();
  await page.getByRole('button', { name: 'Bắt đầu kiểm thử' }).click();
  await expect(page.locator('.detail-heading')).toContainText('Hoàn tất', { timeout: 60000 });
  await expect(page.locator('.metrics').first()).toContainText('FAIL');
  await expect(page.locator('.suite-results')).toContainText('candidate');
  const original = page.url();
  await page.getByRole('button', { name: 'Reset và replay lỗi' }).click();
  await expect(page).not.toHaveURL(original);
  await expect(page.locator('.detail-heading')).toContainText('Hoàn tất', { timeout: 60000 });
  await expect(page.locator('.suite-results')).toContainText('confirmed');
  await page.getByLabel('Lọc kết luận').selectOption('FAIL');
  await expect(page.locator('.case-card').first()).toContainText('wrongAirportContract');
});

test('missing fixture produces BLOCKED with reason and no false coverage', async ({ page }) => {
  await page.goto('/');
  await page.getByLabel('Môi trường đích', { exact: true }).selectOption(profile);
  await page.getByRole('radio', { name: 'Tự sinh test case' }).check();
  await page.getByLabel('Phạm vi sinh ca').selectOption('getAircraft');
  await page.getByLabel('Số ca tối đa').fill('1');
  await page.getByRole('button', { name: 'Bắt đầu kiểm thử' }).click();
  await expect(page.locator('.detail-heading')).toContainText('Hoàn tất');
  await expect(page.locator('.metrics').first()).toContainText('BLOCKED');
  await page.locator('.case-card > summary').first().click();
  await expect(page.locator('.case-card').first()).toContainText('Real fixture binding required');
  await expect(page.locator('.suite-results .metrics')).toContainText('0');
});
