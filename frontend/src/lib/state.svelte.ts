import { api } from "./api";
import type { Photo, Summary, View } from "./types";

interface UndoStep { label: string; run: () => Promise<void> }

/** Everything the whole screen shares: where you are, the library summary,
 *  the notice at the bottom, and what Undo would put back. */
class AppState {
  view = $state<View>({ kind: "todo" });
  summary = $state<Summary | null>(null);
  /** Bumped after any change, so open views reload their photos. */
  version = $state(0);
  toast = $state<{ text: string; error: boolean; undo: boolean } | null>(null);
  newPhotos = $state(0);
  /** Open dialogs. */
  textPhoto = $state<Photo | null>(null);
  keysOpen = $state(false);
  exportQuery = $state<URLSearchParams | null>(null);
  newFolder = $state<((name: string | null) => void) | null>(null);
  confirming = $state<{ title: string; text: string; ok: string; danger: boolean;
                        answer: (yes: boolean) => void } | null>(null);
  askingPath = $state<{ title: string; text: string; answer: (path: string | null) => void } | null>(null);
  private undoStack: UndoStep[] = [];
  private toastTimer: ReturnType<typeof setTimeout> | undefined;
  private knownTotal: number | null = null;

  go(view: View) {
    this.view = view;
    document.getElementById("main")?.focus({ preventScroll: true });
    window.scrollTo({ top: 0 });
  }

  async refresh() {
    const s = await api<Summary>("api/summary");
    this.summary = s;
    this.knownTotal = s.total + s.trash.count;
    this.newPhotos = 0;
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

  /** Photos added by `localsort watch` while this page is open. */
  async checkForNew() {
    if (document.hidden) return;
    try {
      const s = await api<Summary>("api/summary");
      const total = s.total + s.trash.count;
      if (this.knownTotal !== null && total > this.knownTotal) this.newPhotos = total - this.knownTotal;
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

  /** Ask for a new folder name; resolves null if cancelled. */
  askNewFolder(): Promise<string | null> {
    return new Promise((resolve) => { this.newFolder = resolve; });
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
    if (!step) { this.notify("Nothing to undo"); return; }
    try {
      await step.run();
      this.notify(`Undone: ${step.label}`);
      await this.changed();
    } catch (e) {
      this.fail(e);
    }
  }
}

export const app = new AppState();
