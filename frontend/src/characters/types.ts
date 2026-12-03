export type PartSlot =
  | "body"
  | "hair"
  | "eyes"
  | "brows"
  | "mouth"
  | "top"
  | "bottom"
  | "shoes"
  | "glasses"
  | "hat"
  | "accessory";
export type ColorSlot =
  | "skin"
  | "hair"
  | "eyes"
  | "top"
  | "bottom"
  | "shoes"
  | "glasses"
  | "hat"
  | "accessory"
  | "accent";
export interface CharacterConfig {
  version: 1;
  body: string;
  hair: string;
  eyes: string;
  brows: string;
  mouth: string;
  top: string;
  bottom: string;
  shoes: string;
  glasses: string | null;
  hat: string | null;
  accessory: string | null;
  colors: Record<ColorSlot, string>;
}
export interface WardrobePart {
  id: string;
  name: Record<"ru" | "en" | "kz", string>;
  atlas: string;
  index: number;
  rect: [number, number, number, number];
  trim: boolean;
  kind?: string;
  recommended?: string;
  dye?: string;
  // Source temples/eye line/crown in percent, then the target crown Y in pixels.
  hairFit?: [number, number, number, number, number];
  pieces?: {
    source: [number, number, number, number];
    rect: [number, number, number, number];
    clip?: [number, number][];
  }[];
  hairline?: number;
  scalpFit?: boolean;
  sleeves?: "short" | "long";
  handY?: number;
  neckline?: [number, number, number, number];
  neckCutout?: [number, number][];
}
export interface CharacterCatalog {
  version: number;
  frameWidth: number;
  frameHeight: number;
  frameCount: number;
  default: CharacterConfig;
  recommendations?: Record<string, Partial<Record<PartSlot, string[]>>>;
  presets?: Record<string, Partial<Record<PartSlot, string | null>>>;
  groups: Record<PartSlot, WardrobePart[]>;
  atlases: Record<string, { url: string; columns: number; rows: number }>;
}
export const FRAME_WIDTH = 128,
  FRAME_HEIGHT = 160,
  FRAME_COUNT = 10;
export type CharacterPose =
  "idle" | "hit" | "guard" | "jump" | "victory" | "fall" | "reflect";
export const POSE_FRAME: Record<CharacterPose, number> = {
  idle: 0,
  hit: 4,
  guard: 5,
  jump: 6,
  victory: 7,
  fall: 8,
  reflect: 9,
};
