import { api } from "./api";
import { seedColors } from "./colors";
import { plural, t } from "./i18n.svelte";
import type { OldFolder } from "./shell.svelte";
import type { Photo, Summary, View } from "./types";

/** `run` may give back the photo as it is again, so an open viewer can show it. */
interface UndoStep { label: string; run: () => Promise<Photo | void> }

/** What a screen notes about itself, to look the same when you come back to it. */
export interface Kept { shown?: number; picked?: number[]; trip?: string; photo?: number; passed?: number[]; out?: number[] }
interface Step { view: View; top: number; kept: Kept }

/** Everything the whole screen shares: where you are, the library summary,
 *  the notice at the bottom, and what Undo would put back. */
class AppState {
  view = $state<View>({ kind: "home" });
  summary = $state<Summary | null>(null);
  /** Bumped after any change, so open views reload their photos. */
  version = $state(0);
  /** Bumped while a sort fills the library. Only counts, Home and empty lists follow
   *  it: photos you're looking at keep still, and catch up when the sort ends. */
  filling = $state(0);
  /** A sort is running; it reports its own progress. */
  sorting = false;
  toast = $state<{ text: string; error: boolean; undo: boolean } | null>(null);
  /** The full-window viewer is open: lists behind it wait before reloading. */
  viewing = $state(false);
  /** A photo Undo just put back. */
  undone = $state<{ photo: Photo } | null>(null);
  /** Folders you chose by hand lately, newest first. */
  recent = $state<string[]>([]);
  /** The month last opened from the timeline, to return to. */
  lastMonth: string | null = null;
  /** Open dialogs. */
  textPhoto = $state<Photo | null>(null);
  keysOpen = $state(false);
  exportQuery = $state<URLSearchParams | null>(null);
  picking = $state<{ title: string; current: string | null; answer: (name: string | null) => void } | null>(null);
  confirming = $state<{ title: string; text: string; ok: string; danger: boolean;
                        answer: (yes: boolean) => void } | null>(null);
  askingPath = $state<{ title: string; text: string; answer: (path: string | null) => void } | null>(null);
  /** Photos whose date or place is being corrected. */
  fixing = $state<{ ids: number[]; taken?: string | null; start?: "day" | "place"; done?: (p?: Photo) => void } | null>(null);
  /** Photos becoming a book. */
  booking = $state<{ photos: Photo[]; title: string; subtitle: string } | null>(null);
  /** Folders you sorted before, looked at and waiting for your choice. */
  teaching = $state<{ source: string; folders: OldFolder[] } | null>(null);
  private undoStack: UndoStep[] = [];
  private toastTimer: ReturnType<typeof setTimeout> | undefined;
  private knownTotal: number | null = null;

  /** The screens you came through, the last one at the end. */
  past = $state.raw<Step[]>([]);
  /** What the open screen keeps. A screen takes hold of it when it opens. */
  kept: Kept = {};
  private returning = 0;

  /** Open a screen, and remember this one for Back. */
  go(view: View) {
    if (JSON.stringify(view) !== JSON.stringify(this.view)) {
      const top = document.getElementById("main")?.scrollTop ?? 0;
      this.past = [...this.past, { view: $state.snapshot(this.view) as View, top, kept: this.kept }].slice(-60);
    }
    this.show(view, {}, 0);
  }

  /** The screen before this one, just as you left it. */
  back() {
    const to = this.past.at(-1);
    if (!to) return;
    this.past = this.past.slice(0, -1);
    this.show(to.view, to.kept, to.top);
  }

  /** Leave a screen that's finished or gone, so Back never leads to it. */
  leave(view: View) {
    if (this.past.at(-1)?.view.kind === view.kind) this.back();
    else this.show(view, {}, 0);
  }

  /** Drop steps that no longer exist (all of them, without a test). */
  forget(gone: (v: View) => boolean = () => true) {
    this.past = this.past.filter((s) => !gone(s.view));
  }

  private show(view: View, kept: Kept, top: number) {
    const turn = ++this.returning;
    const main = document.getElementById("main");
    this.kept = kept;
    this.view = view;
    main?.focus({ preventScroll: true });
    main?.scrollTo({ top: 0 });
    if (!main || !top) return;
    // The photos arrive a moment later. Hold the place until they're there, or until you scroll.
    const until = performance.now() + 4000;
    let steady = 0;
    const stop = () => { if (turn === this.returning) this.returning++; };
    const signs = ["wheel", "pointerdown", "keydown"] as const;
    for (const s of signs) window.addEventListener(s, stop, { once: true, capture: true });
    const hold = () => {
      if (turn !== this.returning || performance.now() > until || steady > 25) {
        for (const s of signs) window.removeEventListener(s, stop, { capture: true });
        return;
      }
      if (main.scrollHeight - main.clientHeight >= top - 1) steady++;
      if (Math.abs(main.scrollTop - top) > 1) main.scrollTop = top;
      requestAnimationFrame(hold);
    };
    requestAnimationFrame(hold);
  }

  async refresh() {
    const s = await api<Summary>("api/summary");
    seedColors(s.categories);
    this.summary = s;
    this.knownTotal = s.total + s.trash.count;
  }

  /** After a change: reload the summary and tell open views to reload too. */
  async changed(summary?: Summary) {
    if (summary) {
      this.summary = summary;
      this.knownTotal = summary.total + summary.trash.count;
    } else {
      await this.refresh();
    }
    this.version++;
  }

  /** A sort got further. */
  async filled() {
    await this.refresh();
    this.filling++;
  }

  /** Show photos sorted in the background, and notice when the locked folder closes itself. */
  async checkForNew() {
    if (document.hidden || !this.summary || this.sorting) return;
    try {
      const s = await api<Summary>("api/summary");
      if (this.sorting) return; // it started while we asked
      const total = s.total + s.trash.count;
      const added = this.knownTotal === null ? 0 : total - this.knownTotal;
      const closed = this.summary.locked.open && !s.locked.open;
      if (added > 0 || closed) await this.changed(s);
      if (added > 0) this.notify(t("{photos} sorted", { photos: plural(added, "new photo") }));
      if (closed && this.view.kind === "locked") this.notify(t("The locked folder closed by itself"));
    } catch { /* LocalSort was closed */ }
  }

  notify(text: string, opts: { error?: boolean; undo?: UndoStep } = {}) {
    if (opts.undo) this.undoStack.push(opts.undo);
    if (this.undoStack.length > 50) this.undoStack.shift();
    this.toast = { text, error: Boolean(opts.error), undo: Boolean(opts.undo) };
    clearTimeout(this.toastTimer);
    this.toastTimer = setTimeout(() => (this.toast = null), opts.error ? 6000 : opts.undo ? 6000 : 2600);
  }

  fail(e: unknown) {
    this.notify(e instanceof Error ? e.message : String(e), { error: true });
  }

  get canUndo() { return this.undoStack.length > 0; }

  /** Choose a folder, or type a new one; null if cancelled. */
  pickFolder(title: string, current: string | null = null): Promise<string | null> {
    return new Promise((answer) => { this.picking = { title, current, answer }; });
  }

  remember(folder: string) {
    this.recent = [folder, ...this.recent.filter((f) => f !== folder)].slice(0, 6);
  }

  /** A yes/no question in a dialog of our own (the window may not show browser ones). */
  confirm(title: string, text: string, ok: string, danger = false): Promise<boolean> {
    return new Promise((answer) => { this.confirming = { title, text, ok, danger, answer }; });
  }

  /** Ask for a folder path by typing it (when there's no folder picker). */
  askPath(title: string, text: string): Promise<string | null> {
    return new Promise((answer) => { this.askingPath = { title, text, answer }; });
  }

  async undo() {
    const step = this.undoStack.pop();
    if (!step) { this.notify(t("Nothing to undo")); return; }
    try {
      const photo = await step.run();
      this.undone = photo ? { photo } : null;
      this.notify(t("Undone: {what}", { what: step.label }));
      await this.changed();
    } catch (e) {
      this.fail(e);
    }
  }
}

export const app = new AppState();
