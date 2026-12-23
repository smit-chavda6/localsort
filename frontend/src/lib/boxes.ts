import type { Edit, Hidden } from "./types";

/** The same part after turning the photo a quarter to the right. */
export const rightBox = <T extends [number, number, number, number, ...unknown[]]>([x, y, w, h, ...rest]: T): T =>
  [1 - y - h, x, h, w, ...rest] as unknown as T;

/** Hidden parts of a photo that is turned `quarters` more to the right. */
export function turnHidden(hide: Hidden[], quarters: number): Hidden[] {
  let out = hide;
  for (let i = 0; i < ((quarters % 4) + 4) % 4; i++) out = out.map(rightBox);
  return out;
}

/** An edit without empty parts; null when nothing is changed. */
export function editOf(turn: number, crop: Edit["crop"], hide: Hidden[] = []): Edit | null {
  return turn || crop || hide.length ? { turn, crop, ...(hide.length ? { hide } : {}) } : null;
}
