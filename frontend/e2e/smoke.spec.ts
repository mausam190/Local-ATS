import { expect, test } from "@playwright/test";

test("serves the application and same-origin API", async ({ page, request }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Recruiting ATS" })).toBeVisible();
  const health = await request.get("/api/health");
  expect(health.ok()).toBe(true);
  expect(await health.json()).toEqual({ status: "ok" });
});
