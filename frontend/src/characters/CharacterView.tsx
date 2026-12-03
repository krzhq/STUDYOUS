import { useEffect, useRef, useState } from "react";
import {
  CharacterConfig,
  CharacterPose,
  POSE_FRAME,
  FRAME_WIDTH,
  FRAME_HEIGHT,
} from "./types";
import { renderCharacterAtlas, characterKey } from "./compositor";
import { useI18n } from "../i18n";
import "./characters.css";

export function CharacterView({
  character,
  pose = "idle",
  className = "",
  label,
  onReady,
  award,
}: {
  character: CharacterConfig;
  pose?: CharacterPose;
  className?: string;
  label?: string;
  onReady?: () => void;
  award?: number;
}) {
  const { t } = useI18n(),
    ref = useRef<HTMLCanvasElement>(null),
    [ready, setReady] = useState(false),
    [failed, setFailed] = useState(false);
  const key = characterKey(character);
  useEffect(() => {
    let cancelled = false,
      interval: ReturnType<typeof setInterval> | undefined;
    setReady(false);
    setFailed(false);
    renderCharacterAtlas(character, award)
      .then((atlas) => {
        if (cancelled || !ref.current) return;
        const g = ref.current.getContext("2d")!;
        g.imageSmoothingEnabled = false;
        let tick = 0;
        const sequence = [0, 1, 0, 2, 0, 3, 0, 1];
        const draw = () => {
          if (!ref.current) return;
          const frame =
            pose === "idle"
              ? sequence[tick++ % sequence.length]
              : POSE_FRAME[pose];
          g.clearRect(0, 0, FRAME_WIDTH, FRAME_HEIGHT);
          g.drawImage(
            atlas,
            frame * FRAME_WIDTH,
            0,
            FRAME_WIDTH,
            FRAME_HEIGHT,
            0,
            0,
            FRAME_WIDTH,
            FRAME_HEIGHT,
          );
        };
        draw();
        setReady(true);
        onReady?.();
        if (
          pose === "idle" &&
          !matchMedia("(prefers-reduced-motion: reduce)").matches
        )
          interval = setInterval(draw, 340);
      })
      .catch(() => {
        if (!cancelled) setFailed(true);
      });
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, [key, pose, award]);
  return (
    <span
      className={"character-view " + className}
      data-ready={ready}
      data-pose={pose}
    >
      {!ready && !failed && (
        <span className="character-loading" aria-hidden="true" />
      )}
      <canvas
        ref={ref}
        width={FRAME_WIDTH}
        height={FRAME_HEIGHT}
        role="img"
        aria-label={label || t("yourCharacter")}
      />
      {failed && (
        <span className="character-failure" role="alert">
          {t("characterAssetsFailed")}
        </span>
      )}
    </span>
  );
}
