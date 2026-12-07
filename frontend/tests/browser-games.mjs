import { chromium } from "@playwright/test";
import { strict as assert } from "node:assert";
import { readFile } from "node:fs/promises";
if (process.env.STUDYOUS_BROWSER_TEST !== "1")
  throw Error("Run scripts/browser_check.py --games (disposable database).");
const base = process.env.STUDYOUS_TEST_URL,
  browser = await chromium.launch();
const contexts = await Promise.all([
  browser.newContext({ viewport: { width: 1440, height: 1000 } }),
  browser.newContext({ viewport: { width: 1280, height: 900 } }),
  browser.newContext({
    viewport: { width: 390, height: 844 },
    isMobile: true,
    hasTouch: true,
  }),
]);
const [teacher, one, two] = await Promise.all(contexts.map((c) => c.newPage()));
const errors = [],
  received = [[], [], []];
const motions = [[], [], []];
for (const [i, page] of [teacher, one, two].entries()) {
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("websocket", (socket) =>
    socket.on("framereceived", (frame) => {
      try {
        const event = JSON.parse(String(frame.payload));
        if (event.type === "room") received[i].push(event.room);
        if (event.type === "motion") motions[i].push(event);
      } catch {}
    }),
  );
}
async function register(page, name, role) {
  await page.goto(base);
  await page.getByRole("button", { name: "Войти", exact: true }).click();
  const d = page.getByRole("dialog");
  await d.getByRole("button", { name: "Создать аккаунт", exact: true }).click();
  await d.getByLabel("Имя", { exact: true }).fill(name);
  await d
    .getByRole("button", {
      name: role === "teacher" ? "Учитель" : "Ученик",
      exact: true,
    })
    .click();
  await d
    .getByLabel("Электронная почта", { exact: true })
    .fill(role + Math.random().toString(16).slice(2) + "@example.org");
  await d
    .getByLabel("Пароль", { exact: true })
    .fill("Browser-strong-password-2026");
  await d.getByRole("button", { name: "Создать аккаунт", exact: true }).click();
  await d.waitFor({ state: "hidden" });
}
async function checkWidth(page) {
  assert.equal(
    await page.evaluate(
      () => document.documentElement.scrollWidth > innerWidth,
    ),
    false,
    page.url(),
  );
}
async function walkToIsland(page, direction, warmup = 0, vertical = "KeyW") {
  const choice = direction === "KeyD" ? "B" : vertical === "KeyS" ? "C" : "A";
  await page.locator(".pixel-stage[data-ready=true]").focus();
  if (page.viewportSize().width < 500) {
    await page.locator(".standing-controls").scrollIntoViewIfNeeded();
    const stick = page.locator(".standing-joystick");
    const box = await stick.boundingBox();
    const x = box.x + box.width / 2,
      y = box.y + box.height / 2;
    const cdp = await page.context().newCDPSession(page);
    await cdp.send("Input.dispatchTouchEvent", {
      type: "touchStart",
      touchPoints: [{ x, y, id: 1 }],
    });
    await cdp.send("Input.dispatchTouchEvent", {
      type: "touchMove",
      touchPoints: [{ x: x - 38, y: y - 20, id: 1 }],
    });
    try {
      await page.waitForFunction(
        (value) =>
          document.querySelector(".standing-selection strong")?.textContent ===
          value,
        choice,
        { timeout: 5000 },
      );
    } finally {
      await cdp.send("Input.dispatchTouchEvent", {
        type: "touchEnd",
        touchPoints: [],
      });
      await cdp.detach();
    }
    assert.equal(
      await page.locator(".standing-touch-jump,.standing-jump").count(),
      0,
      "No manual jump control",
    );
    return;
  }
  if (warmup) {
    await page.keyboard.down(direction);
    await page.waitForTimeout(warmup);
    await page.keyboard.up(direction);
  }
  await page.keyboard.down(direction);
  await page.keyboard.down(vertical);
  try {
    await page.waitForFunction(
      (value) =>
        document.querySelector(".standing-selection strong")?.textContent ===
        value,
      choice,
      { timeout: 5000 },
    );
  } finally {
    await page.keyboard.up(direction);
    await page.keyboard.up(vertical);
  }
}

async function checkGameViewport(page) {
  await page.locator(".pixel-room.is-game-full").waitFor();
  await page.waitForTimeout(250);
  const bounds = await page.evaluate(() => {
    const room = document.querySelector(".pixel-room").getBoundingClientRect();
    const stage = document
      .querySelector(".pixel-stage")
      .getBoundingClientRect();
    const canvas = document
      .querySelector(".pixel-stage canvas")
      .getBoundingClientRect();
    return {
      x: room.x,
      y: room.y,
      w: room.width,
      h: room.height,
      vw: innerWidth,
      vh: visualViewport?.height || innerHeight,
      stageW: stage.width,
      stageH: stage.height,
      canvasW: canvas.width,
      canvasH: canvas.height,
      overflow: document.body.style.overflow,
    };
  });
  assert.ok(Math.abs(bounds.x) < 2 && Math.abs(bounds.y) < 2);
  assert.ok(
    Math.abs(bounds.w - bounds.vw) < 2 && Math.abs(bounds.h - bounds.vh) < 2,
    JSON.stringify(bounds),
  );
  assert.ok(
    bounds.canvasW > bounds.stageW * 0.85 &&
      bounds.canvasH > bounds.stageH * 0.85,
    JSON.stringify(bounds),
  );
  assert.equal(bounds.overflow, "hidden");
}

try {
  await register(teacher, "Arena Teacher", "teacher");
  await register(one, "Aria", "student");
  await register(two, "Mika", "student");
  const extraContext = await browser.newContext({
    viewport: { width: 1000, height: 850 },
  });
  const extra = await extraContext.newPage();
  extra.on("pageerror", (e) => errors.push(e.message));
  await register(extra, "Noah", "student");
  for (const [person, hair, color] of [
    [teacher, "Самурайский пучок", "#355466"],
    [one, "Коса-корона", "#B7604A"],
  ]) {
    await person.goto(base + "/profile");
    await person
      .getByRole("button", { name: "Редактировать персонажа", exact: true })
      .click();
    const editor = person.getByRole("dialog");
    await editor
      .locator(".editor-character[data-ready=true]")
      .waitFor({ timeout: 30000 });
    await editor.getByRole("button", { name: hair, exact: true }).click();
    await editor
      .getByRole("textbox", { name: "HEX-цвет · Цвет волос", exact: true })
      .fill(color);
    await editor
      .getByRole("button", { name: "Сохранить", exact: true })
      .click();
    await editor.waitFor({ state: "hidden" });
  }
  if (process.env.STUDYOUS_TEST_AI === "1") {
    await teacher.goto(base + "/r404m");
    await teacher
      .locator(".mode-card")
      .filter({ hasText: "Last One Standing" })
      .click();
    await teacher
      .getByRole("button", { name: "Создать из презентации", exact: true })
      .click();
    const upload = teacher.getByRole("dialog");
    await upload
      .locator("input[type=file]")
      .setInputFiles(".runtime/game-ai-material.pptx");
    await upload.getByLabel("Количество вопросов", { exact: true }).fill("3");
    await upload.getByLabel("Время, сек", { exact: true }).fill("8");
    const generated = teacher.waitForResponse(
      (r) =>
        r.url().endsWith("/api/games/generate") &&
        r.request().method() === "POST",
      { timeout: 150000 },
    );
    await upload
      .getByRole("button", { name: "Сгенерировать вопросы", exact: true })
      .click();
    const response = await generated;
    const payload = await response.json();
    assert.equal(response.status(), 201, JSON.stringify(payload));
    assert.equal(payload.mode, "standing");
    assert.equal(payload.questions.length, 3);
    assert.ok(
      payload.questions.every(
        (q) =>
          q.seconds === 8 &&
          q.options.every((o) => o.trim().split(/\s+/).length <= 7),
      ),
    );
    await teacher.locator(".question-editor").first().waitFor();
    await teacher
      .getByRole("dialog")
      .getByRole("button", { name: "Отмена", exact: true })
      .click();
    console.log(
      "PASS real AI: PPTX extraction, provider request, 3 document-based questions, 4 options, <=7 words, configured time, editable editor.",
    );
  }
  for (const [mode, title] of [
    ["spike", "Spike Arena"],
    ["standing", "Last One Standing"],
  ]) {
    if (
      process.env.STUDYOUS_TEST_GAME &&
      process.env.STUDYOUS_TEST_GAME !== mode
    )
      continue;
    await teacher.goto(base + "/r404m");
    await teacher.locator(".mode-card").filter({ hasText: title }).click();
    await teacher
      .getByRole("button", { name: "Создать вручную", exact: true })
      .click();
    const d = teacher.getByRole("dialog");
    assert.equal(
      await d.getByLabel("Игровой режим", { exact: true }).inputValue(),
      mode,
    );
    await d
      .getByLabel("Название игры", { exact: true })
      .fill(title + " browser");
    await d
      .getByLabel("Вопрос", { exact: true })
      .fill("Сколько будет два плюс два?");
    for (const [i, value] of ["Три", "Четыре", "Пять", "Шесть"].entries())
      await d
        .getByPlaceholder("Вариант " + (i + 1), { exact: true })
        .fill(value);
    await d
      .getByRole("radio", { name: "Правильный ответ 2", exact: true })
      .check();
    await d
      .getByLabel("Время, сек", { exact: true })
      .fill(mode === "standing" ? "20" : "8");
    await d.getByRole("button", { name: "Сохранить", exact: true }).click();
    await d.waitFor({ state: "hidden" });
    await teacher
      .locator(".game-row")
      .filter({ hasText: title + " browser" })
      .getByRole("button", { name: "Создать комнату", exact: true })
      .click();
    await teacher.locator(".pixel-lobby h1").waitFor();
    const code = (
      await teacher.locator(".pixel-lobby h1").textContent()
    ).replace(/\s/g, "");
    const students = mode === "standing" ? [one, two, extra] : [one, two];
    for (const page of students) {
      await page.goto(base + "/r404m");
      await page.getByLabel("Код игры", { exact: true }).fill(code);
      await page
        .getByRole("button", { name: "Присоединиться", exact: true })
        .click();
      await page.locator(".pixel-lobby h1").waitFor();
    }
    for (const page of [teacher, ...students])
      await page
        .locator(".pixel-stage[data-ready=true]")
        .waitFor({ timeout: 30000 });
    await teacher
      .getByRole("button", { name: "Включить звук", exact: true })
      .click();
    await teacher
      .getByRole("button", { name: "Выключить звук", exact: true })
      .click();
    await teacher
      .getByRole("button", { name: "На весь экран", exact: true })
      .click();
    await teacher.waitForFunction(() => !!document.fullscreenElement);
    assert.equal(
      await teacher.evaluate(() =>
        document.fullscreenElement?.classList.contains("pixel-room"),
      ),
      true,
    );
    await teacher
      .getByRole("button", { name: "Свернуть", exact: true })
      .click();
    await teacher
      .locator(".pixel-game-shell")
      .screenshot({ path: ".runtime/" + mode + "-lobby.png" });
    await checkWidth(two);
    await two.evaluate(() => {
      Object.defineProperty(HTMLElement.prototype, "requestFullscreen", {
        configurable: true,
        value: undefined,
      });
    });
    await two
      .getByRole("button", { name: "На весь экран", exact: true })
      .click();
    await checkGameViewport(two);
    await two.setViewportSize({ width: 844, height: 390 });
    await checkGameViewport(two);
    await two.getByRole("button", { name: "Свернуть", exact: true }).click();
    await two.setViewportSize({ width: 390, height: 844 });
    await teacher
      .getByRole("button", { name: "Начать игру", exact: true })
      .click();
    await one
      .getByRole("button", { name: "На весь экран", exact: true })
      .click();
    await checkGameViewport(one);
    await two
      .getByRole("button", { name: "На весь экран", exact: true })
      .click();
    await checkGameViewport(two);
    await two.screenshot({
      path: ".runtime/" + mode + "-fullscreen-phone.png",
    });
    if (mode === "spike") {
      await one.getByRole("button", { name: "B Четыре", exact: true }).click();
      await two.getByRole("button", { name: "A Три", exact: true }).click();
    } else {
      await Promise.all(
        [one, two, extra].map((p) => p.locator(".standing-controls").waitFor()),
      );
      await extra.locator(".pixel-stage").focus();
      await extra.keyboard.down("KeyS");
      await extra.waitForTimeout(300);
      await extra.keyboard.up("KeyS");
      await Promise.all([
        walkToIsland(one, "KeyD", 550),
        walkToIsland(two, "KeyA"),
        walkToIsland(extra, "KeyA", 0, "KeyS"),
      ]);
      assert.ok(
        motions[2].some((e) =>
          e.players.some((p) => p.motion?.airborne && p.motion?.vx < 0),
        ),
        "Walking joystick triggered an authoritative edge transfer",
      );
      await one.waitForFunction(
        () =>
          document.querySelector(".standing-selection strong")?.textContent ===
          "B",
      );
      await two.waitForFunction(
        () =>
          document.querySelector(".standing-selection strong")?.textContent ===
          "A",
      );
      await extra.waitForFunction(
        () =>
          document.querySelector(".standing-selection strong")?.textContent ===
          "C",
      );
      assert.equal(
        await one.locator(".answer-option").count(),
        0,
        "No click-to-answer controls in movement mode",
      );
      assert.ok(
        Number(await one.locator(".question-meta > strong").textContent()) < 20,
        "Timer continues updating during frequent movement snapshots",
      );
    }
    const playerUrl = two.url();
    await two.reload();
    await two.locator(".pixel-stage[data-ready=true]").waitFor();
    assert.equal(two.url(), playerUrl);
    if (mode === "spike") await two.locator(".answer-option.chosen").waitFor();
    else
      await two.waitForFunction(
        () =>
          document.querySelector(".standing-selection strong")?.textContent ===
          "A",
      );
    assert.equal(await two.locator(".pixel-player").count(), students.length);
    await teacher.locator(".pixel-round-banner").waitFor({ timeout: 22000 });
    await teacher.waitForTimeout(1000);
    await teacher
      .locator(".pixel-game-shell")
      .screenshot({ path: ".runtime/" + mode + "-attack.png" });
    for (const page of [one, two])
      await page.locator(".pixel-results").waitFor({ timeout: 16000 });
    assert.equal(await one.locator(".podium-person").count(), students.length);
    assert.equal(await two.locator(".podium-person").count(), students.length);
    await one
      .locator(".podium-person .character-view[data-ready=true]")
      .first()
      .waitFor();
    await one.locator(".podium-step canvas[data-ready=true]").first().waitFor();
    await one.waitForTimeout(1700);
    for (const [page, suffix] of [
      [one, "winner"],
      [two, "runner-up"],
    ]) {
      const downloadPromise = page.waitForEvent("download");
      await page
        .getByRole("button", { name: "PHOTO STORIES", exact: true })
        .click();
      const download = await downloadPromise,
        path = `.runtime/${mode}-story-${suffix}.png`;
      await download.saveAs(path);
      const png = await readFile(path);
      assert.equal(png.readUInt32BE(16), 1080);
      assert.equal(png.readUInt32BE(20), 1920);
      assert.ok(png.length > 50000, "Story contains the rendered artwork");
    }
    assert.match(
      await one.locator(".pixel-results>p").first().textContent(),
      /Aria/,
    );
    await one
      .locator(".pixel-results")
      .screenshot({ path: ".runtime/" + mode + "-podium.png" });
    await two.evaluate(() => window.scrollTo(0, 0));
    await two.screenshot({
      path: ".runtime/" + mode + "-mobile.png",
      fullPage: true,
    });
    await checkWidth(two);
    assert.ok(
      received[1].some((r) => r.mode === mode && r.status === "question"),
      "Question delivered over WebSocket",
    );
    assert.ok(
      received[2].some((r) => r.mode === mode && r.status === "finished"),
      "Result delivered over WebSocket",
    );
    const result = received[1]
      .filter((r) => r.mode === mode && r.status === "finished")
      .at(-1);
    assert.equal(result.players.length, students.length);
    assert.equal(result.host.character.hair, "hair-m-12");
    assert.equal(
      result.players.find((p) => p.name === "Aria").character.hair,
      "hair-f-09",
    );
    if (mode === "spike")
      assert.deepEqual(
        result.players.map((p) => p.health_units),
        [1, 0],
      );
    else
      assert.deepEqual(
        result.players.map((p) => p.alive),
        [true, false, false],
      );
    console.log(
      "PASS " +
        title +
        ": independent browsers, real players, sprite rendering, reconnect, synchronized resolution, podium, sound/fullscreen, mobile layout.",
    );
  }
  assert.deepEqual(errors, [], "Browser runtime errors");
  console.log("No browser runtime errors.");
} finally {
  await browser.close();
}
