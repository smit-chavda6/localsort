import { app } from "./state.svelte";
import { shell } from "./shell.svelte";

/** A folder from the computer's picker, or typed in when there isn't one. */
export async function chooseFolder(title: string, text: string, start?: string): Promise<string | null> {
  if (shell.state?.pickers) return shell.pickFolder(start, title);
  return app.askPath(title, text);
}
