import { expect, test } from "@playwright/test";

async function login(
  page: import("@playwright/test").Page,
  email: string,
  password: string,
) {
  await page.goto("/login");
  await page.fill('input[type="email"]', email);
  await page.fill('input[type="password"]', password);
  await page.click('button[type="submit"]');
  await expect(page).toHaveURL(/\/workbench/);
}

test("manager sees P5 metrics and P7 visit effectiveness", async ({ page }) => {
  await login(page, "manager@bizflow.dev", "Manager123!");
  await expect(page.getByTestId("business-metrics")).toBeVisible();
  await expect(page.getByTestId("business-metrics")).not.toBeEmpty();
  await expect(page.getByTestId("visit-effectiveness")).toBeVisible();
  await expect(page.getByText("重复拜访推动率")).toBeVisible();
  await expect(page.getByText("无进展重复拜访")).toBeVisible();
});

test("HR sees team aggregates and exports CSV", async ({ page }) => {
  await login(page, "hr@bizflow.dev", "Hr123!");
  await expect(page.getByTestId("hr-metrics")).toBeVisible();
  await expect(page.getByTestId("baseline-form")).toBeVisible();

  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("link", { name: "导出 CSV" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toContain("hr-dashboard");
});

test("sales can open the visit list", async ({ page }) => {
  await login(page, "sales@bizflow.dev", "Sales123!");
  await page.goto("/visits");
  await expect(page.getByRole("heading", { name: /拜访/ })).toBeVisible();
});

test("admin sees users, teams and audit", async ({ page }) => {
  await login(page, "admin@bizflow.dev", "Admin123!");
  await page.goto("/admin");
  await expect(page.getByTestId("admin-page")).toBeVisible();
  await expect(page.getByText("用户角色与团队")).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "最近审计" }),
  ).toBeVisible();
});
