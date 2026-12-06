import { expect, test } from "@playwright/test";

async function caption(page: import("@playwright/test").Page, text: string) {
  await page.evaluate((value) => {
    let element = document.getElementById("demo-caption");
    if (!element) {
      element = document.createElement("div");
      element.id = "demo-caption";
      element.style.position = "fixed";
      element.style.left = "24px";
      element.style.right = "24px";
      element.style.bottom = "24px";
      element.style.zIndex = "99999";
      element.style.padding = "14px 18px";
      element.style.borderRadius = "12px";
      element.style.background = "rgba(15, 23, 42, 0.92)";
      element.style.color = "#fff";
      element.style.fontSize = "18px";
      element.style.lineHeight = "1.5";
      element.style.boxShadow = "0 10px 30px rgba(0,0,0,.25)";
      document.body.appendChild(element);
    }
    element.textContent = value;
  }, text);
}

async function loginViaApi(
  page: import("@playwright/test").Page,
  email: string,
  password: string,
) {
  const response = await page.request.post("/api/auth/login", {
    data: { email, password },
    headers: { Origin: "http://127.0.0.1:3000" },
  });
  expect(response.ok()).toBeTruthy();
  await page.goto("/workbench");
}

test("BizFlow P6 demo", async ({ page }) => {
  test.setTimeout(300_000);
  await page.goto("/login");
  await caption(page, "BizFlow AI：把拜访纪要变成可确认的商机建议");
  await page.waitForTimeout(17_000);

  await loginViaApi(page, "sales@bizflow.dev", "Sales123!");
  await caption(page, "商务工作台：客户、拜访、商机、任务与经营指标");
  await page.waitForTimeout(17_000);

  await page.goto("/customers");
  await caption(page, "客户主数据：联系人、拜访时间线与负责人");
  await page.waitForTimeout(17_000);
  await page.locator('a[href^="/customers/"]').first().click();
  await caption(page, "客户详情：联系人可编辑，拜访记录保留时间线");
  await page.waitForTimeout(17_000);

  await page.goto("/visits");
  await caption(page, "拜访列表：上传纪要、解析附件、启动 AI 分析");
  await page.waitForTimeout(17_000);
  await page.locator('a[href^="/visits/"]').first().click();
  await caption(page, "拜访详情：附件解析状态与 AI 建议入口");
  await page.waitForTimeout(17_000);

  await page.goto("/tasks");
  await caption(page, "跟进任务：逾期、完成、取消与负责人");
  await page.waitForTimeout(15_000);

  await loginViaApi(page, "manager@bizflow.dev", "Manager123!");
  await page.waitForSelector('[data-testid="business-metrics"]');
  await caption(page, "经理看板：拜访趋势、阶段分布、阶段停留、团队金额");
  await page.waitForTimeout(20_000);

  await loginViaApi(page, "hr@bizflow.dev", "Hr123!");
  await page.waitForSelector('[data-testid="hr-metrics"]');
  await caption(page, "HR 看板：白名单团队聚合、小样本抑制、CSV 导出");
  await page.waitForTimeout(20_000);
  await page.getByTestId("baseline-form").scrollIntoViewIfNeeded();
  await caption(page, "人工基线：交接次数、拜访到商机更新时间、周报耗时");
  await page.waitForTimeout(17_000);

  await caption(page, "FIXTURE 模式可无 LLM Key、无外网复现完整演示");
  await page.waitForTimeout(17_000);
});
