import { chromium } from "@playwright/test";
import { strict as assert } from "node:assert";
if (process.env.STUDYOUS_BROWSER_TEST !== "1")
  throw Error("Use scripts/browser_check.py --characters (isolated DB).");
const base = process.env.STUDYOUS_TEST_URL,
  browser = await chromium.launch();
const desktop = await browser.newContext({
    viewport: { width: 1440, height: 1000 },
  }),
  mobile = await browser.newContext({
    viewport: { width: 390, height: 844 },
    isMobile: true,
    hasTouch: true,
  });
const page = await desktop.newPage(),
  device = await mobile.newPage(),
  errors = [],
  updates = [];
for (const p of [page, device])
  p.on("pageerror", (e) => errors.push(e.message));
page.on("websocket", (ws) =>
  ws.on("framereceived", (frame) => {
    try {
      const event = JSON.parse(String(frame.payload));
      if (event.type === "character") updates.push(event.user);
    } catch {}
  }),
);
const email = "wardrobe-" + Date.now() + "@example.org",
  password = "Wardrobe-secure-pass-2026";
async function openEditor(p) {
  await p
    .getByRole("button", { name: "Редактировать персонажа", exact: true })
    .click();
  const d = p.getByRole("dialog");
  await d
    .locator(".editor-character[data-ready=true]")
    .waitFor({ timeout: 30000 });
  return d;
}
async function save(p, d) {
  const result = p.waitForResponse(
    (r) =>
      r.url().endsWith("/api/characters/me") && r.request().method() === "PUT",
  );
  await d.getByRole("button", { name: "Сохранить", exact: true }).click();
  const response = await result;
  assert.equal(response.status(), 200);
  const data = await response.json();
  await d.waitFor({ state: "hidden" });
  await p.locator(".profile-character[data-ready=true]").waitFor();
  return data;
}
async function checkWidth(p) {
  assert.equal(
    await p.evaluate(() => document.documentElement.scrollWidth > innerWidth),
    false,
    p.url(),
  );
}
try {
  await page.goto(base);
  await page.getByRole("button", { name: "Войти", exact: true }).click();
  let d = page.getByRole("dialog");
  await d.getByRole("button", { name: "Создать аккаунт", exact: true }).click();
  await d.getByLabel("Имя", { exact: true }).fill("Layered Aria");
  await d.getByLabel("Электронная почта", { exact: true }).fill(email);
  await d.getByLabel("Пароль", { exact: true }).fill(password);
  await d.getByRole("button", { name: "Создать аккаунт", exact: true }).click();
  await d.waitFor({ state: "hidden" });
  await page.goto(base + "/profile");
  await page
    .locator(".profile-character[data-ready=true]")
    .waitFor({ timeout: 30000 });
  await page
    .locator(".character-profile")
    .screenshot({ path: ".runtime/character-profile.png" });
  d = await openEditor(page);
  assert.equal(await d.locator(".wardrobe-item").count(), 32);
  await checkWidth(page);
  await d
    .getByRole("button", { name: "Каре с чёлкой-шторкой", exact: true })
    .click();
  await d
    .getByRole("textbox", { name: "HEX-цвет · Цвет волос", exact: true })
    .fill("#6F3FC1");
  await d.getByRole("tab", { name: /^Основа/ }).click();
  await d.getByRole("button", { name: "Женский тип", exact: true }).click();
  await d.getByRole("tab", { name: /^Верх/ }).click();
  await d.getByRole("button", { name: "Платье", exact: true }).click();
  await d
    .getByRole("textbox", { name: "HEX-цвет · Цвет верха", exact: true })
    .fill("#C47489");
  await d.getByRole("tab", { name: /^Очки/ }).click();
  await d.getByRole("button", { name: "Круглые очки", exact: true }).click();
  await d.locator(".editor-character[data-ready=true]").waitFor();
  await d.screenshot({ path: ".runtime/wardrobe-desktop.png" });
  for (const pose of [
    "jump",
    "guard",
    "reflect",
    "hit",
    "fall",
    "victory",
    "idle",
  ]) {
    await d.getByLabel("Анимация", { exact: true }).selectOption(pose);
    await d.locator(".editor-character[data-ready=true]").waitFor();
  }
  const saved = await save(page, d);
  assert.equal(saved.character.body, "feminine");
  assert.equal(saved.character.hair, "hair-f-04");
  assert.equal(saved.character.colors.hair, "#6F3FC1");
  assert.equal(saved.character.top, "top-14");
  await page.reload();
  await page.locator(".profile-character[data-ready=true]").waitFor();
  await page
    .locator(".character-profile")
    .screenshot({ path: ".runtime/character-profile-saved.png" });
  d = await openEditor(page);
  await d.getByRole("button", { name: "Случайный образ", exact: true }).click();
  await d.getByRole("button", { name: "Отмена", exact: true }).click();
  await d.waitFor({ state: "hidden" });
  await device.goto(base);
  await device.getByRole("button", { name: "Войти", exact: true }).click();
  let md = device.getByRole("dialog");
  await md.getByLabel("Электронная почта", { exact: true }).fill(email);
  await md.getByLabel("Пароль", { exact: true }).fill(password);
  await md.getByRole("button", { name: "Войти", exact: true }).click();
  await md.waitFor({ state: "hidden" });
  await device.goto(base + "/profile");
  await device.locator(".profile-character[data-ready=true]").waitFor();
  md = await openEditor(device);
  assert.equal(
    await md
      .getByRole("textbox", { name: "HEX-цвет · Цвет волос", exact: true })
      .inputValue(),
    "#6F3FC1",
  );
  await checkWidth(device);
  await device.waitForTimeout(700);
  assert.ok(
    await md
      .locator(".wardrobe-panel")
      .evaluate(
        (el) =>
          el.clientWidth <=
          document.querySelector(".wardrobe-editor").clientWidth,
      ),
  );
  await md.screenshot({ path: ".runtime/wardrobe-mobile.png" });
  d = await openEditor(page);
  await d
    .getByRole("button", { name: "Самурайский пучок", exact: true })
    .click();
  await md
    .getByRole("textbox", { name: "HEX-цвет · Цвет волос", exact: true })
    .fill("#273D4B");
  const mobileSaved = await save(device, md);
  await page.waitForTimeout(400);
  assert.ok(
    updates.some(
      (u) => u.character_revision === mobileSaved.character_revision,
    ),
  );
  const conflict = page.waitForResponse(
    (r) =>
      r.url().endsWith("/api/characters/me") && r.request().method() === "PUT",
  );
  await d.getByRole("button", { name: "Сохранить", exact: true }).click();
  assert.equal((await conflict).status(), 409);
  await d
    .getByRole("button", { name: "Загрузить сохранённый образ", exact: true })
    .click();
  await d
    .getByRole("textbox", { name: "HEX-цвет · Цвет волос", exact: true })
    .waitFor();
  await page.waitForFunction(
    () =>
      document.querySelector(
        '.wardrobe-editor input[aria-label="HEX-цвет · Цвет волос"]',
      )?.value === "#273D4B",
  );
  await d
    .getByRole("button", { name: "Базовый персонаж", exact: true })
    .click();
  const reset = await save(page, d);
  assert.equal(reset.character.hair, "hair-m-03");
  d = await openEditor(page);
  await d.getByRole("tab", { name: /^Основа/ }).click();
  await d.getByRole("button", { name: "Женский тип", exact: true }).click();
  await d.getByRole("tab", { name: /^Верх/ }).click();
  await d.getByRole("button", { name: "Платье", exact: true }).click();
  await d.getByRole("tab", { name: /^Основа/ }).click();
  await d.getByRole("button", { name: "Мужской тип", exact: true }).click();
  for (let i = 0; i < 4; i++) {
    await d
      .getByRole("button", { name: "Случайный образ", exact: true })
      .click();
    await d.getByRole("tab", { name: /^Основа/ }).click();
    assert.equal(
      await d
        .getByRole("button", { name: "Мужской тип", exact: true })
        .getAttribute("aria-pressed"),
      "true",
    );
    await d.getByRole("tab", { name: /^Глаза/ }).click();
    await d.getByRole("button", { name: /без ресниц/, pressed: true }).waitFor();
    assert.match(
      await d.locator(".wardrobe-item.selected").innerText(),
      /без ресниц/,
    );
  }
  const masculine = await save(page, d);
  assert.equal(masculine.character.body, "masculine");
  assert.ok(masculine.character.hair.startsWith("hair-m-"));
  assert.ok(masculine.character.eyes.startsWith("eyes-m-"));
  assert.ok(!["top-13", "top-14"].includes(masculine.character.top));
  assert.ok(!["bottom-07", "bottom-08"].includes(masculine.character.bottom));
  await device.reload();
  await device.locator(".profile-character[data-ready=true]").waitFor();
  await checkWidth(device);
  assert.deepEqual(errors, [], "Browser errors");
  console.log(
    "PASS wardrobe: 32 hairstyles, layered live preview, arbitrary HEX, both body types, clothing/accessories, all animation poses, save/reload, cancellation, random/reset, cross-device synchronization, revision conflict, desktop/mobile, no runtime errors.",
  );
} finally {
  await browser.close();
}
