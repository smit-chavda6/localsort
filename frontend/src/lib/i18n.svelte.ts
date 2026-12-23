import { gu } from "./lang/gu";
import { hi } from "./lang/hi";

/** The app's words, in English, Hindi or Gujarati. The English text is the key, so
 *  anything without a translation simply shows in English. Folder names are never
 *  translated: they're the names of real folders on the disk. */
export type Lang = "en" | "hi" | "gu";
export type LangChoice = "auto" | Lang;
export const LANGS: [Lang, string][] = [["en", "English"], ["hi", "हिन्दी"], ["gu", "ગુજરાતી"]];
const WORDS: Record<Lang, Record<string, string> | null> = { en: null, hi, gu };

/** The first of the computer's languages that LocalSort speaks. */
function computers(): Lang {
  for (const l of navigator.languages ?? [navigator.language]) {
    const two = l.slice(0, 2).toLowerCase();
    if (two in WORDS) return two as Lang;
  }
  return "en";
}

class Language {
  choice = $state<LangChoice>("auto");
  readonly now: Lang = $derived(this.choice === "auto" ? computers() : this.choice);
  readonly computers = computers();
  /** For dates: the computer's own way in English, ordinary digits in the others. */
  readonly locale: string | undefined = $derived(this.now === "en" ? undefined : `${this.now}-IN-u-nu-latn`);
}
export const language = new Language();

export type Params = Record<string, string | number>;

/** This text in the chosen language, with {names} filled in. */
export function t(text: string, params?: Params): string {
  const out = WORDS[language.now]?.[text] ?? text;
  return params ? out.replace(/\{(\w+)\}/g, (all, k: string) => (k in params ? String(params[k]) : all)) : out;
}

/** Marks a text that is translated later, where it's shown. */
export function mark(text: string) { return text; }

export function plural(n: number, one: string, many = `${one}s`): string {
  if (language.now === "en") return `${n} ${n === 1 ? one : many}`;
  return `${n} ${t(n === 1 ? one : many)}`;
}

/** What LocalSort's engine says (progress, errors) comes in English. Texts with a name or
 *  a number inside are recognised by their shape. */
const SHAPES: [RegExp, string][] = [
  [/^Can't find the folder (.+)\.$/, mark("Can't find the folder {a}.")],
  [/^Can't find the photo folder: (.+)$/, mark("Can't find the photo folder: {a}")],
  [/^(.+) is inside the library, so LocalSort would sort its own output\.$/, mark("{a} is inside the library, so LocalSort would sort its own output.")],
  [/^File (\d+) of (\d+)$/, mark("File {a} of {b}")],
  [/^([\d:]+): sorted (\d+) new photo\(s\)\.$/, mark("{a}: sorted {b} new photos")],
  [/^([\d:]+): problem while checking: (.+)$/, mark("{a}: problem while checking: {b}")],
  [/^Use a passphrase of at least (\d+) characters/, mark("Use a passphrase of at least {a} characters.")],
  [/^The download didn't finish\./, mark("The download didn't finish. Check the internet connection and try again.")],
];
export function say(text: string): string {
  if (!text || language.now === "en") return text;
  // "Please wait: finding faces is still running."
  const busy = /^Please wait: (.)(.+) is still running\.$/.exec(text);
  if (busy) return t("Please wait: “{a}” is still running.", { a: t(busy[1].toUpperCase() + busy[2]) });
  for (const [shape, key] of SHAPES) {
    const m = shape.exec(text);
    if (m) return t(key, { a: m[1], b: m[2] ?? "" });
  }
  return t(text);
}
