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
  await review.getByLabel("Căn cứ của expected").fill("Yêu cầu kiểm thử WEIGHT-01");
  await review.getByRole("button", { name: "Xác nhận expected" }).click();
  await expect(review.getByText("Expected đã duyệt · phiên bản 2")).toBeVisible();
  const downloading = page.waitForEvent("download");
  await page.getByRole("link", { name: "Tải POSTMAN", exact: true }).click();
  expect((await downloading).suggestedFilename()).toMatch(/postman.json$/);
});
