<script lang="ts">
  import Head from "../components/Head.svelte";
  import Sheet from "../components/Sheet.svelte";
  import Frame from "../components/Frame.svelte";
  import Viewer from "../components/Viewer.svelte";
  import { api, plural } from "../lib/api";
  import { app } from "../lib/state.svelte";
  import type { Photo, SearchResults } from "../lib/types";

  let { query }: { query: string } = $props();
  let res = $state<SearchResults | null>(null);
  let all = $state<Photo[]>([]);
  let open = $state(false);
  let idx = $state(0);

  $effect(() => {
    void app.version;
    const q = query;
    open = false;
    api<SearchResults>(`api/search?q=${encodeURIComponent(q)}`)
      .then((r) => { res = r; all = [...r.text, ...r.pictures, ...r.maybe]; })
      .catch((e) => app.fail(e));
  });

  const sections = $derived(res ? [
    { title: "Text or file name contains it", list: res.text, offset: 0 },
    { title: `Looks like “${query}”`, list: res.pictures, offset: res.text.length },
    { title: "Might also match", list: res.maybe, offset: res.text.length + res.pictures.length },
  ].filter((s) => s.list.length) : []);
  const total = $derived(all.length);
  const exportParams = $derived(new URLSearchParams({ q: query }));
</script>

<Head title="“{query}”" lede={res ? (total ? `${plural(total, "photo")} found.` : "") : ""}>
  {#snippet actions()}
    {#if total && !open}<button class="btn quiet" onclick={() => (app.exportQuery = exportParams)}>Export ZIP</button>{/if}
  {/snippet}
</Head>

{#if open}
  <Viewer bind:photos={all} bind:index={idx} mode="library" onclose={() => (open = false)} />
{:else if res}
  {#if res.people.length}
    <h2 class="section">People</h2>
    <div class="people">
      {#each res.people as p (p.id)}
        <Frame src="face/{p.cover_face}" cover name={p.name ?? "Unnamed"} sub={plural(p.photos, "photo")}
               onclick={() => app.go({ kind: "person", id: p.id })} />
      {/each}
    </div>
  {/if}
  {#each sections as s (s.title)}
    <h2 class="section">{s.title}</h2>
    <Sheet>
      {#each s.list as p, i (p.id)}
        <div role="listitem">
          <Frame src="thumb/{p.id}" name={p.name} sub={p.snippet ? "" : p.folder}
                 onclick={() => { idx = s.offset + i; open = true; }}>
            {#snippet extra()}
              {#if p.snippet}
                <span class="snip">{p.snippet.before}<mark>{p.snippet.match}</mark>{p.snippet.after}</span>
              {/if}
            {/snippet}
          </Frame>
        </div>
      {/each}
    </Sheet>
  {/each}
  {#if !total && !res.people.length}
    <div class="empty">
      <h2>Nothing found</h2>
      <p>Try fewer or different words, such as “dog”, “receipt” or someone's name.
        {#if !res.picture_search}Searching by what's in a picture needs the AI model: run <code>localsort setup</code>.{/if}
        Only documents, screenshots and unsure photos are read for text; <code>localsort ocr --all</code> reads the rest.</p>
    </div>
  {/if}
{/if}

<style>
  .section { margin: var(--s6) 0 var(--s3); font-size: var(--t-lg); font-weight: 700; font-stretch: 85%; }
  .section:first-of-type { margin-top: 0; }
  .people { display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 180px)); gap: 3px; }
  .snip { display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
          color: var(--dim); white-space: normal; margin-top: 2px; }
  .empty { max-width: 60ch; }
  .empty h2 { margin: 0 0 var(--s2); font-size: var(--t-xl); font-weight: 750; font-stretch: var(--narrow); }
  .empty p { color: var(--dim); }
  code { font: inherit; color: var(--paper); }
</style>
