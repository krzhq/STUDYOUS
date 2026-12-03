import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { AnimatePresence, LayoutGroup, motion } from "framer-motion";
import { X, Check, Shuffle, RotateCcw, LoaderCircle } from "lucide-react";
import { api, ApiError } from "../api";
import { useApp } from "../context";
import { useI18n } from "../i18n";
import { CharacterView } from "./CharacterView";
import { selectBodyType, suggestedParts } from "./styling";
import {
  getCharacterCatalog,
  drawPartThumbnail,
  characterKey,
} from "./compositor";
import {
  CharacterConfig,
  CharacterCatalog,
  PartSlot,
  ColorSlot,
  CharacterPose,
  WardrobePart,
} from "./types";
import "./characters.css";

const categories: PartSlot[] = [
  "body",
  "hair",
  "eyes",
  "brows",
  "mouth",
  "top",
  "bottom",
  "shoes",
  "glasses",
  "hat",
  "accessory",
];
const colorFor: Record<PartSlot, ColorSlot> = {
  body: "skin",
  hair: "hair",
  eyes: "eyes",
  brows: "hair",
  mouth: "accent",
  top: "top",
  bottom: "bottom",
  shoes: "shoes",
  glasses: "glasses",
  hat: "hat",
  accessory: "accessory",
};
const swatches = [
  "#EAC3A5",
  "#F8DFC6",
  "#D5A886",
  "#AD7557",
  "#754B3B",
  "#452D26",
  "#241F20",
  "#F4EEE3",
  "#B2BE9C",
  "#677D6B",
  "#547580",
  "#7776A0",
  "#B88B9A",
  "#A05D57",
  "#CFB26F",
  "#8599B0",
];
function randomNumber(size: number) {
  const values = new Uint32Array(1);
  crypto.getRandomValues(values);
  return values[0] % size;
}

function PartThumb({
  part,
  color,
  accent,
}: {
  part: WardrobePart;
  color: string;
  accent: string;
}) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    let alive = true;
    const local = document.createElement("canvas");
    local.width = 112;
    local.height = 112;
    drawPartThumbnail(part, color, accent, local)
      .then(() => {
        if (alive && ref.current) {
          const g = ref.current.getContext("2d")!;
          g.imageSmoothingEnabled = false;
          g.clearRect(0, 0, 112, 112);
          g.drawImage(local, 0, 0);
        }
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [part.id, color, accent]);
  return <canvas ref={ref} width={112} height={112} aria-hidden="true" />;
}
function ColorPicker({
  value,
  onChange,
  label,
  disabled = false,
}: {
  value: string;
  onChange: (value: string) => void;
  label: string;
  disabled?: boolean;
}) {
  const { t } = useI18n();
  const [hex, setHex] = useState(value);
  useEffect(() => setHex(value), [value]);
  return (
    <div className="wardrobe-color">
      <div className="wardrobe-color-label">
        <strong>{label}</strong>
        <span>{value}</span>
      </div>
      <div className="wardrobe-swatches">
        {swatches.map((color) => (
          <button
            key={color}
            type="button"
            disabled={disabled}
            className={value === color ? "active" : ""}
            style={{ background: color }}
            title={color}
            aria-label={label + " " + color}
            aria-pressed={value === color}
            onClick={() => onChange(color)}
          />
        ))}
      </div>
      <div className="wardrobe-custom-color">
        <label className="native-color" style={{ background: value }}>
          <input
            type="color"
            disabled={disabled}
            aria-label={t("customColor") + " · " + label}
            value={value}
            onChange={(e) => onChange(e.target.value.toUpperCase())}
          />
        </label>
        <label>
          {t("hexColor")}
          <input
            className="hex-input"
            disabled={disabled}
            aria-label={t("hexColor") + " · " + label}
            value={hex}
            maxLength={7}
            spellCheck={false}
            pattern="#[0-9a-fA-F]{6}"
            onChange={(e) => {
              const next = e.target.value.toUpperCase();
              setHex(next);
              if (/^#[0-9A-F]{6}$/.test(next)) onChange(next);
            }}
            onBlur={() => setHex(value)}
          />
        </label>
      </div>
    </div>
  );
}

export function CharacterCard() {
  const { user } = useApp(),
    { t } = useI18n();
  const [open, setOpen] = useState(false),
    [count, setCount] = useState<number | null>(null);
  useEffect(() => {
    getCharacterCatalog()
      .then((c) =>
        setCount(
          Object.values(c.groups).reduce((n, items) => n + items.length, 0),
        ),
      )
      .catch(() => {});
  }, []);
  if (!user?.character) return null;
  return (
    <LayoutGroup id={"character-" + user.id}>
      <section className="character-profile">
        <motion.div
          layoutId={"character-stage-" + user.id}
          transition={{ type: "spring", stiffness: 180, damping: 28 }}
          className="character-profile-stage"
        >
          <CharacterView
            character={user.character}
            className="profile-character"
            label={user.name}
          />
          <span className="character-floor" />
        </motion.div>
        <div className="character-profile-copy">
          <span className="eyebrow">{t("yourCharacter")}</span>
          <h2>{t("characterCopy")}</h2>
          <p>{t("characterInGames")}</p>
          {count !== null && (
            <span className="character-library-count">
              {count} {t("wardrobeParts")}
            </span>
          )}
          <button className="button primary" onClick={() => setOpen(true)}>
            {t("editCharacter")}
          </button>
        </div>
      </section>
      <AnimatePresence>
        {open && <WardrobeEditor onClose={() => setOpen(false)} />}
      </AnimatePresence>
    </LayoutGroup>
  );
}

function WardrobeEditor({ onClose }: { onClose: () => void }) {
  const { user, setUser, error, toast } = useApp(),
    { t, lang } = useI18n();
  const ref = useRef<HTMLDialogElement>(null),
    busyRef = useRef(false);
  const [catalog, setCatalog] = useState<CharacterCatalog | null>(null),
    [draft, setDraft] = useState<CharacterConfig>(() =>
      structuredClone(user!.character),
    ),
    [original, setOriginal] = useState(() => characterKey(user!.character)),
    [revision, setRevision] = useState(user!.character_revision),
    [category, setCategory] = useState<PartSlot>("hair"),
    [recommend, setRecommend] = useState(false),
    [pose, setPose] = useState<CharacterPose>("idle"),
    [busy, setBusy] = useState(false),
    [loading, setLoading] = useState(true),
    [conflict, setConflict] = useState(false);
  const changed = characterKey(draft) !== original;
  useEffect(() => {
    const focus = document.activeElement as HTMLElement;
    ref.current?.showModal();
    document.body.classList.add("wardrobe-is-open");
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.classList.remove("wardrobe-is-open");
      document.body.style.overflow = previous;
      focus?.focus();
    };
  }, []);
  const reload = async () => {
    setLoading(true);
    try {
      const current = await api("/characters/me");
      setDraft(current.character);
      setOriginal(characterKey(current.character));
      setRevision(current.character_revision);
      setConflict(false);
    } catch (e) {
      error(e);
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => {
    getCharacterCatalog().then(setCatalog).catch(error);
    reload();
  }, []);
  async function save() {
    if (busyRef.current || !changed || loading || conflict) return;
    busyRef.current = true;
    setBusy(true);
    try {
      const current = await api("/characters/me", {
        method: "PUT",
        body: JSON.stringify({
          character: draft,
          character_revision: revision,
        }),
      });
      setUser({ ...user!, ...current });
      toast(t("characterSaved"));
      onClose();
    } catch (e) {
      if (e instanceof ApiError && e.code === "character_conflict")
        setConflict(true);
      else error(e);
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  }
  function randomize() {
    if (!catalog) return;
    const next = structuredClone(catalog.default);
    next.body = draft.body;
    for (const key of categories) {
      if (key === "body") continue;
      const items = suggestedParts(catalog, next.body, key);
      (next as any)[key] =
        ["hat", "glasses", "accessory"].includes(key) && randomNumber(3) === 0
          ? null
          : items[randomNumber(items.length)].id;
    }
    const skinSwatches = swatches.slice(0, 6);
    next.colors.skin = skinSwatches[randomNumber(skinSwatches.length)];
    for (const color of Object.keys(next.colors) as ColorSlot[])
      if (color !== "skin")
        next.colors[color] = swatches[randomNumber(swatches.length)];
    setDraft(next);
  }
  const colorSlot = colorFor[category],
    allItems = catalog?.groups[category] || [],
    items =
      category === "hair" && recommend
        ? allItems.filter((p) => p.recommended === draft.body)
        : allItems;
  return createPortal(
    <motion.dialog
      ref={ref}
      className="wardrobe-editor"
      aria-labelledby="wardrobe-title"
      initial={{ opacity: 0, scale: 0.97, filter: "blur(7px)" }}
      animate={{ opacity: 1, scale: 1, filter: "blur(0px)" }}
      exit={{ opacity: 0, scale: 0.985, filter: "blur(7px)" }}
      transition={{ duration: 0.28 }}
      onCancel={(e) => {
        e.preventDefault();
        if (!busyRef.current) onClose();
      }}
    >
      <header className="wardrobe-header">
        <div>
          <span className="eyebrow">STUDYOUS · {t("yourCharacter")}</span>
          <h2 id="wardrobe-title">{t("wardrobe")}</h2>
        </div>
        <span className="wardrobe-draft-status" aria-live="polite">
          {changed ? t("characterDraft") : t("characterInGames")}
        </span>
        <button
          className="icon-button"
          aria-label={t("close")}
          disabled={busy}
          onClick={onClose}
        >
          <X size={22} />
        </button>
      </header>
      <div className="wardrobe-layout">
        <section className="wardrobe-preview">
          <div className="wardrobe-preview-label">
            <span className="eyebrow">{t("characterLive")}</span>
            <strong>{user?.name}</strong>
          </div>
          <motion.div
            layoutId={"character-stage-" + user!.id}
            transition={{ type: "spring", stiffness: 180, damping: 28 }}
            className="wardrobe-character-stage"
          >
            <CharacterView
              character={draft}
              pose={pose}
              className="editor-character"
              label={user?.name}
            />
            <span className="character-floor" />
          </motion.div>
          <div className="wardrobe-preview-controls">
            <label>
              {t("characterPose")}
              <select
                aria-label={t("characterPose")}
                value={pose}
                onChange={(e) => setPose(e.target.value as CharacterPose)}
              >
                {(
                  [
                    "idle",
                    "jump",
                    "guard",
                    "reflect",
                    "hit",
                    "fall",
                    "victory",
                  ] as CharacterPose[]
                ).map((p) => (
                  <option key={p} value={p}>
                    {t("pose_" + p)}
                  </option>
                ))}
              </select>
            </label>
            <div className="wardrobe-random-row">
              <button
                className="text-button"
                onClick={randomize}
                disabled={busy || loading}
              >
                <Shuffle size={16} />
                {t("randomCharacter")}
              </button>
              <button
                className="text-button"
                disabled={busy || loading || !catalog}
                onClick={() =>
                  catalog && setDraft(structuredClone(catalog.default))
                }
              >
                <RotateCcw size={15} />
                {t("resetCharacter")}
              </button>
            </div>
          </div>
        </section>
        <section className="wardrobe-panel">
          <nav
            className="wardrobe-categories"
            aria-label={t("wardrobe")}
            role="tablist"
          >
            {categories.map((key) => (
              <button
                key={key}
                role="tab"
                aria-selected={category === key}
                aria-controls="wardrobe-items"
                id={"wardrobe-tab-" + key}
                className={category === key ? "selected" : ""}
                onClick={() => setCategory(key)}
              >
                {t("character_" + key)}
                <small>{catalog?.groups[key].length || ""}</small>
              </button>
            ))}
          </nav>
          <div className="wardrobe-panel-scroll">
            <div className="wardrobe-section-heading">
              <div>
                <h3>{t("character_" + category)}</h3>
                <p>{t("unrestrictedStyles")}</p>
              </div>
              {category === "hair" && (
                <button
                  className="text-button"
                  aria-pressed={recommend}
                  onClick={() => setRecommend(!recommend)}
                >
                  {t(recommend ? "allStyles" : "recommendedStyles")}
                </button>
              )}
            </div>
            {conflict && (
              <div className="wardrobe-conflict" role="alert">
                <p>{t("character_conflict")}</p>
                <button className="button outline small" onClick={reload}>
                  {t("reloadCharacter")}
                </button>
              </div>
            )}
            <AnimatePresence mode="wait">
              <motion.div
                key={category}
                id="wardrobe-items"
                role="tabpanel"
                aria-labelledby={"wardrobe-tab-" + category}
                className="wardrobe-items"
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -5 }}
                transition={{ duration: 0.15 }}
              >
                {["hat", "glasses", "accessory"].includes(category) && (
                  <button
                    className={
                      "wardrobe-item remove-piece " +
                      (draft[category] === null ? "selected" : "")
                    }
                    disabled={busy || loading}
                    onClick={() => setDraft({ ...draft, [category]: null })}
                  >
                    <X size={22} />
                    <span>{t("removePart")}</span>
                  </button>
                )}
                {items.map((part) => (
                  <motion.button
                    type="button"
                    whileHover={{ y: -3 }}
                    whileTap={{ scale: 0.97 }}
                    key={part.id}
                    className={
                      "wardrobe-item " +
                      (draft[category] === part.id ? "selected" : "")
                    }
                    aria-pressed={draft[category] === part.id}
                    aria-label={
                      category === "body" ? t(part.id) : part.name[lang]
                    }
                    disabled={busy || loading}
                    onClick={() =>
                      setDraft(
                        category === "body" && catalog
                          ? selectBodyType(draft, part.id, catalog)
                          : { ...draft, [category]: part.id },
                      )
                    }
                  >
                    {category === "body" ? (
                      <CharacterView
                        character={selectBodyType(draft, part.id, catalog!)}
                        className="wardrobe-body-thumbnail"
                      />
                    ) : (
                      <PartThumb
                        part={part}
                        color={draft.colors[colorSlot]}
                        accent={draft.colors.accent}
                      />
                    )}
                    <span>
                      {category === "body" ? t(part.id) : part.name[lang]}
                    </span>
                    {draft[category] === part.id && (
                      <Check className="wardrobe-selected-check" size={14} />
                    )}
                  </motion.button>
                ))}
              </motion.div>
            </AnimatePresence>
            {category !== "mouth" && (
              <ColorPicker
                disabled={busy || loading}
                value={draft.colors[colorSlot]}
                label={t("color_" + colorSlot)}
                onChange={(value) =>
                  setDraft({
                    ...draft,
                    colors: { ...draft.colors, [colorSlot]: value },
                  })
                }
              />
            )}
            {[
              "top-08",
              "top-12",
              "top-13",
              "top-15",
              "hat-05",
              "accessory-00",
            ].includes(draft[category] || "") && (
              <ColorPicker
                disabled={busy || loading}
                value={draft.colors.accent}
                label={t("color_accent")}
                onChange={(value) =>
                  setDraft({
                    ...draft,
                    colors: { ...draft.colors, accent: value },
                  })
                }
              />
            )}
          </div>
        </section>
      </div>
      <footer className="wardrobe-footer">
        <span>{t("wardrobeCopy")}</span>
        <div className="row">
          <button className="button outline" disabled={busy} onClick={onClose}>
            {t("cancel")}
          </button>
          <button
            className="button primary"
            disabled={busy || loading || !changed || conflict}
            onClick={save}
          >
            {busy ? (
              <LoaderCircle className="spin" size={18} />
            ) : (
              <Check size={16} />
            )}{" "}
            {t("save")}
          </button>
        </div>
      </footer>
    </motion.dialog>,
    document.body,
  );
}
