<script lang="ts">
  import { api, bytes, plural } from "../lib/api";
  import { folderLabel } from "../lib/folders";
  import { say, t } from "../lib/i18n.svelte";
  import { app } from "../lib/state.svelte";
  import { shell } from "../lib/shell.svelte";

  let textDlg: HTMLDialogElement;
  let keysDlg: HTMLDialogElement;
  let exportDlg: HTMLDialogElement;
  let confirmDlg: HTMLDialogElement;
  let pathDlg: HTMLDialogElement;

  // ---- text read from a photo
  let text = $state("");
  $effect(() => {
    const p = app.textPhoto;
    if (!p) return;
    text = "";
    api<{ text: string }>(`api/images/${p.id}/text`)
      .then((r) => { text = r.text || t("No text was found in this photo."); textDlg.showModal(); })
      .catch((e) => { app.fail(e); app.textPhoto = null; });
  });
  async function copy() {
    try { await navigator.clipboard.writeText(text); app.notify(t("Copied")); }
    catch { app.notify(t("Couldn't copy. Select the text and copy it instead."), { error: true }); }
  }

  // ---- keyboard help
  $effect(() => { if (app.keysOpen) keysDlg.showModal(); });

  // ---- export
  interface Preview { files: number; bytes: number; with_location: number; left_out_names: string[]; label: string }
  /** The app window asks where to save; a browser puts it in Downloads. */
  const chooses = $derived(Boolean(shell.state?.pickers));
  let keepLocation = $state(false);
  let preview = $state<Preview | null>(null);
  $effect(() => {
    const q = app.exportQuery;
    if (!q) return;
    const params = new URLSearchParams(q);
    if (keepLocation) params.set("keep_location", "1");
    api<Preview>(`api/export-preview?${params}`)
      .then((p) => { preview = p; if (!exportDlg.open) exportDlg.showModal(); })
      .catch((e) => { app.fail(e); app.exportQuery = null; });
  });
  async function download() {
    if (!app.exportQuery) return;
    const params = new URLSearchParams(app.exportQuery);
    if (keepLocation) params.set("keep_location", "1");
    if (chooses) {
      // The app window saves where you choose instead of downloading.
      try {
        const r = await shell.post<{ saved: string | null }>("export", { title: t("Save the ZIP"), query: Object.fromEntries(params) });
        if (r.saved) { exportDlg.close(); app.notify(t("Saving the ZIP…")); }
      } catch (e) { app.fail(e); }
      return;
    }
    const a = document.createElement("a");
    a.href = `export.zip?${params}`;
    a.download = "";
    document.body.append(a);
    a.click();
    a.remove();
    exportDlg.close();
    app.notify(t("Preparing the ZIP. It will appear in your Downloads folder"));
  }

  // ---- yes/no
  $effect(() => { if (app.confirming && !confirmDlg.open) confirmDlg.showModal(); });
  function answer(yes: boolean) {
    app.confirming?.answer(yes);
    app.confirming = null;
    if (confirmDlg.open) confirmDlg.close();
  }

  // ---- typed folder path (no folder picker in a browser)
  let typedPath = $state("");
  $effect(() => { if (app.askingPath && !pathDlg.open) { typedPath = ""; pathDlg.showModal(); } });
  function closePath(ok: boolean) {
    const p = typedPath.trim().replace(/^["']|["']$/g, "");
    app.askingPath?.answer(ok && p ? p : null);
    app.askingPath = null;
    if (pathDlg.open) pathDlg.close();
  }

</script>

<dialog bind:this={textDlg} onclose={() => (app.textPhoto = null)} aria-labelledby="text-title">
  <h2 id="text-title">{t("Text in this photo")}</h2>
  <p class="muted">{app.textPhoto?.name}</p>
  <pre>{text}</pre>
  <p class="muted small">{t("Read on this computer and kept only in this library's index.")}</p>
  <div class="row">
    <button class="btn" onclick={copy}>{t("Copy text")}</button>
    <button class="btn primary" onclick={() => textDlg.close()}>{t("Close")}</button>
  </div>
</dialog>

<dialog bind:this={keysDlg} onclose={() => (app.keysOpen = false)} aria-labelledby="keys-title">
  <h2 id="keys-title">{t("Keyboard shortcuts")}</h2>
  <dl class="keys">
    <dt><kbd>Enter</kbd></dt><dd>{t("Right folder: keep it there (in Quick check, the whole group)")}</dd>
    <dt><kbd>1</kbd>–<kbd>9</kbd></dt><dd>{t("Move it to that folder")}</dd>
    <dt><kbd>M</kbd></dt><dd>{t("Move it to another folder")}</dd>
    <dt><kbd>←</kbd> <kbd>→</kbd></dt><dd>{t("Previous or next photo")}</dd>
    <dt><kbd>S</kbd></dt><dd>{t("Skip this group in Quick check")}</dd>
    <dt><kbd>X</kbd></dt><dd>{t("Move to trash")}</dd>
    <dt><kbd>Z</kbd></dt><dd>{t("Undo the last decision")}</dd>
    <dt><kbd>H</kbd></dt><dd>{t("Add to Favourites, or take out")}</dd>
    <dt><kbd>R</kbd> <kbd>C</kbd></dt><dd>{t("Turn the photo, or crop it")}</dd>
    <dt><kbd>B</kbd></dt><dd>{t("Hide a face, a number or an address")}</dd>
    <dt><kbd>T</kbd></dt><dd>{t("Show the text read from the photo")}</dd>
    <dt><kbd>+</kbd> <kbd>-</kbd> <kbd>0</kbd></dt><dd>{t("Zoom in, zoom out, fit, in a photo or the map (or scroll)")}</dd>
    <dt><kbd>F</kbd></dt><dd>{t("Full screen")}</dd>
    <dt><kbd>Alt</kbd> <kbd>←</kbd></dt><dd>{t("Back to the screen before")}</dd>
    <dt><kbd>Esc</kbd></dt><dd>{t("Close the photo, or clear the selection")}</dd>
    <dt><kbd>Space</kbd></dt><dd>{t("Select a photo in a list (Shift+click for a range, Ctrl+A for all)")}</dd>
    <dt><kbd>/</kbd></dt><dd>{t("Search")}</dd>
  </dl>
  <div class="row"><button class="btn primary" onclick={() => keysDlg.close()}>{t("Close")}</button></div>
</dialog>

<dialog bind:this={exportDlg} onclose={() => { app.exportQuery = null; keepLocation = false; }}
        aria-labelledby="export-title">
  {#if preview}
    <h2 id="export-title">{t("Export {what} as ZIP", { what: folderLabel(say(preview.label)) })}</h2>
    <p>
      {#if preview.files}{t("{photos}, about {size}.", { photos: plural(preview.files, "photo"), size: bytes(preview.bytes) })} {chooses ? t("You choose where to save it.") : t("It's saved to your Downloads folder.")}
      {:else}{t("There are no photos to export here.")}{/if}
    </p>
    <label class="check"><input type="checkbox" bind:checked={keepLocation} /> {t("Keep where each photo was taken (GPS location)")}</label>
    <p class="muted small">
      {#if !keepLocation && preview.with_location}
        {t("{photos} with a location. It's removed from the copies; the pictures themselves don't change.", { photos: plural(preview.with_location, "photo") })}
      {/if}
      {#if keepLocation && preview.with_location}
        {t("Locations are kept. Anyone you share the ZIP with can see where the photos were taken.")}
      {/if}
      {#if preview.left_out_names.length}
        {t("Left out, because their location can't be removed without re-saving them: {files}.", { files: preview.left_out_names.join(", ") })}
      {/if}
      {t("Locked photos are never exported.")}
    </p>
    <div class="row">
      <button class="btn quiet" onclick={() => exportDlg.close()}>{t("Cancel")}</button>
      <button class="btn primary" onclick={download} disabled={!preview.files}>{chooses ? t("Save ZIP…") : t("Download ZIP")}</button>
    </div>
  {/if}
</dialog>

<dialog bind:this={confirmDlg} onclose={() => answer(false)} aria-labelledby="confirm-title">
  {#if app.confirming}
    <h2 id="confirm-title">{app.confirming.title}</h2>
    <p>{app.confirming.text}</p>
    <div class="row">
      <button class="btn quiet" onclick={() => answer(false)}>{t("Cancel")}</button>
      <button class={["btn", app.confirming.danger ? "erase" : "primary"]} onclick={() => answer(true)}>{app.confirming.ok}</button>
    </div>
  {/if}
</dialog>

<dialog bind:this={pathDlg} onclose={() => closePath(false)} aria-labelledby="path-title">
  <form onsubmit={(e) => { e.preventDefault(); closePath(true); }}>
    <h2 id="path-title">{app.askingPath?.title}</h2>
    <p class="muted">{app.askingPath?.text}</p>
    <label class="field">{t("Folder")}
      <input class="text" bind:value={typedPath} required autocomplete="off" spellcheck="false" />
    </label>
    <div class="row">
      <button type="button" class="btn quiet" onclick={() => closePath(false)}>{t("Cancel")}</button>
      <button class="btn primary">{t("OK")}</button>
    </div>
  </form>
</dialog>

<style>
  dialog { width: min(560px, 94vw); padding: var(--s5); border: 0; border-radius: 14px; background: var(--sheet); color: var(--ink); box-shadow: var(--shadow); }
  dialog::backdrop { background: rgba(12, 16, 19, 0.5); }
  h2 { margin: 0 0 var(--s3); font-size: var(--t-xl); }
  p { margin: 0 0 var(--s2); }
  pre { max-height: 50vh; overflow: auto; margin: var(--s3) 0; padding: var(--s4); border-radius: 10px; background: var(--sunk); white-space: pre-wrap; font: inherit; line-height: 1.5; }
  .row { display: flex; justify-content: flex-end; gap: var(--s2); margin-top: var(--s5); }
  .keys { display: grid; grid-template-columns: auto 1fr; gap: var(--s2) var(--s4); margin: var(--s3) 0 0; }
  .keys dt { white-space: nowrap; }
  .keys dd { margin: 0; }
  .field input { min-height: 44px; }
</style>
