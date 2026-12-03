import { useEffect, useRef, ReactNode } from "react";
import { X, LoaderCircle, LockKeyhole, BookOpen, Check } from "lucide-react";
import { useI18n } from "./i18n";
import { useApp } from "./context";
import type { User } from "./context";
import { mediaUrl } from "./endpoints";
export function Modal({
  children,
  onClose,
  wide = false,
}: {
  children: ReactNode;
  onClose: () => void;
  wide?: boolean;
}) {
  const { t } = useI18n();
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const previous = document.activeElement as HTMLElement;
    ref.current?.showModal();
    const body = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = body;
      previous?.focus();
    };
  }, []);
  return (
    <dialog
      ref={ref}
      className={"modal " + (wide ? "wide" : "")}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onClick={(e) => {
        if (e.target === ref.current) onClose();
      }}
    >
      <button
        className="icon-button modal-close"
        aria-label={t("close")}
        onClick={onClose}
      >
        <X size={20} />
      </button>
      {children}
    </dialog>
  );
}
export function Avatar({
  user,
  size = 40,
}: {
  user: Pick<User, "avatar" | "name">;
  size?: number;
}) {
  return user.avatar && /^(https?:\/\/|\/media\/)/.test(user.avatar) ? (
    <img
      className="avatar"
      src={mediaUrl(user.avatar)}
      alt={user.name}
      style={{ width: size, height: size }}
    />
  ) : (
    <span
      className="avatar"
      style={{ width: size, height: size, fontSize: size * 0.36 }}
    >
      {user.avatar || user.name?.[0]}
    </span>
  );
}
export function Loading() {
  const { t } = useI18n();
  return (
    <div className="loading">
      <LoaderCircle className="spin" />
      <span>{t("loading")}</span>
    </div>
  );
}
export function Gate({ children }: { children: ReactNode }) {
  const { user, loading, auth } = useApp();
  const { t } = useI18n();
  if (loading) return <Loading />;
  if (user) return <>{children}</>;
  return (
    <div className="gate container">
      <LockKeyhole size={32} strokeWidth={1} />
      <h1>{t("requiredLogin")}</h1>
      <p>{t("requiredCopy")}</p>
      <button className="button primary" onClick={() => auth()}>
        {t("login")}
      </button>
      <button className="text-button" onClick={() => auth("register")}>
        {t("register")}
      </button>
    </div>
  );
}
export function Empty({
  title,
  copy,
  children,
}: {
  title: string;
  copy?: string;
  children?: ReactNode;
}) {
  return (
    <div className="empty">
      <BookOpen size={30} strokeWidth={1} />
      <h3>{title}</h3>
      {copy && <p>{copy}</p>}
      {children}
    </div>
  );
}
export function PageHead({
  eyebrow,
  title,
  copy,
  children,
}: {
  eyebrow: string;
  title: string;
  copy?: string;
  children?: ReactNode;
}) {
  return (
    <div className="page-head">
      <div>
        <span className="eyebrow">{eyebrow}</span>
        <h1>{title}</h1>
        {copy && <p>{copy}</p>}
      </div>
      {children}
    </div>
  );
}
export function timeString(seconds: number) {
  seconds = Math.max(0, Math.floor(seconds));
  return [
    Math.floor(seconds / 3600),
    Math.floor(seconds / 60) % 60,
    seconds % 60,
  ]
    .map((n) => String(n).padStart(2, "0"))
    .join(":");
}
export function Duration({ seconds }: { seconds: number }) {
  const { t } = useI18n();
  return (
    <>
      {Math.floor(seconds / 3600)}
      <small> {t("hours")} </small>
      {Math.floor(seconds / 60) % 60}
      <small> {t("minutes")}</small>
    </>
  );
}
export function Copy({ value }: { value: string }) {
  const { t } = useI18n();
  const { toast, error } = useApp();
  return (
    <button
      className="text-button"
      onClick={() =>
        navigator.clipboard
          .writeText(value)
          .then(() => toast(t("copied")))
          .catch(error)
      }
    >
      {t("copy")}
    </button>
  );
}
