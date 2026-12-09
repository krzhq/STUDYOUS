import { useEffect, useRef, useState } from "react";
import Phaser from "phaser";
import { ArenaRoom, ArenaPlayer, serverTime } from "./types";
import { GameAudio } from "./audio";
import { useI18n } from "../i18n";
import { renderCharacterAtlas } from "../characters/compositor";
import { sendGameInput } from "../api";
import {
  CharacterConfig,
  FRAME_WIDTH,
  FRAME_HEIGHT,
  FRAME_COUNT,
} from "../characters/types";

type Actor = {
  root: Phaser.GameObjects.Container;
  sprite: Phaser.GameObjects.Sprite;
  label: Phaser.GameObjects.Text;
  bar: Phaser.GameObjects.Graphics;
  hp: Phaser.GameObjects.Text;
  shadow: Phaser.GameObjects.Ellipse;
  guard: Phaser.GameObjects.Graphics;
  skin: number;
  choice: number | null;
  wasAlive: boolean;
  lift?: number;
  jumping?: boolean;
  falling?: boolean;
};
const W = 960,
  H = 600;
export default function PixelStage({
  room,
  ownId,
  audio,
  label,
  onReady,
}: {
  room: ArenaRoom;
  ownId: string;
  audio: GameAudio;
  label: string;
  onReady?: () => void;
}) {
  const { t } = useI18n();
  const parent = useRef<HTMLDivElement>(null),
    latest = useRef(room),
    scene = useRef<BattleScene | null>(null),
    [failure, setFailure] = useState(false),
    [loaded, setLoaded] = useState(false);
  latest.current = room;
  useEffect(() => {
    if (!parent.current) return;
    const battle = new BattleScene(
      () => latest.current,
      ownId,
      audio,
      () => {
        setLoaded(true);
        onReady?.();
      },
      () => setFailure(true),
    );
    scene.current = battle;
    const game = new Phaser.Game({
      type: Phaser.CANVAS,
      parent: parent.current,
      width: W,
      height: H,
      backgroundColor: "#172b28",
      pixelArt: true,
      roundPixels: true,
      render: { antialias: false, roundPixels: true },
      scale: { mode: Phaser.Scale.FIT, autoCenter: Phaser.Scale.CENTER_BOTH },
      scene: battle,
      audio: { noAudio: true },
      banner: false,
      fps: { target: 60, min: 20 },
    });
    const resize = () => {
      const box = parent.current?.getBoundingClientRect();
      if (!box || !box.width || !box.height) return;
      const height = Math.max(
        440,
        Math.min(1400, (W * box.height) / box.width),
      );
      if (Math.abs(game.scale.gameSize.height - height) > 1) {
        game.scale.setGameSize(W, height);
        battle.resizeWorld(height);
      }
      game.scale.refresh();
    };
    const observer = new ResizeObserver(resize);
    observer.observe(parent.current);
    resize();
    return () => {
      observer.disconnect();
      scene.current = null;
      game.destroy(true);
    };
  }, [room.id]);
  return (
    <div
      className="pixel-stage"
      ref={parent}
      role={failure ? undefined : "img"}
      aria-label={label}
      data-ready={loaded}
      tabIndex={0}
      onPointerDown={() => parent.current?.focus({ preventScroll: true })}
    >
      {failure && (
        <div className="pixel-load-error" role="alert">
          {t("gameAssetsFailed")}
          <button className="button outline" onClick={() => location.reload()}>
            {t("retry")}
          </button>
        </div>
      )}
    </div>
  );
}

class BattleScene extends Phaser.Scene {
  worldHeight = H;
  actorScale() {
    return this.worldHeight > 760
      ? this.state().players.length > 12
        ? 1.1
        : 1.45
      : 1;
  }
  resizeWorld(height: number) {
    this.worldHeight = height;
    if (!this.ready) return;
    (this.children.getByName("battle-background") as Phaser.GameObjects.Image)
      ?.setPosition(W / 2, height / 2)
      .setDisplaySize(W, height);
    this.teacher?.setPosition(W / 2, height / 2 - 30).setDepth(height / 2);
    (
      this.children.getByName("host-label") as Phaser.GameObjects.Text
    )?.setPosition(W / 2, height / 2 - 105);
    (
      this.children.getByName("host-shadow") as Phaser.GameObjects.Ellipse
    )?.setPosition(W / 2, height / 2 + 20);
    this.common?.setPosition(W / 2, height / 2);
    this.teacher?.setDisplaySize(
      height > 760 ? 112 : 86,
      height > 760 ? 140 : 107.5,
    );
    this.positionStandingHud();
    this.actors.forEach((a) => {
      a.root.setScale(this.actorScale());
      a.label.setFontSize(height > 760 ? 20 : 16);
      a.hp.setFontSize(height > 760 ? 16 : 11);
    });
    this.islands.forEach((island, i) => {
      const y = height * [0.36, 0.36, 0.72, 0.72][i];
      island.setPosition(W * [0.23, 0.77, 0.23, 0.77][i], y);
      this.islandLabels[i]
        .setPosition(island.x, y - 65)
        .setFontSize(height > 760 ? 24 : 18)
        .setText(
          String.fromCharCode(65 + i) +
            (!this.state().question
              ? ""
              : " · " + this.state().question!.options[i]),
        );
    });
    this.sync(true);
  }

  heroCanvas?: HTMLCanvasElement;
  compiled = new Map<string, number>();
  compiling = new Map<string, Promise<void>>();
  destroyed = false;
  actors = new Map<string, Actor>();
  islands: Phaser.GameObjects.Image[] = [];
  islandLabels: Phaser.GameObjects.Text[] = [];
  standingQuestion?: Phaser.GameObjects.Text;
  standingRound?: Phaser.GameObjects.Text;
  standingClock?: Phaser.GameObjects.Text;
  standingTimer?: Phaser.GameObjects.Graphics;
  common?: Phaser.GameObjects.Image;
  teacher?: Phaser.GameObjects.Sprite;
  lastRound = -9;
  lastStatus = "";
  effectRound = -1;
  ready = false;
  finishedSound = false;
  phase = "";
  effectObjects: Phaser.GameObjects.GameObject[] = [];
  reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  keys = new Set<string>();
  touchAxes = { dx: 0, dy: 0 };
  touchAssist = false;
  inputSeq = 0;
  lastInput = 0;
  canControl() {
    const r = this.state();
    return (
      r.mode === "standing" &&
      r.status === "question" &&
      r.players.some((p) => p.id === this.ownId && p.alive)
    );
  }
  keyDown = (e: KeyboardEvent) => {
    if (
      !this.canControl() ||
      (e.target as HTMLElement)?.closest(
        "input,textarea,select,[contenteditable=true]",
      )
    )
      return;
    if (
      ![
        "KeyW",
        "KeyA",
        "KeyS",
        "KeyD",
        "ArrowUp",
        "ArrowDown",
        "ArrowLeft",
        "ArrowRight",
        "Space",
      ].includes(e.code)
    )
      return;
    e.preventDefault();
    this.touchAssist = false;
    this.keys.add(e.code);
  };
  keyUp = (e: KeyboardEvent) => {
    this.keys.delete(e.code);
  };
  blur = () => {
    this.keys.clear();
    this.touchAxes = { dx: 0, dy: 0 };
  };
  focusInput = (e: Event) => {
    if (
      (e.target as HTMLElement)?.closest(
        "input,textarea,select,[contenteditable=true]",
      )
    )
      this.blur();
  };
  touchControl = (e: Event) => {
    const d = (e as CustomEvent).detail;
    if (d.roomId !== this.state().id || !this.canControl()) return;
    if (typeof d.dx === "number" && typeof d.dy === "number") {
      this.touchAssist = true;
      this.touchAxes = { dx: d.dx, dy: d.dy };
      return;
    }
    if (d.pressed) {
      this.keys.add(d.code);
    } else this.keys.delete(d.code);
  };
  constructor(
    private state: () => ArenaRoom,
    private ownId: string,
    private audio: GameAudio,
    private readyCallback: () => void,
    private fail: () => void,
  ) {
    super("r404m");
  }
  preload() {
    for (const key of ["arena", "sky", "islands"])
      this.load.image(key, "/games/" + key + ".png");
    this.load.on("loaderror", () => this.fail());
  }
  async create() {
    this.events.once(Phaser.Scenes.Events.SHUTDOWN, () => {
      this.destroyed = true;
      window.removeEventListener("keydown", this.keyDown);
      window.removeEventListener("keyup", this.keyUp);
      window.removeEventListener("blur", this.blur);
      window.removeEventListener("standing-control", this.touchControl);
      window.removeEventListener("focusin", this.focusInput);
    });
    window.addEventListener("keydown", this.keyDown);
    window.addEventListener("keyup", this.keyUp);
    window.addEventListener("blur", this.blur);
    window.addEventListener("standing-control", this.touchControl);
    window.addEventListener("focusin", this.focusInput);
    if (!["arena", "sky", "islands"].every((k) => this.textures.exists(k))) {
      this.fail();
      return;
    }
    this.heroCanvas = document.createElement("canvas");
    this.heroCanvas.width = FRAME_WIDTH * FRAME_COUNT;
    this.heroCanvas.height = 25 * FRAME_HEIGHT;
    const heroes = this.textures.addCanvas("characters", this.heroCanvas)!;
    for (let row = 0; row < 25; row++)
      for (let col = 0; col < FRAME_COUNT; col++) {
        heroes.add(
          row * FRAME_COUNT + col,
          0,
          col * FRAME_WIDTH,
          row * FRAME_HEIGHT,
          FRAME_WIDTH,
          FRAME_HEIGHT,
        );
      }
    try {
      const state = this.state();
      await Promise.all([
        this.ensureCharacter(state.host, 0),
        ...state.players.map((p) => this.ensureCharacter(p, p.slot + 1)),
      ]);
      if (this.destroyed) return;
    } catch {
      if (!this.destroyed) this.fail();
      return;
    }
    const islands = this.textures.get("islands"),
      is = islands.getSourceImage() as HTMLImageElement;
    for (let n = 0; n < 4; n++)
      islands.add(
        n,
        0,
        Math.round(((n % 2) * is.width) / 2),
        Math.round((Math.floor(n / 2) * is.height) / 2),
        Math.floor(is.width / 2),
        Math.floor(is.height / 2),
      );
    for (let row = 0; row < 25; row++) {
      this.anims.create({
        key: "idle-" + row,
        frames: [0, 1, 0, 3, 0, 1, 2, 3].map((c) => ({
          key: "characters",
          frame: row * FRAME_COUNT + c,
        })),
        frameRate: 3,
        repeat: -1,
      });
      this.anims.create({
        key: "win-" + row,
        frames: [7, 7, 0, 7].map((c) => ({
          key: "characters",
          frame: row * FRAME_COUNT + c,
        })),
        frameRate: 3,
        repeat: -1,
      });
    }
    const r = this.state();
    this.add
      .image(W / 2, this.worldHeight / 2, r.mode === "spike" ? "arena" : "sky")
      .setName("battle-background")
      .setDisplaySize(W, this.worldHeight)
      .setDepth(-20);
    if (r.mode === "spike") {
      this.add
        .ellipse(W / 2, this.worldHeight / 2 + 20, 52, 16, 0x081815, 0.4)
        .setName("host-shadow")
        .setDepth(-1);
      this.teacher = this.add
        .sprite(W / 2, this.worldHeight / 2 - 30, "characters", 0)
        .setDisplaySize(
          this.worldHeight > 760 ? 112 : 86,
          this.worldHeight > 760 ? 140 : 107.5,
        )
        .play("idle-0");
      this.add
        .text(W / 2, this.worldHeight / 2 - 105, r.host.name, {
          fontFamily: "Inter, sans-serif",
          fontSize: "17px",
          color: "#fff7db",
          stroke: "#1b2922",
          strokeThickness: 5,
        })
        .setName("host-label")
        .setOrigin(0.5)
        .setDepth(10);
      this.teacher.setDepth(this.worldHeight / 2);
    } else {
      this.standingRound = this.add
        .text(22, 18, "", {
          fontFamily: "monospace",
          fontSize: "16px",
          fontStyle: "bold",
          color: "#fff2c7",
          backgroundColor: "#213a31",
          padding: { x: 9, y: 7 },
          stroke: "#101d1a",
          strokeThickness: 3,
        })
        .setOrigin(0, 0)
        .setDepth(1400);
      this.standingClock = this.add
        .text(W - 22, 18, "", {
          fontFamily: "monospace",
          fontSize: "18px",
          fontStyle: "bold",
          color: "#fff2c7",
          backgroundColor: "#213a31",
          padding: { x: 9, y: 7 },
          stroke: "#101d1a",
          strokeThickness: 3,
        })
        .setOrigin(1, 0)
        .setDepth(1400);
      this.standingQuestion = this.add
        .text(W / 2, 12, "", {
          fontFamily: "monospace",
          fontSize: "19px",
          fontStyle: "bold",
          align: "center",
          color: "#fff9dc",
          backgroundColor: "#263e37",
          padding: { x: 13, y: 9 },
          stroke: "#101d1a",
          strokeThickness: 4,
          wordWrap: { width: 620, useAdvancedWrap: true },
          maxLines: 2,
        })
        .setOrigin(0.5, 0)
        .setDepth(1400);
      this.standingTimer = this.add.graphics().setDepth(1400);
      this.common = this.add
        .image(W * 0.5, this.worldHeight * 0.5, "islands", 0)
        .setDisplaySize(310, 310)
        .setOrigin(0.5, 0.43)
        .setDepth(0);
      [
        [0.23, 0.36],
        [0.77, 0.36],
        [0.23, 0.72],
        [0.77, 0.72],
      ].forEach(([x, y], i) => {
        this.islands.push(
          this.add
            .image(W * x, this.worldHeight * y, "islands", i)
            .setDisplaySize(274, 274)
            .setOrigin(0.5, 0.43)
            .setDepth(0),
        );
        this.islandLabels.push(
          this.add
            .text(
              W * x,
              this.worldHeight * y - 65,
              String.fromCharCode(65 + i),
              {
                fontFamily: "Inter, sans-serif",
                fontSize: "17px",
                align: "center",
                wordWrap: { width: 220, useAdvancedWrap: true },
                color: "#f6f9e8",
                backgroundColor: "#263e37",
                padding: { x: 10, y: 5 },
              },
            )
            .setOrigin(0.5, 1)
            .setDepth(900),
        );
      });
    }
    const projectile = this.make.graphics({ x: 0, y: 0 });
    projectile.fillStyle(0xc8ead1);
    projectile.fillPoints(
      [
        { x: 0, y: 8 },
        { x: 17, y: 2 },
        { x: 24, y: 8 },
        { x: 17, y: 14 },
      ],
      true,
    );
    projectile.fillStyle(0x687ca7);
    projectile.fillRect(8, 6, 12, 4);
    projectile.generateTexture("thorn", 24, 16);
    projectile.destroy();
    this.ready = true;
    this.readyCallback();
    this.sync(true);
  }
  positionStandingHud() {
    this.standingQuestion?.setPosition(W / 2, 12).setWordWrapWidth(620);
    this.standingRound?.setPosition(22, 18);
    this.standingClock?.setPosition(W - 22, 18);
    this.standingTimer?.setPosition(0, 0);
  }
  syncStandingHud() {
    const r = this.state();
    if (!this.standingQuestion || !this.standingRound || !this.standingClock)
      return;
    const question = r.question?.text || "";
    if (this.standingQuestion.text !== question)
      this.standingQuestion.setText(question);
    this.standingRound.setText(`${r.question_index + 1} / ${r.question_count}`);
    const seconds = r.question?.seconds || 0;
    const left = Math.max(
      0,
      seconds - (serverTime(r) - Date.parse(r.question_started || r.server_now)) / 1000,
    );
    this.standingClock.setText(`${Math.ceil(left)}s`);
    this.standingClock.setColor(left <= 5 ? "#ffb29b" : "#fff2c7");
    const progress = seconds ? Phaser.Math.Clamp(left / seconds, 0, 1) : 0;
    this.standingTimer?.clear();
    this.standingTimer?.fillStyle(0x172b28, 0.85).fillRect(104, 91, W - 208, 9);
    this.standingTimer
      ?.fillStyle(left <= 5 ? 0xe77d62 : 0xf0d17d, 1)
      .fillRect(107, 94, (W - 214) * progress, 3);
  }
  makeActor(p: ArenaPlayer) {
    const shadow = this.add.ellipse(0, 3, 37, 12, 0x10251f, 0.35),
      sprite = this.add
        .sprite(0, 0, "characters", p.skin * FRAME_COUNT)
        .setOrigin(0.5, 1)
        .setDisplaySize(72, 90)
        .play("idle-" + p.skin);
    const label = this.add
      .text(0, -102, p.name.slice(0, 22), {
        fontFamily: "Inter, sans-serif",
        fontSize: this.worldHeight > 760 ? "20px" : "16px",
        color: p.id === this.ownId ? "#ffeda3" : "#ffffff",
        stroke: "#17271f",
        strokeThickness: 5,
      })
      .setOrigin(0.5);
    const bar = this.add.graphics(),
      guard = this.add.graphics();
    const hp = this.add
      .text(0, -74, "", {
        fontFamily: "Inter, sans-serif",
        fontSize: this.worldHeight > 760 ? "16px" : "11px",
        color: "#edf8df",
        stroke: "#17271f",
        strokeThickness: 3,
      })
      .setOrigin(0.5);
    const root = this.add.container(0, 0, [
      shadow,
      sprite,
      guard,
      label,
      bar,
      hp,
    ]);
    root.setScale(this.actorScale());
    const actor: Actor = {
      root,
      sprite,
      label,
      bar,
      hp,
      shadow,
      guard,
      skin: p.skin,
      choice: null,
      wasAlive: true,
    };
    this.actors.set(p.id, actor);
    return actor;
  }
  sync(initial = false) {
    const r = this.state(),
      newRound = r.question_index !== this.lastRound;
    this.ensureCharacter(r.host, 0).catch(() => this.fail());
    if (newRound) {
      this.blur();
      this.tweens.killAll();
      this.effectObjects.forEach((o) => o.destroy());
      this.effectObjects = [];
      this.effectRound = -1;
      this.phase = "";
      this.teacher?.play("idle-0", true);
      this.islands.forEach((island, i) => {
        island
          .setPosition(
            W * [0.23, 0.77, 0.23, 0.77][i],
            this.worldHeight * [0.36, 0.36, 0.72, 0.72][i],
          )
          .setDisplaySize(274, 274)
          .setAlpha(1)
          .setAngle(0);
        island.clearTint();
        this.islandLabels[i]
          .setFontSize(this.worldHeight > 760 ? 24 : 18)
          .setAlpha(1)
          .setText(
            String.fromCharCode(65 + i) +
              (r.question
                ? " · " + r.question.options[i]
                : ""),
          );
      });
      this.common?.setPosition(W * 0.5, this.worldHeight * 0.5).setAlpha(1);
      if (!initial && r.status === "question") this.audio.play("next");
    }
    const inLobby = r.status === "lobby";
    if (r.mode === "standing" && !inLobby) this.syncStandingHud();
    this.islands.forEach((island, i) => {
      island.setVisible(!inLobby);
      this.islandLabels[i].setVisible(!inLobby);
    });
    r.players.forEach((raw) => {
      const p = { ...raw, skin: raw.slot + 1 };
      this.ensureCharacter(p, p.skin).catch(() => this.fail());
      if (!this.compiled.has(p.id)) return;
      const a = this.actors.get(p.id) || this.makeActor(p);
      if (newRound) {
        a.root.setAlpha(1).setScale(this.actorScale());
        a.sprite.setAngle(0).clearTint();
        a.guard.clear();
        a.choice = null;
        a.wasAlive = p.alive;
        a.sprite.play("idle-" + p.skin, true);
      }
      a.label.setText(p.name.slice(0, 22));
      a.root.setDepth(Math.round(p.position.y * this.worldHeight) + 10);
      const currentOutcome = r.round_outcome.players?.[p.id],
        visible = p.alive || p.eliminated_round === r.question_index;
      a.root.setVisible(inLobby || visible || r.status === "finished");
      if (r.status === "finished") {
        const index = r.players.findIndex((other) => other.id === p.id);
        const top = index < 3;
        a.root
          .setVisible(top)
          .setPosition(W / 2 + (index - 1) * 150, this.worldHeight * 0.56)
          .setScale(index === 0 ? 1.35 : 1.1)
          .setAlpha(1);
        a.sprite.play("win-" + p.skin, true);
        a.bar.clear();
        a.hp.setVisible(false);
        return;
      }
      if (r.mode === "standing" && !inLobby) {
        if (r.status === "question") {
          const m = p.motion,
            lag = Math.min(
              0.12,
              Math.max(0, (serverTime(r) - Date.parse(r.server_now)) / 1000),
            );
          const x = p.position.x * W + (m?.vx || 0) * lag,
            y =
              p.position.y * this.worldHeight +
              ((m?.vy || 0) * lag * this.worldHeight) / H;
          const fall = m?.fall_progress || 0;
          if (newRound || initial || (a.falling && !m?.falling))
            a.root.setPosition(x, y);
          else
            a.root.setPosition(
              Phaser.Math.Linear(a.root.x, x, 0.4),
              Phaser.Math.Linear(a.root.y, y, 0.4),
            );
          a.root
            .setAlpha(m?.falling ? 1 - fall : 1)
            .setScale(this.actorScale() * (m?.falling ? 1 - 0.75 * fall : 1));
          if (m?.falling) a.root.y = y + 300 * fall * fall;
          a.lift =
            newRound || initial
              ? m?.height || 0
              : Phaser.Math.Linear(a.lift || 0, m?.height || 0, 0.4);
          a.sprite.setY(-a.lift);
          a.shadow.setScale(1 - a.lift / 180);
          if (m?.airborne) {
            a.sprite.stop().setFrame(p.skin * FRAME_COUNT + 6);
            if (!a.jumping && p.id === this.ownId) this.audio.play("jump");
          } else if (m?.falling)
            a.sprite.stop().setFrame(p.skin * FRAME_COUNT + 8);
          else a.sprite.play("idle-" + p.skin, true);
          a.jumping = m?.airborne;
          a.falling = m?.falling;
          a.choice = p.choice;
        } else if (newRound || initial || this.lastStatus !== r.status) {
          a.root.setPosition(p.position.x * W, p.position.y * this.worldHeight);
          a.sprite.setY(0);
          a.lift = 0;
          a.jumping = false;
          a.shadow.setScale(1);
        }
      } else
        a.root.setPosition(p.position.x * W, p.position.y * this.worldHeight);
      a.bar.clear();
      if (r.mode === "spike") {
        a.hp.setVisible(true).setText(`${Math.round(p.hp * 100) / 100} HP`);
        a.bar.fillStyle(0x14251c, 0.9).fillRect(-30, -85, 60, 8);
        a.bar
          .fillStyle(p.hp > 30 ? 0x98c879 : 0xe6a179)
          .fillRect(
            -28,
            -83,
            (56 * p.health_units) / Math.max(1, p.health_max),
            4,
          );
      }
      if (
        initial &&
        r.status === "reveal" &&
        r.resolved_at &&
        serverTime(r) - Date.parse(r.resolved_at) > 2100
      ) {
        if (currentOutcome?.fall || !p.alive) a.root.setAlpha(0);
        else if (currentOutcome?.blocked) this.guard(a, false);
      }
    });
    this.lastRound = r.question_index;
    this.lastStatus = r.status;
    if (r.status === "finished" && !this.finishedSound) {
      this.audio.play("win");
      this.finishedSound = true;
      this.confetti();
    }
  }
  guard(actor: Actor, animate = true) {
    actor.sprite.stop().setFrame(actor.skin * FRAME_COUNT + 5);
    actor.guard.clear();
    actor.guard.lineStyle(3, 0xb9f6e0, 0.85);
    actor.guard.strokeCircle(0, -17, 43);
    actor.guard.lineStyle(1, 0xfbffda, 0.8);
    actor.guard.strokeCircle(0, -17, 47);
    if (animate)
      this.time.delayedCall(180, () => {
        if (this.state().status === "reveal")
          actor.sprite.stop().setFrame(actor.skin * FRAME_COUNT + 9);
      });
    if (animate && !this.reduced)
      this.tweens.add({
        targets: actor.guard,
        alpha: { from: 0, to: 1 },
        duration: 170,
        yoyo: true,
        repeat: 3,
      });
  }
  burst(x: number, y: number, color: number, count = 14) {
    if (this.reduced) count = 4;
    for (let i = 0; i < count; i++) {
      const angle = (i / count) * Math.PI * 2,
        particle = this.add
          .rectangle(x, y, 4 + (i % 2) * 2, 4 + (i % 2) * 2, color)
          .setDepth(1000);
      this.effectObjects.push(particle);
      this.tweens.add({
        targets: particle,
        x: x + Math.cos(angle) * (28 + (i % 4) * 10),
        y: y + Math.sin(angle) * (28 + (i % 4) * 10),
        alpha: 0,
        duration: 550,
        onComplete: () => particle.destroy(),
      });
    }
  }
  attack() {
    const r = this.state();
    if (this.effectRound === r.question_index) return;
    this.effectRound = r.question_index;
    const elapsed = r.resolved_at
      ? serverTime(r) - Date.parse(r.resolved_at)
      : 0;
    if (elapsed > 2600) {
      if (r.mode === "standing") this.common?.setAlpha(0);
      if (r.mode === "standing")
        this.islands.forEach((island, i) => {
          if (i !== r.round_outcome.correct) {
            island.setAlpha(0);
            this.islandLabels[i].setAlpha(0.35);
          }
        });
      this.applyAftermath(false);
      return;
    }
    if (r.mode === "spike") {
      this.teacher?.stop().setFrame(7);
      for (let i = 0; i < 48; i++) {
        const angle = (i / 48) * Math.PI * 2,
          travel = Phaser.Math.Clamp((elapsed - 120) / 950, 0, 1),
          thorn = this.add
            .image(
              W / 2 + Math.cos(angle) * 420 * travel,
              this.worldHeight / 2 + Math.sin(angle) * 275 * travel,
              "thorn",
            )
            .setRotation(angle)
            .setDepth(850);
        this.effectObjects.push(thorn);
        this.tweens.add({
          targets: thorn,
          x: W / 2 + Math.cos(angle) * 420,
          y: this.worldHeight / 2 + Math.sin(angle) * 275,
          alpha: { from: 1, to: 0.2 },
          duration: Math.max(1, 950 * (1 - travel)),
          delay: Math.max(0, 120 - elapsed),
          onComplete: () => thorn.destroy(),
        });
      }
      this.audio.play("impact");
      this.time.delayedCall(Math.max(0, 780 - elapsed), () =>
        this.applyAftermath(elapsed < 1900),
      );
    } else {
      // The shared starting island is not an answer and falls with the wrong
      // islands, so a player who stays at the center has no safe platform.
      if (this.common) {
        const progress = Phaser.Math.Clamp((elapsed - 200) / 1200, 0, 1);
        this.common
          .setY(this.worldHeight * 0.5 + 230 * progress * progress * progress)
          .setAlpha(1 - progress);
        this.tweens.add({
          targets: this.common,
          y: this.worldHeight * 0.5 + 230,
          alpha: 0,
          duration: Math.max(1, 1200 * (1 - progress)),
          ease: "Cubic.easeIn",
          delay: Math.max(0, 200 - elapsed),
        });
      }
      this.islands.forEach((island, i) => {
        if (i !== r.round_outcome.correct) {
          const startY = this.worldHeight * [0.36, 0.36, 0.72, 0.72][i],
            duration = this.reduced ? 250 : 1200;
          const progress = Phaser.Math.Clamp((elapsed - 200) / duration, 0, 1);
          island
            .setY(startY + 230 * progress * progress * progress)
            .setAlpha(1 - progress);
          this.burst(island.x, island.y, 0xe4d5a3);
          this.tweens.add({
            targets: island,
            y: startY + 230,
            angle: i % 2 ? 9 : -9,
            alpha: 0,
            duration: Math.max(1, duration * (1 - progress)),
            ease: "Cubic.easeIn",
            delay: Math.max(0, 200 - elapsed),
          });
          this.islandLabels[i].setAlpha(0.35);
        } else island.setTint(0xc8ffc1);
      });
      this.time.delayedCall(Math.max(0, 420 - elapsed), () =>
        this.applyAftermath(elapsed < 1800),
      );
    }
  }
  applyAftermath(animate: boolean) {
    const r = this.state();
    let blocked = false,
      fall = false;
    for (const raw of r.players) {
      const p = { ...raw, skin: raw.slot + 1 };
      const outcome = r.round_outcome.players?.[p.id],
        a = this.actors.get(p.id);
      if (!outcome || !a) continue;
      if (r.mode === "spike") {
        if (outcome.blocked) {
          this.guard(a, animate);
          blocked = true;
          if (animate) {
            this.burst(a.root.x, a.root.y - 25, 0xb7f0c9);
            const dx = W / 2 - a.root.x,
              dy = this.worldHeight / 2 - a.root.y,
              reflection = this.add
                .image(a.root.x, a.root.y, "thorn")
                .setTint(0xfaffcc)
                .setRotation(Math.atan2(dy, dx))
                .setDepth(900);
            this.effectObjects.push(reflection);
            this.tweens.add({
              targets: reflection,
              x: W / 2,
              y: this.worldHeight / 2,
              alpha: 0,
              duration: 550,
              onComplete: () => reflection.destroy(),
            });
          }
        } else {
          a.sprite
            .stop()
            .setFrame(p.skin * FRAME_COUNT + 4)
            .setTint(0xffb5a0);
          if (animate) {
            this.burst(a.root.x, a.root.y, 0xf2b199);
            this.tweens.add({
              targets: a.sprite,
              x: { from: -4, to: 4 },
              duration: 65,
              yoyo: true,
              repeat: 3,
            });
          }
          if (outcome.eliminated)
            this.tweens.add({ targets: a.root, alpha: 0.15, duration: 700 });
        }
      } else if (outcome.fall) {
        fall = true;
        a.sprite.stop().setFrame(p.skin * FRAME_COUNT + 8);
        if (animate) {
          const elapsed = r.resolved_at
            ? serverTime(r) - Date.parse(r.resolved_at)
            : 420;
          const duration = this.reduced ? 200 : 1100,
            progress = Phaser.Math.Clamp((elapsed - 420) / duration, 0, 1);
          const targetY = p.position.y * this.worldHeight + 330;
          a.root
            .setY(
              p.position.y * this.worldHeight +
                330 * progress * progress * progress,
            )
            .setAlpha(1 - progress)
            .setScale(1 - 0.75 * progress);
          this.burst(a.root.x, a.root.y, 0xd6f4e9);
          this.tweens.add({
            targets: a.root,
            y: targetY,
            scaleX: 0.25,
            scaleY: 0.25,
            alpha: 0,
            duration: Math.max(1, duration * (1 - progress)),
            ease: "Cubic.easeIn",
          });
        } else a.root.setAlpha(0);
      } else {
        a.sprite.play("win-" + p.skin, true);
        if (animate) this.burst(a.root.x, a.root.y, 0xe6ffd5, 8);
      }
    }
    if (animate) {
      if (blocked) this.audio.play("shield");
      if (fall) this.audio.play("fall");
      if (!this.reduced) this.cameras.main.shake(170, 0.002);
    }
  }
  confetti() {
    if (this.reduced) return;
    for (let i = 0; i < 45; i++) {
      const particle = this.add
        .rectangle(
          (i * 73) % W,
          -30 - (i % 7) * 20,
          5,
          7,
          [0xf2d18e, 0xa4dab8, 0xabc9de][i % 3],
        )
        .setDepth(1200);
      this.effectObjects.push(particle);
      this.tweens.add({
        targets: particle,
        y: this.worldHeight + 30,
        x: particle.x + Math.sin(i) * 90,
        angle: 180,
        duration: 2800 + (i % 5) * 160,
        delay: i * 30,
        onComplete: () => particle.destroy(),
      });
    }
  }
  update(time: number) {
    if (!this.ready) return;
    this.sync();
    const r = this.state();
    if (r.mode === "standing" && r.status !== "lobby")
      this.syncStandingHud();
    if (this.canControl() && time - this.lastInput >= 90) {
      const left = this.keys.has("KeyA") || this.keys.has("ArrowLeft"),
        right = this.keys.has("KeyD") || this.keys.has("ArrowRight");
      const up = this.keys.has("KeyW") || this.keys.has("ArrowUp"),
        down = this.keys.has("KeyS") || this.keys.has("ArrowDown");
      sendGameInput(
        r.id,
        r.question_index,
        this.touchAssist ? this.touchAxes.dx : Number(right) - Number(left),
        this.touchAssist
          ? (this.touchAxes.dy * H) / this.worldHeight
          : Number(down) - Number(up),
        false,
        this.inputSeq++,
        this.touchAssist,
      );
      this.lastInput = time;
    }
    this.actors.forEach((a) => {
      if (a.sprite.anims.currentAnim?.key.startsWith("idle") && !this.reduced)
        a.sprite.y = -(a.lift || 0) + Math.sin(time / 550 + a.skin) * 1.5;
    });
    if (r.status === "reveal") this.attack();
  }
  async ensureCharacter(
    user: {
      id: string;
      character: CharacterConfig;
      character_revision: number;
    },
    row: number,
  ): Promise<void> {
    if (
      this.destroyed ||
      !this.heroCanvas ||
      this.compiled.get(user.id) === user.character_revision
    )
      return;
    const key = user.id + ":" + user.character_revision;
    const pending = this.compiling.get(key);
    if (pending) return pending;
    const job = renderCharacterAtlas(user.character)
      .then((sheet) => {
        if (this.destroyed || !this.heroCanvas) return;
        const state = this.state(),
          latest =
            state.host.id === user.id
              ? state.host
              : state.players.find((p) => p.id === user.id);
        if (!latest || latest.character_revision !== user.character_revision)
          return;
        const g = this.heroCanvas.getContext("2d")!;
        g.imageSmoothingEnabled = false;
        g.clearRect(0, row * FRAME_HEIGHT, this.heroCanvas.width, FRAME_HEIGHT);
        g.drawImage(sheet, 0, row * FRAME_HEIGHT);
        this.compiled.set(user.id, user.character_revision);
        (
          this.textures.get("characters") as Phaser.Textures.CanvasTexture
        ).refresh();
      })
      .finally(() => this.compiling.delete(key));
    this.compiling.set(key, job);
    return job;
  }
}
