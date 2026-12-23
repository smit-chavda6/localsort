<script lang="ts">
  import CloudNote from "../components/CloudNote.svelte";
  import FolderList from "../components/FolderList.svelte";
  import { colorOf } from "../lib/colors";
  import { chooseFolder } from "../lib/folderpick";
  import { shell } from "../lib/shell.svelte";

  let { ondone }: { ondone: () => void } = $props();

  const s = $derived(shell.state!);
  let sources = $state<string[]>(shell.state?.settings.sources.length
    ? [...shell.state.settings.sources] : shell.state?.defaults.photos ? [shell.state.defaults.photos] : []);
  let library = $state(shell.state?.settings.library ?? shell.state?.defaults.library ?? "");
  let move = $state(false);
  let watch = $state(true);
  let faces = $state(false);
  let error = $state("");
  let busy = $state(false);

  const SAMPLE = ["People", "Travel", "Food", "Nature", "Pets", "Documents", "Events", "Home"];

  async function pickLibrary() {
    const path = await chooseFolder("Where should the sorted photos go?",
      "Type the full path of a folder. A new folder is fine; LocalSort creates it.", library);
    if (path) library = path;
  }
  async function start(e: SubmitEvent) {
    e.preventDefault();
    error = "";
    busy = true;
    try {
      await shell.post("setup", { sources, library, move, watch, faces, new_folders: true });
      ondone(); // the home screen fills up while it sorts
    } catch (err) {
      error = err instanceof Error ? err.message : String(err);
    } finally { busy = false; }
  }
</script>

<div class="setup">
  <div class="intro">
    <div class="tabs" aria-hidden="true">
      {#each SAMPLE as name, i (name)}<span style:--c={colorOf(name)} style:--i={i}>{name}</span>{/each}
    </div>
    <h1>Your photos, in folders that make sense</h1>
    <p>LocalSort looks at each photo and files it: beaches with beaches, receipts with receipts. It all happens on this
      computer. Nothing is uploaded, ever.</p>
  </div>

  <form onsubmit={start}>
    <section>
      <h2>Which photos?</h2>
      <FolderList bind:folders={sources} start={s.defaults.photos ?? undefined} />
    </section>
    <section>
      <h2>Where should the sorted photos go?</h2>
      <div class="pick">
        <input class="text" bind:value={library} aria-label="Library folder" required readonly={s.pickers} onclick={() => s.pickers && pickLibrary()} />
        <button type="button" class="btn quiet" onclick={pickLibrary}>Change…</button>
      </div>
      {#if library}<CloudNote path={library} />{/if}
    </section>
    <section>
      <h2>How?</h2>
      <label class="check"><input type="radio" name="how" value={false} bind:group={move} />
        <span><b>Copy</b> them and leave the originals alone</span></label>
      <label class="check"><input type="radio" name="how" value={true} bind:group={move} />
        <span><b>Move</b> them, to save space</span></label>
      <label class="check"><input type="checkbox" bind:checked={watch} /> <span>Sort new photos by itself while LocalSort is open</span></label>
      <label class="check"><input type="checkbox" bind:checked={faces} /> <span>Group photos by face, only on this computer</span></label>
    </section>
    {#if !s.model_ready}
      <p class="muted">First, LocalSort downloads its AI model (about 420 MB). It's the only time it uses the internet, and it
        sends nothing about you or your photos.</p>
    {/if}
    {#if error}<p class="error" role="alert">{error}</p>{/if}
    <button class="btn primary go" disabled={busy || !sources.length || !library}>
      {!sources.length ? "Add a folder with photos first" : s.model_ready ? "Start sorting" : "Download and start sorting"}
    </button>
  </form>
</div>

<style>
  .setup { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); min-height: 100vh; }
  .intro { display: flex; flex-direction: column; justify-content: flex-end; padding: var(--s7); }
  /* Index tabs, one behind the other: what the photos get sorted into. */
  .tabs { position: relative; height: 330px; margin-bottom: var(--s6); }
  .tabs span {
    position: absolute; left: 0; right: 0; top: calc(var(--i) * 38px); height: 64px; padding: 8px 18px 0; color: #fff; font-weight: 700;
    font-size: var(--t-lg); background: var(--c); border-radius: 12px 12px 0 0;
    clip-path: polygon(calc(var(--i) * 9%) 0, calc(var(--i) * 9% + 130px) 0, calc(var(--i) * 9% + 140px) 16px, 100% 16px, 100% 100%, 0 100%, 0 16px, calc(var(--i) * 9%) 16px);
    padding-left: calc(var(--i) * 9% + 16px);
  }
  h1 { margin: 0; font-size: clamp(2.2rem, 4vw, 3.4rem); max-width: 13ch; }
  .intro p { max-width: 46ch; margin: var(--s4) 0 0; font-size: var(--t-lg); color: var(--dim); }
  form { display: flex; flex-direction: column; justify-content: center; gap: var(--s5); padding: var(--s6) var(--s7); background: var(--sheet); }
  form > * { width: 100%; max-width: 560px; margin: 0; }
  h2 { margin: 0 0 var(--s3); font-size: var(--t-xl); }
  .pick { display: flex; gap: var(--s2); }
  .pick input { flex: 1; min-width: 0; }
  .pick input[readonly] { cursor: pointer; }
  .go { width: auto; align-self: flex-start; min-height: 52px; padding: 0 var(--s6); font-size: var(--t-lg); }
  @media (max-width: 860px) {
    .setup { grid-template-columns: 1fr; } .tabs { display: none; }
    .intro, form { padding: var(--s5); }
  }
</style>
