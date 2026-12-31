import { expect, test } from "@playwright/test";

test("review a conflict and matching rules, then catch the fix with a regression run", async ({ page, request }) => {
  const target = process.env.APITEST_E2E_CATALOG;
  test.skip(!target, "Run the smoke stack to start disposable Catalog backends");
  test.setTimeout(60000);
  const spec = await (await request.get(target + "/openapi.json")).text();
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));

  await page.goto("/");
  await page.getByRole("button", { name: "Nghĩa vụ nhiều bước" }).click();
  await page.locator("#upload").setInputFiles({
    name: "catalog.json", mimeType: "application/json", buffer: Buffer.from(spec),
  });
  await expect(page.locator("#spec").locator("option:checked")).toHaveText("catalog.json");
  await page.getByRole("button", { name: "Tạo bộ nghĩa vụ" }).click();
  await expect(page.getByRole("heading", { name: "8 nghĩa vụ" })).toBeVisible({ timeout: 20000 });
  await page.getByRole("button", { name: "Tiếp tục chạy thử" }).click();

  const trial = page.getByRole("tabpanel", { name: "Chạy thử", exact: true });
  await trial.getByLabel("Môi trường thử nghiệm").selectOption("faulty-catalog");
  await trial.getByRole("button", { name: "Chạy thử", exact: true }).click();
  await expect(trial.getByText("Mâu thuẫn 1", { exact: true })).toBeVisible({ timeout: 20000 });
  await expect(trial.getByText("Phù hợp 7", { exact: true })).toBeVisible();
  await trial.getByRole("button", { name: "Tiếp tục duyệt" }).click();

  // The conflict comes first and shows both sides. Nothing is called PASS or FAIL yet.
  const review = page.getByRole("tabpanel", { name: "Duyệt", exact: true });
  await expect(review).not.toContainText(/PASS|FAIL/);
  await review.getByRole("button", { name: /^Mâu thuẫn removeProduct/ }).click();
  await expect(review.getByText("Spec thiếu, dữ liệu sai, hay API sai?")).toBeVisible();
  const read = review.getByRole("row", { name: /2\. status/ });
  await expect(read).toContainText("404");
  await expect(read).toContainText("200");
  await expect(read).toContainText("Trái");
  await review.getByText("Xem chuỗi request và response").click();
  await expect(review.getByText(/DELETE http/)).toBeVisible();

  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/review.png`, fullPage: true });
  const save = review.getByRole("button", { name: "Lưu quyết định" });
  await expect(save).toBeDisabled();
  await review.getByLabel("Người duyệt").fill("QA");
  await review.getByLabel("Quy tắc đúng, dùng làm test").check();
  await review.getByLabel("Lý do").fill("Xóa rồi thì không được đọc lại");
  await save.click();
  await expect(review.getByText("Không còn mâu thuẫn cần quyết định.")).toBeVisible();
  await expect(review.getByText(/1 câu đã trả lời/)).toBeVisible();

  await review.getByRole("button", { name: "Quyết định nhiều nhóm phù hợp cùng lúc" }).click();
  await review.getByRole("button", { name: "Chọn tất cả" }).click();
  await review.getByLabel("Quy tắc đúng, dùng làm test").check();
  await review.getByLabel("Lý do").fill("Giữ làm hồi quy");
  await review.getByRole("button", { name: "Lưu quyết định" }).click();
  await expect(review.getByText(/Còn 0\//)).toBeVisible();

  await page.getByRole("tab", { name: "Hồi quy", exact: true }).click();
  const regression = page.getByRole("tabpanel", { name: "Hồi quy", exact: true });
  await expect(regression.getByText(/^8 nghĩa vụ đã được chấp nhận/)).toBeVisible();
  await regression.getByRole("button", { name: "Chạy chính thức" }).click();
  await expect(regression.getByText("FAIL 1", { exact: true })).toBeVisible({ timeout: 20000 });
  await expect(regression.getByText("PASS 7", { exact: true })).toBeVisible();

  await regression.getByLabel("Môi trường thử nghiệm").selectOption("catalog-fixture");
  await regression.getByRole("button", { name: "Chạy hồi quy" }).click();
  await expect(regression.getByText("1 nghĩa vụ đổi kết quả so với lượt gốc")).toBeVisible({ timeout: 20000 });
  await expect(regression.getByText(/remove-product-gone · FAIL → PASS/)).toBeVisible();
  await expect(regression.getByText("PASS 8", { exact: true })).toBeVisible();

  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/regression.png`, fullPage: true });
  await page.reload();
  await expect(page.getByRole("heading", { name: "Nghĩa vụ kiểm thử" })).toBeVisible();
  await page.getByRole("tab", { name: "Hồi quy", exact: true }).click();
  await expect(regression.getByLabel("Lịch sử chạy").locator("option")).toHaveCount(2);
  expect(errors).toEqual([]);
});

test("the review screen fits a phone and can be used from the keyboard", async ({ page }) => {
  test.skip(!process.env.APITEST_E2E_CATALOG, "Needs the set made by the previous test");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/?obligations");
  await page.getByRole("tab", { name: "Đề xuất", exact: true }).focus();
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("Enter");
  const review = page.getByRole("tabpanel", { name: "Duyệt", exact: true });
  await review.getByLabel("Chỉ hiện câu chưa quyết định").uncheck();
  const conflict = review.getByRole("button", { name: /^Mâu thuẫn/ });
  await conflict.focus();
  await page.keyboard.press("Enter");
  await expect(conflict).toHaveAttribute("aria-expanded", "true");
  await expect(review.getByText(/Đã chấp nhận bởi QA/)).toBeVisible();
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/phone.png` });
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
  expect(overflow).toBeLessThanOrEqual(0);
});
