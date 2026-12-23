import { ApiError, api } from "./api";
import { language, plural, say, t, type LangChoice } from "./i18n.svelte";
import { app } from "./state.svelte";
import { folderLabel } from "./folders";

/** The desktop app's side of things: folders, settings and long tasks.
 *  In plain `localsort review` (no app) `state` stays null and nothing here shows. */

export interface Job {
  id: string;
  kind: "sort" | "download" | "faces" | "text" | "export" | "refile" | "ai" | "learn" | "book";
  title: string;
  state: "running" | "done" | "failed";
  step: string;
  done: number;
  total: number;
  unit: "photos" | "bytes";
  detail: string;
  folder: string;
  stopping: boolean;
  result: {
    sorted?: number; unsure?: number; duplicates?: number; errors?: number;
    new_folders?: string[]; missing?: string[];
    stopped?: boolean; found?: number;
    faces?: number; people?: number; scanned?: number;
    saved?: string; photos?: number; part?: "model" | "faces" | "ai";
    pages?: number; missing_photos?: number;
    source?: string; folders?: OldFolder[];
    moved?: number; before?: { id: number; category: string; to: string }[];
  };
  error: string | null;
}

/** A folder you sorted yourself, and where its kind of photo could go. */
export interface OldFolder { name: string; photos: number; to: string | null; why: "name" | "looks" | "yours" | "mixed" | "occasion" | "few" }

export interface Settings {
  sources: string[];
  library: string | null;
  move: boolean;
  new_folders: boolean;
  learn: boolean;
  two_folders: boolean;
  together: boolean;
  faces: boolean;
  watch: boolean;
  theme: "system" | "light" | "dark";
  tile: number;
  on_this_day: boolean;
  language: LangChoice;
}

export interface ShellState {
  app: true;
  version: string;
  /** From the Microsoft Store, which updates it by itself. */
  store: boolean;
  pickers: boolean;
  model_ready: boolean;
  faces_ready: boolean;
  ai_ready: boolean;
  ocr_ready: boolean;
  library: string | null;
  /** The sync service that uploads the library folder, if any. */
  library_cloud: string | null;
  settings: Settings;
  watching: boolean;
  watch_note: string;
  job: Job | null;
  defaults: { photos: string | null; library: string };
}

class Shell {
  state = $state<ShellState | null>(null);
  /** False until we know whether this is the desktop app. */
  known = $state(false);
  private filledIn = 0;
  private seenJob: string | null = null;
  private timer: ReturnType<typeof setTimeout> | undefined;

  get on() { return this.state !== null; }
  get job() { return this.state?.job ?? null; }
  get busy() { return this.state?.job?.state === "running"; }

  async load() {
    try {
      this.apply(await api<ShellState>("api/app/state"));
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 404)) throw e;
      this.state = null; // plain review screen
    }
    this.known = true;
    if (this.state?.job) this.seenJob = this.state.job.state === "running" ? null : this.state.job.id;
    this.schedule();
  }

  private schedule() {
    clearTimeout(this.timer);
    if (!this.state) return;
    this.timer = setTimeout(() => this.poll(), this.busy ? 500 : 4000);
  }

  private async poll() {
    try { this.apply(await api<ShellState>("api/app/state")); }
    catch { /* LocalSort is closing */ }
    this.schedule();
  }

  private apply(s: ShellState) {
    const before = this.state?.job;
    this.state = s;
    language.choice = s.settings.language;
    const job = s.job;
    app.sorting = job?.state === "running" && job.kind === "sort";
    if (job && job.state !== "running" && this.seenJob !== job.id) {
      this.seenJob = job.id;
      this.finished(job);
    } else if (job?.state === "running" && before?.state === "running" && job.kind === "sort"
               && job.done !== before.done && Date.now() - this.filledIn > 2500) {
      this.filledIn = Date.now();
      void app.filled().catch(() => {}); // let long sorts fill in as they go
    }
  }

  /** A task just ended: refresh the library and say how it went. */
  private finished(job: Job) {
    if (job.kind !== "learn" && job.kind !== "book") void app.changed().catch(() => {});
    if (job.state === "failed") { app.notify(say(job.error ?? "") || t("Something went wrong"), { error: true }); return; }
    const r = job.result;
    if (job.kind === "sort") {
      const parts = [r.stopped ? t("Stopped after {photos}", { photos: plural(r.sorted ?? 0, "photo") }) : r.sorted ? t("Sorted {photos}", { photos: plural(r.sorted, "photo") }) : t("No new photos")];
      if (r.new_folders?.length) parts.push(`${plural(r.new_folders.length, "new folder")}: ${r.new_folders.map(folderLabel).join(", ")}`);
      if (r.errors) parts.push(t("{n} couldn't be opened", { n: r.errors }));
      if (r.missing?.length) parts.push(t("couldn't find {folders}", { folders: r.missing.join(", ") }));
      if (job.error) parts.push(say(job.error));
      app.notify(parts.join("; "), { error: Boolean(job.error) });
    } else if (job.kind === "refile") {
      const before = r.before ?? [];
      if (!before.length) { app.notify(t("Every photo is already where LocalSort would put it")); return; }
      app.notify(t("Moved {photos} to a better folder", { photos: plural(before.length, "photo") }),
        { undo: { label: t("sorted again"), run: async () => { await api("api/batch", { action: "undo", items: before }); } } });
    } else if (job.kind === "ai") {
      app.notify((r.stopped ? t("Stopped.") + " " : "") + t("Checked {photos}: {n} made with AI, or likely", { photos: plural(r.scanned ?? 0, "photo"), n: r.found ?? 0 }));
    } else if (job.kind === "faces") {
      app.notify(t("Checked {photos} for faces", { photos: plural(r.scanned ?? 0, "photo") }));
    } else if (job.kind === "text") {
      app.notify(t("Read {photos}, {n} with text. Search finds their words now", { photos: plural(r.scanned ?? 0, "photo"), n: r.found ?? 0 }));
    } else if (job.kind === "export" && r.saved) {
      app.notify(t("Saved {photos} to {file}", { photos: plural(r.photos ?? 0, "photo"), file: r.saved }));
    } else if (job.kind === "learn") {
      if (!r.stopped) app.teaching = { source: r.source!, folders: r.folders ?? [] };
    } else if (job.kind === "book" && r.saved) {
      app.notify(t("Saved the photo book, {pages}: {file}", { pages: plural(r.pages ?? 0, "page"), file: r.saved })
        + (r.missing_photos ? ". " + t("{n} couldn't be opened", { n: r.missing_photos }) : ""));
    } else if (job.kind === "download") {
      app.notify(r.part === "faces" ? t("Face grouping is ready") : r.part === "ai" ? t("The AI-picture check is ready") : t("The AI model is ready"));
    }
  }

  /** Run an app action; returns its answer (the new state for most). */
  async post<T = ShellState>(what: string, body: object = {}): Promise<T> {
    const r = await api<T>(`api/app/${what}`, body);
    if (r && typeof r === "object" && "app" in r) this.apply(r as unknown as ShellState);
    this.schedule();
    return r;
  }

  /** Ask for a folder with the computer's own picker; null if cancelled or unavailable. */
  async pickFolder(start?: string, title?: string): Promise<string | null> {
    if (!this.state?.pickers) return null;
    const r = await api<{ path: string | null }>("api/app/pick", { start, title });
    return r.path;
  }
}

export const shell = new Shell();
