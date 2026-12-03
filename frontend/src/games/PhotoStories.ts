import { renderCharacterAtlas } from "../characters/compositor";
import { ArenaRoom, ArenaPlayer } from "./types";
import { loadAwardParts } from "./awards";

function loadImage(src: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const im = new Image();
    im.onload = () => resolve(im);
    im.onerror = reject;
    im.src = src;
  });
}
export async function createPhotoStory(
  room: ArenaRoom,
  player: ArenaPlayer,
  copy: { place: string; correct: string; tagline: string },
) {
  await document.fonts.ready;
  await Promise.all([
    document.fonts.load("800 150px Inter, sans-serif", "#123"),
    document.fonts.load("700 78px Inter, sans-serif", player.name),
    document.fonts.load(
      "500 34px Inter, sans-serif",
      copy.place + copy.correct + copy.tagline,
    ),
  ]);
  const [background, atlas, awards] = await Promise.all([
    loadImage(room.mode === "standing" ? "/games/sky.png" : "/games/arena.png"),
    renderCharacterAtlas(
      player.character,
      player.rank <= 3 ? player.rank : undefined,
    ),
    loadAwardParts(),
  ]);
  const c = document.createElement("canvas");
  c.width = 1080;
  c.height = 1920;
  const g = c.getContext("2d")!;
  g.imageSmoothingEnabled = false;
  const scale = Math.max(
    c.width / background.width,
    c.height / background.height,
  );
  g.drawImage(
    background,
    (1080 - background.width * scale) / 2,
    0,
    background.width * scale,
    background.height * scale,
  );
  const shade = g.createLinearGradient(0, 0, 0, 1920);
  shade.addColorStop(0, "#102c2ce8");
  shade.addColorStop(0.4, "#102c2c22");
  shade.addColorStop(0.75, "#102c2c66");
  shade.addColorStop(1, "#102c2cf5");
  g.fillStyle = shade;
  g.fillRect(0, 0, 1080, 1920);
  g.textAlign = "center";
  g.fillStyle = "#fff7df";
  g.font = "600 38px Inter, sans-serif";
  g.fillText("STUDYOUS / R404M", 540, 150);
  g.font = "500 30px Inter, sans-serif";
  g.fillStyle = "#d7e7cd";
  g.fillText(
    room.mode === "standing"
      ? "LAST ONE STANDING"
      : room.mode === "spike"
        ? "SPIKE ARENA"
        : "CLASSIC QUIZ",
    540,
    225,
  );
  g.fillStyle = "#fff6db";
  g.font = "800 150px Inter, sans-serif";
  g.fillText("#" + player.rank, 540, 440);
  g.font = "500 34px Inter, sans-serif";
  g.fillText(copy.place, 540, 505);
  const podiumY = 1205;
  if (player.rank <= 3)
    g.drawImage(awards[player.rank - 1], 300, podiumY, 480, 270);
  g.drawImage(atlas, 7 * 128, 0, 128, 160, 260, podiumY - 660, 560, 700);
  let size = 78;
  g.font = `700 ${size}px Inter, sans-serif`;
  while (g.measureText(player.name).width > 900 && size > 26) {
    size -= 2;
    g.font = `700 ${size}px Inter, sans-serif`;
  }
  g.fillStyle = "#fff6db";
  g.fillText(player.name, 540, 1570, 940);
  g.font = "500 34px Inter, sans-serif";
  g.fillStyle = "#e2edda";
  g.fillText(
    `${player.correct_count} / ${room.question_count} · ${copy.correct}`,
    540,
    1640,
  );
  g.font = "600 32px Inter, sans-serif";
  g.fillText(copy.tagline, 540, 1790, 930);
  g.font = "500 25px Inter, sans-serif";
  g.fillStyle = "#bfcebe";
  g.fillText("PHOTO STORIES · STUDYOUS", 540, 1850);
  const blob = await new Promise<Blob>((resolve, reject) =>
    c.toBlob(
      (b) => (b ? resolve(b) : reject(Error("unknown_error"))),
      "image/png",
    ),
  );
  return { blob, canvas: c };
}
export async function downloadPhotoStory(
  room: ArenaRoom,
  player: ArenaPlayer,
  copy: Parameters<typeof createPhotoStory>[2],
) {
  const { blob } = await createPhotoStory(room, player, copy),
    url = URL.createObjectURL(blob),
    a = document.createElement("a");
  a.href = url;
  a.download = `Studyous-${player.name.replace(/[^\p{L}\p{N}_-]/gu, "_").slice(0, 40)}-${player.rank}.png`;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}
