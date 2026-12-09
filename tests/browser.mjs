import { chromium as playwright } from "playwright-core";
import chromium from "@sparticuz/chromium";
import { spawn, execFileSync } from "node:child_process";
import { mkdtempSync, rmSync, mkdirSync } from "node:fs";
import { tmpdir } from "node:os";
import { brotliDecompressSync } from "node:zlib";
import { readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import assert from "node:assert/strict";
const temp = mkdtempSync(path.join(tmpdir(), "uag-browser-"));
const env = {
  ...process.env,
  PYTHONPATH: "apps/api",
  DATABASE_URL: "sqlite:///" + path.join(temp, "test.db"),
  APP_URL: "http://127.0.0.1:8100",
  SECURE_COOKIES: "false",
  ENCRYPTION_KEY: execFileSync(".venv/bin/python", [
    "-c",
    "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())",
  ])
    .toString()
    .trim(),
};
execFileSync(".venv/bin/alembic", ["upgrade", "head"], { env });
const server = spawn(
  ".venv/bin/uvicorn",
  [
    "gateway.main:app",
    "--host",
    "127.0.0.1",
    "--port",
    "8100",
    "--no-access-log",
  ],
  { env, stdio: ["ignore", "pipe", "pipe"] },
);
let browser;
if (process.platform === "linux") {
  const libs = path.join(temp, "chromium-libs");
  mkdirSync(libs);
  writeFileSync(
    path.join(libs, "libs.tar"),
    brotliDecompressSync(
      readFileSync("node_modules/@sparticuz/chromium/bin/al2023.tar.br"),
    ),
  );
  execFileSync("tar", ["-xf", path.join(libs, "libs.tar"), "-C", libs]);
  process.env.LD_LIBRARY_PATH =
    path.join(libs, "lib") + ":" + (process.env.LD_LIBRARY_PATH || "");
}
try {
  await new Promise((resolve, reject) => {
    const timeout = setTimeout(
      () => reject(new Error("Server startup timeout")),
      15000,
    );
    server.stderr.on("data", (data) => {
      if (data.toString().includes("Uvicorn running")) {
        clearTimeout(timeout);
        resolve();
      }
    });
    server.on("exit", (code) => reject(new Error("Server exited " + code)));
  });
  browser = await playwright.launch({
    executablePath: await chromium.executablePath(),
    args: chromium.args.filter(
      (arg) =>
        ![
          "--disable-web-security",
          "--allow-running-insecure-content",
        ].includes(arg),
    ),
    headless: true,
  });
  const page = await browser.newPage({
    viewport: { width: 1440, height: 1050 },
  });
  const errors = [];
  page.on("pageerror", (err) => errors.push(err.message));
  await page.goto("http://127.0.0.1:8100/#register");
  await page.getByLabel("Your name", { exact: true }).fill("Alex Morgan");
  await page.getByLabel("Organization name").fill("Acme Studio");
  await page.getByLabel("Work email").fill("alex@example.com");
  await page
    .getByLabel("Password", { exact: true })
    .fill("browser-test-password-123");
  await page.getByRole("button", { name: "Create workspace" }).click();
  await page
    .getByRole("heading", { name: "Your AI infrastructure, at a glance." })
    .waitFor();
  await page.getByRole("button", { name: "Add provider", exact: true }).click();
  await page.getByLabel("Display name").fill("Development Echo");
  await page.getByRole("button", { name: "Create connection" }).click();
  await page
    .getByRole("heading", { name: "Development Echo", exact: true })
    .waitFor();
  await page.getByRole("button", { name: "Validate connection" }).click();
  await page.getByRole("cell", { name: "mock-echo", exact: true }).waitFor();
  await page.getByRole("link", { name: "API Keys", exact: true }).click();
  await page.getByRole("button", { name: "Create API key" }).click();
  await page.getByLabel("Key name").fill("Browser test");
  await page.getByRole("button", { name: "Generate key" }).click();
  await page.locator("#secret").waitFor();
  const key = await page.locator("#secret").textContent();
  assert.match(key, /^uag_/);
  await page.getByRole("button", { name: "Close", exact: true }).click();
  await page.getByRole("link", { name: "API Playground", exact: true }).click();
  await page.locator("#model option").nth(1).waitFor({ state: "attached" });
  const model = await page
    .locator("#model option")
    .nth(1)
    .getAttribute("value");
  await page.getByLabel("Provider / Model").selectOption(model);
  await page.getByLabel("Gateway API key").fill(key);
  await page.getByLabel("User message").fill("Hello from a real browser");
  await page.getByRole("button", { name: "Send request" }).click();
  await page
    .locator("#response-meta")
    .filter({ hasText: "Completed" })
    .waitFor();
  assert.match(
    await page.locator("#output").textContent(),
    /Mock provider · Hello from a real browser/,
  );
  await page.getByRole("link", { name: "Overview", exact: true }).click();
  await page
    .getByRole("heading", { name: "Your AI infrastructure, at a glance." })
    .waitFor();
  assert.equal(await page.locator(".stat-value").first().textContent(), "1");
  mkdirSync(".artifacts", { recursive: true });
  await page.screenshot({
    path: ".artifacts/dashboard-desktop.png",
    fullPage: true,
  });
  for (const label of [
    "AI Providers",
    "Browser Sessions",
    "API Keys",
    "Usage Analytics",
    "API Documentation",
    "Team Members",
    "Organizations",
    "Settings",
    "Audit Logs",
    "System Health",
  ]) {
    await page.getByRole("link", { name: label, exact: true }).click();
    await page.locator("#content .panel, #content .cardgrid").first().waitFor();
    assert.equal(await page.locator("#content > .errorbox").count(), 0, label);
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("http://127.0.0.1:8100/#overview");
  await page
    .getByRole("heading", { name: "Your AI infrastructure, at a glance." })
    .waitFor();
  assert.ok(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
    "No mobile overflow",
  );
  await page.screenshot({
    path: ".artifacts/dashboard-mobile.png",
    fullPage: true,
  });
  assert.deepEqual(errors, []);
  console.log(
    "PASS: browser registration, provider validation, key creation, SSE playground, real analytics, all navigation pages, mobile layout; no JavaScript errors.",
  );
} finally {
  await browser?.close();
  server.kill("SIGTERM");
  await new Promise((resolve) => server.on("exit", resolve));
  rmSync(temp, { recursive: true, force: true });
}
