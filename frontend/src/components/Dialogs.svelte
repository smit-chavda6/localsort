<script lang="ts">
  import { api, bytes, plural } from "../lib/api";
  import { app } from "../lib/state.svelte";

  let textDlg: HTMLDialogElement;
  let keysDlg: HTMLDialogElement;
  let exportDlg: HTMLDialogElement;
  let folderDlg: HTMLDialogElement;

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
  function download() {
    if (!app.exportQuery) return;
    const params = new URLSearchParams(app.exportQuery);
    if (keepLocation) params.set("keep_location", "1");
    const a = document.createElement("a");
    a.href = `export.zip?${params}`;
    a.download = "";
    document.body.append(a);
    a.click();
    a.remove();
    exportDlg.close();
    app.notify("Preparing the ZIP. It will appear in your Downloads folder");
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
      {#if preview.files}{plural(preview.files, "photo")}, about {bytes(preview.bytes)}. It's saved to your Downloads folder.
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
      <button class="btn primary" onclick={download} disabled={!preview.files}>Download ZIP</button>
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
  .check { display: flex; gap: var(--s2); align-items: center; margin: var(--s3) 0 var(--s2); }
  .check input { width: 18px; height: 18px; accent-color: var(--amber); }
  .field { display: flex; flex-direction: column; gap: var(--s1); margin-top: var(--s3); color: var(--dim); }
  .field input { color: var(--paper); height: 40px; }
</style>
