import { useI18n } from "../i18n";
import { GameMode } from "./types";
import "./games.css";

export function SpritePortrait({
  skin = 0,
  victory = false,
  palette = 0,
}: {
  skin?: number;
  victory?: boolean;
  palette?: number;
}) {
  return (
    <span
      className="pixel-portrait"
      aria-hidden="true"
      style={{
        backgroundPosition: `${victory ? 100 : 0}% ${(skin / 7) * 100}%`,
        filter: palette ? `hue-rotate(${palette * 42}deg)` : undefined,
      }}
    />
  );
}
export function ModeCards({
  mode,
  onChange,
}: {
  mode: GameMode;
  onChange: (mode: GameMode) => void;
}) {
  const { t } = useI18n();
  return (
    <section className="mode-picker">
      <div className="section-heading">
        <h2>{t("chooseMode")}</h2>
        <button
          className={
            "text-button classic-mode " + (mode === "quiz" ? "chosen-mode" : "")
          }
          aria-pressed={mode === "quiz"}
          onClick={() => onChange("quiz")}
        >
          {t("quizMode")}
        </button>
      </div>
      <div className="mode-cards">
        {(["spike", "standing"] as const).map((value) => (
          <button
            key={value}
            type="button"
            className={"mode-card " + (mode === value ? "is-selected" : "")}
            aria-pressed={mode === value}
            onClick={() => onChange(value)}
          >
            <span className={"mode-preview " + value} aria-hidden="true">
              {value === "spike" ? (
                <>
                  <span className="preview-wizard">
                    <SpritePortrait />
                  </span>
                  <span className="preview-hero left">
                    <SpritePortrait skin={1} />
                  </span>
                  <span className="preview-hero right">
                    <SpritePortrait skin={2} />
                  </span>
                  <span className="preview-hp">100 HP</span>
                </>
              ) : (
                <>
                  <span className="preview-island left" />
                  <span className="preview-island right" />
                  <span className="preview-hero left">
                    <SpritePortrait skin={3} />
                  </span>
                  <span className="preview-hero right">
                    <SpritePortrait skin={4} />
                  </span>
                </>
              )}
            </span>
            <span className="mode-card-content">
              <span className="mode-card-heading">
                <strong>{t(value)}</strong>
                <span className="mode-radio" />
              </span>
              <span>{t(value === "spike" ? "spikeCopy" : "standingCopy")}</span>
            </span>
          </button>
        ))}
      </div>
    </section>
  );
}
