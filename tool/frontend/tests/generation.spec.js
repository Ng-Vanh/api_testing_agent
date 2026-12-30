import { test, expect } from "@playwright/test";

test("upload an independent contract, plan, generate, reopen and export", async ({
  page,
}) => {
  await page.goto("/");
  const spec = {
    openapi: "3.0.3",
    info: { title: "Weights", version: "1" },
    paths: {
      "/weights": {
        post: {
          operationId: "addWeight",
          requestBody: {
            required: true,
            content: {
              "application/json": {
                schema: {
                  type: "object",
                  required: ["grams"],
                  properties: {
                    grams: { type: "integer", minimum: 1, maximum: 10 },
                  },
                },
              },
            },
          },
          responses: { 201: { description: "Created" } },
        },
      },
    },
  };
  await page.locator("#upload").setInputFiles({
    name: "weights.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(spec)),
  });
  await expect(page.locator("#op")).toContainText("/weights");
  await page.locator("#allocation").selectOption("depth");
  await page.locator("#limit").fill("3");
  await page.getByRole("button", { name: "Xem trước mục tiêu" }).click();
  await expect(page.getByText(/mục tiêu$/).last()).toBeVisible();
  await expect(
    page.getByText("4 mục tiêu ngoài giới hạn số ca."),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Sinh testcase", exact: true })
    .click();
  await expect(page.getByText(/completed ·/)).toBeVisible({ timeout: 20000 });
  await page.reload();
  await expect(page.getByText(/completed ·/)).toBeVisible();
  await expect(page.getByText(/3 \/ 7 mục tiêu được chọn/)).toBeVisible();
  const casesTab = page.getByRole("tab", { name: "Testcase", exact: true });
  const expectedTab = page.getByRole("tab", { name: "Expected", exact: true });
  await expect(casesTab).toHaveAttribute("aria-selected", "true");
  const casePanel = page.getByRole("tabpanel", { name: "Testcase", exact: true });
  await expect(casePanel.getByLabel("HTTP status mong đợi")).toHaveCount(0);
  await casePanel.getByRole("checkbox").first().check();
  await casePanel.getByRole("button", { name: "Xem trước file" }).click();
  const json = casePanel.getByLabel("Xem trước JSON", { exact: true });
  await expect(json).toContainText('"cases"');
  expect(JSON.parse(await json.textContent()).cases).toHaveLength(1);
  const format = casePanel.getByLabel("Định dạng xuất");
  for (const [value, name, content] of [
    ["csv", "CSV", "case_id,method,path,intent"],
    ["postman", "Postman Collection", "collection/v2.1.0"],
    ["environment", "Postman Environment", '"key": "baseUrl"'],
  ]) {
    await format.selectOption(value);
    await expect(casePanel.getByLabel(`Xem trước ${name}`, { exact: true })).toContainText(content);
  }
  await casesTab.focus();
  await casesTab.press("ArrowRight");
  await expect(expectedTab).toBeFocused();
  await expectedTab.press("Enter");
  const review = page.getByRole("tabpanel", { name: "Expected", exact: true }).locator("article").first();
  await review.getByText("Duyệt expected", { exact: true }).click();
  await review.getByLabel("HTTP status mong đợi").fill("201");
  await review.getByLabel("Người duyệt").fill("QA");
  await review
    .getByLabel("Căn cứ của expected")
    .fill("Yêu cầu kiểm thử WEIGHT-01");
  await review.getByRole("button", { name: "Xác nhận expected" }).click();
  await expect(
    review.getByText("Expected đã duyệt · phiên bản 2"),
  ).toBeVisible();
  await casesTab.click();
  await format.selectOption("postman");
  await expect(casePanel.getByLabel("Xem trước Postman Collection")).toContainText("Expected status");
  const downloading = page.waitForEvent("download");
  await casePanel.getByRole("link", { name: "Tải Postman Collection", exact: true }).click();
  expect((await downloading).suggestedFilename()).toMatch(/postman.json$/);
  for (const width of [320, 768, 1024, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    await expect(page.getByRole("tab", { name: "Báo cáo", exact: true })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  }
});

test("run approved positive and negative Catalog cases in the product", async ({
  page,
  request,
}) => {
  const target = process.env.APITEST_E2E_CATALOG;
  test.skip(
    !target,
    "Run the smoke stack to start a disposable Catalog backend",
  );
  const spec = await (await request.get(target + "/openapi.json")).text();
  await page.goto("/");
  await page.locator("#upload").setInputFiles({
    name: "catalog.json",
    mimeType: "application/json",
    buffer: Buffer.from(spec),
  });
  await expect(page.locator("#spec").locator("option:checked")).toHaveText(
    "catalog.json",
  );
  await page.locator("#op").selectOption("addProduct");
  await page.getByLabel("boundary", { exact: true }).uncheck();
  await page.locator("#limit").fill("2");
  await page
    .getByRole("button", { name: "Sinh testcase", exact: true })
    .click();
  await expect(page.getByText(/completed ·/)).toBeVisible({ timeout: 20000 });
  await page.getByRole("tab", { name: "Expected", exact: true }).click();
  const cases = page.getByRole("tabpanel", { name: "Expected", exact: true }).locator("article");
  await expect(cases).toHaveCount(2);
  for (const [index, status] of ["201", "422"].entries()) {
    const article = cases.nth(index);
    await article.getByText("Duyệt expected", { exact: true }).click();
    await article.getByLabel("HTTP status mong đợi").fill(status);
    await article.getByLabel("Người duyệt").fill("QA");
    await article
      .getByLabel("Căn cứ của expected")
      .fill("Catalog fixture acceptance");
    await article.getByRole("button", { name: "Xác nhận expected" }).click();
    await expect(
      article.getByText("Expected đã duyệt · phiên bản 2"),
    ).toBeVisible();
  }
  await page.getByRole("button", { name: "Tiếp tục thực thi" }).click();
  await expect(page.getByLabel("Môi trường thử nghiệm")).toHaveValue(
    "catalog-fixture",
  );
  await page.getByRole("button", { name: "Chạy bộ ca" }).click();
  await expect(
    page.getByText("Lượt thực thi · completed · 2/2 ca"),
  ).toBeVisible({
    timeout: 20000,
  });
  await expect(page.getByText("PASS 2", { exact: true })).toBeVisible();
  const report = page.getByRole("tabpanel", { name: "Báo cáo", exact: true });
  const created = report.locator("details.report-case").filter({ hasText: "HTTP 201" });
  await created.getByText("HTTP 201", { exact: true }).click();
  await expect(created.getByRole("table")).toContainText("status");
  await expect(created.getByLabel("Response body", { exact: true })).toContainText('"number"');
  await page.getByRole("button", { name: "Chạy hồi quy" }).click();
  await expect(page.getByText("0 ca đổi kết quả so với lượt gốc")).toBeVisible({
    timeout: 20000,
  });
  await page.reload();
  await page.getByRole("tab", { name: "Báo cáo", exact: true }).click();
  await expect(report.getByText("PASS 2", { exact: true })).toBeVisible();
  await expect(report.getByLabel("Lịch sử thực thi").locator("option")).toHaveCount(2);
});

test("configure a profile, test its health and enter an ID for one execution", async ({ page, request }) => {
  const target = process.env.APITEST_E2E_CATALOG;
  test.skip(!target, "Run the smoke stack to start a disposable Catalog backend");
  const product = await request.post(target + "/products", {
    data: { title: "Runtime profile smoke", units: 1, category: "book" },
  });
  expect(product.ok()).toBeTruthy();
  const { number } = await product.json();
  const spec = await (await request.get(target + "/openapi.json")).text();
  await page.goto("/");
  await page.getByRole("button", { name: "Môi trường", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Cấu hình môi trường" });
  await dialog.getByLabel("Tên profile").fill("catalog-ui");
  await dialog.getByLabel("Base URL").fill(target);
  await dialog.getByLabel("Bearer token").fill("browser-fixture-token");
  await dialog.getByRole("button", { name: "Kiểm tra kết nối" }).click();
  await expect(dialog.getByText("Kết nối thành công · HTTP 200")).toBeVisible();
  await dialog.getByRole("button", { name: "Lưu profile" }).click();
  await expect(dialog.getByText("Đã lưu profile catalog-ui.")).toBeVisible();
  await expect(dialog.getByLabel("Bearer token")).toHaveValue("");
  await dialog.getByRole("button", { name: "Đóng", exact: true }).click();

  await page.locator("#upload").setInputFiles({
    name: "catalog.json",
    mimeType: "application/json",
    buffer: Buffer.from(spec),
  });
  await page.locator("#op").selectOption("fetchProduct");
  await page.getByLabel("boundary", { exact: true }).uncheck();
  await page.getByLabel("invalid", { exact: true }).uncheck();
  await page.getByRole("button", { name: "Sinh testcase", exact: true }).click();
  await expect(page.getByText(/completed ·/)).toBeVisible({ timeout: 20000 });
  await page.getByRole("button", { name: "Tiếp tục duyệt expected" }).click();
  const review = page.getByRole("tabpanel", { name: "Expected", exact: true }).locator("article");
  await review.getByText("Duyệt expected", { exact: true }).click();
  await review.getByLabel("HTTP status mong đợi").fill("200");
  await review.getByLabel("Người duyệt").fill("QA");
  await review.getByLabel("Căn cứ của expected").fill("The seeded product exists");
  await review.getByRole("button", { name: "Xác nhận expected" }).click();
  await expect(review.getByText("Expected đã duyệt · phiên bản 2")).toBeVisible();
  await page.getByRole("button", { name: "Tiếp tục thực thi" }).click();
  await page.getByLabel("Môi trường thử nghiệm").selectOption("catalog-ui");
  const execution = page.getByRole("tabpanel", { name: "Thực thi", exact: true });
  await expect(execution.getByText("/products/{number}", { exact: true })).toBeVisible();
  const start = execution.getByRole("button", { name: "Chạy bộ ca" });
  await expect(start).toBeDisabled();
  await execution.getByLabel("number (số nguyên)", { exact: true }).fill(String(number));
  await expect(execution.getByText(target + "/products/" + number, { exact: true })).toBeVisible();
  await start.click();
  const report = page.getByRole("tabpanel", { name: "Báo cáo", exact: true });
  await expect(report.getByText("PASS 1", { exact: true })).toBeVisible({ timeout: 20000 });
  await report.getByText("HTTP 200", { exact: true }).click();
  await expect(report.getByLabel("Response body")).toContainText("Runtime profile smoke");
});
