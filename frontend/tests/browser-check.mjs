import { chromium } from "@playwright/test";
import { strict as assert } from "node:assert";
import { readFile } from "node:fs/promises";
if (process.env.STUDYOUS_BROWSER_TEST !== "1")
  throw new Error(
    "Run with scripts/browser_check.py so test accounts never enter your real database.",
  );
const base = process.env.STUDYOUS_TEST_URL;
const browser = await chromium.launch();
const teacherContext = await browser.newContext({
  viewport: { width: 1440, height: 1000 },
});
const studentContext = await browser.newContext({
  viewport: { width: 390, height: 844 },
  isMobile: true,
  hasTouch: true,
});
const teacher = await teacherContext.newPage(),
  student = await studentContext.newPage();
const errors = [];
for (const page of [teacher, student])
  page.on("pageerror", (error) => errors.push(error.message));
async function checkWidth(page) {
  assert.equal(
    await page.evaluate(
      () => document.documentElement.scrollWidth > innerWidth,
    ),
    false,
    "Horizontal overflow at " + page.url(),
  );
}
async function register(page, role) {
  await page.goto(base);
  await page.getByRole("button", { name: "Войти", exact: true }).click();
  const dialog = page.getByRole("dialog");
  await dialog
    .getByRole("button", { name: "Создать аккаунт", exact: true })
    .click();
  await dialog
    .getByLabel("Имя", { exact: true })
    .fill(role === "teacher" ? "Browser Teacher" : "Browser Student");
  await dialog
    .getByRole("button", {
      name: role === "teacher" ? "Учитель" : "Ученик",
      exact: true,
    })
    .click();
  await dialog
    .getByLabel("Электронная почта", { exact: true })
    .fill(role + "-" + Date.now() + "@example.org");
  await dialog
    .getByLabel("Пароль", { exact: true })
    .fill("Browser-strong-password-2026");
  await dialog
    .getByRole("button", { name: "Создать аккаунт", exact: true })
    .click();
  await dialog.waitFor({ state: "hidden" });
}
try {
  await teacher.goto(base);
  await teacher.getByRole("heading", { level: 1 }).waitFor();
  await teacher.screenshot({ path: ".runtime/home-desktop.png" });
  await checkWidth(teacher);
  await student.goto(base);
  await student.screenshot({ path: ".runtime/home-mobile.png" });
  await checkWidth(student);
  await register(teacher, "teacher");
  await register(student, "student");
  await student.goto(base + "/study");
  await student
    .getByRole("button", { name: "Добавить предмет", exact: true })
    .first()
    .click();
  let dialog = student.getByRole("dialog");
  await dialog.getByLabel("Название предмета").fill("Математика");
  await dialog.getByRole("button", { name: "Сохранить", exact: true }).click();
  await dialog.waitFor({ state: "hidden" });
  await student.getByRole("button", { name: "Начать", exact: true }).click();
  await student.locator(".active-timer").waitFor();
  await student.reload();
  await student.locator(".active-timer").waitFor();
  await student.getByRole("button", { name: "Пауза", exact: true }).click();
  await student
    .getByRole("button", { name: "Продолжить", exact: true })
    .waitFor();
  await student.getByRole("button", { name: "Завершить", exact: true }).click();
  await student.locator(".active-timer").waitFor({ state: "hidden" });
  await checkWidth(student);
  await student.screenshot({
    path: ".runtime/study-mobile.png",
    fullPage: true,
  });
  await student.goto(base + "/while");
  await student
    .getByRole("button", { name: "Пока не растает лёд", exact: true })
    .click();
  await student.locator(".object-stage.ice").waitFor();
  await student.getByRole("button", { name: "Начать", exact: true }).click();
  await student.getByRole("button", { name: "Пауза", exact: true }).waitFor();
  await checkWidth(student);
  await student.screenshot({
    path: ".runtime/while-mobile.png",
    fullPage: true,
  });
  await student.getByRole("button", { name: "Завершить", exact: true }).click();
  await teacher.goto(base + "/r404m");
  await teacher
    .getByRole("button", { name: "Создать вручную", exact: true })
    .click();
  dialog = teacher.getByRole("dialog");
  await dialog
    .getByLabel("Название игры", { exact: true })
    .fill("Браузерная викторина");
  await dialog
    .getByLabel("Вопрос", { exact: true })
    .fill("Сколько будет два плюс два?");
  for (const [i, value] of ["3", "4", "5", "6"].entries())
    await dialog
      .getByPlaceholder("Вариант " + (i + 1), { exact: true })
      .fill(value);
  await dialog
    .getByRole("radio", { name: "Правильный ответ 2", exact: true })
    .check();
  await dialog.getByRole("button", { name: "Сохранить", exact: true }).click();
  await dialog.waitFor({ state: "hidden" });
  await teacher
    .getByRole("button", { name: "Создать комнату", exact: true })
    .click();
  await teacher.locator(".lobby-hero h1").waitFor();
  const code = (await teacher.locator(".lobby-hero h1").textContent()).replace(
    /\s/g,
    "",
  );
  await student.goto(base + "/r404m");
  await student.getByLabel("Код игры", { exact: true }).fill(code);
  await student
    .getByRole("button", { name: "Присоединиться", exact: true })
    .click();
  await student.locator(".lobby-hero h1").waitFor();
  await teacher
    .getByRole("button", { name: "Начать игру", exact: true })
    .click();
  await student
    .getByRole("heading", { name: "Сколько будет два плюс два?", exact: true })
    .waitFor();
  await student.getByRole("button", { name: "B 4", exact: true }).click();
  await student.locator(".answer-option.is-correct").waitFor();
  await teacher
    .getByRole("button", { name: "Результаты", exact: true })
    .click();
  await student.locator(".results").waitFor();
  assert.equal(
    await student.locator(".podium-person").count(),
    1,
    "Single-player quiz has only one podium place",
  );
  const photoPromise = student.waitForEvent("download");
  await student
    .getByRole("button", { name: "PHOTO STORIES", exact: true })
    .click();
  await (await photoPromise).saveAs(".runtime/classic-story.png");
  const photo = await readFile(".runtime/classic-story.png");
  assert.equal(photo.readUInt32BE(16), 1080);
  assert.equal(photo.readUInt32BE(20), 1920);
  assert.match(
    await student.locator(".results-list").textContent(),
    /Browser Student/,
  );
  await student.screenshot({
    path: ".runtime/results-mobile.png",
    fullPage: true,
  });
  await checkWidth(student);
  await student.locator("footer .footer-feedback-row button").click();
  const feedbackDialog = student.getByRole("dialog");
  await feedbackDialog
    .getByRole("textbox", { name: "Ваш отзыв", exact: true })
    .waitFor();
  assert.match(
    await feedbackDialog.locator(".feedback-author").innerText(),
    /Browser Student/,
  );
  assert.equal(
    await feedbackDialog
      .getByRole("button", { name: "Отправить отзыв", exact: true })
      .isDisabled(),
    true,
  );
  await feedbackDialog
    .getByRole("textbox", { name: "Ваш отзыв", exact: true })
    .fill(
      "Studyous browser feedback: useful games and clear learning materials.",
    );
  await feedbackDialog.screenshot({ path: ".runtime/feedback-mobile.png" });
  const feedbackResponse = student.waitForResponse(
    (r) => r.url().endsWith("/api/feedback") && r.request().method() === "POST",
  );
  await feedbackDialog
    .getByRole("button", { name: "Отправить отзыв", exact: true })
    .click();
  assert.equal((await feedbackResponse).status(), 201);
  await feedbackDialog.waitFor({ state: "hidden" });
  for (const lang of ["en", "kz", "ru"]) {
    await teacher.locator(".language select").selectOption(lang);
    await teacher.goto(base + "/friends");
    await teacher.locator(".page-head h1").waitFor();
    await checkWidth(teacher);
  }
  for (const route of ["/leaderboard", "/profile", "/friends"]) {
    await student.goto(base + route);
    await student.locator(".page-head h1").waitFor();
    await checkWidth(student);
  }
  // A temporary DB/provider outage must not turn an authenticated user out.
  const outage = teacher.waitForResponse(
    (r) => r.url().endsWith("/api/auth/refresh") && r.status() === 503,
  );
  await teacher.route(
    "**/api/auth/refresh",
    (route) =>
      route.fulfill({
        status: 503,
        contentType: "application/json",
        body: JSON.stringify({ detail: "database_unavailable" }),
      }),
    { times: 1 },
  );
  await teacher.route(
    "**/api/study/session",
    (route) =>
      route.fulfill({
        status: 401,
        contentType: "application/json",
        body: JSON.stringify({ detail: "auth_required" }),
      }),
    { times: 1 },
  );
  await teacher.evaluate(() => {
    window.__unexpectedSignOut = false;
    window.addEventListener("signed-out", () => {
      window.__unexpectedSignOut = true;
    });
  });
  await teacher.locator('header nav a[href="/study"]').click();
  await outage;
  await teacher.evaluate(
    () =>
      new Promise((resolve) =>
        requestAnimationFrame(() => requestAnimationFrame(resolve)),
      ),
  );
  assert.equal(await teacher.evaluate(() => window.__unexpectedSignOut), false);
  assert.equal(await teacher.locator(".header .profile-link").count(), 1);
  await teacher.unroute("**/api/auth/refresh");
  await teacher.unroute("**/api/study/session");
  await teacher.goto(base + "/while");
  await teacher.screenshot({
    path: ".runtime/while-desktop.png",
    fullPage: true,
  });
  assert.deepEqual(errors, [], "Browser runtime errors");
  console.log(
    "PASS: desktop/mobile layout, registration, timer reload/pause/finish, focus timer, manual game, real two-browser multiplayer, results, all locales, friends/ranking/profile routes; no runtime errors.",
  );
} finally {
  await browser.close();
}
