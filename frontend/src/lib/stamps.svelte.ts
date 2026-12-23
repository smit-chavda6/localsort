import { SvelteMap } from "svelte/reactivity";

/** Browsers show a picture they already have when the address is the same. After a photo
 *  is turned or cropped its addresses get a new ending, everywhere it's shown. */
const stamps = new SvelteMap<number, number>();
let last = 0;
export const stampOf = (id: number) => stamps.get(id) ?? 0;
export function restamp(id: number) { stamps.set(id, ++last); }
const ending = (id: number, first: string) => (stamps.has(id) ? `${first}v=${stamps.get(id)}` : "");

/** Thumbnail address, big enough for `side` CSS pixels on this screen. */
export function thumb(id: number, side: number): string {
  return `thumb/${id}?s=${Math.ceil(side * Math.min(3, window.devicePixelRatio || 1))}${ending(id, "&")}`;
}
export function picture(id: number, full = false): string {
  return full ? `image/${id}?full=1${ending(id, "&")}` : `image/${id}${ending(id, "?")}`;
}
