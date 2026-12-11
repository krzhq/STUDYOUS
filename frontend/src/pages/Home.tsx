import { useRef, useState, useEffect } from "react";
import {
  motion,
  useScroll,
  useTransform,
  useReducedMotion,
} from "framer-motion";
import { Link, useNavigate } from "react-router-dom";
import { Plus, Users, Clock3, BookOpen } from "lucide-react";
import { useI18n } from "../i18n";
import { useApp } from "../context";
import { api, post, setSession } from "../api";
import { Duration, Modal } from "../ui";
import { FriendList } from "./Social";

export function JoinForm({ onJoined }: { onJoined?: () => void }) {
  const { t } = useI18n(),
    { error, user, setUser, auth, loading } = useApp(),
    navigate = useNavigate();
  const [code, setCode] = useState(new URLSearchParams(location.search).get("code") || ""),
    [name, setName] = useState(""),
    [verified, setVerified] = useState(false),
    [busy, setBusy] = useState(false);
  return (
    <form
      className="join-form"
      onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        try {
          if (!user && !verified) {
            await api("/rooms/code/" + code);
            setVerified(true);
            return;
          }
          if (!user) {
            const session = await post("/auth/guest", { code, name });
            setSession(session);
            setUser(session.user);
          }
          const room = await post("/rooms/join", { code });
          onJoined?.();
          navigate("/room/" + room.id);
        } catch (e) {
          error(e);
        } finally {
          setBusy(false);
        }
      }}
    >
      <label>
        {t("gameCode")}
        <input
          className="code-input"
          aria-label={t("gameCode")}
          value={code}
          inputMode="numeric"
          pattern="[0-9]{6}"
          maxLength={6}
          minLength={6}
          required
          placeholder="000 000"
          onChange={(e) => { setCode(e.target.value.replace(/\D/g, "")); setVerified(false); }}
        />
        <small>{t("sixDigits")}</small>
      </label>
      {!user && verified && <label>{t("name")}<input required autoFocus maxLength={60} value={name} onChange={e => setName(e.target.value)} /></label>}
      {(!user || user.is_guest) && <p className="muted">{t("guestCharacterHint")} <button type="button" className="text-button" onClick={() => auth("register")}>{t("register")}</button></p>}
      <button className="button primary" disabled={busy || loading}>
        {t(busy ? "loading" : "join")}
      </button>
    </form>
  );
}
export function Home() {
  const { t } = useI18n(),
    { user, auth, error } = useApp(),
    navigate = useNavigate();
  const hero = useRef(null),
    reduce = useReducedMotion();
  const { scrollYProgress } = useScroll({
    target: hero,
    offset: ["start start", "end start"],
  });
  const scale = useTransform(scrollYProgress, [0, 0.65], [1, 0.83]),
    opacity = useTransform(scrollYProgress, [0, 0.45, 0.75], [1, 1, 0]),
    y = useTransform(scrollYProgress, [0, 0.8], [0, -70]);
  const [join, setJoin] = useState(false),
    [stats, setStats] = useState<any>(null),
    [rooms, setRooms] = useState<any[]>([]);
  useEffect(() => {
    if (user) {
      api("/study/stats?period=day").then(setStats).catch(error);
      api("/rooms").then(setRooms).catch(error);
    }
  }, [user?.id]);
  const start = () => (user ? navigate("/study") : auth("register"));
  return (
    <>
      <section className="hero-scroll" ref={hero}>
        <div className="hero-sticky">
          <motion.div
            style={reduce ? {} : { opacity, y }}
            className="hero-intro"
          >
            <span className="eyebrow">{t("heroEyebrow")}</span>
            <h1>
              {t("heroTitle")} <em>{t("heroEnd")}</em>
            </h1>
            <p>{t("heroDescription")}</p>
            <div className="hero-actions">
              <button className="button primary" onClick={start}>
                {t("startStudy")}
              </button>
              <button
                className="button outline"
                onClick={() => setJoin(true)}
              >
                {t("joinGame")}
              </button>
            </div>
          </motion.div>
          <motion.div
            className="focus-word"
            style={reduce ? {} : { scale, opacity }}
            aria-label="FOCUS"
          >
            <span>FOCUS</span>
          </motion.div>
          <div className="hero-bottom">
            <span>STUDYOUS — A SPACE FOR YOUR MIND.</span>
            <span>
              {t("scroll")} <span className="scroll-line" />
            </span>
          </div>
        </div>
      </section>
      {user && (
        <section className="dashboard-strip container">
          <div className="dashboard-welcome">
            <span className="eyebrow">{t("yourSpace")}</span>
            <h2>
              {t("greeting")} {user.name}.
            </h2>
          </div>
          <div>
            <span>{t("today")}</span>
            <strong>
              <Duration seconds={stats?.today_seconds || 0} />
            </strong>
          </div>
          <div>
            <span>{t("streak")}</span>
            <strong>
              {stats?.streak || 0} <small>{t("days")}</small>
            </strong>
          </div>
          <Link className="button outline" to="/study">
            {t("startStudy")}
          </Link>
        </section>
      )}
      <section className="manifesto container">
        <motion.div
          initial={{ opacity: 0, y: 30 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, amount: 0.3 }}
          transition={{ duration: 0.8 }}
        >
          <span className="eyebrow">{t("homeNote")}</span>
          <h2>{t("manifesto")}</h2>
          <div className="manifesto-bottom">
            <BookOpen size={28} strokeWidth={1} />
            <p>{t("manifestoCopy")}</p>
            <Link className="text-button" to="/study">
              {t("study")}
            </Link>
          </div>
        </motion.div>
      </section>
      <section className="game-story">
        <div className="container story-layout">
          <motion.div
            className="story-copy"
            initial={{ opacity: 0, y: 30 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true }}
            transition={{ duration: 0.7 }}
          >
            <span className="eyebrow">R404M · PLAY TO DISCOVER</span>
            <h2>{t("learnTogether")}</h2>
            <p>{t("gameCopy")}</p>
            <Link className="button primary" to="/r404m">
              {t("openR404")}
            </Link>
          </motion.div>
          <div className="game-art" aria-hidden="true">
            <div className="art-orbit orbit-one" />
            <div className="art-orbit orbit-two" />
            <div className="art-tile tile-r">R</div>
            <div className="art-tile tile-4">4</div>
            <div className="art-tile tile-0">0</div>
            <div className="art-tile tile-m">
              M<span>{t("playLearnRepeat")}</span>
            </div>
          </div>
        </div>
      </section>
      <section className="quiet-story container">
        <div className="quiet-photo">
          <img
            src="/lock_in.png"
            alt="LOCK IN"
            loading="lazy"
            decoding="async"
          />
        </div>
        <motion.div
          className="story-copy"
          initial={{ opacity: 0, y: 30 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true }}
          transition={{ duration: 0.7 }}
        >
          <span className="eyebrow">STUDY WHILE · STAY PRESENT</span>
          <h2>{t("quietTitle")}</h2>
          <p>{t("quietCopy")}</p>
          <Link className="button outline" to="/while">
            {t("openWhile")}
          </Link>
        </motion.div>
      </section>
      {user && (
        <section className="container home-social">
          <div>
            <div className="section-heading">
              <h2>{t("friends")}</h2>
              <Link to="/friends" className="text-button">
                {t("addFriend")}
              </Link>
            </div>
            <FriendList
              compact
              rooms={rooms.filter((r) => r.status === "lobby")}
            />
          </div>
          <div>
            <div className="section-heading">
              <h2>R404M</h2>
              <Link to="/r404m" className="text-button">
                {t("joinGame")}
              </Link>
            </div>
            {rooms.length ? (
              rooms.slice(0, 4).map((r) => (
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
              ))
            ) : (
              <p className="muted">{t("emptyGames")}</p>
            )}
          </div>
        </section>
      )}
      {join && (
        <Modal onClose={() => setJoin(false)}>
          <span className="eyebrow">R404M</span>
          <h2>{t("joinGame")}</h2>
          <JoinForm onJoined={() => setJoin(false)} />
        </Modal>
      )}
    </>
  );
}
