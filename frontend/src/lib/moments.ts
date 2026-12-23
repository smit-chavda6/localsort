import { api } from "./api";
import { language, t } from "./i18n.svelte";

/** When and where one photo was taken. */
export interface Moment {
  id: number;
  /** "2024-03-12T10:15", or "" when unknown. */
  at: string;
  /** Only the file's own date was known. */
  guess: boolean;
  /** Never shown as a cover (documents, screenshots, unsure, blurry). */
  hidden: boolean;
  main: string;
  place: Place | null;
  lat: number;
  lon: number;
}
export interface Place { town: string; region: string; country: string }
export interface Moments { all: Moment[]; waiting: number }

type Row = [number, string, number, number, number, number, number | null, number | null];

export async function loadMoments(): Promise<Moments> {
  const r = await api<{ photos: Row[]; mains: string[]; places: Place[]; waiting: number }>("api/moments");
  return {
    waiting: r.waiting,
    all: r.photos.map(([id, at, guess, hidden, main, place, lat, lon]) => ({
      id, at, guess: guess === 1, hidden: hidden === 1, main: r.mains[main],
      place: r.places[place] ?? null, lat: lat ?? 0, lon: lon ?? 0,
    })),
  };
}

export const placeName = (p: Place | null) => (p ? p.town || p.region || p.country || t("At sea") : "");

const formats = new Map<string, Intl.DateTimeFormat>();
function format(name: string, how: Intl.DateTimeFormatOptions): Intl.DateTimeFormat {
  const key = `${name} ${language.locale}`;
  return formats.get(key) ?? formats.set(key, new Intl.DateTimeFormat(language.locale, how)).get(key)!;
}
const local = (key: string) => new Date(Number(key.slice(0, 4)), Number(key.slice(5, 7) || 1) - 1, Number(key.slice(8, 10) || 1));
export const monthName = (key: string) => format("month", { month: "long", year: "numeric" }).format(local(key));
export const monthShort = (m: number) => format("short", { month: "short" }).format(new Date(2023, m, 1));
export const dayName = (key: string) => format("day", { weekday: "long", day: "numeric", month: "long" }).format(local(key));
/** "10 to 14 March 2025", written the way this language does. */
export const span = (from: string, to: string) =>
  format("span", { day: "numeric", month: "long", year: "numeric" }).formatRange(local(from), local(to));

/** The photo that stands for a group: a good one from the middle, or none if all are private. */
export function cover(list: Moment[]): Moment | null {
  const open = list.filter((m) => !m.hidden);
  return open[Math.floor(open.length / 2)] ?? null;
}

/** Up to `most` photos that show what a group holds: spread over its days, in order. */
export function covers(list: Moment[], most = 4): Moment[] {
  const open = list.filter((m) => !m.hidden);
  const days = new Map<string, Moment[]>();
  for (const m of open) (days.get(m.at.slice(0, 10)) ?? days.set(m.at.slice(0, 10), []).get(m.at.slice(0, 10))!).push(m);
  // One from the middle of each day; if there are few days, more from the fullest ones.
  const spread = (from: Moment[], n: number) => (from.length <= n ? from
    : Array.from({ length: n }, (_, i) => from[Math.floor(((i + 0.5) * from.length) / n)]));
  const picked = new Set(spread([...days.values()].map((d) => d[d.length >> 1]), most));
  for (const m of spread(open.filter((x) => !picked.has(x)), most - picked.size)) picked.add(m);
  return open.filter((m) => picked.has(m)).slice(0, most);
}

/** The places in these photos, most photos first. */
export function placesIn(list: Moment[]): { place: Place; photos: Moment[] }[] {
  const by = new Map<Place, Moment[]>();
  for (const m of list) if (m.place) (by.get(m.place) ?? by.set(m.place, []).get(m.place)!).push(m);
  return [...by].map(([place, photos]) => ({ place, photos })).sort((a, b) => b.photos.length - a.photos.length);
}
