import { useState } from "react";
import { LoaderCircle, Send } from "lucide-react";
import { post } from "./api";
import { useApp } from "./context";
import { useI18n } from "./i18n";
import { Modal } from "./ui";

export function FeedbackModal({ onClose }: { onClose: () => void }) {
  const { user, error, toast } = useApp(),
    { t } = useI18n();
  const [body, setBody] = useState(""),
    [busy, setBusy] = useState(false);
  if (!user) return null;
  return (
    <Modal onClose={onClose}>
      <h2>{t("leaveFeedback")}</h2>
      <p className="feedback-author">
        {t("feedbackFrom")} <strong>{user.name}</strong> · #{user.public_id}
      </p>
      <form
        className="form-stack"
        onSubmit={async (e) => {
          e.preventDefault();
          if (busy || !body.trim()) return;
          setBusy(true);
          try {
            await post("/feedback", { body: body.trim() });
            toast(t("feedbackThanks"));
            onClose();
          } catch (e) {
            error(e);
          } finally {
            setBusy(false);
          }
        }}
      >
        <label>
          {t("feedbackText")}
          <textarea
            autoFocus
            value={body}
            onChange={(e) => setBody(e.target.value)}
            maxLength={3000}
            rows={6}
            required
            disabled={busy}
            placeholder={t("feedbackPlaceholder")}
          />
        </label>
        <div className="feedback-count">{body.length} / 3000</div>
        <button className="button primary" disabled={busy || !body.trim()}>
          {busy ? (
            <LoaderCircle size={16} className="spin" />
          ) : (
            <Send size={16} />
          )}{" "}
          {t("sendFeedback")}
        </button>
      </form>
    </Modal>
  );
}
