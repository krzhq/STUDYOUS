import { CharacterCatalog, CharacterConfig, PartSlot } from "./types";

export function suggestedParts(
  catalog: CharacterCatalog,
  body: string,
  slot: PartSlot,
) {
  const allowed = catalog.recommendations?.[body]?.[slot];
  return allowed
    ? catalog.groups[slot].filter((part) => allowed.includes(part.id))
    : catalog.groups[slot];
}

export function selectBodyType(
  current: CharacterConfig,
  body: string,
  catalog: CharacterCatalog,
): CharacterConfig {
  const next = structuredClone(current);
  next.body = body;
  const preset = catalog.presets?.[body];
  for (const slot of [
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
  ] as PartSlot[]) {
    const selected = next[slot],
      choices = suggestedParts(catalog, body, slot);
    if (selected && !choices.some((part) => part.id === selected)) {
      (next as any)[slot] = preset?.[slot] ?? (choices[0]?.id || null);
    }
  }
  return next;
}
