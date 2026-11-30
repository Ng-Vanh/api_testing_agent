import { test, expect } from '@playwright/test';

const profile = process.env.APITEST_E2E_PROFILE;

test('queued run can be cancelled from UI without a worker', async ({ page }) => {
  await page.goto('/');
  await page.getByLabel('Môi trường đích', { exact: true }).selectOption(profile);
  await page.getByRole('button', { name: 'Bắt đầu kiểm thử' }).click();
  await page.getByRole('button', { name: 'Dừng lượt chạy' }).click();
  await expect(page.locator('.detail-heading')).toContainText('Đã hủy');
  await expect(page.locator('.metrics')).toContainText('SKIPPED');
});

test('read-only run, reload, trace, report download and responsive view', async ({ page }) => {
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  let posts = 0;
  page.on('request', r => { if (r.method() === 'POST' && r.url().endsWith('/api/runs')) posts += 1; });
  await page.goto('/');
  await page.getByLabel('Môi trường đích', { exact: true }).selectOption(profile);
  await page.getByLabel('Operation', { exact: true }).selectOption('listAirports');
  await page.getByRole('button', { name: 'Bắt đầu kiểm thử' }).click();
  await expect(page.locator('.metrics')).toContainText('PASS');
  await page.locator('.trace summary').first().click();
  await expect(page.locator('.trace-content pre').last()).toContainText('airports');
  const original = page.url();
  await page.reload();
  await expect(page.locator('.metrics')).toContainText('PASS');
  expect(page.url()).toBe(original);
  expect(posts).toBe(1);
  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Tải báo cáo' }).click();
  expect((await download).suggestedFilename()).toContain('run-');
  await page.screenshot({ path: 'test-results/m2-desktop.png', fullPage: true });
  await page.setViewportSize({ width: 320, height: 900 });
  await expect(page.getByRole('button', { name: 'Bắt đầu kiểm thử' })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: 'test-results/m2-mobile.png', fullPage: true });
  expect(errors).toEqual([]);
});

test('Booking scenario reaches all steps and shows pending oracles', async ({ page }) => {
  await page.goto('/');
  await page.getByLabel('Môi trường đích', { exact: true }).selectOption(profile);
  await page.getByRole('radio', { name: 'Kịch bản nhiều bước' }).check();
  await page.getByRole('button', { name: 'Bắt đầu kiểm thử' }).click();
  await expect(page.locator('.detail-heading')).toContainText('Hoàn tất');
  await expect(page.locator('.steps li')).toHaveCount(7);
  await expect(page.locator('.metrics')).toContainText('UNKNOWN');
  await expect(page.getByRole('table')).toContainText('Business rule awaits review');
});

test('invalid OpenAPI upload shows a visible error', async ({ page }) => {
  await page.goto('/');
  await page.getByLabel('Tải lên JSON hoặc YAML').setInputFiles({ name: 'invalid.json', mimeType: 'application/json', buffer: Buffer.from('{}') });
  await expect(page.getByRole('alert')).toContainText('OpenAPI is invalid');
});

test('valid OpenAPI upload persists and can execute an operation', async ({ page }) => {
  const spec = { openapi: '3.0.0', info: { title: 'Uploaded', version: '1' }, paths: {
    '/api/airports': { get: { operationId: 'uploadedAirports', responses: {
      '200': { description: 'Airports', content: { 'application/json': { schema: {
        type: 'object', required: ['airports'], properties: { airports: { type: 'array' } }
      } } } }
    } } }
  } };
  await page.goto('/');
  await page.getByLabel('Môi trường đích', { exact: true }).selectOption(profile);
  await page.getByLabel('Tải lên JSON hoặc YAML').setInputFiles({ name: 'minimal-demo.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(spec)) });
  await expect(page.getByLabel('Operation', { exact: true })).toContainText('uploadedAirports');
  await page.getByRole('button', { name: 'Bắt đầu kiểm thử' }).click();
  await expect(page.locator('.metrics')).toContainText('PASS');
  await page.reload();
  await expect(page.getByLabel('Đặc tả OpenAPI', { exact: true })).toContainText('minimal-demo.json');
});
