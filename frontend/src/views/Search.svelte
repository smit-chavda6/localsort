<script lang="ts">
  import Grid from "../components/Grid.svelte";
  import Head from "../components/Head.svelte";
  import Icon from "../components/Icon.svelte";
  import PersonCard from "../components/PersonCard.svelte";
  import Viewer from "../components/Viewer.svelte";
  import { api, plural, thumb } from "../lib/api";
  import { label } from "../lib/actions";
  import { shell } from "../lib/shell.svelte";
  import { app } from "../lib/state.svelte";
  import type { Photo, SearchResults } from "../lib/types";

  let { query }: { query: string } = $props();
  let res = $state<SearchResults | null>(null);
  let all = $state<Photo[]>([]);
  let open = $state(false);
  let idx = $state(0);
  let looking = $state(true);

  let asked = "";
  $effect(() => {
    void app.version;
    const q = query;
    if (q !== asked) { looking = true; open = false; asked = q; }
    if (open) return;
    api<SearchResults>(`api/search?q=${encodeURIComponent(q)}`)
      .then((r) => { if (q === query && !open) { res = r; all = [...r.text, ...r.pictures, ...r.maybe]; } })
      .catch((e) => app.fail(e))
      .finally(() => { if (q === query) looking = false; });
  });

  const total = $derived(res ? res.text.length + res.pictures.length + res.maybe.length : 0);
  async function readAll() {
    try { await shell.post("read-text"); app.notify("Reading text in your photos. You can keep working"); }
    catch (e) { app.fail(e); }
  }
</script>

<Head title="“{query}”" lede={looking ? "Looking…" : res && total ? `${plural(total, "photo")} found.` : ""}>
  {#snippet actions()}
    {#if total}
      <button class="btn quiet" onclick={() => (app.exportQuery = new URLSearchParams({ q: query }))}><Icon name="zip" size={18} /> Export ZIP</button>
    {/if}
  {/snippet}
</Head>

{#if res && !looking}
  {#if res.people.length}
    <h2>People</h2>
    <div class="people">{#each res.people as p (p.id)}<PersonCard person={p} />{/each}</div>
  {/if}
  {#if res.text.length}
    <h2>Words in the photo or its name</h2>
    <ul>
      {#each res.text as p, i (p.id)}
        <li><button onclick={() => { idx = i; open = true; }}>
          <img src={thumb(p.id, 110)} alt="" loading="lazy" />
          <span class="what"><b>{p.name}</b>
            {#if p.snippet}<span>{p.snippet.before}<mark>{p.snippet.match}</mark>{p.snippet.after}</span>{:else}<span>{label(p.category)}</span>{/if}
          </span>
        </button></li>
      {/each}
    </ul>
  {/if}
  {#if res.pictures.length}
    <h2>Looks like “{query}”</h2>
    <Grid photos={res.pictures} start={res.text.length} height={210} selectable={false} colours onopen={(i) => { idx = i; open = true; }} />
  {/if}
  {#if res.maybe.length}
    <h2>Might also match</h2>
    <Grid photos={res.maybe} start={res.text.length + res.pictures.length} height={130} selectable={false} colours
          onopen={(i) => { idx = i; open = true; }} />
  {/if}
  {#if !total && !res.people.length}
    <div class="empty">
      <h2>Nothing found</h2>
      <p>Try fewer or different words, such as “dog”, “receipt” or someone's name.
        {#if !res.picture_search}Searching by what's in a picture needs the AI model{shell.on ? ", which you can download in Settings" : ""}.{/if}</p>
      {#if shell.on && shell.state?.ocr_ready}
        <p>LocalSort reads text in documents, screenshots and unsure photos. It can read signs and labels in all the others too.</p>
        <button class="btn quiet" onclick={readAll} disabled={shell.busy}><Icon name="text" size={18} /> Read text in all photos</button>
      {/if}
    </div>
  {/if}
{/if}

{#if open}
  <Viewer bind:photos={all} bind:index={idx} mode="library" title="Search" onclose={() => (open = false)} />
{/if}

<style>
  h2 { margin: var(--s6) 0 var(--s3); font-size: var(--t-xl); }
  :global(.head) + h2 { margin-top: 0; }
  .people { display: flex; flex-wrap: wrap; gap: var(--s5); }
  ul { display: grid; grid-template-columns: repeat(auto-fill, minmax(340px, 1fr)); gap: var(--s2); margin: 0; padding: 0; list-style: none; }
  li button { display: flex; gap: var(--s3); width: 100%; height: 100%; padding: var(--s2); border: 0; border-radius: 10px; background: var(--sunk); text-align: left; }
  li button:hover { background: var(--press); }
  li img { flex: none; width: 88px; height: 88px; object-fit: cover; border-radius: 6px; }
  .what { min-width: 0; padding-top: 2px; overflow: hidden; }
  .what b { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .what span { display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; color: var(--dim); font-size: var(--t-sm); }
</style>
