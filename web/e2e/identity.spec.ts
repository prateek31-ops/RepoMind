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

async function selectLocalSource(page: Page, id: string) {
  // The previous dashboard also has a "Filter by source" combo with a local option.
  await expect(
    page.getByRole("heading", { name: "Add repository" }),
  ).toBeVisible();
  const source = page.getByRole("combobox", { name: "Source", exact: true });
  await source.selectOption("local");
  await expect(source).toHaveValue("local");
  const field = page.getByLabel("Approved source ID");
  await expect(field).toBeVisible();
  await field.fill(id);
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
  await selectLocalSource(page, "sample");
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

test("explore symbols, source evidence and dependency cycles", async ({
  page,
}, info) => {
  test.setTimeout(125000);
  await enroll(page);
  await page.getByRole("link", { name: "Add repository" }).click();
  await selectLocalSource(page, "project");
  await page.getByRole("button", { name: "Register repository" }).click();
  await page.getByLabel("Branch to ingest").fill("base");
  await page.getByRole("button", { name: "Start ingestion" }).click();
  const panel = page.getByRole("region", { name: "Code intelligence" });
  const button = (name: string) =>
    panel.getByRole("button", { name, exact: true });
  await button("Analyze snapshot").click({ timeout: 35000 });
  await expect(button("Analyze again")).toBeVisible({ timeout: 35000 });
  const review = panel.getByRole("region", { name: "Change review" });
  await review.getByLabel("Unified diff").fill("invalid");
  await review.getByRole("button", { name: "Run review" }).click();
  await expect(review.getByRole("alert")).toContainText("Check paths");
  await review
    .getByLabel("Unified diff")
    .fill(
      "--- a/billing/rates.py\n+++ b/billing/rates.py\n@@ -1 +1 @@\n-def tax(price):\n+def levy(price):\n",
    );
  await review.getByRole("button", { name: "Run review" }).click();
  await expect(review.getByText("HIGH \u00b7 1")).toBeVisible();
  await review.getByText("modified \u00b7 billing/rates.py").click();
  await expect(
    review.getByText("cli.py", { exact: true }).last(),
  ).toBeVisible();
  const impact = review.getByLabel("Dependency graph");
  await impact.getByRole("button", { name: /cli.py/ }).click();
  await expect(impact.getByRole("button", { pressed: true })).toContainText(
    "cli.py",
  );
  await expect(
    review.getByRole("link", { name: "billing/orders.py" }),
  ).toHaveAttribute("href", /,1$/);
  await review
    .getByRole("button", { name: /Base .*billing\/rates.py:1/ })
    .first()
    .click();
  await expect(
    page.getByLabel("Source code").locator("[data-selected=true]"),
  ).toContainText("def tax");
  await fits(page);
  await review.getByText("modified \u00b7 billing/rates.py").click();
  await review.getByLabel("Unified diff").fill("");
  await panel.getByLabel("Search symbols").fill("total");
  await panel.getByLabel("Symbol kind").selectOption("function");
  await panel.getByRole("button", { name: /total.*function/ }).click();
  await expect(
    page.getByLabel("Source code").locator("[data-selected=true]"),
  ).toHaveText("4def total(price):");
  const lines = page.getByLabel("Source code").locator(".source-line");
  await expect(lines.nth(1)).toHaveText("5    log(price)");
  const coords = await lines.evaluateAll((rows) =>
    rows.map((row) => {
      const { x, y } = row.getBoundingClientRect();
      return { x, y };
    }),
  );
  if (!coords[0] || !coords[1]) throw new Error("Missing source lines");
  expect(coords[1].x).toBe(coords[0].x);
  expect(coords[1].y).toBeGreaterThan(coords[0].y);
  await button("File outline").click();
  await expect(panel.getByText("total", { exact: true })).toBeVisible();
  await button("Graph").click();
  await panel
    .getByRole("combobox", { name: "Relationship", exact: true })
    .selectOption("imports");
  await panel.getByLabel("Graph depth").selectOption("2");
  const graph = panel.getByLabel("Dependency graph");
  await expect(
    graph.getByRole("button", { name: /audit.py.*Cycle/ }),
  ).toBeVisible();
  await expect(graph.locator("path[marker-end]").first()).toBeVisible();
  await button("Incoming").click();
  await expect(graph.getByRole("button", { name: /cli.py/ })).toBeVisible();
  await graph.getByRole("button", { name: /audit.py/ }).click();
  await expect(graph.getByRole("button", { pressed: true })).toContainText(
    "audit.py",
  );
  await fits(page);
  await page.screenshot({ path: info.outputPath("graph.png"), fullPage: true });
  await button("Diagnostics").click();
  await expect(panel.getByText(/broken.py/)).toBeVisible();
  await button("Imports").click();
  await panel.getByLabel("Resolution").selectOption("dynamic");
  await expect(panel.getByText(/tools.js/).first()).toBeVisible();
  await page.getByLabel("Branch to ingest").fill("main");
  await page.getByRole("button", { name: "Start ingestion" }).click();
  const snapshot = page.getByLabel("Select snapshot");
  await expect(snapshot.locator("option:checked")).toContainText("main", {
    timeout: 35000,
  });
  const id = await snapshot.inputValue();
  const accepted = page.waitForResponse(
    (r) =>
      r.url().endsWith("/snapshots/" + id + "/analysis") &&
      r.request().method() === "POST",
  );
  await button("Analyze snapshot").click({ timeout: 35000 });
  expect((await accepted).status()).toBe(202);
  await expect(panel.getByText("12 reused", { exact: true })).toBeVisible({
    timeout: 35000,
  });
  await button("Imports").click();
  await panel.getByLabel("Resolution").selectOption("unresolved");
  await expect(panel.getByText(/export_not_found/)).toBeVisible();
  await review.getByRole("button", { name: "Compare snapshots" }).click();
  await expect(
    review.getByLabel("Head snapshot").locator("option"),
  ).toHaveCount(2);
  await review.getByLabel("Head snapshot").selectOption({ index: 1 });
  await review.getByRole("button", { name: "Run review" }).click();
  await expect(review.getByText(/4 changed files/)).toBeVisible();
  await expect(review.getByText(/renamed .*billing\/ledger.py/)).toBeVisible();
  await fits(page);
});

test("search pinned evidence and inspect measured retrieval results", async ({
  page,
}, info) => {
  test.setTimeout(120000);
  await enroll(page);
  await page.getByRole("link", { name: "Add repository" }).click();
  await selectLocalSource(page, "project");
  await page.getByRole("button", { name: "Register repository" }).click();
  await page.getByLabel("Branch to ingest").fill("base");
  await page.getByRole("button", { name: "Start ingestion" }).click();
  await page
    .getByRole("button", { name: "Analyze snapshot" })
    .click({ timeout: 35000 });
  const panel = page.getByRole("region", { name: "Code search" });
  const button = (name: string) =>
    panel.getByRole("button", { name, exact: true });
  const semantic = process.env.RM_TEST_MODEL === "1";
  await button(semantic ? "Build hybrid index" : "Build lexical index").click({
    timeout: 35000,
  });
  const field = panel.getByLabel("Search code");
  await expect(field).toBeVisible({ timeout: 35000 });
  await expect(button("Search")).toBeDisabled();
  await field.fill("total");
  await panel.getByLabel("Search mode").selectOption("keyword");
  await panel.getByLabel("Include test files").uncheck();
  await expect(panel.getByLabel("Allow BM25 fallback")).toHaveCount(0);
  const prefix = panel.getByLabel("Path prefix", { exact: true });
  await prefix.fill("missing/");
  const request = page.waitForRequest((r) => r.url().endsWith("/search"));
  await button("Search").click();
  expect((await request).postDataJSON()).toMatchObject({
    include_tests: false,
    fallback: false,
  });
  await expect(panel.getByText(/No matching evidence/)).toBeVisible();
  await prefix.fill("billing/orders");
  await panel.getByLabel("Search language").selectOption("python");
  await panel.getByLabel("Search kind").selectOption("function");
  await button("Search").click();
  const hits = panel.locator(".hits");
  await expect(hits.locator("button")).toContainText("billing/orders.py · L4");
  await expect(hits).toContainText("BM25 #1");
  await hits.getByRole("link", { name: "Source link" }).click();
  await expect(page).toHaveURL(/#evidence=.*?,4$/);
  const selected = page
    .getByLabel("Source code")
    .locator("[data-selected=true]");
  await expect(selected).toHaveText("4def total(price):");
  await page.getByRole("button", { name: "Return to evidence" }).click();
  await expect(hits.getByRole("link", { name: "Source link" })).toBeFocused();
  const rail = page.getByRole("navigation", { name: "Workspace sections" });
  if (info.project.name === "mobile") {
    await rail.getByLabel("Jump to section").selectOption("analysis");
  } else {
    await rail.getByRole("button", { name: "Analysis" }).click();
  }
  await expect(page.locator("#analysis")).toBeFocused();
  if (semantic) {
    await prefix.clear();
    await panel.getByLabel("Search kind").selectOption("");
    await field.fill("calculate total price");
    await panel.getByLabel("Search mode").selectOption("dependency_hybrid");
    const fallback = panel.getByLabel("Allow BM25 fallback");
    await expect(fallback).not.toBeChecked();
    await fallback.check();
    const graph = page.waitForRequest((r) => r.url().endsWith("/search"));
    await button("Search").click();
    expect((await graph).postDataJSON().fallback).toBe(true);
    await expect(hits).toContainText("Cosine #");
    await expect(hits).toContainText("RRF ");
    await expect(hits.locator(".accent").first()).toBeVisible();
  }
  const response = page.waitForResponse((r) =>
    r.url().endsWith("/evaluations"),
  );
  await button("Evaluation").click();
  const saved = await (await response).json();
  const dashboard = panel.getByRole("region", { name: "Reference evaluation" });
  await expect(
    dashboard.getByLabel("Evaluation query").locator("option"),
  ).toHaveCount(saved.queries.length);
  await expect(dashboard.locator("tbody tr")).toHaveCount(4);
  await expect(
    dashboard
      .locator("tbody tr")
      .filter({ hasText: "Vector" })
      .locator("td")
      .nth(2),
  ).toHaveText(saved.summary.vector.recall10.toFixed(3));
  await button("Show failures").click();
  await expect(dashboard).toContainText("Expected");
  await fits(page);
  await page.screenshot({
    path: info.outputPath("retrieval.png"),
    fullPage: true,
  });
  await page.reload();
  await expect(selected).toHaveText("4def total(price):", { timeout: 10000 });
});

test("private assistant, grounded issue, evidence and durable abstention", async ({
  page,
}) => {
  test.setTimeout(150000);
  await enroll(page);
  await page.getByRole("link", { name: "Add repository" }).click();
  await selectLocalSource(page, "agentlab");
  await page.getByRole("button", { name: "Register repository" }).click();
  await page.getByLabel("Branch to ingest").fill("main");
  const click = async (name: string) =>
    page.getByRole("button", { name, exact: true }).click({ timeout: 35000 });
  await click("Start ingestion");
  await click("Analyze snapshot");
  await click(
    process.env.RM_TEST_MODEL === "1"
      ? "Build hybrid index"
      : "Build lexical index",
  );
  const panel = page.getByRole("region", { name: "Repository assistant" });
  await expect(panel).toBeVisible({ timeout: 35000 });
  await panel.getByText("MCP access", { exact: true }).click();
  await expect(
    panel.getByRole("button", { name: "Copy new MCP token" }),
  ).toBeVisible();
  await expect(panel.getByText("Import public GitHub issue")).toHaveCount(0);
  await click("AI evaluation");
  await expect(panel).toContainText("criteria passes");
  const field = panel.getByLabel("Question or issue");
  await field.fill("What is nonexistent_thing()?");
  await fits(page);
  if (process.env.RM_TEST_GENERATOR !== "1") {
    await expect(panel).toContainText("generator unavailable");
    await expect(
      panel.getByRole("button", { name: "Ask assistant" }),
    ).toBeDisabled();
    return;
  }
  const events = page.waitForResponse((r) => r.url().endsWith("/stream"));
  await click("Ask assistant");
  expect((await events).headers()["content-type"]).toContain(
    "text/event-stream",
  );
  await expect(panel).toContainText("Insufficient verified evidence", {
    timeout: 30000,
  });
  await panel.getByLabel("Assistant task").selectOption("investigate");
  await field.fill("checkout() fails when role is a guest.");
  await panel.getByLabel("Error message").fill("shipment denied");
  await click("Investigate");
  await expect(panel).toContainText("Suggested correction", { timeout: 60000 });
  const branch = panel.locator(".ai-branch").first();
  await expect(branch).toContainText("contains the reported error text");
  await expect(branch.locator("pre")).toContainText("checkout");
  await expect(branch).toContainText("access.py");
  await panel.getByText(/Execution timeline/).click();
  await expect(panel.locator("ol")).toContainText("get_dependencies");
  await fits(page);
  await expect(panel.locator(".ai-card .accent")).toHaveCount(2);
  await panel.locator(".ai-card .accent").first().click();
  await expect(page).toHaveURL(/#evidence=/);
  await page.reload();
  await panel
    .getByLabel("Conversation", { exact: true })
    .selectOption({ index: 1 });
  await panel.getByLabel("Saved runs").selectOption({ index: 2 });
  await expect(panel).toContainText("Insufficient verified evidence");
  await field.fill("What does refund() return for an accepted refund?");
  await click("Ask assistant");
  await click("Cancel run");
  await expect(panel.getByRole("status")).toHaveText("cancelled");
});
