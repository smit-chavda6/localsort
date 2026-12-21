<script lang="ts">
  import Head from "../components/Head.svelte";
  import FolderList from "../components/FolderList.svelte";
  import Progress from "../components/Progress.svelte";
  import { chooseFolder } from "../lib/folderpick";
  import { shell, type Settings } from "../lib/shell.svelte";
  import { app } from "../lib/state.svelte";

  const s = $derived(shell.state!);
  let sources = $state<string[]>([...(shell.state?.settings.sources ?? [])]);
  // Save folder changes as soon as they're made.
  $effect(() => {
    const now = $state.snapshot(sources);
    const saved = shell.state?.settings.sources ?? [];
    if (JSON.stringify(now) !== JSON.stringify(saved)) save({ sources: now });
  });

  async function save(change: Partial<Settings>) {
    try { await shell.post("settings", change); }
    catch (e) { app.fail(e); sources = [...(shell.state?.settings.sources ?? [])]; }
  }
  async function run(what: string, body: object = {}) {
    try { await shell.post(what, body); } catch (e) { app.fail(e); }
  }
  async function otherLibrary() {
    const path = await chooseFolder("Open another library",
      "Type the full path of a LocalSort library, or of a new folder to start one.", s.library ?? undefined);
    if (!path) return;
    await run("library", { path });
    await app.changed();
    app.go({ kind: "todo" });
  }
</script>

<Head title="Settings" />

<div class="cols">
  <section>
    <h2>Photo folders</h2>
    <p class="muted">LocalSort sorts the photos in these folders. {s.settings.move ? "Photos are moved out of them." : "Your originals stay where they are."}</p>
    <FolderList bind:folders={sources} start={s.defaults.photos} />
    <label class="check"><input type="checkbox" checked={s.settings.watch}
           onchange={(e) => save({ watch: e.currentTarget.checked })} />
      <span>Sort new photos automatically while LocalSort is open
        {#if s.watching}<span class="muted small"><br />Watching. {s.watch_note}</span>{/if}</span></label>
    <button class="btn" disabled={shell.busy || !s.settings.sources.length} onclick={() => run("sort")}>Check for new photos now</button>
  </section>

  <section>
    <h2>Sorting</h2>
    <label class="check"><input type="radio" name="how" checked={!s.settings.move} onchange={() => save({ move: false })} />
      <span><b>Copy</b> photos into the library <span class="muted">(originals stay untouched)</span></span></label>
    <label class="check"><input type="radio" name="how" checked={s.settings.move} onchange={() => save({ move: true })} />
      <span><b>Move</b> photos into the library</span></label>
    <label class="check"><input type="checkbox" checked={s.settings.new_folders}
           onchange={(e) => save({ new_folders: e.currentTarget.checked })} />
      <span>Create new folders for photos that fit none of the others
        <span class="muted small"><br />Like Nature › Snow or Musical instruments. They're marked “new” in the sidebar.</span></span></label>
  </section>

  <section>
    <h2>Library</h2>
    <p class="path" title={s.library}>{s.library}</p>
    <div class="row">
      <button class="btn" onclick={() => run("reveal")}>Show in file manager</button>
      <button class="btn quiet" onclick={otherLibrary}>Open another library…</button>
    </div>
  </section>

  <section>
    <h2>Faces</h2>
    <label class="check"><input type="checkbox" checked={s.settings.faces}
           onchange={(e) => save({ faces: e.currentTarget.checked })} />
      <span>Group new photos by face <span class="muted small"><br />Faces are compared only on this computer.</span></span></label>
    <button class="btn" disabled={shell.busy} onclick={() => run("faces")}>Find faces in all photos now</button>
  </section>

  <section>
    <h2>Privacy</h2>
    <p>LocalSort can't reach the internet while it runs: every network connection from it is blocked, even to
      this computer's own proxies. Your photos, folders and the text read from them stay here.</p>
    {#if s.model_ready}
      <p class="muted small">AI model installed. Text reading: {s.ocr_ready ? "installed" : "not installed"}.</p>
    {:else}
      <p>The AI model isn't installed yet. Downloading it (about 200 MB, once) is the only time LocalSort goes online.</p>
      <button class="btn primary" disabled={shell.busy} onclick={() => run("download")}>Download the AI model</button>
    {/if}
  </section>

  {#if shell.job?.state === "running"}
    <section class="job"><Progress job={shell.job} /></section>
  {/if}
</div>

<style>
  .cols { display: grid; grid-template-columns: repeat(auto-fill, minmax(340px, 1fr)); gap: var(--s6) var(--s7); max-width: 1100px; }
  section { min-width: 0; }
  h2 { margin: 0 0 var(--s2); font-size: var(--t-lg); font-weight: 650; }
  p { margin: 0 0 var(--s3); }
  .path { padding: var(--s2) var(--s3); background: var(--well); border-radius: 6px; overflow-wrap: anywhere; }
  .row { display: flex; flex-wrap: wrap; gap: var(--s2); }
  b { font-weight: 650; }
</style>
