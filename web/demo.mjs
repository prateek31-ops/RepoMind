// Opt-in live demo against the isolated project. No persisted login or browser trace.
import { chromium } from "@playwright/test";
import { createHash, randomBytes, randomUUID } from "node:crypto";
import { execFileSync } from "node:child_process";
import { mkdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import assert from "node:assert/strict";
const baseURL = "http://127.0.0.1:15176";
const out = fileURLToPath(new URL("../.local/demo9/", import.meta.url));
mkdirSync(out, { recursive: true });
const browser = await chromium.launch({
  channel: process.env.BROWSER_CHANNEL || "msedge",
});
const page = await browser.newPage({
  baseURL,
  viewport: { width: 1440, height: 960 },
});
page.setDefaultTimeout(60000);
const errors = [];
page.on("pageerror", () => errors.push("page"));
page.on("console", (m) => {
  if (m.type() === "error") errors.push("console");
});
const button = (name, region = page) =>
  region.getByRole("button", { name, exact: true });
const label = (name) => page.getByLabel(name, { exact: true });
async function snap(name, selector) {
  await page.evaluate(() => document.fonts.ready);
  if (selector)
    await page
      .locator(selector)
      .first()
      .evaluate((el) =>
        window.scrollTo(
          0,
          el.getBoundingClientRect().top +
            scrollY -
            (innerWidth < 850 ? 68 : 22),
        ),
      );
  await page.mouse.move(0, 0);
  await page.waitForTimeout(300);
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
    name + " overflow",
  );
  await page.screenshot({ path: out + name + ".png" });
}
try {
  const pw = randomUUID();
  await page.goto("/register");
  await label("Email address").fill(randomUUID() + "@example.org");
  await label("Password").fill(pw);
  await button("Create account").click();
  await page.getByText(/Registration submitted/).waitFor();
  await label("Password").fill(pw);
  const session = page.waitForResponse(
    (r) => r.url().endsWith("/sessions") && r.status() === 201,
  );
  await button("Sign in").click();
  const csrf = (await (await session).json()).csrf_token;
  await page.getByRole("link", { name: "Add repository" }).click();
  await page
    .getByLabel("GitHub URL")
    .fill("https://github.com/pallets/itsdangerous");
  await button("Register repository").click();
  await button("Start ingestion").click();
  await button("Analyze snapshot").click({ timeout: 120000 });
  await button("Build hybrid index").click();
  await label("Search code").waitFor({ timeout: 150000 });
  const sid = await label("Select snapshot").inputValue();
  const repo = new URL(page.url()).pathname;
  const root = "/api/v1" + repo + "/snapshots/" + sid;
  const commit = await page.locator(".commit").innerText();
  console.log("Indexed", commit);
  await snap("workspace", ".repo-title");
  const search = page.locator("#code-search");
  await label("Search code").fill("TimestampSigner");
  await label("Search mode").selectOption("keyword");
  await button("Search", search).click();
  await page.locator(".hits button").first().waitFor();
  await snap("search", "#code-search");
  await page.locator(".hits button").first().click();
  await label("Source code").waitFor();
  await snap("source", "#pinned-source");
  await button("Return to evidence").click();
  await button("Graph").click();
  await label("Relationship").selectOption("imports");
  await page.locator(".diagram button").first().waitFor();
  await snap("graph", ".tool-tabs");
  async function api(path, body) {
    const r = await page.request.fetch(root + path, {
      method: body ? "POST" : "GET",
      data: body,
      headers: { Origin: baseURL, "X-RepoMind": "1", "X-CSRF-Token": csrf },
    });
    assert(r.ok(), path + " " + r.status());
    return r.json();
  }
  const token = "rm_" + randomBytes(32).toString("base64url");
  const grant = await api("/analysis/mcp-grant", {
    fingerprint: createHash("sha256").update(token).digest("hex"),
  });
  try {
    execFileSync(
      process.execPath,
      [fileURLToPath(new URL("../mcp/check.mjs", import.meta.url)), "--public"],
      {
        stdio: "inherit",
        timeout: 60000,
        env: {
          ...process.env,
          REPOMIND_TOKEN: token,
          REPO: grant.repository,
          SNAPSHOT: sid,
        },
      },
    );
  } finally {
    await api("/analysis/mcp-grant", { fingerprint: null });
  }
  const timed = (await api("/analysis/symbols?q=get_timestamp")).items.find(
    (i) => i.path === "src/itsdangerous/timed.py",
  );
  const src = await api("/files/" + timed.file_id + "/content");
  assert.equal(src.commit_oid, commit);
  const lines = src.text.split("\n");
  const n = lines.findIndex((s) => s.trim() === "if age > max_age:");
  assert(n > 0, "Upstream expiry guard changed");
  const patch =
    "--- a/" +
    timed.path +
    "\n+++ b/" +
    timed.path +
    "\n@@ -" +
    (n + 1) +
    " +" +
    (n + 1) +
    " @@\n-" +
    lines[n] +
    "\n+" +
    lines[n].replace("> ", ">= ") +
    "\n";
  await label("Unified diff").fill(patch);
  const review = page.waitForResponse((r) =>
    r.url().endsWith("/analysis/review"),
  );
  await button("Run review").click();
  const data = await (await review).json();
  console.log(
    "Review line",
    n + 1,
    data.findings.map((f) => f.category),
    data.changes[0].graphs[0].items.length,
  );
  await snap("review", "#review");
  await page.locator("#review .review-file summary").last().click();
  await snap("impact", "#review .ai-branch");
  for (const [task, question] of [
    ["ask", "What does get_timestamp() return?"],
    [
      "investigate",
      "TimestampSigner.unsign raises SignatureExpired when verifying an older value. Which age check rejects it?",
    ],
  ]) {
    await label("Assistant task").selectOption(task);
    await label("Question or issue").fill(question);
    const run = page.waitForResponse((r) => r.url().endsWith("/runs/" + task));
    await button(task === "ask" ? "Ask assistant" : "Investigate").click();
    const job = await (await run).json();
    const path = "/assistant/runs/" + job.id;
    let record;
    for (let i = 0; i < 160; i++) {
      record = await api(path);
      if (record.done) break;
      await page.waitForTimeout(900);
    }
    assert.equal(record.state, "completed");
    const result = record.result;
    console.log(
      task,
      result.status,
      result.answer?.citations?.length ?? 0,
      result.branches?.length ?? 0,
    );
    for (const key of result.answer?.citations ?? []) {
      const ref = await api(path + "/evidence/" + key);
      const actual = await api(
        "/files/" + ref.file_id + "/content?line=" + ref.start_line,
      );
      assert.equal(actual.commit_oid, commit);
      assert.equal(
        actual.text
          .split("\n")
          .slice(0, ref.end_line - ref.start_line + 1)
          .join("\n"),
        ref.text,
      );
      console.log("Verified", ref.path, ref.start_line, ref.end_line);
    }
    await page.waitForTimeout(1300);
    await snap(task, "#assistant");
    if (result.answer) {
      await page.locator(".ai-reference a").first().click();
      await label("Source code").waitFor();
    }
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await snap("mobile-search", "#code-search");
  await snap("mobile-review", "#review");
  await page.goto("/results");
  await snap("mobile-results");
  await page.setViewportSize({ width: 1440, height: 960 });
  await snap("results");
  console.log("Browser errors", errors.length);
  assert.equal(errors.length, 0);
} finally {
  await browser.close();
}
