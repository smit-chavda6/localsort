import { mainOf } from "./folders";

/** Each main folder's colour. All dark enough for white text (4.5:1 or better). */
const KNOWN: Record<string, string> = {
  People: "#c2385a", Events: "#a63ba0", Food: "#b84a08", Documents: "#55677a",
  Screenshots: "#6a5acd", Nature: "#2b7a39", Travel: "#0b70b0", Pets: "#8f6208",
  Animals: "#8a5438", Vehicles: "#3f4fb5", Home: "#0c7873", Sports: "#5b730c", Art: "#8c3fc0",
};
/** For folders LocalSort or you created: always the same colour for the same name. */
const SPARE = ["#1f6f8b", "#99403d", "#7b4b94", "#7a5c1e", "#2f6b5b", "#a8326f", "#4a4a55", "#77632f", "#345c9c", "#6b3f2a"];
export const UNSURE = "#6a7178";

export function colorOf(category: string): string {
  const main = mainOf(category);
  if (main.startsWith("_") || main === "Unsure") return UNSURE;
  if (KNOWN[main]) return KNOWN[main];
  const mine = taken.get(main);
  if (mine) return mine;
  let h = 0;
  for (const ch of main) h = (h * 31 + ch.codePointAt(0)!) >>> 0;
  // Two of your folders never share a colour while there are colours left.
  const used = new Set(taken.values());
  const order = SPARE.map((_, i) => SPARE[(h + i) % SPARE.length]);
  const color = order.find((c) => !used.has(c)) ?? order[0];
  taken.set(main, color);
  return color;
}

const taken = new Map<string, string>();
/** Hand out colours in a fixed order, so they're the same every time you open the library. */
export function seedColors(categories: string[]) {
  for (const c of categories) colorOf(c);
}
