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
  const review = page.locator("article").first();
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
  const downloading = page.waitForEvent("download");
  await page.getByRole("link", { name: "Tải POSTMAN", exact: true }).click();
  expect((await downloading).suggestedFilename()).toMatch(/postman.json$/);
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
  const cases = page.locator("article");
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
  await page.getByRole("button", { name: "Chạy hồi quy" }).click();
  await expect(page.getByText("0 ca đổi kết quả so với lượt gốc")).toBeVisible({
    timeout: 20000,
  });
});
