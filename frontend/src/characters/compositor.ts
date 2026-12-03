import {
  CharacterConfig,
  CharacterCatalog,
  WardrobePart,
  PartSlot,
  ColorSlot,
  FRAME_WIDTH as W,
  FRAME_HEIGHT as H,
  FRAME_COUNT,
} from "./types";
import { loadAwardParts } from "../games/awards";
import { apiUrl } from "../endpoints";

let catalogPromise: Promise<CharacterCatalog> | undefined,
  assetsPromise: Promise<Assets> | undefined;
type Assets = {
  catalog: CharacterCatalog;
  images: Record<string, HTMLImageElement>;
};
const sourceCache = new Map<string, HTMLCanvasElement>(),
  layerCache = new Map<string, HTMLCanvasElement>(),
  atlasCache = new Map<string, Promise<HTMLCanvasElement>>();
const canvas = (w = W, h = H) => {
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  return c;
};
function ctx(c: HTMLCanvasElement) {
  const g = c.getContext("2d", { willReadFrequently: true })!;
  g.imageSmoothingEnabled = false;
  return g;
}
function boundedSet<T>(
  cache: Map<string, T>,
  key: string,
  value: T,
  limit: number,
) {
  if (cache.size >= limit) {
    const first = cache.keys().next().value;
    if (first) cache.delete(first);
  }
  cache.set(key, value);
}
export function getCharacterCatalog() {
  catalogPromise ??= fetch(apiUrl("/characters/catalog"))
    .then((r) => {
      if (!r.ok) throw Error("character_catalog_unavailable");
      return r.json();
    })
    .catch((e) => {
      catalogPromise = undefined;
      throw e;
    });
  return catalogPromise;
}
export function loadCharacterAssets(): Promise<Assets> {
  assetsPromise ??= getCharacterCatalog()
    .then(async (catalog) => {
      const entries = await Promise.all(
        Object.entries(catalog.atlases).map(
          ([key, definition]) =>
            new Promise<[string, HTMLImageElement]>((resolve, reject) => {
              const image = new Image();
              image.onload = () => resolve([key, image]);
              image.onerror = () =>
                reject(Error("character_assets_unavailable"));
              image.src = definition.url;
            }),
        ),
      );
      return { catalog, images: Object.fromEntries(entries) };
    })
    .catch((e) => {
      assetsPromise = undefined;
      throw e;
    });
  return assetsPromise;
}
export function characterKey(character: CharacterConfig) {
  return JSON.stringify(character);
}
function partSource(assets: Assets, part: WardrobePart) {
  const key = part.atlas + ":" + part.index;
  if (sourceCache.has(key)) return sourceCache.get(key)!;
  const image = assets.images[part.atlas],
    definition = assets.catalog.atlases[part.atlas];
  const column = part.index % definition.columns,
    row = Math.floor(part.index / definition.columns);
  const x = Math.round((column * image.naturalWidth) / definition.columns),
    y = Math.round((row * image.naturalHeight) / definition.rows);
  const width =
      Math.round(((column + 1) * image.naturalWidth) / definition.columns) - x,
    height =
      Math.round(((row + 1) * image.naturalHeight) / definition.rows) - y;
  const source = canvas(width, height),
    g = ctx(source);
  g.drawImage(image, x, y, width, height, 0, 0, width, height);
  // Atlas exports contain faint matte/dust pixels outside the painted parts.
  const clean = g.getImageData(0, 0, width, height);
  for (let i = 3; i < clean.data.length; i += 4)
    if (clean.data[i] < 100) clean.data[i] = 0;
  g.putImageData(clean, 0, 0);
  let result = source;
  if (part.trim) {
    const pixels = g.getImageData(0, 0, width, height).data;
    let minX = width,
      minY = height,
      maxX = -1,
      maxY = -1;
    for (let py = 0; py < height; py++)
      for (let px = 0; px < width; px++) {
        if (pixels[(py * width + px) * 4 + 3] > 100) {
          minX = Math.min(minX, px);
          minY = Math.min(minY, py);
          maxX = Math.max(maxX, px);
          maxY = Math.max(maxY, py);
        }
      }
    if (maxX >= minX) {
      result = canvas(maxX - minX + 1, maxY - minY + 1);
      ctx(result).drawImage(
        source,
        minX,
        minY,
        result.width,
        result.height,
        0,
        0,
        result.width,
        result.height,
      );
    }
  }
  sourceCache.set(key, result);
  return result;
}
function rgb(hex: string) {
  return [1, 3, 5].map((index) => parseInt(hex.slice(index, index + 2), 16));
}
function dyePixel(
  pixels: Uint8ClampedArray,
  i: number,
  color: number[],
  lum: number,
) {
  const shade = lum / 180;
  for (let c = 0; c < 3; c++)
    pixels[i + c] =
      shade <= 1
        ? color[c] * shade
        : color[c] + (255 - color[c]) * Math.min(0.8, (lum - 180) / 100);
}
function tinted(
  assets: Assets,
  part: WardrobePart,
  color: string,
  accent: string,
) {
  const key = part.id + ":" + part.rect.join(",") + ":" + color + ":" + accent;
  if (layerCache.has(key)) return layerCache.get(key)!;
  const c = canvas(),
    g = ctx(c),
    [x, y, width, height] = part.rect;
  const source = partSource(assets, part);
  if (part.hairFit) {
    // Register the face opening, not the sprite-cell border. Each painted style
    // has a different crown and parting; all share the same temple/eye anchors.
    const [left, right, eye, crown, crownY] = part.hairFit;
    const upperScale = (54 - crownY) / (eye - crown);
    const sx = [0, left, right, 100],
      tx = [8, 42, 86, 120];
    const sy = [0, eye, 100],
      ty = [crownY - crown * upperScale, 54, 54 + (100 - eye) * 1.1];
    for (let row = 0; row < 2; row++)
      for (let col = 0; col < 3; col++)
        g.drawImage(
          source,
          (sx[col] * source.width) / 100,
          (sy[row] * source.height) / 100,
          ((sx[col + 1] - sx[col]) * source.width) / 100,
          ((sy[row + 1] - sy[row]) * source.height) / 100,
          Math.round(tx[col]),
          Math.round(ty[row]),
          Math.round(tx[col + 1] - tx[col]),
          Math.round(ty[row + 1] - ty[row]),
        );
  } else if (part.pieces) {
    for (const piece of part.pieces) {
      const [px, py, pw, ph] = piece.source;
      g.save();
      if (piece.clip) {
        const [x, y, width, height] = piece.rect;
        g.beginPath();
        piece.clip.forEach(([cx, cy], index) => {
          if (index === 0) g.moveTo(x + cx * width, y + cy * height);
          else g.lineTo(x + cx * width, y + cy * height);
        });
        g.closePath();
        g.clip();
      }
      g.drawImage(
        source,
        px * source.width,
        py * source.height,
        pw * source.width,
        ph * source.height,
        ...piece.rect,
      );
      g.restore();
    }
  } else g.drawImage(source, x, y, width, height);
  if (part.neckCutout) {
    // Some painted hood interiors are opaque. Open only the neck aperture,
    // preserving the surrounding hood, collar seam and drawstrings.
    g.save();
    g.globalCompositeOperation = "destination-out";
    g.beginPath();
    part.neckCutout.forEach(([px, py], index) => {
      const point: [number, number] = [x + px * width, y + py * height];
      if (index === 0) g.moveTo(...point);
      else g.lineTo(...point);
    });
    g.closePath();
    g.fill();
    g.restore();
  }
  const data = g.getImageData(0, 0, W, H),
    pixels = data.data,
    target = rgb(color),
    detail = rgb(accent);
  for (let i = 0; i < pixels.length; i += 4) {
    if (!pixels[i + 3]) continue;
    const r = pixels[i],
      green = pixels[i + 1],
      b = pixels[i + 2],
      lum = r * 0.299 + green * 0.587 + b * 0.114;
    const chroma = Math.max(r, green, b) - Math.min(r, green, b),
      greenMask = green > r * 1.18 && green > b * 1.1 && chroma > 20;
    if (part.dye === "iris") {
      if (greenMask) dyePixel(pixels, i, target, Math.max(110, lum));
      continue;
    }
    if (part.atlas === "bodies" && chroma > 25) continue;
    dyePixel(pixels, i, greenMask ? detail : target, lum);
  }
  // Remove isolated raster dust while retaining the painted garment, seams and highlights.
  if (["tops", "bottoms", "shoes"].includes(part.atlas)) {
    const seen = new Uint8Array(W * H);
    for (let pixel = 0; pixel < W * H; pixel++) {
      if (seen[pixel] || pixels[pixel * 4 + 3] < 80) continue;
      const stack = [pixel],
        component: number[] = [];
      seen[pixel] = 1;
      while (stack.length) {
        const current = stack.pop()!;
        component.push(current);
        const px = current % W,
          py = Math.floor(current / W);
        for (let dy = -1; dy <= 1; dy++)
          for (let dx = -1; dx <= 1; dx++) {
            const x = px + dx,
              y = py + dy;
            if (x < 0 || x >= W || y < 0 || y >= H) continue;
            const next = y * W + x;
            if (!seen[next] && pixels[next * 4 + 3] >= 80) {
              seen[next] = 1;
              stack.push(next);
            }
          }
      }
      if (component.length < 6)
        for (const p of component) pixels[p * 4 + 3] = 0;
    }
  }
  g.putImageData(data, 0, 0);
  boundedSet(layerCache, key, c, 180);
  return c;
}
function layer(assets: Assets, config: CharacterConfig, slot: PartSlot) {
  const selected = config[slot];
  if (!selected) return null;
  const part = assets.catalog.groups[slot].find((p) => p.id === selected);
  if (!part) return null;
  const colorSlot: ColorSlot =
    slot === "body"
      ? "skin"
      : slot === "brows"
        ? "hair"
        : slot === "mouth"
          ? "hair"
          : slot;
  let fitted = part;
  if (config.body === "masculine" && (slot === "top" || slot === "bottom")) {
    const [x, y, width, height] = part.rect;
    fitted = {
      ...part,
      rect: [
        Math.round(64 - (64 - x) * 1.15),
        slot === "top" ? y - 3 : y + 1,
        Math.round(width * 1.15),
        Math.round(height * (slot === "top" ? 1.1 : 1.04)),
      ],
    };
  }
  return tinted(
    assets,
    fitted,
    slot === "mouth" ? "#6C4042" : config.colors[colorSlot],
    config.colors.accent,
  );
}
function drawRegion(
  g: CanvasRenderingContext2D,
  image: HTMLCanvasElement | null,
  rect: [number, number, number, number],
  pivot?: [number, number],
  angle = 0,
  dy = 0,
) {
  if (!image) return;
  g.save();
  if (pivot) {
    g.translate(pivot[0], pivot[1] + dy);
    g.rotate((angle * Math.PI) / 180);
    g.translate(-pivot[0], -pivot[1]);
  } else g.translate(0, dy);
  g.beginPath();
  g.rect(...rect);
  g.clip();
  g.drawImage(image, 0, 0);
  g.restore();
}
function compose(
  assets: Assets,
  config: CharacterConfig,
  frame: number,
  destination: HTMLCanvasElement,
  dx = 0,
  trophy?: HTMLCanvasElement,
) {
  const target = ctx(destination);
  target.save();
  target.translate(dx, 0);
  const layers = Object.fromEntries(
    (Object.keys(assets.catalog.groups) as PartSlot[]).map((slot) => [
      slot,
      layer(assets, config, slot),
    ]),
  ) as Record<PartSlot, HTMLCanvasElement | null>;
  const bob = frame === 1 ? -1 : frame === 3 ? 1 : 0,
    headBob = frame === 1 ? -1 : 0;
  target.translate(0, bob);
  if (frame === 4) {
    target.translate(64, 110);
    target.rotate((-5 * Math.PI) / 180);
    target.translate(-64, -110);
  }
  const headAngle = 0;
  const armAngle =
    frame === 7
      ? trophy
        ? 145
        : 100
      : frame === 6
        ? 60
        : frame === 8
          ? 110
          : frame === 5
            ? 65
            : frame === 9
              ? 110
              : frame === 4
                ? 12
                : 0;
  const legAngle = frame === 6 ? 16 : frame === 8 ? 24 : frame === 7 ? 4 : 0;
  // Keep the whole head assembly on one neck anchor; skin stays inside the hair silhouette.
  const head = (draw: () => void) => {
    target.save();
    target.translate(64, 82);
    target.scale(0.9, 0.9);
    target.translate(-64, -82);
    draw();
    target.restore();
  };
  const hatPart = assets.catalog.groups.hat.find((p) => p.id === config.hat);
  const hairPart = assets.catalog.groups.hair.find((p) => p.id === config.hair);
  const topPart = assets.catalog.groups.top.find((p) => p.id === config.top);
  const hairline = hatPart?.hairline || 0;
  const drawHair = (front: boolean) => {
    target.save();
    target.beginPath();
    target.rect(0, hairline + headBob, W, H - hairline);
    target.clip();
    if (hairPart?.scalpFit) {
      // Short hair wraps the scalp. Its source-cell tails must not become a
      // detached U-shaped outline behind the jaw or shoulders.
      target.beginPath();
      target.rect(0, headBob, W, 54);
      target.moveTo(95, 49 + headBob);
      target.ellipse(64, 49 + headBob, 31, 23, 0, 0, Math.PI * 2);
      target.rect(48, 64 + headBob, 32, 30);
      target.clip();
    }
    if (front) {
      drawRegion(target, layers.hair, [0, 0, W, 58], undefined, 0, headBob);
      drawRegion(target, layers.hair, [0, 58, 37, 70], undefined, 0, headBob);
      drawRegion(target, layers.hair, [91, 58, 37, 70], undefined, 0, headBob);
    } else drawRegion(target, layers.hair, [0, 0, W, H], undefined, 0, headBob);
    target.restore();
  };
  // Rear brims and the headphone band pass behind the head and hair.
  head(() => {
    drawRegion(target, layers.hat, [0, 0, W, H], undefined, 0, headBob);
    if (config.accessory === "accessory-04")
      drawRegion(
        target,
        layers.accessory,
        [0, 0, W, 47],
        undefined,
        0,
        headBob,
      );
  });
  // Long hair is painted behind the body. The fringe is drawn after the face.
  head(() => drawHair(false));
  head(() => {
    target.save();
    // The body atlas includes a bald cranium. Only expose the face opening;
    // otherwise its upper corners poke through short or side-parted hair.
    target.beginPath();
    target.ellipse(64, 56, 27, 25, 0, 0, Math.PI * 2);
    target.clip();
    target.translate(64, 0);
    target.scale(0.86, 1);
    target.translate(-64, 0);
    drawRegion(
      target,
      layers.body,
      [0, 26, W, 56],
      [64, 80],
      headAngle,
      headBob,
    );
    target.restore();
  });
  // Only the neck and collar opening are exposed. The old torso silhouette
  // protruded beyond fitted shirts at the shoulders, armpits and waist.
  drawRegion(target, layers.body, topPart?.neckline ?? [55, 80, 18, 20]);
  const bottomPart = assets.catalog.groups.bottom.find(
    (p) => p.id === config.bottom,
  );
  // Covered legs are not a second silhouette beneath narrow/flared trousers.
  if (bottomPart?.kind !== "trousers")
    for (const side of [0, 1]) {
      const region: [number, number, number, number] =
          side === 0 ? [20, 124, 44, 36] : [64, 124, 44, 36],
        pivot: [number, number] = side === 0 ? [52, 123] : [76, 123];
      drawRegion(
        target,
        layers.body,
        region,
        pivot,
        (side === 0 ? 1 : -1) * legAngle,
        frame === 6 ? -5 : 0,
      );
    }
  if (bottomPart?.kind === "skirt")
    drawRegion(target, layers.bottom, [0, 116, W, 44]);
  else
    for (const side of [0, 1])
      drawRegion(
        target,
        layers.bottom,
        side === 0 ? [20, 116, 44, 44] : [64, 116, 44, 44],
        side === 0 ? [52, 123] : [76, 123],
        (side === 0 ? 1 : -1) * legAngle,
        frame === 6 ? -5 : 0,
      );
  for (const side of [0, 1])
    drawRegion(
      target,
      layers.shoes,
      side === 0 ? [20, 138, 44, 22] : [64, 138, 44, 22],
      side === 0 ? [52, 123] : [76, 123],
      (side === 0 ? 1 : -1) * legAngle,
      frame === 6 ? -5 : 0,
    );
  drawRegion(target, layers.top, [42, 78, 44, 82]);
  if (
    assets.catalog.groups.top.find((p) => p.id === config.top)?.kind === "dress"
  )
    drawRegion(target, layers.top, [0, 129, W, 31]);
  // A crossbody bag sits against the torso; the arm passes in front of it.
  if (config.accessory === "accessory-07")
    drawRegion(target, layers.accessory, [0, 0, W, H]);
  const drawArms = () => {
    for (const side of [0, 1]) {
      const region: [number, number, number, number] =
          side === 0
            ? [15, 80, 27, config.top === "top-15" ? 70 : 50]
            : [86, 80, 27, config.top === "top-15" ? 70 : 50],
        pivot: [number, number] = side === 0 ? [41, 85] : [87, 85],
        angle = (side === 0 ? 1 : -1) * armAngle;
      target.save();
      target.translate(...pivot);
      target.rotate((angle * Math.PI) / 180);
      // Keep the entire wrist and cuff inside the shared game sprite frame.
      const reach = Math.abs(angle) >= 45 ? 0.84 : 1;
      target.scale(reach, reach);
      target.translate(-pivot[0], -pivot[1]);
      if (topPart?.sleeves === "short") {
        // Bare forearms begin below the short sleeve, never at the shoulder.
        drawRegion(
          target,
          layers.body,
          side === 0 ? [15, 101, 27, 24] : [86, 101, 27, 24],
        );
      } else if (layers.body) {
        // Move the painted hand to the garment cuff, then rotate the complete
        // hand/sleeve assembly around the same shoulder anchor.
        target.drawImage(
          layers.body,
          side === 0 ? 26 : 88,
          110,
          14,
          12,
          side === 0 ? 31 : 88,
          topPart?.handY ?? 125,
          9,
          8,
        );
      }
      drawRegion(target, layers.top, region);
      target.restore();
    }
  };
  if (armAngle < 90) drawArms();
  head(() => {
    target.save();
    target.translate(0, headBob);
    if (frame === 2) {
      target.translate(0, 55);
      target.scale(1, 0.12);
      target.translate(0, -55);
    }
    if (layers.eyes) target.drawImage(layers.eyes, 0, 0);
    target.restore();
    drawRegion(target, layers.brows, [0, 0, W, H], undefined, 0, headBob);
    drawRegion(target, layers.mouth, [0, 0, W, H], undefined, 0, headBob);
    drawHair(true);
    drawRegion(target, layers.glasses, [0, 0, W, H], undefined, 0, headBob);
    // The front crown ends at the forehead. Low side brims remain behind it.
    drawRegion(target, layers.hat, [0, 0, W, 42], undefined, 0, headBob);
  });
  if (
    ["accessory-04", "accessory-05", "accessory-06"].includes(
      config.accessory || "",
    )
  )
    head(() =>
      drawRegion(
        target,
        layers.accessory,
        config.accessory === "accessory-04" ? [0, 47, W, H - 47] : [0, 0, W, H],
        undefined,
        0,
        headBob,
      ),
    );
  else if (config.accessory !== "accessory-07")
    drawRegion(target, layers.accessory, [0, 0, W, H]);
  if (armAngle >= 90) drawArms();
  if (trophy && frame === 7)
    target.drawImage(
      trophy,
      topPart?.sleeves === "short" ? 22 : 12,
      topPart?.sleeves === "short" ? 31 : 24,
      23,
      31,
    );
  if ((frame === 5 || frame === 9) && assets.catalog.atlases.equipment) {
    const part: WardrobePart = {
      id: frame === 5 ? "combat-shield" : "combat-sword",
      name: { ru: "", en: "", kz: "" },
      atlas: "equipment",
      index: frame === 5 ? 0 : 1,
      rect: frame === 5 ? [83, 81, 37, 43] : [91, 51, 26, 67],
      trim: true,
    };
    target.drawImage(
      tinted(assets, part, "#BCCBC7", config.colors.accent),
      0,
      0,
    );
  }
  target.restore();
}
export function renderCharacterAtlas(
  config: CharacterConfig,
  award?: number,
): Promise<HTMLCanvasElement> {
  const key = characterKey(config) + ":" + (award || 0);
  const cached = atlasCache.get(key);
  if (cached) return cached;
  const promise = Promise.all([
    loadCharacterAssets(),
    award ? loadAwardParts() : Promise.resolve(undefined),
  ])
    .then(([assets, awards]) => {
      const sheet = canvas(W * FRAME_COUNT, H);
      for (let frame = 0; frame < FRAME_COUNT; frame++)
        compose(
          assets,
          config,
          frame,
          sheet,
          frame * W,
          awards?.[2 + Math.min(3, Math.max(1, award || 1))],
        );
      return sheet;
    })
    .catch((e) => {
      atlasCache.delete(key);
      throw e;
    });
  boundedSet(atlasCache, key, promise, 32);
  return promise;
}
export async function drawPartThumbnail(
  part: WardrobePart,
  color: string,
  accent: string,
  target: HTMLCanvasElement,
) {
  const assets = await loadCharacterAssets(),
    image = tinted(assets, part, color, accent),
    g = ctx(target);
  g.clearRect(0, 0, target.width, target.height);
  const [x, y, w, h] = part.rect,
    margin = 12,
    ratio = Math.min(
      (target.width - margin * 2) / w,
      (target.height - margin * 2) / h,
    );
  g.drawImage(
    image,
    x,
    y,
    w,
    h,
    (target.width - w * ratio) / 2,
    (target.height - h * ratio) / 2,
    w * ratio,
    h * ratio,
  );
}
