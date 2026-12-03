import { useState, useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import {
  Play,
  Pause,
  Square,
  Plus,
  Trash2,
  Maximize,
  Minimize,
  Flame,
  Snowflake,
  Clock3,
  Check,
} from "lucide-react";
import { useI18n } from "../i18n";
import { useApp } from "../context";
import { api, post } from "../api";
import { PageHead, Empty, Loading, Modal, Duration, timeString } from "../ui";

export function useTimerSeconds() {
  const { timer } = useApp();
  const [tick, setTick] = useState(0);
  useEffect(() => {
    const id = setInterval(() => setTick((t) => t + 1), 250);
    return () => clearInterval(id);
  }, []);
  let value = timer
    ? (timer.elapsed_ms +
        (timer.status === "running"
          ? Math.max(0, performance.now() - timer.received)
          : 0)) /
      1000
    : 0;
  return timer?.duration ? Math.min(value, timer.duration) : value;
}
export function AddSubject({
  onClose,
  onAdded,
}: {
  onClose: () => void;
  onAdded: () => void;
}) {
  const { t } = useI18n(),
    { error } = useApp();
  const [busy, setBusy] = useState(false);
  return (
    <Modal onClose={onClose}>
      <h2>{t("addSubject")}</h2>
      <form
        className="form-stack"
        onSubmit={async (e) => {
          e.preventDefault();
          const data = new FormData(e.currentTarget);
          setBusy(true);
          try {
            await post("/study/subjects", { name: data.get("name") });
            onAdded();
            onClose();
          } catch (e) {
            error(e);
          } finally {
            setBusy(false);
          }
        }}
      >
        <label>
          {t("subjectName")}
          <input name="name" autoFocus required maxLength={80} />
        </label>
        <button className="button primary" disabled={busy}>
          {t("save")}
        </button>
      </form>
    </Modal>
  );
}

export function Stats({ refreshKey = 0 }: { refreshKey?: number }) {
  const { t, lang } = useI18n(),
    { error } = useApp();
  const [period, setPeriod] = useState("week"),
    [stats, setStats] = useState<any>(null),
    [calendar, setCalendar] = useState<any>(null);
  useEffect(() => {
    api("/study/stats?period=" + period)
      .then(setStats)
      .catch(error);
    api("/study/stats?period=year").then(setCalendar).catch(error);
  }, [period, refreshKey]);
  if (!stats) return <Loading />;
  const max = Math.max(60, ...stats.days.map((d: any) => d.seconds));
  const bins =
    period === "year"
      ? Array.from({ length: 12 }, (_, i) => ({
          date: String(i + 1),
          seconds: stats.days
            .filter((d: any) => new Date(d.date).getMonth() === i)
            .reduce((s: number, d: any) => s + d.seconds, 0),
        }))
      : stats.days;
  const maxBar = Math.max(60, ...bins.map((d: any) => d.seconds));
  const monthFormat = new Intl.DateTimeFormat(lang === "kz" ? "kk-KZ" : lang, {
    month: "short",
  });
  const dateFormat = new Intl.DateTimeFormat(lang === "kz" ? "kk-KZ" : lang, {
    day: "numeric",
    month: "short",
  });
  return (
    <section className="stats-section">
      <div className="section-heading">
        <h2>{t("statistics")}</h2>
        <div className="segmented">
          {["day", "week", "month", "year"].map((p) => (
            <button
              key={p}
              className={p === period ? "selected" : ""}
              onClick={() => setPeriod(p)}
            >
              {t(p)}
            </button>
          ))}
        </div>
      </div>
      <div className="stats-top">
        <div className="stat-large">
          <span>{t(period)}</span>
          <strong>
            <Duration seconds={stats.total_seconds} />
          </strong>
        </div>
        <div>
          <span>{t("total")}</span>
          <strong>
            <Duration seconds={stats.lifetime_seconds} />
          </strong>
        </div>
        <div>
          <span>{t("streak")}</span>
          <strong>
            {stats.streak}
            <small> {t("days")}</small>
          </strong>
        </div>
      </div>
      <div className="stats-grid">
        <div className="chart-panel">
          <div className="bar-chart" role="img" aria-label={t("time")}>
            {bins.map((d: any, i: number) => (
              <div
                className="bar-column"
                key={d.date}
                title={`${d.date}: ${timeString(d.seconds)}`}
              >
                <div className="bar-track">
                  <div
                    className="bar-fill"
                    style={{
                      height: `${d.seconds ? Math.max(2, (d.seconds / maxBar) * 100) : 0}%`,
                    }}
                  />
                </div>
                <span>
                  {period === "year"
                    ? monthFormat.format(
                        new Date(new Date().getFullYear(), i, 1),
                      )
                    : bins.length > 10
                      ? i % 5 === 0
                        ? new Date(d.date).getDate()
                        : ""
                      : new Date(d.date).getDate()}
                </span>
              </div>
            ))}
          </div>
          {!stats.total_seconds && (
            <p className="chart-empty">{t("noStats")}</p>
          )}
        </div>
        <div className="distribution">
          <h3>{t("distribution")}</h3>
          {!stats.subjects.length && <p className="muted">{t("noStats")}</p>}
          {stats.subjects
            .sort((a: any, b: any) => b.seconds - a.seconds)
            .map((s: any, i: number) => (
              <div key={s.id} className="distribution-row">
                <div>
                  <span>{s.name}</span>
                  <span>{timeString(s.seconds)}</span>
                </div>
                <div className="distribution-track">
                  <i
                    style={{
                      width: `${Math.max(1, (s.seconds / Math.max(1, stats.total_seconds)) * 100)}%`,
                      opacity: 1 - i * 0.08,
                    }}
                  />
                </div>
              </div>
            ))}
        </div>
      </div>
      <div className="activity-section">
        <div className="section-heading">
          <h3>{t("activity")}</h3>
          <span className="muted">{new Date().getFullYear()}</span>
        </div>
        <div className="heatmap">
          {calendar?.days.map((d: any) => (
            <span
              key={d.date}
              title={`${dateFormat.format(new Date(d.date))}: ${timeString(d.seconds)}`}
              style={{
                background: d.seconds
                  ? `rgba(28,28,26,${Math.min(1, 0.2 + d.seconds / 7200)})`
                  : undefined,
              }}
            />
          ))}
        </div>
        <div className="heatmap-key">
          <span>{t("less")}</span>
          {[0.07, 0.25, 0.5, 0.75, 1].map((n) => (
            <i key={n} style={{ background: `rgba(28,28,26,${n})` }} />
          ))}
          <span>{t("more")}</span>
        </div>
      </div>
    </section>
  );
}

export function Study() {
  const { t } = useI18n(),
    { timer, setTimer, loadTimer, error, toast } = useApp();
  const seconds = useTimerSeconds();
  const [subjects, setSubjects] = useState<any[] | null>(null),
    [add, setAdd] = useState(false),
    [busy, setBusy] = useState(false),
    [version, setVersion] = useState(0);
  const load = () => api("/study/subjects").then(setSubjects).catch(error);
  useEffect(() => {
    load();
  }, []);
  async function act(action: string) {
    if (!timer) return;
    setBusy(true);
    try {
      const result = await post("/study/session/" + timer.id + "/" + action);
      setTimer(result);
      if (action === "finish") {
        toast(t("saved"));
        setVersion((v) => v + 1);
      }
    } catch (e) {
      error(e);
      loadTimer();
    } finally {
      setBusy(false);
    }
  }
  async function start(id: string) {
    setBusy(true);
    try {
      setTimer(await post("/study/session", { subject_id: id }));
      setVersion((v) => v + 1);
    } catch (e) {
      error(e);
      loadTimer();
    } finally {
      setBusy(false);
    }
  }
  const active = subjects?.find((s) => s.id === timer?.subject_id);
  return (
    <div className="container page">
      <PageHead
        eyebrow="STUDY · FIND YOUR RHYTHM"
        title={t("studyHeading")}
        copy={t("studyCopy")}
      />
      {timer && (
        <div className="active-timer">
          <div>
            <span className="eyebrow">
              <span className={timer.status === "running" ? "live-dot" : ""} />
              {t(timer?.status === "running" ? "running" : "paused")}
            </span>
            <h2>{active?.name}</h2>
          </div>
          <strong className="timer-numbers">{timeString(seconds)}</strong>
          <div className="row">
            <button
              className="button outline"
              onClick={() =>
                act(timer.status === "running" ? "pause" : "resume")
              }
              disabled={busy}
            >
              {timer.status === "running" ? (
                <Pause size={16} />
              ) : (
                <Play size={16} />
              )}{" "}
              {t(timer.status === "running" ? "pause" : "resume")}
            </button>
            <button
              className="button primary"
              onClick={() => act("finish")}
              disabled={busy}
            >
              <Square size={13} />
              {t("finish")}
            </button>
          </div>
        </div>
      )}
      <section>
        <div className="section-heading">
          <h2>{t("subjects")}</h2>
          <button className="text-button" onClick={() => setAdd(true)}>
            <Plus size={17} />
            {t("addSubject")}
          </button>
        </div>
        {!subjects ? (
          <Loading />
        ) : subjects.length ? (
          <div className="subject-list">
            {subjects.map((s, i) => (
              <div
                key={s.id}
                className={
                  "subject-row " + (timer?.subject_id === s.id ? "active" : "")
                }
              >
                <span className="subject-number">
                  {String(i + 1).padStart(2, "0")}
                </span>
                <h3>{s.name}</h3>
                {timer?.subject_id === s.id ? (
                  <span className="tag">
                    {t(timer?.status === "running" ? "running" : "paused")}
                  </span>
                ) : (
                  <button
                    className="icon-button"
                    disabled={!!timer || busy}
                    aria-label={t("start")}
                    onClick={() => start(s.id)}
                  >
                    <Play size={18} />
                  </button>
                )}
                <button
                  className="icon-button subtle"
                  disabled={timer?.subject_id === s.id}
                  aria-label={t("archive")}
                  onClick={() =>
                    api("/study/subjects/" + s.id, { method: "DELETE" })
                      .then(load)
                      .catch(error)
                  }
                >
                  <Trash2 size={15} />
                </button>
              </div>
            ))}
          </div>
        ) : (
          <Empty title={t("emptySubjects")} copy={t("emptySubjectsCopy")}>
            <button className="button outline" onClick={() => setAdd(true)}>
              {t("addSubject")}
            </button>
          </Empty>
        )}
      </section>
      <Stats refreshKey={version} />
      {add && <AddSubject onClose={() => setAdd(false)} onAdded={load} />}
    </div>
  );
}

export function StudyWhile() {
  const { t } = useI18n(),
    { timer, setTimer, loadTimer, error, toast } = useApp();
  const seconds = useTimerSeconds();
  const [mode, setMode] = useState("candle"),
    [duration, setDuration] = useState(25),
    [subjects, setSubjects] = useState<any[]>([]),
    [subject, setSubject] = useState(""),
    [add, setAdd] = useState(false),
    [busy, setBusy] = useState(false),
    [completed, setCompleted] = useState(false),
    [full, setFull] = useState(false);
  const scene = useRef<HTMLDivElement>(null),
    wasActive = useRef(false);
  const active = timer && timer.mode !== "study";
  const currentMode = active ? timer.mode : mode;
  const progress = active
    ? seconds / (timer.duration || duration * 60)
    : completed
      ? 1
      : 0;
  const load = () =>
    api("/study/subjects")
      .then((data) => {
        setSubjects(data);
        if (!subject && data.length) setSubject(data[0].id);
      })
      .catch(error);
  useEffect(() => {
    load();
  }, []);
  useEffect(() => {
    if (active) {
      wasActive.current = true;
      setCompleted(false);
      setMode(timer.mode);
    } else if (wasActive.current) {
      setCompleted(true);
      wasActive.current = false;
      toast(t("sessionComplete"));
    }
  }, [!!active]);
  useEffect(() => {
    const handler = () => setFull(!!document.fullscreenElement);
    document.addEventListener("fullscreenchange", handler);
    return () => document.removeEventListener("fullscreenchange", handler);
  }, []);
  async function start() {
    setBusy(true);
    try {
      setCompleted(false);
      setTimer(
        await post("/study/session", {
          subject_id: subject,
          mode,
          duration: duration * 60,
        }),
      );
    } catch (e) {
      error(e);
      loadTimer();
    } finally {
      setBusy(false);
    }
  }
  async function action(action: string) {
    if (!timer) return;
    setBusy(true);
    try {
      if (action === "finish") {
        wasActive.current = false;
        setCompleted(false);
      }
      setTimer(await post("/study/session/" + timer.id + "/" + action));
      if (action === "finish") toast(t("saved"));
    } catch (e) {
      error(e);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="container page focus-page">
      <PageHead
        eyebrow="STUDY WHILE · STAY PRESENT"
        title={t("focusHeading")}
      />
      <div className="focus-scene" ref={scene}>
        <div className="scene-top">
          <div className="segmented">
            {["candle", "ice"].map((m) => (
              <button
                key={m}
                disabled={!!timer}
                className={currentMode === m ? "selected" : ""}
                onClick={() => {
                  setMode(m);
                  setCompleted(false);
                }}
              >
                {m === "candle" ? <Flame size={16} /> : <Snowflake size={16} />}{" "}
                {t(m)}
              </button>
            ))}
          </div>
          <button
            className="icon-button"
            aria-label={t(full ? "exitFullscreen" : "fullscreen")}
            onClick={() => {
              const p = document.fullscreenElement
                ? document.exitFullscreen()
                : scene.current?.requestFullscreen();
              p?.catch(error);
            }}
          >
            {full ? <Minimize size={20} /> : <Maximize size={20} />}
          </button>
        </div>
        <div className={"object-stage " + currentMode} aria-hidden="true">
          {currentMode === "candle" ? (
            <>
              <div
                className="candle-photo"
                style={{
                  transform: `scaleY(${Math.max(0.035, 1 - progress * 0.965)})`,
                  opacity: progress >= 1 ? 0 : 1,
                }}
              />
              <div
                className={
                  "flame " + (timer?.status === "paused" ? "still" : "")
                }
                style={{
                  bottom: `${(1 - progress) * 76 + 13}%`,
                  opacity: active && progress < 1 ? 1 : 0,
                }}
              >
                <i />
              </div>
              <div
                className="wax-pool"
                style={{ opacity: progress, width: `${25 + progress * 55}%` }}
              />
            </>
          ) : (
            <>
              <div className="glass-photo melted" />
              <div
                className="glass-photo"
                style={{
                  opacity: 1 - progress,
                  filter: `blur(${progress * 1.5}px)`,
                }}
              />
            </>
          )}
        </div>
        <div className="scene-timer">
          <span className="eyebrow">
            {t(
              completed
                ? "sessionComplete"
                : active
                  ? timer.status === "running"
                    ? "running"
                    : "paused"
                  : currentMode,
            )}
          </span>
          <strong>
            {timeString(
              active
                ? Math.max(0, (timer.duration || 0) - seconds)
                : completed
                  ? 0
                  : duration * 60,
            )}
          </strong>
          <div className="scene-progress">
            <i style={{ width: `${progress * 100}%` }} />
          </div>
        </div>
        <div className="scene-controls">
          {active ? (
            <>
              <button
                className="button outline"
                disabled={busy}
                onClick={() =>
                  action(timer.status === "running" ? "pause" : "resume")
                }
              >
                {timer.status === "running" ? (
                  <Pause size={16} />
                ) : (
                  <Play size={16} />
                )}{" "}
                {t(timer.status === "running" ? "pause" : "resume")}
              </button>
              <button
                className="button primary"
                disabled={busy}
                onClick={() => action("finish")}
              >
                <Square size={13} />
                {t("finish")}
              </button>
            </>
          ) : timer ? (
            <p>
              {t("otherTimer")}{" "}
              <Link className="text-button" to="/study">
                {t("study")}
              </Link>
            </p>
          ) : (
            <>
              <label>
                {t("selectSubject")}
                <select
                  value={subject}
                  onChange={(e) => setSubject(e.target.value)}
                  required
                >
                  <option value="" disabled>
                    {t("selectSubject")}
                  </option>
                  {subjects.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                {t("duration")}
                <input
                  type="number"
                  min={1}
                  max={240}
                  value={duration}
                  onChange={(e) => setDuration(Number(e.target.value))}
                />
              </label>
              <button
                className="button primary"
                onClick={start}
                disabled={!subject || duration < 1 || duration > 240 || busy}
              >
                <Play size={15} />
                {t("start")}
              </button>
            </>
          )}
        </div>
        {!subjects.length && !timer && (
          <button className="text-button" onClick={() => setAdd(true)}>
            <Plus size={16} />
            {t("addSubject")}
          </button>
        )}
      </div>
      {add && <AddSubject onClose={() => setAdd(false)} onAdded={load} />}
    </div>
  );
}
