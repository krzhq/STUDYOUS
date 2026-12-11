import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  Plus,
  Upload,
  Pencil,
  Play,
  Trash2,
  Check,
  Clock3,
  Send,
  Users,
  Copy as CopyIcon,
  LoaderCircle,
} from "lucide-react";
import { useI18n } from "../i18n";
import { useApp } from "../context";
import { api, post } from "../api";
import { PageHead, Empty, Loading, Modal, Avatar, Copy } from "../ui";
import { JoinForm } from "./Home";
import { FriendList } from "./Social";
import { ModeCards } from "../games/ModeCards";
import { PixelRoom, Podium } from "../games/PixelRoom";
import { HostControls, RoomQR } from "../games/RoomTools";
import type { GameMode } from "../games/types";
interface Question {
  text: string;
  options: string[];
  correct: number;
  seconds: number;
  explanation: string;
}
const blankQuestion = (): Question => ({
  text: "",
  options: ["", "", "", ""],
  correct: 0,
  seconds: 30,
  explanation: "",
});

function GameEditor({
  game,
  onClose,
  onSave,
}: {
  game: any;
  onClose: () => void;
  onSave: () => void;
}) {
  const { t } = useI18n(),
    { error } = useApp();
  const [title, setTitle] = useState(game?.title || ""),
    [mode, setMode] = useState<GameMode>(game?.mode || "quiz"),
    [questions, setQuestions] = useState<Question[]>(
      game?.questions || [blankQuestion()],
    ),
    [busy, setBusy] = useState(false);
  function update(index: number, patch: Partial<Question>) {
    setQuestions((all) =>
      all.map((q, i) => (i === index ? { ...q, ...patch } : q)),
    );
  }
  return (
    <Modal wide onClose={onClose}>
      <span className="eyebrow">R404M · CREATE</span>
      <h2>{t(game?.id ? "edit" : "newGame")}</h2>
      <form
        className="form-stack editor"
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          try {
            await api("/games" + (game?.id ? "/" + game.id : ""), {
              method: game?.id ? "PUT" : "POST",
              body: JSON.stringify({ title, questions, mode }),
            });
            onSave();
            onClose();
          } catch (e) {
            error(e);
          } finally {
            setBusy(false);
          }
        }}
      >
        <label className="pixel-mode-select">
          {t("mode")}
          <select
            aria-label={t("mode")}
            value={mode}
            onChange={(e) => setMode(e.target.value as GameMode)}
          >
            {(["quiz", "spike", "standing"] as const).map((m) => (
              <option key={m} value={m}>
                {t(m === "quiz" ? "quizMode" : m)}
              </option>
            ))}
          </select>
          {mode === "standing" && <small>{t("shortOptions")}</small>}
        </label>
        <label>
          {t("title")}
          <input
            required
            maxLength={120}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
          />
        </label>
        {questions.map((q, i) => (
          <div className="question-editor" key={i}>
            <div className="section-heading">
              <span className="eyebrow">
                {t("question")} {i + 1}
              </span>
              {questions.length > 1 && (
                <button
                  className="icon-button"
                  type="button"
                  aria-label={t("remove")}
                  onClick={() =>
                    setQuestions(questions.filter((_, j) => i !== j))
                  }
                >
                  <Trash2 size={16} />
                </button>
              )}
            </div>
            <label>
              {t("question")}
              <textarea
                required
                maxLength={500}
                rows={2}
                value={q.text}
                onChange={(e) => update(i, { text: e.target.value })}
              />
            </label>
            <div className="options-editor">
              {q.options.map((o, j) => (
                <label
                  className={
                    "option-editor " + (q.correct === j ? "correct-option" : "")
                  }
                  key={j}
                >
                  <input
                    type="radio"
                    name={"correct-" + i}
                    checked={q.correct === j}
                    onChange={() => update(i, { correct: j })}
                    aria-label={t("correct") + " " + (j + 1)}
                  />
                  <span>{String.fromCharCode(65 + j)}</span>
                  <input
                    type="text"
                    required
                    maxLength={250}
                    value={o}
                    placeholder={t("option") + " " + (j + 1)}
                    onChange={(e) =>
                      update(i, {
                        options: q.options.map((v, k) =>
                          k === j ? e.target.value : v,
                        ),
                      })
                    }
                  />
                </label>
              ))}
            </div>
            <small>
              {t("correct")}: {String.fromCharCode(65 + q.correct)}
            </small>
            <div className="editor-bottom">
              <label>
                {t("seconds")}
                <input
                  type="number"
                  min={5}
                  max={120}
                  required
                  value={q.seconds}
                  onChange={(e) =>
                    update(i, { seconds: Number(e.target.value) })
                  }
                />
              </label>
              <label>
                {t("explanation")}
                <input
                  value={q.explanation}
                  maxLength={1000}
                  onChange={(e) => update(i, { explanation: e.target.value })}
                />
              </label>
            </div>
          </div>
        ))}
        <button
          type="button"
          className="button outline"
          disabled={questions.length >= 50}
          onClick={() => setQuestions([...questions, blankQuestion()])}
        >
          <Plus size={16} />
          {t("addQuestion")}
        </button>
        <div className="modal-actions">
          <button type="button" className="button outline" onClick={onClose}>
            {t("cancel")}
          </button>
          <button className="button primary" disabled={busy}>
            {busy ? <LoaderCircle size={18} className="spin" /> : t("save")}
          </button>
        </div>
      </form>
    </Modal>
  );
}
function GenerateModal({
  onClose,
  onGenerated,
  mode,
}: {
  onClose: () => void;
  onGenerated: (g: any) => void;
  mode: GameMode;
}) {
  const { t, lang } = useI18n(),
    { error } = useApp();
  const [file, setFile] = useState<File | null>(null),
    [count, setCount] = useState(8),
    [seconds, setSeconds] = useState(30),
    [busy, setBusy] = useState(false),
    [drag, setDrag] = useState(false);
  return (
    <Modal
      onClose={() => {
        if (!busy) onClose();
      }}
    >
      <span className="eyebrow">R404M · AI</span>
      <h2>{t("generate")}</h2>
      <p className="muted">{t(mode === "quiz" ? "quizMode" : mode)}</p>
      <form
        className="form-stack"
        onSubmit={async (e) => {
          e.preventDefault();
          if (!file) return;
          setBusy(true);
          const form = new FormData();
          form.append("file", file);
          form.append("count", String(count));
          form.append("language", lang);
          form.append("mode", mode);
          form.append("seconds", String(seconds));
          try {
            onGenerated(
              await api("/games/generate", { method: "POST", body: form }),
            );
            onClose();
          } catch (e) {
            error(e);
          } finally {
            setBusy(false);
          }
        }}
      >
        <label
          className={"upload-area " + (drag ? "drag" : "")}
          onDragOver={(e) => {
            e.preventDefault();
            setDrag(true);
          }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDrag(false);
            setFile(e.dataTransfer.files[0] || null);
          }}
        >
          <Upload size={28} strokeWidth={1} />
          <strong>{file?.name || t("upload")}</strong>
          <span>{t("uploadHint")}</span>
          <input
            type="file"
            accept=".pdf,.pptx,.docx,.txt"
            disabled={busy}
            onChange={(e) => setFile(e.target.files?.[0] || null)}
          />
        </label>
        <label>
          {t("questionCount")}
          <input
            type="number"
            min={3}
            max={30}
            value={count}
            onChange={(e) => setCount(Number(e.target.value))}
          />
        </label>
        {busy && (
          <p className="generating">
            <LoaderCircle size={18} className="spin" />
            {t("generating")}
          </p>
        )}
        <label>
          {t("seconds")}
          <input
            type="number"
            min={5}
            max={120}
            required
            value={seconds}
            onChange={(e) => setSeconds(Number(e.target.value))}
          />
        </label>
        {mode === "standing" && (
          <small className="muted">{t("shortOptions")}</small>
        )}
        <button
          className="button primary"
          disabled={
            !file ||
            busy ||
            count < 3 ||
            count > 30 ||
            seconds < 5 ||
            seconds > 120
          }
        >
          {t("generateAction")}
        </button>
      </form>
    </Modal>
  );
}
export function Games() {
  const { t } = useI18n(),
    { user, error } = useApp(),
    navigate = useNavigate();
  const [games, setGames] = useState<any[] | null>(null),
    [mode, setMode] = useState<GameMode>("quiz"),
    [rooms, setRooms] = useState<any[]>([]),
    [editor, setEditor] = useState<any>(null),
    [generate, setGenerate] = useState(false),
    [busy, setBusy] = useState("");
  const load = () => {
    if (user?.role === "teacher") api("/games").then(setGames).catch(error);
    api("/rooms").then(setRooms).catch(error);
  };
  useEffect(() => {
    load();
  }, []);
  async function launch(id: string) {
    setBusy(id);
    try {
      const room = await post("/rooms", { game_id: id });
      navigate("/room/" + room.id);
    } catch (e) {
      error(e);
    } finally {
      setBusy("");
    }
  }
  return (
    <div className="container page">
      <PageHead
        eyebrow="R404M · PLAY TO DISCOVER"
        title={t("rHeading")}
        copy={t("rCopy")}
      />
      {user?.role === "teacher" && <ModeCards mode={mode} onChange={setMode} />}
      <section className="game-entry">
        <div>
          <span className="eyebrow">{t("letsPlay")}</span>
          <h2>{t("joinGame")}</h2>
          <JoinForm />
        </div>
        <div className="game-entry-copy">
          {user?.role === "teacher" ? (
            <>
              <h2>{t("newGame")}</h2>
              <p>{t("emptyGamesCopy")}</p>
              <div className="row">
                <button
                  className="button primary"
                  onClick={() => setGenerate(true)}
                >
                  {t("generate")}
                </button>
                <button
                  className="button outline"
                  onClick={() => setEditor({ mode })}
                >
                  <Plus size={16} />
                  {t("manual")}
                </button>
              </div>
            </>
          ) : (
            <>
              <Users size={36} strokeWidth={1} />
              <h2>{t("learnTogether")}</h2>
              <p>{t("teacherHint")}</p>
            </>
          )}
        </div>
      </section>
      {user?.role === "teacher" && (
        <section className="library">
          <div className="section-heading">
            <h2>{t("library")}</h2>
            <span className="muted">{games?.length || 0}</span>
          </div>
          {!games ? (
            <Loading />
          ) : !games.length ? (
            <Empty title={t("emptyGames")} copy={t("emptyGamesCopy")} />
          ) : (
            <div className="game-list">
              {games.map((g) => (
                <div className="game-row" key={g.id}>
                  <div className="game-thumbnail">
                    <img src="/presentation_game.png" alt="" loading="lazy" />
                  </div>
                  <div className="game-row-title">
                    <h3>{g.title}</h3>
                    <p>
                      {g.questions.length} {t("questions")}
                      {g.mode && g.mode !== "quiz" && <> · {t(g.mode)}</>}
                    </p>
                  </div>
                  <button
                    className="icon-button"
                    aria-label={t("edit")}
                    onClick={() => setEditor(g)}
                  >
                    <Pencil size={17} />
                  </button>
                  <button
                    className="button primary small"
                    disabled={busy === g.id}
                    onClick={() => launch(g.id)}
                  >
                    <Play size={14} />
                    {t("launch")}
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>
      )}
      {rooms.length > 0 && (
        <section className="rooms-section">
          <div className="section-heading">
            <h2>{t("rooms")}</h2>
          </div>
          {rooms.map((r) => (
            <Link className="room-row" to={"/room/" + r.id} key={r.id}>
              <span>
                {r.title || "R404M"}
                <small>{r.code}</small>
              </span>
              <span className="tag">
                {t(
                  r.status === "question"
                    ? "running"
                    : r.status === "reveal"
                      ? "results"
                      : r.status,
                )}
              </span>
            </Link>
          ))}
        </section>
      )}
      {editor && (
        <GameEditor
          game={editor}
          onClose={() => setEditor(null)}
          onSave={load}
        />
      )}{" "}
      {generate && (
        <GenerateModal
          mode={mode}
          onClose={() => setGenerate(false)}
          onGenerated={(game) => {
            load();
            setEditor(game);
          }}
        />
      )}
    </div>
  );
}

export function RoomPage() {
  const { id } = useParams(),
    { t } = useI18n(),
    { user, error, toast } = useApp();
  const [room, setRoom] = useState<any>(null),
    [busy, setBusy] = useState(false),
    [message, setMessage] = useState(""),
    [remaining, setRemaining] = useState(0),
    [invite, setInvite] = useState(false);
  const receive = (r: any) =>
    setRoom((old: any) => {
      if (
        old &&
        ((r.revision ?? 0) < (old.revision ?? 0) ||
          ((r.revision ?? 0) === (old.revision ?? 0) &&
            Date.parse(r.server_now) < Date.parse(old.server_now)))
      )
        return old;
      return { ...r, received: performance.now() };
    });
  const load = () =>
    api("/rooms/" + id)
      .then(receive)
      .catch(error);
  useEffect(() => {
    load();
    const interval = setInterval(load, 4000);
    const handler = (e: Event) => {
      const data = (e as CustomEvent).detail;
      if (data.type === "room" && data.room.id === id) receive(data.room);
      if (data.type === "motion" && data.room_id === id)
        setRoom((old: any) => {
          if (
            !old ||
            old.status !== "question" ||
            old.question_index !== data.question_index ||
            Date.parse(data.server_now) < Date.parse(old.server_now)
          )
            return old;
          const positions = new Map(data.players.map((p: any) => [p.id, p]));
          const players = old.players.map((p: any) => ({
            ...p,
            ...((positions.get(p.id) as any) || {}),
          }));
          return {
            ...old,
            players,
            own_answer:
              players.find((p: any) => p.id === user?.id)?.choice ?? null,
            server_now: data.server_now,
            received: performance.now(),
          };
        });
      if (data.type === "connected") load();
      if (data.type === "character") load();
    };
    window.addEventListener("live-event", handler);
    return () => {
      clearInterval(interval);
      window.removeEventListener("live-event", handler);
      void post(`/rooms/${id}/leave`).catch(() => {});
    };
  }, [id, user?.id]);
  useEffect(() => {
    const tick = () => {
      if (room?.question_started && room.question) {
        const elapsed =
          (new Date(room.server_now).getTime() -
            new Date(room.question_started).getTime() +
            performance.now() -
            room.received) /
          1000;
        setRemaining(Math.max(0, room.question.seconds - elapsed));
      }
    };
    tick();
    const interval = setInterval(tick, 100);
    return () => clearInterval(interval);
  }, [room]);
  async function next() {
    setBusy(true);
    try {
      receive(await post("/rooms/" + id + "/next"));
    } catch (e) {
      error(e);
    } finally {
      setBusy(false);
    }
  }
  async function control(action: "finish" | "restart") {
    setBusy(true);
    try { receive(await post(`/rooms/${id}/control/${action}`)); }
    catch (e) { error(e); }
    finally { setBusy(false); }
  }
  async function answer(choice: number) {
    setBusy(true);
    try {
      receive(
        await post("/rooms/" + id + "/answer", {
          question_index: room.question_index,
          choice,
        }),
      );
    } catch (e) {
      error(e);
      load();
    } finally {
      setBusy(false);
    }
  }
  if (!room) return <Loading />;
  const host = user?.id === room.host_id,
    question = room.question,
    revealed = ["reveal", "finished"].includes(room.status);
  if (room.mode && room.mode !== "quiz")
    return (
      <div className="container page">
        <PixelRoom
          room={room}
          onNext={next}
          onControl={control}
          onAnswer={answer}
          busy={busy}
          onRefresh={load}
        />
      </div>
    );
  return (
    <div className="container page room-page">
      <div className="room-header">
        <Link to="/r404m" className="text-button">
          {t("back")}
        </Link>
        <span className="eyebrow">
          R404M{room.title && <> · {room.title}</>}
        </span>
        <span className="tag">{room.code}</span>
      </div>
      {host && <HostControls status={room.status} busy={busy} onNext={next} onControl={control} />}
      {room.status === "lobby" ? (
        <>
          <div className="lobby-hero">
            <span className="eyebrow">{t("shareCode")}</span>
            <h1>
              {room.code.slice(0, 3)} {room.code.slice(3)}
            </h1>
            <Copy value={room.code} />
            {host && <RoomQR code={room.code} />}
            <h2>{t("waiting")}</h2>
            {host && (
              <div className="row">
                <button
                  className="button primary"
                  disabled={busy || !room.players.length}
                  onClick={next}
                >
                  <Play size={16} />
                  {t("startGame")}
                </button>
                <button
                  className="button outline"
                  onClick={() => setInvite(true)}
                >
                  <Plus size={16} />
                  {t("invite")}
                </button>
              </div>
            )}
          </div>
          <div className="section-heading">
            <h2>
              {t("players")}{" "}
              <span className="muted">{room.players.length}</span>
            </h2>
          </div>
          {room.players.length ? (
            <div className="lobby-players">
              {room.players.map((p: any) => (
                <div key={p.id}>
                  <Avatar user={p} />
                  <span>{p.name}</span>
                </div>
              ))}
            </div>
          ) : (
            <Empty title={t("noPlayers")} />
          )}
        </>
      ) : room.status === "finished" ? (
        <div className="results">
          <Podium room={room} />
          <div className="results-list">
            {room.players.map((p: any, i: number) => (
              <div
                className={"rank-row " + (p.id === user?.id ? "is-you" : "")}
                key={p.id}
              >
                <span className="rank">
                  {String(p.rank ?? i + 1).padStart(2, "0")}
                </span>
                <Avatar user={p} />
                <strong>
                  {p.name} {p.id === user?.id && <small>{t("you")}</small>}
                </strong>
                <span>
                  {p.score} <small>{t("points")}</small>
                </span>
              </div>
            ))}
          </div>
        </div>
      ) : (
        <section className="question-stage">
          <div className="question-meta">
            <span>
              {t("question")} {room.question_index + 1} / {room.question_count}
            </span>
            <span>
              {t("answered")}: {room.answered} / {room.players.length}
            </span>
            <strong>
              <Clock3 size={17} />
              {revealed ? "—" : Math.ceil(remaining)}
            </strong>
          </div>
          <div className="question-progress">
            <i
              style={{
                width: `${revealed ? 0 : (remaining / question.seconds) * 100}%`,
              }}
            />
          </div>
          <h1>{question.text}</h1>
          <div className="answer-grid">
            {question.options.map((option: string, i: number) => (
              <button
                key={i}
                className={
                  "answer-option " +
                  (room.own_answer === i ? "chosen " : "") +
                  (revealed && question.correct === i ? "is-correct " : "") +
                  (revealed && room.own_answer === i && question.correct !== i
                    ? "is-wrong"
                    : "")
                }
                disabled={
                  host ||
                  busy ||
                  room.own_answer !== null ||
                  revealed ||
                  remaining <= 0
                }
                onClick={() => answer(i)}
              >
                <span>{String.fromCharCode(65 + i)}</span>
                <strong>{option}</strong>
                {revealed && question.correct === i && <Check size={20} />}
              </button>
            ))}
          </div>
          {room.own_answer !== null && !revealed && (
            <p className="answer-note">
              <Check size={16} />
              {t("answerSaved")}
            </p>
          )}
          {revealed && question.explanation && (
            <div className="question-explanation">
              <span className="eyebrow">{t("explanation")}</span>
              <p>{question.explanation}</p>
            </div>
          )}
          {host && (
            <button className="button primary" onClick={next} disabled={busy}>
              {t(
                room.status === "question"
                  ? "reveal"
                  : room.question_index + 1 === room.question_count
                    ? "results"
                    : "nextQuestion",
              )}
            </button>
          )}
        </section>
      )}
      <div className="room-bottom">
        <section>
          <div className="section-heading">
            <h2>{t("players")}</h2>
          </div>
          {room.players.map((p: any, i: number) => (
            <div className="room-player-row" key={p.id}>
              <span className="muted">{i + 1}</span>
              <Avatar user={p} size={32} />
              <strong>{p.name}</strong>
              <span>{p.score}</span>
            </div>
          ))}
        </section>
        <section className="room-chat">
          <div className="section-heading">
            <h2>{t("chat")}</h2>
          </div>
          <div className="messages" aria-live="polite">
            {!room.messages.length && <p className="muted">{t("empty")}</p>}
            {room.messages.map((m: any) => (
              <div className="message" key={m.id}>
                <strong>{m.name}</strong>
                <p>{m.body}</p>
              </div>
            ))}
          </div>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              if (!message.trim() || busy) return;
              setBusy(true);
              try {
                await post("/rooms/" + id + "/messages", { body: message });
                setMessage("");
                load();
              } catch (e) {
                error(e);
              } finally {
                setBusy(false);
              }
            }}
          >
            <input
              value={message}
              maxLength={500}
              placeholder={t("message")}
              aria-label={t("message")}
              required
              onChange={(e) => setMessage(e.target.value)}
            />
            <button
              className="icon-button"
              aria-label={t("send")}
              disabled={busy}
            >
              <Send size={18} />
            </button>
          </form>
        </section>
      </div>
      {invite && (
        <Modal onClose={() => setInvite(false)}>
          <h2>{t("invite")}</h2>
          <FriendList compact rooms={[room]} />
        </Modal>
      )}
    </div>
  );
}
