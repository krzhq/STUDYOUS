import { chromium } from "@playwright/test";
import { strict as assert } from "node:assert";
if (process.env.STUDYOUS_BROWSER_TEST !== "1")
  throw new Error("Run with scripts/browser_check.py --split");
const browser = await chromium.launch();
try {
  const context = await browser.newContext();
  const page = await context.newPage();
  page.setDefaultTimeout(15000);
  const apiRequests = [],
    sockets = [],
    errors = [];
  page.on("request", (r) => {
    if (new URL(r.url()).pathname.startsWith("/api/"))
      apiRequests.push(r.url());
  });
  page.on("websocket", (ws) => sockets.push(ws.url()));
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(process.env.STUDYOUS_TEST_URL);
  const email = `split-${Date.now()}@example.org`;
  const register = await page.evaluate(async (email) => {
    const r = await fetch("http://127.0.0.1:8001/api/auth/register", {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: "Split Browser",
        email,
        password: "Test-strong-password-2026",
        role: "teacher",
        timezone: "Asia/Qyzylorda",
      }),
    });
    return r.status;
  }, email);
  assert.equal(register, 201);
  // Reload forces the real frontend to refresh via VITE_API_URL, then open WS.
  await page.reload();
  await page.locator(".header .profile-link").waitFor();
  await page.locator(".header .profile-link").click();
  await page
    .getByRole("heading", { name: "Split Browser", exact: true })
    .waitFor();
  await page.locator(".profile-character[data-ready=true]").waitFor();
  await page.waitForFunction(() => !!document.querySelector("canvas"));
  const avatar = await page.evaluate(async () => {
    const refreshed = await fetch("http://127.0.0.1:8001/api/auth/refresh", {
      method: "POST",
      credentials: "include",
    }).then((r) => r.json());
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 12;
    canvas.getContext("2d").fillRect(0, 0, 12, 12);
    const blob = await new Promise((resolve) =>
      canvas.toBlob(resolve, "image/png"),
    );
    const body = new FormData();
    body.append("file", blob, "avatar.png");
    const r = await fetch("http://127.0.0.1:8001/api/profile/avatar", {
      method: "POST",
      credentials: "include",
      headers: { Authorization: "Bearer " + refreshed.access_token },
      body,
    });
    return { status: r.status, user: await r.json() };
  });
  assert.equal(avatar.status, 200);
  await page.reload();
  const image = page
    .locator('img.avatar[src^="http://127.0.0.1:8001/media/"]')
    .first();
  await image.waitFor();
  await page.waitForFunction(() =>
    [...document.querySelectorAll("img.avatar")].some(
      (im) => im.naturalWidth > 0,
    ),
  );
  const refreshRequest = apiRequests.find((url) =>
    url.endsWith("/api/auth/refresh"),
  );
  assert.ok(refreshRequest?.startsWith("http://127.0.0.1:8001/"));
  assert.ok(apiRequests.some((url) => url.endsWith("/api/characters/catalog")));
  assert.ok(apiRequests.every((url) => new URL(url).port === "8001"));
  assert.ok(
    sockets.some((url) => url.startsWith("ws://127.0.0.1:8001/ws?ticket=")),
  );
  const denied = await context.request.post(
    "http://127.0.0.1:8001/api/auth/refresh",
    { headers: { Origin: "https://evil.example" } },
  );
  assert.equal(denied.status(), 403);
  assert.deepEqual(errors, []);
  console.log(
    "PASS: separate frontend/API origins, CORS, registration, refresh after reload, character catalog/profile and direct backend WebSocket; hostile origin denied.",
  );
} finally {
  await browser.close();
}
