import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Plus,
  Check,
  X,
  UserPlus,
  Trophy,
  Award,
  Clock3,
  Flame,
  Pencil,
  Camera,
  LogOut,
  ChevronDown,
} from "lucide-react";
import { useI18n } from "../i18n";
import { useApp } from "../context";
import { api, post } from "../api";
import { PageHead, Empty, Loading, Modal, Avatar, Duration, Copy } from "../ui";
import { Stats } from "./Study";
import { CharacterCard } from "../characters/WardrobeEditor";

export function FriendList({
  compact = false,
  rooms = [],
  onChange,
}: {
  compact?: boolean;
  rooms?: any[];
  onChange?: () => void;
}) {
  const { t } = useI18n(),
    { user, error, toast } = useApp();
  const [friends, setFriends] = useState<any[] | null>(null),
    [roomId, setRoomId] = useState(""),
    [busy, setBusy] = useState("");
  const load = () => api("/friends").then(setFriends).catch(error);
  useEffect(() => {
    load();
    const timer = setInterval(load, 10000);
    const handler = (e: Event) => {
      if (["friends", "connected"].includes((e as CustomEvent).detail.type))
        load();
    };
    window.addEventListener("live-event", handler);
    return () => {
      clearInterval(timer);
      window.removeEventListener("live-event", handler);
    };
  }, []);
  const myRooms = rooms.filter(
    (r) => user?.role === "student" || r.host_id === user?.id || !r.host_id,
  );
  async function action(id: string, action: string) {
    setBusy(id);
    try {
      await api("/friends/" + id + (action === "accept" ? "/accept" : ""), {
        method: action === "accept" ? "POST" : "DELETE",
      });
      load();
      onChange?.();
    } catch (e) {
      error(e);
    } finally {
      setBusy("");
    }
  }
  if (!friends) return <Loading />;
  const accepted = friends.filter((f) => f.status === "accepted"),
    pending = friends.filter((f) => f.status === "pending");
  return (
    <>
      {!compact && pending.length > 0 && (
        <section className="friend-requests">
          <h3>{t("requests")}</h3>
          {pending.map((f) => (
            <div className="friend-row" key={f.id}>
              <Avatar user={f} />
              <div>
                <strong>{f.name}</strong>
                <small>{f.incoming ? t("requests") : t("pending")}</small>
              </div>
              {f.incoming && (
                <button
                  className="button outline small"
                  disabled={busy === f.friendship_id}
                  onClick={() => action(f.friendship_id, "accept")}
                >
                  <Check size={15} />
                  {t("accept")}
                </button>
              )}
              <button
                className="icon-button"
                aria-label={t("decline")}
                disabled={busy === f.friendship_id}
                onClick={() => action(f.friendship_id, "remove")}
              >
                <X size={17} />
              </button>
            </div>
          ))}
        </section>
      )}
      {!accepted.length ? (
        <Empty title={t("emptyFriends")} copy={t("friendHint")} />
      ) : (
        <>
          <div className="friends-list">
            {accepted.map((f) => (
              <div className="friend-row" key={f.id}>
                <Avatar user={f} />
                <div>
                  <strong>{f.name}</strong>
                  <small>
                    <span
                      className={
                        f.studying
                          ? "status-dot studying"
                          : f.online
                            ? "status-dot"
                            : ""
                      }
                    />
                    {t(
                      f.studying ? "studying" : f.online ? "online" : "offline",
                    )}
                  </small>
                </div>
                <span className="friend-id">#{f.public_id}</span>
                {f.role === "student" && myRooms.length > 0 && (
                  <button
                    className="button outline small"
                    disabled={busy === f.id}
                    onClick={async () => {
                      setBusy(f.id);
                      try {
                        await post(
                          "/rooms/" + (roomId || myRooms[0].id) + "/invite",
                          { user_id: f.id },
                        );
                        toast(t("invited"));
                      } catch (e) {
                        error(e);
                      } finally {
                        setBusy("");
                      }
                    }}
                  >
                    {t("invite")}
                  </button>
                )}
                {!compact && (
                  <button
                    className="icon-button subtle"
                    aria-label={t("remove")}
                    disabled={busy === f.friendship_id}
                    onClick={() => action(f.friendship_id, "remove")}
                  >
                    <X size={16} />
                  </button>
                )}
              </div>
            ))}
          </div>
          {myRooms.length > 1 && (
            <label className="invite-room-label">
              {t("rooms")}
              <select
                value={roomId || myRooms[0].id}
                onChange={(e) => setRoomId(e.target.value)}
              >
                {myRooms.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.title || "R404M"} · {r.code}
                  </option>
                ))}
              </select>
            </label>
          )}
        </>
      )}
    </>
  );
}
export function Friends() {
  const { t } = useI18n(),
    { user, error, toast } = useApp();
  const [add, setAdd] = useState(false),
    [id, setId] = useState(""),
    [busy, setBusy] = useState(false),
    [rooms, setRooms] = useState<any[]>([]),
    [version, setVersion] = useState(0);
  useEffect(() => {
    api("/rooms")
      .then((r) => setRooms(r.filter((r: any) => r.status === "lobby")))
      .catch(error);
  }, []);
  return (
    <div className="container page">
      <PageHead
        eyebrow="FRIENDS · BETTER TOGETHER"
        title={t("friendsHeading")}
        copy={t("friendsCopy")}
      >
        <button className="button primary" onClick={() => setAdd(true)}>
          <UserPlus size={16} />
          {t("addFriend")}
        </button>
      </PageHead>
      <div className="public-id-strip">
        <span>{t("yourId")}</span>
        <strong>#{user?.public_id}</strong>
        <Copy value={user?.public_id || ""} />
      </div>
      <FriendList key={version} rooms={rooms} />
      {add && (
        <Modal onClose={() => setAdd(false)}>
          <span className="eyebrow">STUDYOUS · FRIENDS</span>
          <h2>{t("addFriend")}</h2>
          <p className="muted">{t("friendHint")}</p>
          <form
            className="form-stack"
            onSubmit={async (e) => {
              e.preventDefault();
              setBusy(true);
              try {
                await post("/friends", { public_id: id });
                toast(t("requestSent"));
                setVersion((v) => v + 1);
                setAdd(false);
                setId("");
              } catch (e) {
                error(e);
              } finally {
                setBusy(false);
              }
            }}
          >
            <label>
              {t("publicId")}
              <input
                value={id}
                onChange={(e) =>
                  setId(
                    e.target.value.replace(/[^a-fA-F0-9]/g, "").toUpperCase(),
                  )
                }
                minLength={8}
                maxLength={8}
                pattern="[A-Fa-f0-9]{8}"
                placeholder="A1B2C3D4"
                required
                autoFocus
              />
            </label>
            <button className="button primary" disabled={busy}>
              {t("addFriend")}
            </button>
          </form>
        </Modal>
      )}
    </div>
  );
}
export function Leaderboard() {
  const { t } = useI18n(),
    { user, error } = useApp();
  const [scope, setScope] = useState("global"),
    [period, setPeriod] = useState("week"),
    [data, setData] = useState<any>(null);
  useEffect(() => {
    setData(null);
    api(`/leaderboard?scope=${scope}&period=${period}`)
      .then(setData)
      .catch(error);
  }, [scope, period]);
  return (
    <div className="container page">
      <PageHead
        eyebrow="LEADERBOARD · KEEP SHOWING UP"
        title={t("leaderboardHeading")}
        copy={t("leaderboardCopy")}
      />
      <div className="leaderboard-filters">
        <div className="segmented">
          {["global", "friends"].map((s) => (
            <button
              key={s}
              className={scope === s ? "selected" : ""}
              onClick={() => setScope(s)}
            >
              {t(s === "friends" ? "friendScope" : "global")}
            </button>
          ))}
        </div>
        <div className="segmented">
          {["day", "week", "month", "year"].map((p) => (
            <button
              key={p}
              className={period === p ? "selected" : ""}
              onClick={() => setPeriod(p)}
            >
              {t(p)}
            </button>
          ))}
        </div>
      </div>
      {!data ? (
        <Loading />
      ) : !data.entries.length ? (
        <Empty title={t("noRanking")} />
      ) : (
        <>
          <div className="rank-header">
            <span>#</span>
            <span>{t("participant")}</span>
            <span>{t("time")}</span>
          </div>
          {data.entries.map((p: any) => (
            <div
              className={"rank-row " + (p.id === user?.id ? "is-you" : "")}
              key={p.id}
            >
              <span className="rank">{String(p.rank).padStart(2, "0")}</span>
              <Avatar user={p} />
              <strong>
                {p.name}
                {p.id === user?.id && <small>{t("you")}</small>}
              </strong>
              <span>
                <Duration seconds={p.seconds} />
              </span>
            </div>
          ))}
          {data.own && (
            <div className="own-position">
              <span>{t("yourPosition")}</span>
              <strong>#{data.own.rank}</strong>
              <Duration seconds={data.own.seconds} />
            </div>
          )}
        </>
      )}
    </div>
  );
}
export function Profile() {
  const { t } = useI18n(),
    { user, setUser, error, toast, logout } = useApp();
  const [edit, setEdit] = useState(false),
    [name, setName] = useState(user?.name || ""),
    [stats, setStats] = useState<any>(null),
    [busy, setBusy] = useState(false);
  useEffect(() => {
    api("/study/stats?period=year").then(setStats).catch(error);
    api("/auth/me").then(setUser).catch(error);
  }, []);
  if (!user) return null;
  async function upload(file: File) {
    setBusy(true);
    const form = new FormData();
    form.append("file", file);
    try {
      setUser(await api("/profile/avatar", { method: "POST", body: form }));
      toast(t("savedProfile"));
    } catch (e) {
      error(e);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="container page">
      <PageHead
        eyebrow="PROFILE · YOUR OWN JOURNEY"
        title={t("profileHeading")}
      />
      <div className="profile-hero">
        <div className="profile-picture">
          <Avatar user={user} size={112} />
          <label className="avatar-upload" aria-label={t("changeAvatar")}>
            <Camera size={18} />
            <input
              type="file"
              accept="image/png,image/jpeg,image/webp"
              disabled={busy}
              onChange={(e) => {
                if (e.target.files?.[0]) upload(e.target.files[0]);
              }}
            />
          </label>
        </div>
        <div className="profile-info">
          <span className="tag">{t(user.role)}</span>
          <h2>{user.name}</h2>
          <div className="row">
            <span className="muted">#{user.public_id}</span>
            <Copy value={user.public_id} />
          </div>
          <p>{user.email}</p>
        </div>
        <button
          className="button outline profile-edit"
          aria-label={t("editProfile")}
          title={t("editProfile")}
          onClick={() => {
            setName(user.name);
            setEdit(true);
          }}
        >
          <Pencil size={16} />
          <span className="profile-edit-label">{t("editProfile")}</span>
        </button>
      </div>
      <CharacterCard />
      <section className="achievements">
        <div className="section-heading">
          <h2>{t("achievements")}</h2>
          <span className="muted">{stats?.achievements.length || 0}</span>
        </div>
        {!stats?.achievements.length ? (
          <p className="muted">{t("noAchievements")}</p>
        ) : (
          <div className="achievement-list">
            {stats.achievements.map((key: string) => (
              <div key={key}>
                <Award size={30} strokeWidth={1} />
                <span>{t(key)}</span>
              </div>
            ))}
          </div>
        )}
      </section>
      <Stats />
      <div className="logout-row">
        <button className="text-button" onClick={() => logout().catch(error)}>
          <LogOut size={16} />
          {t("logout")}
        </button>
      </div>
      {edit && (
        <Modal onClose={() => setEdit(false)}>
          <h2>{t("editProfile")}</h2>
          <form
            className="form-stack"
            onSubmit={async (e) => {
              e.preventDefault();
              setBusy(true);
              try {
                setUser(
                  await api("/auth/me", {
                    method: "PATCH",
                    body: JSON.stringify({ name }),
                  }),
                );
                setEdit(false);
                toast(t("savedProfile"));
              } catch (e) {
                error(e);
              } finally {
                setBusy(false);
              }
            }}
          >
            <label>
              {t("name")}
              <input
                value={name}
                required
                maxLength={60}
                onChange={(e) => setName(e.target.value)}
              />
            </label>
            <button className="button primary" disabled={busy}>
              {t("save")}
            </button>
          </form>
        </Modal>
      )}
    </div>
  );
}
