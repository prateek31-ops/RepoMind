import { expect, test, type Page } from "@playwright/test";
import { randomUUID } from "node:crypto";

async function enroll(page: Page) {
  const email = randomUUID() + "@example.org";
  const password = randomUUID();
  await page.goto("/register");
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByText(/Registration submitted/)).toBeVisible();
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("No repositories yet")).toBeVisible();
  const account = await page.locator(".account-id code").innerText();
  expect(await page.evaluate(() => Object.keys(localStorage))).toEqual([]);
  expect(await page.evaluate(() => document.cookie)).not.toContain("repomind");
  return account;
}

async function fits(page: Page) {
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
}

test("ingest branches, read pinned source and recover from missing refs", async ({
  page,
}, info) => {
  test.setTimeout(90000);
  await enroll(page);
  await page.getByRole("link", { name: "Add repository" }).click();
  page.setDefaultTimeout(8000);
  await page.getByRole("combobox", { name: "Source" }).selectOption("local");
  await page.getByLabel("Approved source ID").fill("sample");
  await page.getByRole("button", { name: "Register repository" }).click();
  const branch = page.getByLabel("Branch to ingest");
  const start = page.getByRole("button", { name: "Start ingestion" });
  await branch.fill("base");
  await start.click();
  const snapshot = page.getByLabel("Select snapshot");
  await expect(snapshot).toContainText("base", { timeout: 30000 });
  const first = await snapshot.inputValue();
  await page.getByRole("button", { name: "src", exact: true }).click();
  await page.getByRole("button", { name: "hello.py" }).click();
  await expect(page.getByLabel("Source code")).toContainText("first");
  await branch.fill("main");
  await start.click();
  await expect(snapshot).toContainText("main", { timeout: 30000 });
  await expect(page.getByText("1 renamed", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "src", exact: true }).click();
  await page.getByRole("button", { name: "hello.py" }).click();
  await expect(page.getByLabel("Source code")).toContainText("second");
  await fits(page);
  await page.screenshot({
    path: info.outputPath("explorer.png"),
    fullPage: true,
  });
  await snapshot.selectOption(first);
  await page.getByRole("button", { name: "src", exact: true }).click();
  await page.getByRole("button", { name: "hello.py" }).click();
  await expect(page.getByLabel("Source code")).toContainText("first");
  await branch.fill("absent");
  await start.click();
  await expect(page.getByText("The branch could not be found.")).toBeVisible({
    timeout: 30000,
  });
  await expect(page.getByRole("button", { name: "Retry job" })).toBeEnabled();
  await page.getByText("Attempt history").click();
  await expect(page.getByText(/#1 ·/)).toBeVisible();
  await fits(page);
});

test("protected routes, registration, logout and session loss", async ({
  page,
}, info) => {
  await page.goto("/repositories");
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await fits(page);
  await page.screenshot({
    path: info.outputPath("signin.png"),
    fullPage: true,
  });
  await enroll(page);
  await page.reload();
  await expect(page.getByText("No repositories yet")).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  expect((await page.request.get("/api/v1/me")).status()).toBe(401);
  await enroll(page);
  await page.context().clearCookies();
  await page.getByLabel("Find a repository").fill("renew");
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
});

test("owners manage metadata and grants across independent accounts", async ({
  page,
  browser,
}, info) => {
  test.setTimeout(60000);
  const second = await browser.newContext({
    baseURL: info.project.use.baseURL,
    viewport: info.project.use.viewport,
  });
  const other = await second.newPage();
  try {
    const otherId = await enroll(other);
    await enroll(page);
    await page.getByRole("link", { name: "Add repository" }).click();
    await page
      .getByLabel("GitHub URL")
      .fill("https://github.com/example/atlas.git");
    await page.getByLabel("Display name").fill("Atlas");
    await page.getByRole("button", { name: "Register repository" }).click();
    await expect(
      page.getByRole("heading", { name: "Atlas", exact: true }),
    ).toBeVisible();
    await expect(page.getByText("Not indexed")).toBeVisible();
    await page.getByLabel("Default branch").fill("dev");
    await page.getByRole("button", { name: "Save changes" }).click();
    await expect(page.getByText("Changes saved")).toBeVisible();
    const path = page.url();
    await other.goto(path);
    await expect(other.getByRole("alert")).toContainText("unavailable");
    await page.getByLabel("Account ID", { exact: true }).fill(otherId);
    await page.getByRole("button", { name: "Grant access" }).click();
    const role = page.getByLabel("Role for " + otherId);
    await expect(role).toHaveValue("viewer");
    await fits(page);
    await page.screenshot({
      path: info.outputPath("details.png"),
      fullPage: true,
    });
    await other.reload();
    await expect(other.getByText("Your access")).toBeVisible();
    await expect(other.getByText("Save changes")).toHaveCount(0);
    await role.selectOption("maintainer");
    await expect(role).toHaveValue("maintainer");
    await other.reload();
    await other.getByLabel("Display name").fill("Updated Atlas");
    await other.getByRole("button", { name: "Save changes" }).click();
    await expect(
      other.getByRole("heading", { name: "Updated Atlas" }),
    ).toBeVisible();
    await expect(other.getByText("Archive repository")).toHaveCount(0);
    page.once("dialog", (dialog) => void dialog.accept());
    await page
      .locator(".member")
      .filter({ hasText: otherId })
      .getByText("Remove")
      .click();
    await expect(role).toHaveCount(0);
    await other.reload();
    await expect(other.getByRole("alert")).toContainText("unavailable");
    await page.goto("/repositories");
    await expect(page.getByText("Updated Atlas")).toBeVisible();
    await fits(page);
    await page.screenshot({
      path: info.outputPath("dashboard.png"),
      fullPage: true,
    });
    await page.getByText("Updated Atlas").click();
    await page.getByText("Archive repository").click();
    await page.getByText("Confirm archive").click();
    await expect(page.getByText("No repositories yet")).toBeVisible();
  } finally {
    await second.close();
  }
});
