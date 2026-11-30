import { test, expect } from '@playwright/test';

test('benchmark evaluation is separate, persistent and explicit about draft labels', async ({ page }) => {
  await page.goto('/');
  await page.getByLabel('Môi trường đích', { exact: true }).selectOption(process.env.APITEST_E2E_PROFILE);
  await page.getByLabel('Operation', { exact: true }).selectOption('listAirports');
  await page.getByRole('button', { name: 'Bắt đầu kiểm thử' }).click();
  await page.getByRole('button', { name: 'Chấm benchmark' }).click();
  const section = page.getByRole('region', { name: 'Đánh giá benchmark độc lập' });
  await expect(section).toContainText('0 / 76');
  await expect(section).toContainText('Chưa có ground truth được duyệt');
  await expect(section).toContainText('Response Validation Accuracy');
  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Tải kết quả đánh giá' }).click();
  expect((await download).suggestedFilename()).toContain('evaluation-');
  await page.reload();
  await expect(page.getByRole('region', { name: 'Đánh giá benchmark độc lập' })).toContainText('0 / 76');
});

test('model modes reflect provider readiness without calling a model', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('radio', { name: 'Tự sinh test case' }).check();
  const capabilities = await (await page.request.get('/api/capabilities')).json();
  const option = page.locator('#generation-mode option[value="agent-assisted"]');
  if (capabilities.llm.configured) await expect(option).toBeEnabled();
  else { await expect(option).toBeDisabled(); await expect(page.locator('.run-form')).toContainText('Chưa cấu hình nhà cung cấp LLM'); }
  await expect(page.getByLabel('Chế độ sinh ca')).toHaveValue('schema-only');
});

test('independent Catalog API uses the same UI without Booking presets', async ({ page }) => {
  test.skip(!process.env.APITEST_E2E_CATALOG_SPEC, 'Use smoke_m4_ui to start the independent service');
  await page.goto('/');
  await page.getByLabel('Đặc tả OpenAPI', { exact: true }).selectOption(process.env.APITEST_E2E_CATALOG_SPEC);
  await page.getByLabel('Môi trường đích', { exact: true }).selectOption(process.env.APITEST_E2E_CATALOG_PROFILE);
  await page.getByRole('radio', { name: 'Tự sinh test case' }).check();
  await page.getByLabel('Phạm vi sinh ca').selectOption('addProduct');
  await expect(page.locator('.run-form')).not.toContainText('Booking');
  await page.getByLabel('Số ca tối đa').fill('3');
  await page.getByRole('button', { name: 'Bắt đầu kiểm thử' }).click();
  await expect(page.locator('.detail-heading')).toContainText('Hoàn tất');
  await expect(page.locator('.suite-results')).toContainText('addProduct');
  const runId = new URL(page.url()).searchParams.get('run');
  const report = await (await page.request.get(`/api/runs/${runId}/report`)).json();
  expect(report.metrics.verdict_counts.ERROR).toBe(0);
  expect(report.traces.some(t => t.request.method === 'DELETE')).toBe(true);
});
