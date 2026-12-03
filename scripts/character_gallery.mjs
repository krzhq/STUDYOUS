// Read-only visual QA for the real layered renderer; no accounts or data writes.
import { chromium } from "../frontend/node_modules/playwright/index.mjs";
import { build } from "../frontend/node_modules/esbuild/lib/main.js";
import { unlink, readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
const qaPath = fileURLToPath(
  new URL("../frontend/dist/qa-renderer.js", import.meta.url),
);
await build({
  entryPoints: [
    fileURLToPath(
      new URL("../frontend/src/characters/compositor.ts", import.meta.url),
    ),
  ],
  bundle: true,
  format: "esm",
  outfile: qaPath,
});
const browser = await chromium.launch(),
  page = await browser.newPage({ viewport: { width: 1510, height: 1050 } });
try {
  // Review candidate registrations without restarting the live backend each time.
  const manifest = await readFile(
    new URL("../backend/app/data/wardrobe.json", import.meta.url),
    "utf8",
  );
  await page.route("**/api/characters/catalog", (route) =>
    route.fulfill({ contentType: "application/json", body: manifest }),
  );
  await page.goto("http://localhost:8000");
  await page.evaluate(async () => {
    const { getCharacterCatalog, renderCharacterAtlas } =
      await import("/qa-renderer.js");
    const catalog = await getCharacterCatalog();
    document.body.replaceChildren();
    document.body.style.cssText =
      "background:#f7f7f0;padding:24px;font-family:Arial";
    const grid = document.createElement("div");
    grid.id = "gallery";
    grid.style.cssText =
      "display:grid;grid-template-columns:repeat(8,1fr);gap:14px";
    document.body.append(grid);
    for (const item of catalog.groups.hair) {
      const config = structuredClone(catalog.default);
      config.hair = item.id;
      config.body = item.recommended;
      config.colors.hair = "#695268";
      const atlas = await renderCharacterAtlas(config),
        figure = document.createElement("figure");
      figure.style.cssText =
        "margin:0;background:#fff;border:1px solid #ddd;padding:8px;text-align:center";
      const canvas = document.createElement("canvas");
      canvas.width = 128;
      canvas.height = 160;
      canvas.style.cssText =
        "width:128px;height:160px;image-rendering:pixelated";
      canvas.getContext("2d").drawImage(atlas, 0, 0, 128, 160, 0, 0, 128, 160);
      const name = document.createElement("figcaption");
      name.textContent = item.id + " · " + item.name.en;
      name.style.cssText = "font-size:11px;max-width:140px";
      figure.append(canvas, name);
      grid.append(figure);
    }
  });
  await page
    .locator("#gallery")
    .screenshot({ path: ".runtime/all-hairstyles.png" });
  await page.evaluate(async () => {
    const { getCharacterCatalog, renderCharacterAtlas } =
        await import("/qa-renderer.js"),
      catalog = await getCharacterCatalog(),
      grid = document.querySelector("#gallery");
    grid.replaceChildren();
    grid.style.gridTemplateColumns = "repeat(10,1fr)";
    for (const [i, top] of ["top-04", "top-14", "top-08"].entries()) {
      const config = structuredClone(catalog.default);
      config.top = top;
      config.hair = ["hair-m-12", "hair-f-06", "hair-m-02"][i];
      config.glasses = "glasses-00";
      config.hat = i === 2 ? "hat-02" : null;
      const atlas = await renderCharacterAtlas(config);
      for (let frame = 0; frame < 10; frame++) {
        const box = document.createElement("div"),
          canvas = document.createElement("canvas");
        canvas.width = 128;
        canvas.height = 160;
        canvas.style.imageRendering = "pixelated";
        canvas
          .getContext("2d")
          .drawImage(atlas, frame * 128, 0, 128, 160, 0, 0, 128, 160);
        const label = document.createElement("p");
        label.style.fontSize = "12px";
        label.textContent = top + " · " + frame;
        box.append(canvas, label);
        grid.append(box);
      }
    }
  });
  await page
    .locator("#gallery")
    .screenshot({ path: ".runtime/character-poses.png" });
  for (const slot of ["mouth", "hat", "accessory", "bottom", "top"]) {
    await page.evaluate(async (slot) => {
      const { getCharacterCatalog, renderCharacterAtlas } =
        await import("/qa-renderer.js");
      const catalog = await getCharacterCatalog(),
        grid = document.querySelector("#gallery");
      grid.replaceChildren();
      grid.style.gridTemplateColumns = "repeat(8,1fr)";
      for (const body of ["masculine", "feminine"])
        for (const part of catalog.groups[slot]) {
          const config = {
            ...structuredClone(catalog.default),
            ...catalog.presets[body],
            [slot]: part.id,
          };
          const atlas = await renderCharacterAtlas(config),
            box = document.createElement("div"),
            canvas = document.createElement("canvas");
          canvas.width = 128;
          canvas.height = 160;
          canvas.style.cssText =
            "width:160px;height:200px;image-rendering:pixelated";
          canvas
            .getContext("2d")
            .drawImage(atlas, 0, 0, 128, 160, 0, 0, 128, 160);
          const label = document.createElement("p");
          label.textContent = body + " / " + part.id;
          label.style.fontSize = "11px";
          box.append(canvas, label);
          grid.append(box);
        }
    }, slot);
    await page
      .locator("#gallery")
      .screenshot({ path: `.runtime/fit-${slot}.png` });
  }
  await page.evaluate(async () => {
    const { getCharacterCatalog, renderCharacterAtlas } =
      await import("/qa-renderer.js");
    const catalog = await getCharacterCatalog(),
      grid = document.querySelector("#gallery");
    grid.replaceChildren();
    grid.style.gridTemplateColumns = "repeat(9,1fr)";
    for (const hair of [
      "hair-m-02",
      "hair-m-06",
      "hair-m-12",
      "hair-f-00",
      "hair-f-06",
      "hair-f-13",
    ]) {
      const body = hair.startsWith("hair-m") ? "masculine" : "feminine";
      for (const item of [...catalog.groups.hat, catalog.groups.accessory[4]]) {
        const config = {
          ...structuredClone(catalog.default),
          ...catalog.presets[body],
          hair,
          ...(item.id.startsWith("hat")
            ? { hat: item.id }
            : { accessory: item.id }),
        };
        const atlas = await renderCharacterAtlas(config),
          box = document.createElement("div"),
          c = document.createElement("canvas");
        c.width = 128;
        c.height = 160;
        c.style.imageRendering = "pixelated";
        c.getContext("2d").drawImage(atlas, 0, 0, 128, 160, 0, 0, 128, 160);
        const label = document.createElement("p");
        label.style.fontSize = "10px";
        label.textContent = hair + " / " + item.id;
        box.append(c, label);
        grid.append(box);
      }
    }
  });
  await page
    .locator("#gallery")
    .screenshot({ path: ".runtime/fit-combinations.png" });
  await page.evaluate(async () => {
    const { getCharacterCatalog, renderCharacterAtlas } =
      await import("/qa-renderer.js");
    const catalog = await getCharacterCatalog(),
      grid = document.querySelector("#gallery");
    grid.replaceChildren();
    grid.style.gridTemplateColumns = "repeat(4,1fr)";
    for (const hair of catalog.groups.hair.filter(
      (p) => p.recommended === "masculine",
    )) {
      const config = {
        ...structuredClone(catalog.default),
        hair: hair.id,
        top: "top-03",
        hat: "hat-00",
        glasses: "glasses-00",
        eyes: "eyes-m-04",
      };
      Object.assign(config.colors, {
        skin: "#AD7557",
        hair: "#7776A0",
        top: "#B88B9A",
        bottom: "#754B3B",
        hat: "#677D6B",
      });
      const atlas = await renderCharacterAtlas(config),
        box = document.createElement("div"),
        c = document.createElement("canvas");
      c.width = 128;
      c.height = 160;
      c.style.cssText = "width:256px;height:320px;image-rendering:pixelated";
      c.getContext("2d").drawImage(atlas, 0, 0, 128, 160, 0, 0, 128, 160);
      const p = document.createElement("p");
      p.textContent = hair.id;
      box.append(c, p);
      grid.append(box);
    }
  });
  await page
    .locator("#gallery")
    .screenshot({ path: ".runtime/reported-outfit.png" });
  await page
    .locator("#gallery canvas")
    .nth(1)
    .screenshot({ path: ".runtime/reported-outfit-fixed.png" });
  await page.evaluate(async () => {
    const { getCharacterCatalog, renderCharacterAtlas } =
      await import("/qa-renderer.js");
    const catalog = await getCharacterCatalog(),
      grid = document.querySelector("#gallery");
    grid.replaceChildren();
    grid.style.gridTemplateColumns = "repeat(6,1fr)";
    for (const body of ["masculine", "feminine"])
      for (const top of ["top-00", "top-04", "top-14"])
        for (let award = 1; award <= 3; award++) {
          const config = {
            ...structuredClone(catalog.default),
            ...catalog.presets[body],
            top,
          };
          const atlas = await renderCharacterAtlas(config, award),
            box = document.createElement("div"),
            c = document.createElement("canvas");
          c.width = 128;
          c.height = 160;
          c.style.imageRendering = "pixelated";
          c.getContext("2d").drawImage(
            atlas,
            7 * 128,
            0,
            128,
            160,
            0,
            0,
            128,
            160,
          );
          const label = document.createElement("p");
          label.style.fontSize = "11px";
          label.textContent = body + " / " + top + " / #" + award;
          box.append(c, label);
          grid.append(box);
        }
  });
  await page
    .locator("#gallery")
    .screenshot({ path: ".runtime/award-poses.png" });
  const checked = await page.evaluate(async () => {
    const { getCharacterCatalog, renderCharacterAtlas } =
      await import("/qa-renderer.js");
    const catalog = await getCharacterCatalog();
    let checks = 0;
    const sample = (atlas, frame) => {
      const c = document.createElement("canvas");
      c.width = 32;
      c.height = 9;
      const g = c.getContext("2d");
      g.drawImage(atlas, frame * 128 + 48, 56, 32, 9, 0, 0, 32, 9);
      return g.getImageData(0, 0, 32, 9).data;
    };
    for (const body of ["masculine", "feminine"]) {
      const base = {
        ...structuredClone(catalog.default),
        ...catalog.presets[body],
      };
      const baseline = await renderCharacterAtlas(base);
      // Regression for the reported pink-shirt outfit: changing skin must not
      // change pixels outside the collar, bare short sleeves, or cuff hands.
      for (const top of catalog.groups.top) {
        const a = await renderCharacterAtlas({
          ...base,
          top: top.id,
          colors: { ...base.colors, skin: "#F8DFC6" },
        });
        const b = await renderCharacterAtlas({
          ...base,
          top: top.id,
          colors: { ...base.colors, skin: "#452D26" },
        });
        const pixels = (atlas, frame) => {
          const c = document.createElement("canvas");
          c.width = 128;
          c.height = 160;
          const g = c.getContext("2d");
          g.drawImage(atlas, frame * 128, 0, 128, 160, 0, 0, 128, 160);
          return g.getImageData(0, 0, 128, 160).data;
        };
        for (let frame = 0; frame < 4; frame++) {
          const before = pixels(a, frame),
            after = pixels(b, frame);
          if (top.id === "top-04" || top.id === "top-05") {
            let visibleSkin = 0;
            for (let y = 82; y < 93; y++)
              for (let x = 55; x < 73; x++) {
                const offset = (y * 128 + x) * 4;
                if (
                  before[offset] !== after[offset] ||
                  before[offset + 1] !== after[offset + 1]
                )
                  visibleSkin++;
              }
            if (visibleSkin < 8)
              throw Error(
                `Missing body inside hoodie neckline: ${body}/${top.id}/frame-${frame}`,
              );
          }
          for (let y = 84; y < 121; y++)
            for (let x = 15; x < 113; x++) {
              const [neckX, neckY, neckW, neckH] = top.neckline ?? [
                55, 80, 18, 20,
              ];
              if (
                x >= neckX &&
                x < neckX + neckW &&
                y >= neckY - 1 &&
                y <= neckY + neckH + 1
              )
                continue;
              if (top.sleeves === "short" && y >= 100 && (x < 42 || x >= 86))
                continue;
              const offset = (y * 128 + x) * 4;
              for (let channel = 0; channel < 4; channel++)
                if (before[offset + channel] !== after[offset + channel])
                  throw Error(
                    `Skin outside clothing: ${body}/${top.id}/frame-${frame} at ${x},${y}`,
                  );
            }
          checks++;
        }
      }
      const bareHead = await renderCharacterAtlas({ ...base, hair: "" });
      const bagAtlas = await renderCharacterAtlas({
        ...base,
        accessory: "accessory-07",
      });
      {
        const c = document.createElement("canvas");
        c.width = 128;
        c.height = 160;
        const g = c.getContext("2d");
        g.drawImage(baseline, 0, 0, 128, 160, 0, 0, 128, 160);
        const before = g.getImageData(42, 90, 44, 46).data;
        g.clearRect(0, 0, 128, 160);
        g.drawImage(bagAtlas, 0, 0, 128, 160, 0, 0, 128, 160);
        const after = g.getImageData(42, 90, 44, 46).data;
        let covered = 0;
        for (let i = 0; i < before.length; i += 4)
          if (
            before[i] !== after[i] ||
            before[i + 1] !== after[i + 1] ||
            before[i + 2] !== after[i + 2]
          )
            covered++;
        if (covered > 44 * 46 * 0.45)
          throw Error(`Crossbody bag obscures the torso: ${body}`);
        checks++;
      }
      for (const hair of catalog.groups.hair.filter((p) => p.scalpFit)) {
        const atlas = await renderCharacterAtlas({ ...base, hair: hair.id });
        for (let frame = 0; frame < 4; frame++) {
          const c = document.createElement("canvas");
          c.width = 128;
          c.height = 160;
          const g = c.getContext("2d");
          g.drawImage(atlas, frame * 128, 0, 128, 160, 0, 0, 128, 160);
          const actual = g.getImageData(0, 0, 128, 160).data;
          g.clearRect(0, 0, 128, 160);
          g.drawImage(bareHead, frame * 128, 0, 128, 160, 0, 0, 128, 160);
          const expected = g.getImageData(0, 0, 128, 160).data;
          for (let y = 75; y < 98; y++)
            for (let x = 0; x < 128; x++) {
              if (x >= 48 && x <= 80) continue;
              const offset = (y * 128 + x) * 4;
              for (let channel = 0; channel < 4; channel++)
                if (actual[offset + channel] !== expected[offset + channel])
                  throw Error(
                    `Detached short-hair tail: ${body}/${hair.id}/frame-${frame} at ${x},${y}`,
                  );
            }
          checks++;
        }
      }
      for (const slot of ["hat", "accessory"])
        for (const part of catalog.groups[slot]) {
          const atlas = await renderCharacterAtlas({
            ...base,
            [slot]: part.id,
          });
          for (let frame = 0; frame < 10; frame++) {
            const expected = sample(baseline, frame),
              actual = sample(atlas, frame);
            if (!actual.every((v, i) => v === expected[i]))
              throw Error(`Face occlusion: ${body}/${part.id}/frame-${frame}`);
            checks++;
          }
        }
      for (const part of catalog.groups.bottom.filter(
        (p) => p.kind === "trousers",
      )) {
        const atlas = await renderCharacterAtlas({ ...base, bottom: part.id });
        for (let frame = 0; frame < 4; frame++) {
          const c = document.createElement("canvas");
          c.width = 44;
          c.height = 30;
          const g = c.getContext("2d");
          g.drawImage(atlas, frame * 128 + 42, 128, 44, 30, 0, 0, 44, 30);
          const pixels = g.getImageData(0, 0, 44, 30).data;
          for (let i = 0; i < pixels.length; i += 4)
            if (
              pixels[i + 3] > 200 &&
              pixels[i] > 60 &&
              pixels[i + 1] > 35 &&
              pixels[i] > pixels[i + 1] * 1.08 &&
              pixels[i + 1] > pixels[i + 2] * 1.08
            )
              throw Error(
                `Exposed skin under trousers: ${body}/${part.id}/frame-${frame} at ${42 + ((i / 4) % 44)},${128 + Math.floor(i / 4 / 44)} rgb=${pixels.slice(i, i + 3)}`,
              );
          checks++;
        }
      }
    }
    return checks;
  });
  console.log(
    `PASS ${checked} rendered checks: clear eyes, covered legs/torso/shoulders, no detached short-hair tails.`,
  );
  console.log(
    "Layered renderer gallery saved: all 32 hair models and 30 rig/garment combinations.",
  );
} finally {
  await browser.close();
  await unlink(qaPath).catch(() => {});
}
