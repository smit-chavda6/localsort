<script lang="ts">
  import { api, bytes, plural } from "../lib/api";
  import { app } from "../lib/state.svelte";
  import { shell } from "../lib/shell.svelte";

  let textDlg: HTMLDialogElement;
  let keysDlg: HTMLDialogElement;
  let exportDlg: HTMLDialogElement;
  let folderDlg: HTMLDialogElement;
  let confirmDlg: HTMLDialogElement;
  let pathDlg: HTMLDialogElement;

  // ---- text read from a photo
  let text = $state("");
  $effect(() => {
    const p = app.textPhoto;
    if (!p) return;
    text = "";
    api<{ text: string }>(`api/images/${p.id}/text`)
      .then((r) => { text = r.text || "No text was found in this photo."; textDlg.showModal(); })
      .catch((e) => { app.fail(e); app.textPhoto = null; });
  });
  async function copy() {
    try { await navigator.clipboard.writeText(text); app.notify("Copied"); }
    catch { app.notify("Couldn't copy. Select the text and copy it instead.", { error: true }); }
  }

  // ---- keyboard help
  $effect(() => { if (app.keysOpen) keysDlg.showModal(); });

  // ---- export
  interface Preview { files: number; bytes: number; with_location: number; left_out_names: string[]; label: string }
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
    if (shell.on) {
      // The app window saves where you choose instead of downloading.
      try {
        const r = await shell.post<{ saved: string | null }>("export", { query: Object.fromEntries(params) });
        if (r.saved) { exportDlg.close(); app.notify("Saving the ZIP…"); }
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
    app.notify("Preparing the ZIP. It will appear in your Downloads folder");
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

  // ---- new folder
  let folderName = $state("");
  $effect(() => { if (app.newFolder) { folderName = ""; folderDlg.showModal(); } });
  function closeFolder(ok: boolean) {
    const name = folderName.trim();
    app.newFolder?.(ok && name ? name : null);
    app.newFolder = null;
    folderDlg.close();
  }
</script>

<dialog bind:this={textDlg} onclose={() => (app.textPhoto = null)} aria-labelledby="text-title">
  <h2 id="text-title">Text in this photo</h2>
  <p class="muted">{app.textPhoto?.name}</p>
  <pre>{text}</pre>
  <p class="muted small">Read on this computer and kept only in this library's index.</p>
  <div class="row">
    <button class="btn" onclick={copy}>Copy text</button>
    <button class="btn primary" onclick={() => textDlg.close()}>Close</button>
  </div>
</dialog>

<dialog bind:this={keysDlg} onclose={() => (app.keysOpen = false)} aria-labelledby="keys-title">
  <h2 id="keys-title">Keyboard shortcuts</h2>
  <dl class="keys">
    <dt><kbd>1</kbd>–<kbd>9</kbd></dt><dd>Move the photo to that folder</dd>
    <dt><kbd>Enter</kbd></dt><dd>It's right: keep it where it is</dd>
    <dt><kbd>←</kbd> <kbd>→</kbd></dt><dd>Previous or next photo</dd>
    <dt><kbd>X</kbd></dt><dd>Move to trash</dd>
    <dt><kbd>Z</kbd></dt><dd>Undo the last decision</dd>
    <dt><kbd>T</kbd></dt><dd>Show the text read from the photo</dd>
    <dt><kbd>Esc</kbd></dt><dd>Back to the grid</dd>
    <dt><kbd>/</kbd></dt><dd>Search</dd>
  </dl>
  <div class="row"><button class="btn primary" onclick={() => keysDlg.close()}>Close</button></div>
</dialog>

<dialog bind:this={exportDlg} onclose={() => { app.exportQuery = null; keepLocation = false; }}
        aria-labelledby="export-title">
  {#if preview}
    <h2 id="export-title">Export {preview.label} as ZIP</h2>
    <p>
      {#if preview.files}{plural(preview.files, "photo")}, about {bytes(preview.bytes)}. {shell.on ? "You choose where to save it." : "It's saved to your Downloads folder."}
      {:else}There are no photos to export here.{/if}
    </p>
    <label class="check"><input type="checkbox" bind:checked={keepLocation} /> Keep where each photo was taken (GPS location)</label>
    <p class="muted small">
      {#if !keepLocation && preview.with_location}
        {preview.with_location === 1 ? "1 photo records where it was taken." : `${preview.with_location} photos record where they were taken.`}
        That's removed from the copies; the pictures themselves don't change.
      {/if}
      {#if keepLocation && preview.with_location}
        Locations are kept. Anyone you share the ZIP with can see where the photos were taken.
      {/if}
      {#if preview.left_out_names.length}
        Left out, because their location can't be removed without re-saving them: {preview.left_out_names.join(", ")}.
      {/if}
      Locked photos are never exported.
    </p>
    <div class="row">
      <button class="btn quiet" onclick={() => exportDlg.close()}>Cancel</button>
      <button class="btn primary" onclick={download} disabled={!preview.files}>{shell.on ? "Save ZIP…" : "Download ZIP"}</button>
    </div>
  {/if}
</dialog>

<dialog bind:this={folderDlg} oncancel={() => closeFolder(false)} aria-labelledby="folder-title">
  <form onsubmit={(e) => { e.preventDefault(); closeFolder(true); }}>
    <h2 id="folder-title">New folder</h2>
    <label class="field">Name
      <input class="text" bind:value={folderName} maxlength="121" required autocomplete="off"
             placeholder="Garden, or Travel/Road trips" aria-describedby="folder-hint" />
    </label>
    <p class="muted small" id="folder-hint">For a subfolder, put a slash between: Travel/Road trips.
      Later sorts file photos like this one here too.</p>
    <div class="row">
      <button type="button" class="btn quiet" onclick={() => closeFolder(false)}>Cancel</button>
      <button class="btn primary">Create and move</button>
    </div>
  </form>
</dialog>

<dialog bind:this={confirmDlg} oncancel={() => answer(false)} aria-labelledby="confirm-title">
  {#if app.confirming}
    <h2 id="confirm-title">{app.confirming.title}</h2>
    <p>{app.confirming.text}</p>
    <div class="row">
      <button class="btn quiet" onclick={() => answer(false)}>Cancel</button>
      <button class={["btn", app.confirming.danger ? "danger" : "primary"]} onclick={() => answer(true)}>{app.confirming.ok}</button>
    </div>
  {/if}
</dialog>

<dialog bind:this={pathDlg} oncancel={() => closePath(false)} aria-labelledby="path-title">
  <form onsubmit={(e) => { e.preventDefault(); closePath(true); }}>
    <h2 id="path-title">{app.askingPath?.title}</h2>
    <p class="muted">{app.askingPath?.text}</p>
    <label class="field">Folder
      <input class="text" bind:value={typedPath} required autocomplete="off" spellcheck="false" />
    </label>
    <div class="row">
      <button type="button" class="btn quiet" onclick={() => closePath(false)}>Cancel</button>
      <button class="btn primary">OK</button>
    </div>
  </form>
</dialog>

<style>
  dialog {
    width: min(560px, 92vw); padding: var(--s5); border: 1px solid var(--line); border-radius: 10px;
    background: var(--raised); color: var(--paper);
  }
  dialog::backdrop { background: rgba(10, 10, 10, 0.62); }
  h2 { margin: 0 0 var(--s2); font-size: var(--t-xl); font-weight: 750; font-stretch: var(--narrow); }
  p { margin: 0 0 var(--s2); }
  pre {
    max-height: 50vh; overflow: auto; margin: var(--s3) 0; padding: var(--s3); border-radius: 6px;
    background: var(--well); white-space: pre-wrap; font: inherit; line-height: 1.55;
  }
  .row { display: flex; justify-content: flex-end; gap: var(--s2); margin-top: var(--s4); }
  .keys { display: grid; grid-template-columns: auto 1fr; gap: var(--s2) var(--s4); margin: var(--s3) 0 0; }
  .keys dd { margin: 0; color: var(--dim); }
</style>
