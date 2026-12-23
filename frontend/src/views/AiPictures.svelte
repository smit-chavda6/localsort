<script lang="ts">
  import Grid from "../components/Grid.svelte";
  import Head from "../components/Head.svelte";
  import Viewer from "../components/Viewer.svelte";
  import { aiSays, checkFile } from "../lib/ai";
  import { api, plural } from "../lib/api";
  import { shell } from "../lib/shell.svelte";
  import { app } from "../lib/state.svelte";
  import type { AiAnswer, Photo } from "../lib/types";

  // Which pictures were made with AI: the ones that say so, then the ones that look it.
  interface Found { checked: number; left: number; ready: boolean; images: Photo[] }
  let found = $state<Found | null>(null);
  let photos = $state<Photo[]>([]);
  let open = $state(false);
  let idx = $state(0);
  $effect(() => {
    void app.version;
    if (open) return;
    api<Found>("api/ai").then((r) => { found = r; photos = r.images; }).catch((e) => app.fail(e));
  });

  const KINDS = [
    { title: "The file says so", note: "Written into the file by the program that made it.", has: ["made", "edited"] },
    { title: "Likely made with AI", note: "A guess from how the picture looks. Real photos can end up here by mistake.", has: ["likely"] },
    { title: "Can't tell", note: "Some signs of AI, but not enough to say.", has: ["maybe"] },
  ];
  const groups = $derived(KINDS.map((k) => {
    const list = photos.filter((p) => p.ai && k.has.includes(p.ai.verdict));
    return { ...k, list, start: list.length ? photos.indexOf(list[0]) : 0 };
  }).filter((g) => g.list.length));

  // About 4 seconds a photo on an ordinary computer.
  const time = $derived.by(() => {
    const m = ((found?.left ?? 0) * 4) / 60;
    return m < 1.5 ? "about a minute" : m < 90 ? `about ${Math.round(m)} minutes` : `about ${Math.round(m / 60)} hours`;
  });
  const checking = $derived(shell.busy && shell.job?.kind === "ai");
  async function scan() {
    try { await shell.post("ai-scan"); } catch (e) { app.fail(e); }
  }

  // ---- one picture from anywhere
  let input: HTMLInputElement | undefined = $state();
  let over = $state(false);
  let one = $state<{ name: string; url: string; answer: AiAnswer | null } | null>(null);
  async function look(file: File | undefined) {
    if (!file || (one && !one.answer)) return;
    if (one) URL.revokeObjectURL(one.url);
    one = { name: file.name, url: URL.createObjectURL(file), answer: null };
    try { one.answer = await checkFile(file); }
    catch (e) { app.fail(e); URL.revokeObjectURL(one.url); one = null; }
  }
  $effect(() => () => { if (one) URL.revokeObjectURL(one.url); });
</script>

<Head title="Made with AI?" lede="LocalSort looks for marks that AI programs leave in files, and for how AI pictures tend to look. It misses some and is sometimes wrong, so nothing is moved or deleted because of it." />

<div class="top">
  <div class={["one", { over }]} role="group" aria-label="Check one picture"
       ondragover={(e) => { if (e.dataTransfer?.types.includes("Files")) { e.preventDefault(); over = true; } }}
       ondragleave={() => (over = false)} ondrop={(e) => { e.preventDefault(); over = false; void look(e.dataTransfer?.files[0]); }}>
    {#if one}
      <img src={one.url} alt="" onerror={(e) => ((e.currentTarget as HTMLElement).hidden = true)} />
      <div aria-live="polite">
        <p class="file">{one.name}</p>
        {#if one.answer}
          {#each [aiSays(one.answer)] as says}<h2>{says.title}</h2><p>{says.more}</p>{/each}
        {:else}<h2>Looking…</h2><p>This takes a few seconds.</p>{/if}
        <button class="btn quiet" disabled={!one.answer} onclick={() => input?.click()}>Check another picture</button>
      </div>
    {:else}
      <div>
        <h2>Check one picture</h2>
        <p>Drop any picture here, or choose one. It isn't added to your library.</p>
        <button class="btn primary" onclick={() => input?.click()}>Choose a picture</button>
      </div>
    {/if}
    <input type="file" accept="image/*,.heic,.heif" hidden bind:this={input}
           onchange={(e) => { void look(e.currentTarget.files?.[0]); e.currentTarget.value = ""; }} />
  </div>

  {#if shell.on && found}
    <div class="all">
      <h2>Check your library</h2>
      {#if checking && shell.job}
        <p>{shell.job.total ? `${shell.job.done} of ${plural(shell.job.total, "photo")} checked.` : "Getting ready…"} You can keep using LocalSort.</p>
        <button class="btn quiet" disabled={shell.job.stopping} onclick={() => shell.post("stop").catch((e) => app.fail(e))}>{shell.job.stopping ? "Stopping…" : "Stop"}</button>
      {:else if found.left}
        <p>{found.checked ? `${plural(found.checked, "photo")} checked, ${found.left} to go.` : `${plural(found.left, "photo")} to check.`}
          It takes {time}, and you can stop and go on later.</p>
        <button class="btn primary" disabled={shell.busy} onclick={scan}>Check {plural(found.left, "photo")}</button>
      {:else}<p>{found.checked ? `All ${plural(found.checked, "photo")} are checked.` : "There are no photos yet."}</p>{/if}
    </div>
  {/if}
</div>

{#each groups as g (g.title)}
  <section>
    <h2>{g.title} <span>{g.list.length}</span></h2>
    <p class="muted">{g.note}</p>
    <Grid photos={g.list} start={g.start} height={170} selectable={false} colours onopen={(i) => { idx = i; open = true; }} />
  </section>
{:else}
  {#if found?.checked}<div class="empty"><p>None of the {plural(found.checked, "photo")} checked so far show signs of AI.</p></div>{/if}
{/each}

{#if open}<Viewer bind:photos bind:index={idx} mode="library" title="Made with AI?" onclose={() => (open = false)} />{/if}

<style>
  .top { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 340px), 1fr)); gap: var(--s5); margin-bottom: var(--s6); }
  .one, .all { padding: var(--s5); border-radius: 12px; }
  .one { display: flex; align-items: center; gap: var(--s5); border: 2px dashed var(--line); }
  .one.over { border-color: var(--ink); background: var(--sunk); }
  .one img { flex: none; width: 150px; height: 150px; object-fit: cover; border-radius: 8px; background: var(--sunk); }
  .all { background: var(--sunk); }
  .top h2 { margin: 0 0 var(--s2); font-size: var(--t-xl); }
  .top p { margin: 0 0 var(--s4); color: var(--dim); }
  .top .file { margin: 0 0 var(--s1); font-size: var(--t-sm); overflow-wrap: anywhere; }
  section { margin-bottom: var(--s6); }
  section h2 { margin: 0; font-size: var(--t-xl); }
  section h2 span { color: var(--dim); font-weight: 400; }
  section p { margin: var(--s1) 0 var(--s3); }
</style>
