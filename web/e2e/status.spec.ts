import { expect, test } from "@playwright/test";

test("saved measurements remain readable without signing in", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Results", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Evaluation results" }),
  ).toBeVisible();
  await expect(page.locator(".score-row strong")).toHaveCount(4);
  await expect(page.getByText(/No independent human grading/)).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
});

test("shows live readiness and the persisted worker check", async ({
  page,
}, info) => {
  const response = page.waitForResponse("**/api/v1/status");
  await page.goto("/");
  const status = await response;
  expect(status.ok()).toBeTruthy();
  expect(status.headers()["x-request-id"]).toBeTruthy();
  expect(await status.json()).toMatchObject({
    redis: true,
    database: true,
    vector: true,
    schema_current: true,
    last_probe: { state: "succeeded" },
  });
  await expect(page.getByRole("heading", { name: "API ready" })).toBeVisible();
  await expect(page.getByText("Passed", { exact: true })).toHaveCount(4);
  await expect(page.getByText("succeeded", { exact: true })).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBeTruthy();
  await page.screenshot({
    path: info.outputPath("status.png"),
    fullPage: true,
  });
  await page.getByText("pgvector", { exact: true }).click();
  await expect(page.getByText(/computes cosine distance/)).toBeVisible();
  const refresh = page.waitForResponse("**/api/v1/status");
  await page.getByRole("button", { name: "Refresh" }).click();
  expect((await refresh).ok()).toBeTruthy();
  expect((await page.request.get("/health/ready")).ok()).toBeTruthy();
  expect((await page.request.get("/docs")).ok()).toBeTruthy();
});

test("clears stale success on a failed refresh and recovers", async ({
  page,
}) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "API ready" })).toBeVisible();
  await page.route("**/api/v1/status", (route) => route.abort());
  await page.getByRole("button", { name: "Refresh" }).click();
  await expect(
    page.getByRole("heading", { name: "API unreachable" }),
  ).toBeVisible();
  await expect(page.getByText("Passed", { exact: true })).toHaveCount(0);
  await page.unroute("**/api/v1/status");
  await page.getByRole("button", { name: "Refresh" }).click();
  await expect(page.getByRole("heading", { name: "API ready" })).toBeVisible();
});
