import { shell } from "./shell.svelte";

/** Follow the computer's light or dark setting, unless one was chosen in Settings. */
export function applyTheme(choice: "system" | "light" | "dark") {
  const dark = choice === "dark" || (choice === "system" && matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
}
applyTheme("system");
matchMedia("(prefers-color-scheme: dark)").addEventListener("change",
  () => applyTheme(shell.state?.settings.theme ?? "system"));
