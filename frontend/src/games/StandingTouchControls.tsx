import { useEffect, useRef, useState } from "react";
import type { PointerEvent } from "react";
import { useI18n } from "../i18n";

export function StandingTouchControls({ roomId }: { roomId: string }) {
  const { t } = useI18n();
  const pointer = useRef<number | null>(null);
  const launched = useRef(false);
  const axes = useRef({ dx: 0, dy: 0 });
  const [knob, setKnob] = useState({ x: 0, y: 0 });
  const send = (dx: number, dy: number, jump = false) => {
    window.dispatchEvent(
      new CustomEvent("standing-control", {
        detail: { roomId, dx, dy, jump, assist: true },
      }),
    );
  };
  const move = (e: PointerEvent<HTMLDivElement>) => {
    if (e.pointerId !== pointer.current) return;
    e.preventDefault();
    const box = e.currentTarget.getBoundingClientRect();
    const x = (e.clientX - box.x - box.width / 2) / 42;
    const y = (e.clientY - box.y - box.height / 2) / 42;
    const length = Math.hypot(x, y);
    const scale = Math.max(1, length);
    const dx = length < 0.18 ? 0 : x / scale;
    const dy = length < 0.18 ? 0 : y / scale;
    axes.current = { dx, dy };
    setKnob({ x: dx * 32, y: dy * 32 });
    const jump = !launched.current && length >= 0.55;
    if (jump) launched.current = true;
    send(dx, dy, jump);
  };
  const release = () => {
    pointer.current = null;
    launched.current = false;
    axes.current = { dx: 0, dy: 0 };
    setKnob({ x: 0, y: 0 });
    send(0, 0);
  };
  useEffect(() => {
    const stop = () => release();
    const visibility = () => {
      if (document.hidden) stop();
    };
    window.addEventListener("blur", stop);
    document.addEventListener("visibilitychange", visibility);
    return () => {
      window.removeEventListener("blur", stop);
      document.removeEventListener("visibilitychange", visibility);
      send(0, 0);
    };
  }, [roomId]);
  return (
    <div className="standing-touch-controls">
      <div
        className={
          "standing-joystick" + (pointer.current !== null ? " active" : "")
        }
        role="group"
        aria-label={t("moveStick")}
        onPointerDown={(e) => {
          if (pointer.current !== null) return;
          pointer.current = e.pointerId;
          launched.current = false;
          e.currentTarget.setPointerCapture(e.pointerId);
          move(e);
        }}
        onPointerMove={move}
        onPointerUp={(e) => {
          if (pointer.current === e.pointerId) release();
        }}
        onPointerCancel={(e) => {
          if (pointer.current === e.pointerId) release();
        }}
        onLostPointerCapture={(e) => {
          if (pointer.current === e.pointerId) release();
        }}
      >
        <span className="joystick-guide" aria-hidden="true">
          ↖ ↗<br />↙ ↘
        </span>
        <span
          className="joystick-knob"
          style={{ transform: `translate(${knob.x}px, ${knob.y}px)` }}
        />
      </div>
      <div className="standing-touch-action">
        <button
          type="button"
          className="standing-touch-jump"
          onPointerDown={(e) => {
            e.preventDefault();
            e.currentTarget.setPointerCapture(e.pointerId);
            send(axes.current.dx, axes.current.dy, true);
          }}
        >
          <span aria-hidden="true">↗</span>
          {t("jump")}
        </button>
        <p>{t("standingTouchControls")}</p>
      </div>
    </div>
  );
}
