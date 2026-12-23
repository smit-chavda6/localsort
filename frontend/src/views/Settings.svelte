<script lang="ts">
  import CloudNote from "../components/CloudNote.svelte";
  import FolderList from "../components/FolderList.svelte";
  import Head from "../components/Head.svelte";
  import { chooseFolder } from "../lib/folderpick";
  import { shell, type Settings } from "../lib/shell.svelte";
  import { app } from "../lib/state.svelte";
  import { applyTheme } from "../lib/theme";

  const s = $derived(shell.state!);
  let sources = $state<string[]>([...(shell.state?.settings.sources ?? [])]);
  // Save folder changes as soon as they're made.
  $effect(() => {
    const now = $state.snapshot(sources);
    const saved = shell.state?.settings.sources ?? [];
    if (JSON.stringify(now) !== JSON.stringify(saved)) void save({ sources: now });
  });

  async function save(change: Partial<Settings>) {
    try { await shell.post("settings", change); }
    catch (e) { app.fail(e); sources = [...(shell.state?.settings.sources ?? [])]; }
  }
  async function run(what: string, body: object = {}) {
    try { await shell.post(what, body); return true; } catch (e) { app.fail(e); return false; }
  }
  async function theme(t: Settings["theme"]) { applyTheme(t); await save({ theme: t }); }
  async function otherLibrary() {
    const path = await chooseFolder("Open another library",
      "Type the full path of a LocalSort library, or of a new folder to start one.", s.library ?? undefined);
    if (!path || !await run("library", { path })) return;
    app.go({ kind: "home" });
    await app.changed();
  }
  async function forgetFaces() {
    const yes = await app.confirm("Delete all face data?",
      "The groups and the names you gave people are deleted from this library, and new photos aren't checked for faces. Your photos stay.", "Delete face data", true);
    if (!yes || !await run("forget-faces")) return;
    await shell.load();
    app.notify("Deleted all face data");
    await app.changed();
  }
</script>

<Head title="Settings" />

<div class="rows">
  <section>
    <h2>Photo folders</h2>
    <div>
      <p>LocalSort sorts the photos in these folders. {s.settings.move ? "They're moved out into the library." : "Your originals stay where they are."}</p>
      <FolderList bind:folders={sources} start={s.defaults.photos ?? undefined} />
      <label class="check"><input type="checkbox" checked={s.settings.watch} onchange={(e) => save({ watch: e.currentTarget.checked })} />
        <span>Sort new photos by itself while LocalSort is open
          {#if s.watching && s.watch_note}<br /><span class="muted small">{s.watch_note}</span>{/if}</span></label>
      <button class="btn quiet" disabled={shell.busy || !s.settings.sources.length} onclick={() => run("sort")}>Check for new photos now</button>
    </div>
  </section>

  <section>
    <h2>Sorting</h2>
    <div>
      <label class="check"><input type="radio" name="how" checked={!s.settings.move} onchange={() => save({ move: false })} />
        <span><b>Copy</b> photos into the library and leave the originals alone</span></label>
      <label class="check"><input type="radio" name="how" checked={s.settings.move} onchange={() => save({ move: true })} />
        <span><b>Move</b> photos into the library, to save space</span></label>
      <label class="check"><input type="checkbox" checked={s.settings.new_folders} onchange={(e) => save({ new_folders: e.currentTarget.checked })} />
        <span>Make new folders for photos that fit none of the others</span></label>
      <label class="check"><input type="checkbox" checked={s.settings.learn} onchange={(e) => save({ learn: e.currentTarget.checked })} />
        <span>Learn from the photos I check
          <br /><span class="muted small">Starts after 50 checked photos, or 3 in a folder you made. The more you check, the better it sorts yours.</span></span></label>
      <label class="check"><input type="checkbox" checked={s.settings.together} onchange={(e) => save({ together: e.currentTarget.checked })} />
        <span>Use photos taken around the same time
          <br /><span class="muted small">An unsure photo goes with the ones taken within an hour of it, if most of those are in one folder.</span></span></label>
      <label class="check"><input type="checkbox" checked={s.settings.two_folders} onchange={async (e) => { await save({ two_folders: e.currentTarget.checked }); await app.changed(); }} />
        <span>Show a photo in two folders when both fit
          <br /><span class="muted small">A bridge over a river shows in Bridges and in Water. The file is only saved once.</span></span></label>
      <p class="then">After an update that sorts better, or once you've corrected some photos, sort the rest again. Photos you checked, and documents and screenshots, stay where they are.</p>
      <button class="btn quiet" disabled={shell.busy || !s.library} onclick={() => run("refile")}>Sort unchecked photos again</button>
    </div>
  </section>

  <section>
    <h2>Library</h2>
    <div>
      <p class="path">{s.library}</p>
      {#if s.library}<CloudNote path={s.library} />{/if}
      <div class="line">
        <button class="btn quiet" onclick={() => run("reveal")}>Open in file manager</button>
        <button class="btn quiet" onclick={otherLibrary} disabled={shell.busy}>Use another library…</button>
      </div>
    </div>
  </section>

  <section>
    <h2>Look</h2>
    <div class="segments" role="radiogroup" aria-label="Colours">
      {#each [["system", "Same as computer"], ["light", "Light"], ["dark", "Dark"]] as const as [value, text] (value)}
        <label><input type="radio" name="theme" checked={s.settings.theme === value} onchange={() => theme(value)} /><span>{text}</span></label>
      {/each}
    </div>
  </section>

  <section>
    <h2>Search</h2>
    <div>
      {#if s.ocr_ready}
        <p>Words in documents, screenshots and unsure photos are read as they're sorted. You can also read signs and labels in all other photos.</p>
        <button class="btn quiet" disabled={shell.busy} onclick={() => run("read-text")}>Read text in all photos</button>
      {:else}<p>Reading text isn't available in this copy of LocalSort.</p>{/if}
    </div>
  </section>

  <section>
    <h2>Faces</h2>
    <div>
      <label class="check"><input type="checkbox" checked={s.settings.faces} onchange={(e) => save({ faces: e.currentTarget.checked })} />
        <span>Group new photos by face, only on this computer</span></label>
      <div class="line">
        <button class="btn quiet" disabled={shell.busy} onclick={() => run("faces")}>Find faces in all photos</button>
        <button class="btn quiet danger" disabled={shell.busy} onclick={forgetFaces}>Delete all face data…</button>
      </div>
    </div>
  </section>

  <section>
    <h2>Privacy</h2>
    <div>
      <p>While LocalSort runs, every network connection it could make is blocked. Your photos, folder names and the text
        read from them stay in your library folder.</p>
      {#if !s.model_ready}
        <p>The AI model isn't installed yet. Downloading it once (about 420 MB) is the only time LocalSort goes online.</p>
        <button class="btn primary" disabled={shell.busy} onclick={() => run("download")}>Download the AI model</button>
      {/if}
    </div>
  </section>
</div>

<style>
  .rows { max-width: 900px; }
  section { display: grid; grid-template-columns: 180px minmax(0, 1fr); gap: var(--s2) var(--s5); padding: var(--s5) 0; border-top: 1px solid var(--line); }
  h2 { margin: 0; font-size: var(--t-lg); }
  p { margin: 0 0 var(--s3); max-width: 64ch; }
  .then { margin-top: var(--s4); }
  .path { width: fit-content; max-width: 100%; padding: var(--s2) var(--s3); border-radius: 8px; background: var(--sunk); overflow-wrap: anywhere; }
  .line { display: flex; flex-wrap: wrap; gap: var(--s2); margin-top: var(--s3); }
  .segments { display: flex; width: fit-content; padding: 4px; border-radius: 10px; background: var(--sunk); }
  .segments input { position: absolute; opacity: 0; }
  .segments span { display: block; padding: 7px var(--s4); border-radius: 7px; cursor: pointer; }
  .segments input:checked + span { background: var(--ink); color: var(--sheet); font-weight: 600; }
  .segments input:focus-visible + span { outline: 3px solid var(--ink); outline-offset: 2px; }
  @media (max-width: 720px) { section { grid-template-columns: 1fr; } }
</style>
