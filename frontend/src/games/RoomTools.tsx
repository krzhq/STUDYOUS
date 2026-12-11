import { useEffect, useState } from "react";
import QRCode from "qrcode";
import { useI18n } from "../i18n";

export function RoomQR({ code }: { code: string }) {
  const { t } = useI18n();
  const [image, setImage] = useState("");
  const url = `${location.origin}/join?code=${encodeURIComponent(code)}`;
  useEffect(() => {
    let active = true;
    QRCode.toDataURL(url, { width: 176, margin: 2, errorCorrectionLevel: "M" })
      .then(value => { if (active) setImage(value); }).catch(() => {});
    return () => { active = false; };
  }, [url]);
  return <a href={url} className="room-qr" aria-label={t("scanJoin")}>
    {image && <img src={image} width={176} height={176} alt={t("scanJoin")} />}
    <small>{t("scanJoin")}</small>
  </a>;
}

export function HostControls({ status, busy, onNext, onControl }: {
  status: string; busy: boolean; onNext: () => void;
  onControl: (action: "finish" | "restart") => void;
}) {
  const { t } = useI18n();
  return <div className="host-controls">
    {status === "finished" ? <button className="button primary small" disabled={busy} onClick={() => onControl("restart")}>{t("playAgain")}</button>
      : status !== "lobby" && <>
        <button className="button outline small" disabled={busy || status === "reveal"} onClick={onNext}>{t("nextQuestion")}</button>
        <button className="button outline small" disabled={busy} onClick={() => onControl("finish")}>{t("endGame")}</button>
      </>}
  </div>;
}
