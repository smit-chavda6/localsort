// Checks the translations: every text in the app has one in each language, with the
// same {names} and **bold** marks, and no translation is left over. `--list` prints the texts.
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import ts from "typescript";

const files = (dir) => readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
  const p = join(dir, e.name);
  return e.isDirectory() ? (e.name === "lang" ? [] : files(p)) : /\.(svelte|ts)$/.test(p) ? [p] : [];
});
const texts = new Set();
const str = (s) => ts.transpile(`(${s})`).trim().replace(/;$/, "");
for (const f of files("src")) {
  const code = readFileSync(f, "utf8");
  const S = `("(?:[^"\\\\]|\\\\.)*"|'(?:[^'\\\\]|\\\\.)*')`;
  for (const m of code.matchAll(new RegExp(`\\b(?:t|mark)\\(\\s*${S}`, "g"))) texts.add((0, eval)(str(m[1])));
  for (const m of code.matchAll(/<Rich[^>]*?\btext=\{?"([^"]*)"/g)) texts.add(m[1]);
  for (const m of code.matchAll(new RegExp(`\\bplural\\([^"'\`]*?, ${S}(?:, ${S})?`, "g"))) {
    const one = (0, eval)(str(m[1]));
    texts.add(one).add(m[2] ? (0, eval)(str(m[2])) : `${one}s`);
  }
}
// What the engine says.
for (const line of readFileSync("engine-texts.txt", "utf8").split("\n")) if (line && !line.startsWith("#")) texts.add(line);
if (process.argv.includes("--list")) { console.log([...texts].map((x) => JSON.stringify(x)).join("\n")); process.exit(0); }

let bad = 0;
const say = (...a) => { bad++; console.error(...a); };
const marks = (s) => [...s.matchAll(/\{\w+\}|\*\*/g)].map((m) => m[0]).sort().join(" ");
for (const lang of ["hi", "gu"]) {
  const js = ts.transpileModule(readFileSync(`src/lib/lang/${lang}.ts`, "utf8"), { compilerOptions: { module: "ESNext", target: "ES2022" } }).outputText;
  const words = (await import(`data:text/javascript,${encodeURIComponent(js)}`))[lang];
  for (const x of texts) {
    if (!(x in words)) say(`${lang}: missing ${JSON.stringify(x)}`);
    else if (marks(x) !== marks(words[x])) say(`${lang}: marks differ in ${JSON.stringify(x)}`);
  }
  for (const x of Object.keys(words)) if (!texts.has(x)) say(`${lang}: not used any more ${JSON.stringify(x)}`);
}
if (bad) { console.error(`${bad} problems`); process.exit(1); }
console.log(`${texts.size} texts, all translated`);
