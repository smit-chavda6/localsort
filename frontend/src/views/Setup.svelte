<script lang="ts">
  import FolderList from "../components/FolderList.svelte";
  import Progress from "../components/Progress.svelte";
  import { chooseFolder } from "../lib/folderpick";
  import { shell } from "../lib/shell.svelte";

  let { ondone }: { ondone: () => void } = $props();

  const s = $derived(shell.state!);
  let sources = $state<string[]>(shell.state?.settings.sources.length
    ? [...shell.state.settings.sources] : [shell.state?.defaults.photos ?? ""].filter(Boolean));
  let library = $state(shell.state?.settings.library ?? shell.state?.defaults.library ?? "");
  let move = $state(false);
  let watch = $state(true);
  let faces = $state(false);
  let error = $state("");
  let started = $state(false);

  const job = $derived(shell.job);
  const running = $derived(started && job?.state === "running");
  // Done: show the library. Failed: stay here with the reason.
  $effect(() => {
    if (!started || !job || job.state === "running") return;
    if (job.state === "done") ondone();
    else { error = job.error ?? "Something went wrong."; started = false; }
  });

  async function pickLibrary() {
    const path = await chooseFolder("Where should the sorted library go?",
      "Type the full path of a folder. A new folder is fine; LocalSort creates it.", library);
    if (path) library = path;
  }

  async function start(e: SubmitEvent) {
    e.preventDefault();
    error = "";
    try {
      await shell.post("setup", { sources, library, move, watch, faces, new_folders: true });
      started = true;
    } catch (err) {
      error = err instanceof Error ? err.message : String(err);
    }
  }
</script>

<div class="setup">
  <p class="brand">LocalSort</p>

  {#if running && job}
    <h1>Sorting your photos</h1>
    <p class="lede">
      {#if job.unit === "bytes"}
        Downloading the AI model. This happens once; after this LocalSort never goes online.
      {:else}
        You can start reviewing as soon as this finishes. Your {move ? "photos are being moved" : "originals stay exactly where they are"}.
      {/if}
    </p>
    <div class="card"><Progress {job} /></div>
  {:else}
    <h1>Sort your photos, privately</h1>
    <p class="lede">LocalSort looks at your photos on this computer and files them into folders like
      Travel › Beaches or Food › Desserts. Nothing is uploaded, ever.</p>

    <form onsubmit={start}>
      <section>
        <h2><span class="n">1</span> Where are your photos?</h2>
        <FolderList bind:folders={sources} start={s.defaults.photos} />
      </section>

      <section>
        <h2><span class="n">2</span> Where should the sorted library go?</h2>
        <div class="pick">
          <input class="text" bind:value={library} aria-label="Library folder" required
                 readonly={s.pickers} onclick={() => s.pickers && pickLibrary()} />
          <button type="button" class="btn" onclick={pickLibrary}>Change…</button>
        </div>
        <p class="muted small">A new folder is fine. Sorted photos go here, in folders by subject and year.</p>
      </section>

      <section>
        <h2><span class="n">3</span> How?</h2>
        <fieldset>
          <legend class="sr">Copy or move</legend>
          <label class="check"><input type="radio" name="how" value={false} bind:group={move} />
            <span><b>Copy</b> into the library <span class="muted">(recommended: your originals stay untouched)</span></span></label>
          <label class="check"><input type="radio" name="how" value={true} bind:group={move} />
            <span><b>Move</b> into the library <span class="muted">(saves space)</span></span></label>
        </fieldset>
        <label class="check"><input type="checkbox" bind:checked={watch} />
          <span>Sort new photos automatically while LocalSort is open</span></label>
        <label class="check"><input type="checkbox" bind:checked={faces} />
          <span>Group photos by face <span class="muted">(face data stays on this computer)</span></span></label>
      </section>

      {#if !s.model_ready}
        <p class="note">First, LocalSort downloads its AI model once (about 200 MB). That's the only time it uses
          the internet, and it sends nothing about you or your photos.</p>
      {/if}
      {#if error}<p class="error" role="alert">{error}</p>{/if}
      <button class="btn primary go" disabled={!sources.length || !library}>
        {s.model_ready ? "Start sorting" : "Download and start sorting"}
      </button>
    </form>
  {/if}
</div>

<style>
  .setup { max-width: 640px; margin: 0 auto; padding: var(--s7) var(--s5); }
  .brand { margin: 0 0 var(--s6); font-weight: 800; font-stretch: var(--narrow); font-size: 1.375rem; }
  h1 { margin: 0; font-size: 2.75rem; line-height: 1.02; font-weight: 800; font-stretch: var(--narrow); }
  .lede { margin: var(--s3) 0 var(--s6); color: var(--dim); font-size: var(--t-lg); max-width: 54ch; }
  section { margin-bottom: var(--s6); }
  h2 { display: flex; align-items: center; gap: var(--s2); margin: 0 0 var(--s3); font-size: var(--t-lg); font-weight: 650; }
  .n { display: inline-grid; place-items: center; width: 24px; height: 24px; border-radius: 50%;
       border: 1.5px solid var(--amber); color: var(--amber); font-size: var(--t-sm); font-weight: 700; }
  .pick { display: flex; gap: var(--s2); }
  .pick input { flex: 1; min-width: 0; height: 36px; }
  .pick input[readonly] { cursor: pointer; }
  fieldset { border: 0; margin: 0; padding: 0; }
  .note { padding: var(--s3) var(--s4); border-left: 3px solid var(--amber); background: var(--raised); border-radius: 0 6px 6px 0; }
  .go { height: 44px; padding: 0 var(--s5); font-size: var(--t-lg); }
  .card { padding: var(--s5); background: var(--raised); border-radius: 10px; }
  b { font-weight: 650; }
</style>
