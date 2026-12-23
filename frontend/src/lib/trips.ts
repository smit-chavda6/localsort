import { api, plural } from "./api";
import { mainOf, subOf } from "./folders";
import { t } from "./i18n.svelte";
import { span } from "./moments";
import { app } from "./state.svelte";
import type { Trip } from "./types";

type Named = Omit<Trip, "covers">;

/** Your name for it, or one made from where and when it was. */
export function tripName(g: Named): string {
  if (g.name) return g.name;
  const places = g.places.map((p) => p.town || p.region || p.country);
  const subject = g.subject ? subOf(g.subject) ?? mainOf(g.subject) : "";
  if (g.kind === "event") {
    if (subject && places.length) return t("{what} in {place}", { what: subject, place: places[0] });
    return subject || (places.length ? t("A day in {place}", { place: places[0] }) : t("A day with many photos"));
  }
  return places.length > 1 ? t("{a} and {b}", { a: places[0], b: places[1] }) : places[0] ?? t("A trip");
}
export const tripWhen = (g: Named) => span(g.start.slice(0, 10), g.end.slice(0, 10));

type Change = { what: "rename" | "join" | "hide" | "show" | "take-out"; trips: string[]; name?: string; photos?: number[] };
/** Change a trip, with Undo. Gives back its id, which is new the first time you change it. */
export async function changeTrip(body: Change, said: string, undone: string, onid?: (id: string) => void): Promise<string> {
  const r = await api<{ id: string; undo: string }>("api/trips", body);
  app.notify(said, { undo: { label: undone, run: async () => { await api("api/trips", { undo: r.undo }); } } });
  onid?.(r.id); // before anything asks for it again
  app.version++;
  return r.id;
}
export const tripSize = (g: Named) => plural(g.photos, "photo");
