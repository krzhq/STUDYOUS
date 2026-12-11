import React from "react";
import ReactDOM from "react-dom/client";
import {
  BrowserRouter,
  Routes,
  Route,
  NavLink,
  Link,
  useLocation,
  useNavigate,
} from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { Menu, X, Bell, LogIn, ChevronDown, MessageSquare } from "lucide-react";
import { FeedbackModal } from "./Feedback";
import { I18nProvider, useI18n, Lang } from "./i18n";
import { AppProvider, useApp } from "./context";
import { Avatar, Gate } from "./ui";
import { Home, JoinForm } from "./pages/Home";
import { NotFound } from "./pages/NotFound";
import { Ceo } from "./pages/Ceo";
import { Study, StudyWhile } from "./pages/Study";
import { Games, RoomPage } from "./pages/Games";
import { Friends, Leaderboard, Profile } from "./pages/Social";
import { post, api } from "./api";
import "@fontsource/inter/400.css";
import "@fontsource/inter/500.css";
import "@fontsource/inter/600.css";
import "@fontsource/inter/700.css";
import "@fontsource/inter/800.css";
import "./style.css";

function Shell() {
  const { t, lang, setLang } = useI18n(),
    { user, auth, invitations, loadInvites, error } = useApp();
  const location = useLocation(),
    navigate = useNavigate();
  const [menu, setMenu] = React.useState(false),
    [notifications, setNotifications] = React.useState(false),
    [feedbackOpen, setFeedbackOpen] = React.useState(false);
  React.useEffect(() => {
    setMenu(false);
    setNotifications(false);
    window.scrollTo(0, 0);
  }, [location.pathname]);
  const nav = [
    ["/", "home"],
    ["/r404m", "R404M"],
    ["/study", "study"],
    ["/while", "while"],
    ["/leaderboard", "leaderboard"],
    ["/friends", "friends"],
    ["/profile", "profile"],
  ];
  async function join(code: string) {
    try {
      const room = await post("/rooms/join", { code });
      navigate("/room/" + room.id);
      setNotifications(false);
      loadInvites();
    } catch (e) {
      error(e);
    }
  }
  if (location.pathname.replace(/\/$/, "") === "/ceo") return <Ceo />;
  return (
    <>
      <header className="header">
        <div className="header-inner">
          <Link
            to="/"
            className="brand brand-image"
            aria-label={lang === "en" ? "Studyous" : "Стадиус"}
          >
            <img
              src={lang === "en" ? "/avatar_eng.png" : "/avatar.png"}
              alt={lang === "en" ? "Studyous" : "Стадиус"}
            />
          </Link>
          <nav
            className={menu ? "navigation open" : "navigation"}
            aria-label={t("mainNav")}
          >
            {nav.map(([url, key]) => (
              <NavLink key={url} to={url} end={url === "/"}>
                {key === "R404M" ? key : t(key)}
              </NavLink>
            ))}
          </nav>
          <div className="header-actions">
            <div className="language">
              <select
                value={lang}
                onChange={(e) => setLang(e.target.value as Lang)}
                aria-label={t("language")}
              >
                <option value="en">EN</option>
                <option value="ru">RU</option>
                <option value="kz">KZ</option>
              </select>
              <ChevronDown size={12} />
            </div>
            {user ? (
              <>
                <div className="notification-wrap">
                  <button
                    className="icon-button"
                    aria-label={t("invitation")}
                    onClick={() => setNotifications(!notifications)}
                  >
                    <Bell size={19} />
                    {invitations.length > 0 && (
                      <span className="badge-count">{invitations.length}</span>
                    )}
                  </button>
                  {notifications && (
                    <div className="notification-panel">
                      <h3>{t("invitation")}</h3>
                      {!invitations.length && <p>{t("empty")}</p>}
                      {invitations.map((i) => (
                        <div className="invite-item" key={i.id}>
                          <p>{i.host}</p>
                          <strong>{i.code}</strong>
                          <div className="row">
                            <button
                              className="button primary small"
                              onClick={() => join(i.code)}
                            >
                              {t("join")}
                            </button>
                            <button
                              className="text-button"
                              onClick={() =>
                                api("/invitations/" + i.id, {
                                  method: "DELETE",
                                })
                                  .then(loadInvites)
                                  .catch(error)
                              }
                            >
                              {t("decline")}
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
                <NavLink
                  to="/profile"
                  className="profile-link"
                  aria-label={t("profile")}
                >
                  <Avatar user={user} size={34} />
                </NavLink>
              </>
            ) : (
              <button className="header-login" onClick={() => auth()}>
                {t("login")}
                <LogIn size={15} />
              </button>
            )}
            <button
              className="icon-button mobile-menu"
              onClick={() => setMenu(!menu)}
              aria-label={menu ? t("close") : t("menu")}
            >
              {menu ? <X /> : <Menu />}
            </button>
          </div>
        </div>
      </header>
      <main>
        <AnimatePresence mode="wait">
          <motion.div
            key={location.pathname}
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.2 }}
          >
            <Routes location={location}>
              <Route path="/join" element={<div className="container page"><JoinForm /></div>} />
              <Route path="/" element={<Home />} />
              <Route
                path="/study"
                element={
                  <Gate>
                    <Study />
                  </Gate>
                }
              />
              <Route
                path="/while"
                element={
                  <Gate>
                    <StudyWhile />
                  </Gate>
                }
              />
              <Route
                path="/r404m"
                element={
                  user ? <Games /> : <div className="container page"><h1>{t("joinGame")}</h1><JoinForm /></div>
                }
              />
              <Route
                path="/room/:id"
                element={
                  <Gate>
                    <RoomPage />
                  </Gate>
                }
              />
              <Route
                path="/friends"
                element={
                  <Gate>
                    <Friends />
                  </Gate>
                }
              />
              <Route
                path="/leaderboard"
                element={
                  <Gate>
                    <Leaderboard />
                  </Gate>
                }
              />
              <Route
                path="/profile"
                element={
                  <Gate>
                    <Profile />
                  </Gate>
                }
              />
              <Route path="*" element={<NotFound />} />
            </Routes>
          </motion.div>
        </AnimatePresence>
      </main>
      <footer>
        <Link className="footer-wordmark" to="/">
          Studyous®
        </Link>
        <p>{t("footer")}</p>
        <span>© {new Date().getFullYear()} Studyous</span>
        <div className="footer-feedback-row">
          <button
            className="button outline small"
            onClick={() => (user ? setFeedbackOpen(true) : auth())}
          >
            <MessageSquare size={16} />
            {t("leaveFeedback")}
          </button>
        </div>
      </footer>
      {feedbackOpen && user && (
        <FeedbackModal onClose={() => setFeedbackOpen(false)} />
      )}
    </>
  );
}
ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <I18nProvider>
      <BrowserRouter>
        <AppProvider>
          <Shell />
        </AppProvider>
      </BrowserRouter>
    </I18nProvider>
  </React.StrictMode>,
);
