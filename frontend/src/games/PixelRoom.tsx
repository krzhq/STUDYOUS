import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  Play,
  Plus,
  Send,
  Volume2,
  VolumeX,
  Maximize,
  Minimize,
  Download,
} from "lucide-react";
import { motion, useReducedMotion } from "framer-motion";
import { useApp } from "../context";
import { useI18n } from "../i18n";
import { Copy, Loading, Modal } from "../ui";
import { post } from "../api";
import { FriendList } from "../pages/Social";
import { ArenaRoom, ArenaPlayer, serverTime } from "./types";
import { GameAudio } from "./audio";
import { CharacterView } from "../characters/CharacterView";
import { loadAwardParts } from "./awards";
import { downloadPhotoStory } from "./PhotoStories";
import { StandingTouchControls } from "./StandingTouchControls";
import "./games.css";
const PixelStage = lazy(() => import("./PixelStage"));

function Hp({ player }: { player: ArenaPlayer }) {
  const { lang } = useI18n();
  const display = new Intl.NumberFormat(lang === "kz" ? "kk-KZ" : lang, {
    maximumFractionDigits: 2,
  }).format(player.hp);
  return (
    <span
      className="pixel-hp"
      title={`${player.health_units} / ${player.health_max}`}
    >
      <i>
        <b
          style={{
            width: `${(player.health_units / player.health_max) * 100}%`,
          }}
        />
      </i>
      <strong>{display} HP</strong>
    </span>
  );
}
function AwardArt({ place }: { place: number }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    let alive = true;
    loadAwardParts()
      .then((parts) => {
        if (!alive || !ref.current) return;
        const g = ref.current.getContext("2d")!;
        g.imageSmoothingEnabled = false;
        g.clearRect(0, 0, 256, 220);
        g.drawImage(parts[Math.min(3, place) - 1], 0, 0, 256, 220);
        ref.current.dataset.ready = "true";
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [place]);
  return <canvas ref={ref} width={256} height={220} aria-hidden="true" />;
}
export function Podium({ room }: { room: ArenaRoom }) {
  const { t } = useI18n(),
    { user, error } = useApp(),
    reduced = useReducedMotion();
  const [preparing, setPreparing] = useState(false);
  const top = room.players.slice(0, 3),
    order =
      top.length === 3
        ? [top[1], top[0], top[2]]
        : top.length === 2
          ? [top[1], top[0]]
          : top;
  const own = room.players.find((p) => p.id === user?.id);
  const allTied = room.winners.length === room.players.length;
  return (
    <section
      className={
        "pixel-results victory-scene " +
        (room.mode === "standing" ? "sky-victory" : "arena-victory")
      }
    >
      <div className="victory-confetti" aria-hidden="true">
        {Array.from({ length: 24 }, (_, i) => (
          <i
            key={i}
            style={{
              left: `${(i * 73) % 100}%`,
              animationDelay: `${i * 0.09}s`,
              background: ["#f3d992", "#a7dfc5", "#b9d8ee"][i % 3],
            }}
          />
        ))}
      </div>
      <span className="eyebrow">
        {t("podium")} · TOP {top.length}
      </span>
      <h2>
        {t(
          room.winners.length > 1
            ? allTied
              ? "tie"
              : "sharedVictory"
            : "winner",
        )}
      </h2>
      <p>
        {room.players
          .filter((p) => room.winners.includes(p.id))
          .map((p) => p.name)
          .join(" · ")}
      </p>
      {room.result_reason === "all_wrong_final" && (
        <p className="pixel-result-note">{t("allWrongFinal")}</p>
      )}
      <div className="pixel-podium victory-podium">
        {order.map((p) => (
          <motion.div
            key={p.id}
            className={"podium-person place-" + Math.min(p.rank, 3)}
            initial={reduced ? false : { y: 360, opacity: 0 }}
            animate={{ y: 0, opacity: 1 }}
            transition={{
              duration: reduced ? 0 : 1.1,
              delay: reduced ? 0 : p.rank === 1 ? 0.6 : p.rank === 2 ? 0.3 : 0,
              ease: [0.16, 1, 0.3, 1],
            }}
          >
            <CharacterView
              character={p.character}
              pose="victory"
              label={p.name}
              award={p.rank <= 3 ? p.rank : undefined}
            />
            <div
              className="podium-step"
              aria-label={`${t("storyPlace")} ${p.rank}`}
            >
              <AwardArt place={p.rank} />
            </div>
            <div className="podium-caption">
              <strong>{p.name}</strong>
              <span>
                #{p.rank} ·
                {room.mode === "spike" ? (
                  <Hp player={p} />
                ) : (
                  <>
                    {p.correct_count} {t("correctAnswers")}
                  </>
                )}
              </span>
            </div>
          </motion.div>
        ))}
      </div>
      <div className="victory-actions">
        {own && (
          <button
            className="button primary photo-stories"
            disabled={preparing}
            onClick={async () => {
              setPreparing(true);
              try {
                await downloadPhotoStory(room, own, {
                  place: t("storyPlace"),
                  correct: t("correctAnswers"),
                  tagline: t("storyTagline"),
                });
              } catch (e) {
                error(e);
              } finally {
                setPreparing(false);
              }
            }}
          >
            <Download size={17} />
            {preparing ? t("storyPreparing") : "PHOTO STORIES"}
          </button>
        )}
        <Link to="/r404m" className="button outline">
          {t("back")}
        </Link>
      </div>
    </section>
  );
}
export function PixelRoom({
  room,
  onNext,
  onAnswer,
  busy,
  onRefresh,
}: {
  room: ArenaRoom;
  onNext: () => void;
  onAnswer: (choice: number) => void;
  busy: boolean;
  onRefresh: () => void;
}) {
  const { t } = useI18n(),
    { user, error } = useApp(),
    audio = useRef(new GameAudio());
  const [sound, setSound] = useState(false),
    [invite, setInvite] = useState(false),
    [message, setMessage] = useState(""),
    [sending, setSending] = useState(false),
    [now, setNow] = useState(() => serverTime(room)),
    [connected, setConnected] = useState(true),
    [full, setFull] = useState(false);
  const shell = useRef<HTMLDivElement>(null),
    messages = useRef<HTMLDivElement>(null);
  useEffect(() => {
    setNow(serverTime(room));
    const timer = setInterval(() => setNow(serverTime(room)), 100);
    return () => clearInterval(timer);
  }, [room.server_now, room.received]);
  useEffect(() => () => audio.current.dispose(), []);
  useEffect(() => {
    loadAwardParts().catch(() => {});
  }, [room.id]);
  useEffect(() => {
    if (room.status === "finished") audio.current.play("win");
  }, [room.status]);
  useEffect(() => {
    messages.current?.scrollTo({
      top: messages.current.scrollHeight,
      behavior: "smooth",
    });
  }, [room.messages.length]);
  useEffect(() => {
    const handler = (e: Event) =>
      setConnected((e as CustomEvent).detail.connected);
    window.addEventListener("socket-state", handler);
    const change = () => setFull(!!document.fullscreenElement);
    document.addEventListener("fullscreenchange", change);
    return () => {
      window.removeEventListener("socket-state", handler);
      document.removeEventListener("fullscreenchange", change);
    };
  }, []);
  const host = user?.id === room.host_id,
    own = room.players.find((p) => p.id === user?.id),
    revealed = room.status === "reveal",
    lobby = room.status === "lobby",
    finished = room.status === "finished";
  const remaining = Math.max(
    0,
    (room.question?.seconds || 0) -
      (now - Date.parse(room.question_started || room.server_now)) / 1000,
  );
  const transition = Math.max(
    0,
    Math.ceil(
      room.animation_seconds -
        (now - Date.parse(room.resolved_at || room.server_now)) / 1000,
    ),
  );
  const alive = room.players.filter((p) => p.alive).length;
  return (
    <div className="pixel-room" ref={shell}>
      <div className="room-header">
        <Link to="/r404m" className="text-button">
          {t("back")}
        </Link>
        <span className="eyebrow">
          {t(room.mode)}
          {room.title && <> · {room.title}</>}
        </span>
        <div className="row">
          <span className="tag">{room.code}</span>
          {lobby && (
            <button className="text-button" onClick={() => setInvite(true)}>
              <Plus size={15} />
              {t("invite")}
            </button>
          )}
        </div>
      </div>
      {!connected && (
        <p className="pixel-connection" role="status">
          {t("reconnecting")}
        </p>
      )}
      {lobby && (
        <div className="pixel-lobby">
          <div>
            <span className="eyebrow">{t("shareCode")}</span>
            <h1>
              {room.code.slice(0, 3)} {room.code.slice(3)}
            </h1>
            <Copy value={room.code} />
          </div>
          <div>
            <h2>{t("waiting")}</h2>
            <p>{t(room.mode === "spike" ? "spikeCopy" : "standingCopy")}</p>
            <p>{t("waitingTwo")}</p>
            {host && (
              <button
                className="button primary"
                onClick={onNext}
                disabled={busy || room.players.length < 2}
              >
                <Play size={16} />
                {t("startGame")}
              </button>
            )}
          </div>
        </div>
      )}
      {!lobby && !finished && (
        <div className="pixel-question">
          <div className="question-meta">
            <span>
              {t("round")} {room.question_index + 1} / {room.question_count}
            </span>
            <span>
              {t("alive")}: {alive} / {room.players.length}
            </span>
            <strong>{revealed ? "—" : Math.ceil(remaining)}</strong>
          </div>
          <div className="question-progress">
            <i
              style={{
                width: `${revealed ? 0 : (remaining / (room.question?.seconds || 1)) * 100}%`,
              }}
            />
          </div>
          <h1>{room.question?.text}</h1>
        </div>
      )}
      <div
        className={
          "pixel-game-shell " + (room.mode === "standing" ? "sky-shell" : "")
        }
      >
        <div className="pixel-toolbar">
          <span>{t(room.mode)}</span>
          <div>
            <button
              className="icon-button"
              title={t(sound ? "soundOn" : "soundOff")}
              aria-label={t(sound ? "soundOn" : "soundOff")}
              onClick={() => audio.current.toggle().then(setSound).catch(error)}
            >
              {sound ? <Volume2 size={19} /> : <VolumeX size={19} />}
            </button>
            <button
              className="icon-button"
              aria-label={t(full ? "exitFullscreen" : "fullscreen")}
              onClick={() => {
                const promise = document.fullscreenElement
                  ? document.exitFullscreen()
                  : shell.current?.requestFullscreen();
                promise?.catch(error);
              }}
            >
              {full ? <Minimize size={19} /> : <Maximize size={19} />}
            </button>
          </div>
        </div>
        {finished ? (
          <Podium room={room} />
        ) : (
          <Suspense fallback={<Loading />}>
            <PixelStage
              room={room}
              ownId={user?.id || ""}
              audio={audio.current}
              label={t("roomGamePreview")}
            />
          </Suspense>
        )}
        {revealed && (
          <div className="pixel-round-banner" role="status">
            <strong>
              {t(
                room.round_outcome.replay
                  ? "allWrongReplay"
                  : room.mode === "spike"
                    ? "attackComing"
                    : "islandsFalling",
              )}
            </strong>
            <span>
              {t(room.finish_after_reveal ? "finishIn" : "nextRoundIn")}{" "}
              {transition}
            </span>
          </div>
        )}
      </div>
      {finished
        ? null
        : !lobby && (
            <>
              <div className="pixel-answer-panel">
                {!host && own && !own.alive && (
                  <div className="spectator-notice">
                    <strong>{t("spectating")}</strong>
                    <p>{t("spectatorsCopy")}</p>
                  </div>
                )}
                {room.mode === "standing" && (
                  <>
                    <p className="standing-help">{t("standingControls")}</p>
                    {!host && own?.alive && !revealed && (
                      <div
                        className="standing-controls"
                        aria-label={t("standingControls")}
                      >
                        <StandingTouchControls
                          key={room.question_index}
                          roomId={room.id}
                        />
                        <div className="standing-dpad">
                          {[
                            ["ArrowUp", "↑"],
                            ["ArrowLeft", "←"],
                            ["ArrowDown", "↓"],
                            ["ArrowRight", "→"],
                          ].map(([code, label]) => (
                            <button
                              key={code}
                              className={code}
                              aria-label={t("move") + " " + label}
                              onPointerDown={(e) => {
                                e.preventDefault();
                                e.currentTarget.setPointerCapture(e.pointerId);
                                window.dispatchEvent(
                                  new CustomEvent("standing-control", {
                                    detail: {
                                      roomId: room.id,
                                      code,
                                      pressed: true,
                                    },
                                  }),
                                );
                              }}
                              onPointerUp={(e) => {
                                e.preventDefault();
                                window.dispatchEvent(
                                  new CustomEvent("standing-control", {
                                    detail: {
                                      roomId: room.id,
                                      code,
                                      pressed: false,
                                    },
                                  }),
                                );
                              }}
                              onPointerCancel={() =>
                                window.dispatchEvent(
                                  new CustomEvent("standing-control", {
                                    detail: {
                                      roomId: room.id,
                                      code,
                                      pressed: false,
                                    },
                                  }),
                                )
                              }
                            >
                              {label}
                            </button>
                          ))}
                        </div>
                        <button
                          className="standing-jump"
                          aria-label={t("jump")}
                          onPointerDown={(e) => {
                            e.preventDefault();
                            e.currentTarget.setPointerCapture(e.pointerId);
                            window.dispatchEvent(
                              new CustomEvent("standing-control", {
                                detail: {
                                  roomId: room.id,
                                  code: "Space",
                                  pressed: true,
                                },
                              }),
                            );
                          }}
                          onPointerUp={() =>
                            window.dispatchEvent(
                              new CustomEvent("standing-control", {
                                detail: {
                                  roomId: room.id,
                                  code: "Space",
                                  pressed: false,
                                },
                              }),
                            )
                          }
                        >
                          SPACE<span>{t("jump")}</span>
                        </button>
                        <p className="standing-selection" aria-live="polite">
                          {t("currentIsland")}:{" "}
                          <strong>
                            {own.choice === null
                              ? t("commonIsland")
                              : String.fromCharCode(65 + own.choice)}
                          </strong>
                        </p>
                      </div>
                    )}
                    <div className="standing-answers">
                      {room.question?.options.map((answer, index) => (
                        <div
                          key={index}
                          className={
                            (own?.choice === index ? "selected " : "") +
                            (revealed && room.question?.correct === index
                              ? "correct"
                              : "")
                          }
                        >
                          <b>{String.fromCharCode(65 + index)}</b>
                          {answer}
                        </div>
                      ))}
                    </div>
                  </>
                )}
                {room.mode !== "standing" && (
                  <div className="answer-grid">
                    {room.question?.options.map((answer, index) => (
                      <button
                        key={index}
                        className={
                          "answer-option " +
                          (room.own_answer === index ? "chosen " : "") +
                          (revealed && room.question?.correct === index
                            ? "is-correct"
                            : "")
                        }
                        onClick={() => onAnswer(index)}
                        disabled={
                          host ||
                          !own?.alive ||
                          busy ||
                          revealed ||
                          remaining <= 0 ||
                          room.own_answer !== null
                        }
                      >
                        <span>{String.fromCharCode(65 + index)}</span>
                        <strong>{answer}</strong>
                      </button>
                    ))}
                  </div>
                )}
                {room.mode !== "standing" &&
                  room.own_answer !== null &&
                  !revealed && (
                    <p className="answer-note">{t("answerSaved")}</p>
                  )}
                {revealed && room.question?.explanation && (
                  <div className="question-explanation">
                    <span className="eyebrow">{t("explanation")}</span>
                    <p>{room.question.explanation}</p>
                  </div>
                )}
              </div>
            </>
          )}
      <div className="pixel-roster">
        <div className="section-heading">
          <h2>
            {t("players")} · {room.players.length}
          </h2>
          {room.mode === "spike" && (
            <span className="pixel-damage-note">
              {t("damagePerRound")}: 100 / {room.question_count} HP
            </span>
          )}
        </div>
        <div className="pixel-player-grid">
          {room.players.map((p) => (
            <div
              key={p.id}
              className={
                "pixel-player " +
                (!p.alive ? "out " : "") +
                (p.id === user?.id ? "self" : "")
              }
            >
              <CharacterView character={p.character} label={p.name} />
              <div>
                <strong>
                  {p.name}
                  {p.id === user?.id && <small> · {t("you")}</small>}
                </strong>
                <span className="pixel-player-status">
                  {lobby
                    ? t(p.connected ? "online" : "offline")
                    : t(p.alive ? "alive" : "eliminated")}
                </span>
                {room.mode === "spike" && !lobby ? (
                  <Hp player={p} />
                ) : (
                  !lobby && (
                    <span className="pixel-player-status">
                      {p.correct_count} {t("correctAnswers")}
                    </span>
                  )
                )}
              </div>
              {finished && <span className="pixel-rank">#{p.rank}</span>}
            </div>
          ))}
        </div>
      </div>
      <section className="pixel-chat">
        <div className="section-heading">
          <h2>{t("chat")}</h2>
        </div>
        <div className="messages" ref={messages} aria-live="polite">
          {!room.messages.length ? (
            <p className="muted">{t("empty")}</p>
          ) : (
            room.messages.map((m) => (
              <div className="message" key={m.id}>
                <strong>{m.name}</strong>
                <p>{m.body}</p>
              </div>
            ))
          )}
        </div>
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            if (sending || !message.trim()) return;
            setSending(true);
            try {
              await post("/rooms/" + room.id + "/messages", { body: message });
              setMessage("");
              onRefresh();
            } catch (e) {
              error(e);
            } finally {
              setSending(false);
            }
          }}
        >
          <input
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            placeholder={t("message")}
            aria-label={t("message")}
            maxLength={500}
            required
          />
          <button
            className="icon-button"
            aria-label={t("send")}
            disabled={sending}
          >
            <Send size={18} />
          </button>
        </form>
      </section>
      {invite && (
        <Modal onClose={() => setInvite(false)}>
          <h2>{t("invite")}</h2>
          <FriendList compact rooms={[room]} />
        </Modal>
      )}
    </div>
  );
}
