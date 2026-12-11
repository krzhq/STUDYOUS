import {
  createContext,
  useContext,
  useEffect,
  useState,
  ReactNode,
  useCallback,
} from "react";
import { api, post, refresh, setToken, setSession, connectEvents, ApiError } from "./api";
import { useI18n } from "./i18n";
import type { CharacterConfig } from "./characters/types";
export interface User {
  id: string;
  public_id: string;
  name: string;
  avatar: string;
  role: "student" | "teacher";
  is_guest?: boolean;
  email?: string;
  character: CharacterConfig;
  character_revision: number;
}
export interface Timer {
  id: string;
  subject_id: string;
  mode: string;
  status: string;
  duration: number | null;
  elapsed_ms: number;
  server_now: string;
  received: number;
}
const AuthContext = createContext<any>(null);
export const useApp = () =>
  useContext(AuthContext) as {
    user: User | null;
    loading: boolean;
    setUser: (u: User | null) => void;
    auth: (mode?: string) => void;
    toast: (m: string) => void;
    error: (e: unknown) => void;
    timer: Timer | null;
    loadTimer: () => Promise<void>;
    setTimer: (t: any) => void;
    logout: () => Promise<void>;
    invitations: any[];
    loadInvites: () => Promise<void>;
  };
export function AppProvider({ children }: { children: ReactNode }) {
  const { t } = useI18n();
  const [user, setUser] = useState<User | null>(null),
    [loading, setLoading] = useState(true),
    [authMode, setAuthMode] = useState(""),
    [notice, setNotice] = useState("");
  const [timer, setTimerState] = useState<Timer | null>(null),
    [invitations, setInvitations] = useState<any[]>([]);
  const commitUser = useCallback(
    (next: User | null) =>
      setUser((previous) => {
        if (
          next &&
          previous &&
          next.id === previous.id &&
          previous.character_revision > next.character_revision
        )
          return {
            ...next,
            character: previous.character,
            character_revision: previous.character_revision,
          };
        return next;
      }),
    [],
  );
  const toast = useCallback((m: string) => {
    setNotice(m);
  }, []);
  const error = useCallback(
    (e: unknown) => {
      toast(t(e instanceof ApiError ? e.code : "unknown_error"));
    },
    [t, toast],
  );
  const setTimer = useCallback(
    (value: any) =>
      setTimerState(
        value && value.status !== "finished"
          ? { ...value, received: performance.now() }
          : null,
      ),
    [],
  );
  const loadTimer = useCallback(async () => {
    setTimer(await api("/study/session"));
  }, [setTimer]);
  const loadInvites = useCallback(async () => {
    setInvitations(await api("/invitations"));
  }, []);
  useEffect(() => {
    let active = true, running = false, failures = 0;
    let retry: ReturnType<typeof setTimeout>;
    const restore = async () => {
      if (!active || running || document.hidden) return;
      running = true;
      try {
        const next = await refresh();
        if (active) { commitUser(next); setLoading(false); failures = 0; }
      } catch {
        // Sleeping Render, offline mode and interrupted responses must not
        // turn a recoverable session into the logged-out screen.
        if (active) retry = setTimeout(restore, Math.min(15000, 1000 * 2 ** Math.min(failures++, 4)));
      } finally { running = false; }
    };
    const resume = () => { clearTimeout(retry); void restore(); };
    void restore();
    document.addEventListener("visibilitychange", resume);
    window.addEventListener("online", resume);
    window.addEventListener("pageshow", resume);
    return () => {
      active = false;
      clearTimeout(retry);
      document.removeEventListener("visibilitychange", resume);
      window.removeEventListener("online", resume);
      window.removeEventListener("pageshow", resume);
    };
  }, [commitUser]);
  useEffect(() => {
    if (!notice) return;
    const id = setTimeout(() => setNotice(""), 5000);
    return () => clearTimeout(id);
  }, [notice]);
  useEffect(() => {
    const handler = () => setUser(null);
    const otherTab = (e: StorageEvent) => {
      if (e.key === "studyous:logout") { setToken(""); setUser(null); }
    };
    window.addEventListener("signed-out", handler);
    window.addEventListener("storage", otherTab);
    return () => { window.removeEventListener("signed-out", handler); window.removeEventListener("storage", otherTab); };
  }, []);
  useEffect(() => {
    if (!user) {
      setTimer(null);
      setInvitations([]);
      return;
    }
    loadTimer().catch(() => {});
    loadInvites().catch(() => {});
    const stop = connectEvents((data) => {
      if (data.type === "character" && data.user.id === user.id)
        setUser((previous) =>
          previous &&
          data.user.character_revision >= previous.character_revision
            ? { ...previous, ...data.user }
            : previous,
        );
      if (data.type === "invitation" || data.type === "connected")
        loadInvites().catch(() => {});
      window.dispatchEvent(new CustomEvent("live-event", { detail: data }));
    });
    const interval = setInterval(() => {
      loadTimer().catch(() => {});
      loadInvites().catch(() => {});
    }, 5000);
    const visible = () => {
      if (!document.hidden) {
        loadTimer().catch(() => {});
        loadInvites().catch(() => {});
      }
    };
    document.addEventListener("visibilitychange", visible);
    return () => {
      stop();
      clearInterval(interval);
      document.removeEventListener("visibilitychange", visible);
    };
  }, [user?.id, loadTimer, loadInvites, setTimer]);
  const logout = async () => {
    await post("/auth/logout");
    setToken("");
    setUser(null);
    try { localStorage.setItem("studyous:logout", String(Date.now())); } catch { /* Private mode may disable storage. */ }
  };
  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        setUser: commitUser,
        auth: (mode = "login") => setAuthMode(mode),
        toast,
        error,
        timer,
        loadTimer,
        setTimer,
        logout,
        invitations,
        loadInvites,
      }}
    >
      {children}
      {authMode && (
        <AuthModal
          mode={authMode}
          setMode={setAuthMode}
          onClose={() => setAuthMode("")}
          onSuccess={commitUser}
        />
      )}
      <div
        className="toast"
        role="status"
        aria-live="polite"
        data-visible={!!notice}
      >
        {notice}
      </div>
    </AuthContext.Provider>
  );
}
import { X, LoaderCircle } from "lucide-react";
import { Modal } from "./ui";
function AuthModal({
  mode,
  setMode,
  onClose,
  onSuccess,
}: {
  mode: string;
  setMode: (m: string) => void;
  onClose: () => void;
  onSuccess: (u: User) => void;
}) {
  const { t } = useI18n();
  const [role, setRole] = useState("student"),
    [busy, setBusy] = useState(false),
    [failure, setFailure] = useState("");
  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setFailure("");
    const data = new FormData(e.currentTarget);
    try {
      const result = await post(
        "/auth/" + (mode === "register" ? "register" : "login"),
        {
          email: data.get("email"),
          password: data.get("password"),
          ...(mode === "register"
            ? {
                name: data.get("name"),
                role,
                timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
              }
            : {}),
        },
      );
      setSession(result);
      onSuccess(result.user);
      onClose();
    } catch (e) {
      setFailure(t(e instanceof ApiError ? e.code : "connection_error"));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal onClose={onClose}>
      <div className="auth-head">
        <span className="eyebrow">STUDYOUS</span>
        <h2>{t(mode === "register" ? "createAccount" : "welcome")}</h2>
        <p>{t("authCopy")}</p>
      </div>
      <form onSubmit={submit} className="form-stack">
        {mode === "register" && (
          <>
            <label>
              {t("name")}
              <input name="name" required maxLength={60} autoComplete="name" />
            </label>
            <label>{t("role")}</label>
            <div className="segmented">
              <button
                type="button"
                className={role === "student" ? "selected" : ""}
                onClick={() => setRole("student")}
              >
                {t("student")}
              </button>
              <button
                type="button"
                className={role === "teacher" ? "selected" : ""}
                onClick={() => setRole("teacher")}
              >
                {t("teacher")}
              </button>
            </div>
          </>
        )}
        <label>
          {t("email")}
          <input
            name="email"
            type="email"
            autoComplete="email"
            required
            maxLength={254}
          />
        </label>
        <label>
          {t("password")}
          <input
            aria-label={t("password")}
            name="password"
            type="password"
            minLength={mode === "register" ? 10 : 1}
            maxLength={128}
            autoComplete={
              mode === "register" ? "new-password" : "current-password"
            }
            required
          />
          {mode === "register" && <small>{t("passwordHint")}</small>}
        </label>
        {failure && (
          <p className="form-error" role="alert">
            {failure}
          </p>
        )}
        <button className="button primary" disabled={busy}>
          {busy ? (
            <LoaderCircle className="spin" size={18} />
          ) : (
            t(mode === "register" ? "register" : "login")
          )}
        </button>
      </form>
      <p className="auth-switch">
        {t(mode === "register" ? "haveAccount" : "noAccount")}{" "}
        <button
          className="text-button"
          onClick={() => {
            setFailure("");
            setMode(mode === "register" ? "login" : "register");
          }}
        >
          {t(mode === "register" ? "login" : "register")}
        </button>
      </p>
    </Modal>
  );
}
