<script lang="ts">
  import type { Snippet } from "svelte";
  import Head from "../components/Head.svelte";
  import Sheet from "../components/Sheet.svelte";
  import Frame from "../components/Frame.svelte";
  import Viewer, { type Mode } from "../components/Viewer.svelte";
  import { app } from "../lib/state.svelte";
  import { takenDate } from "../lib/api";
  import type { Photo } from "../lib/types";

  // A set of photos as a contact sheet. Clicking one opens it in the viewer.
  let {
    title, lede = "", load, mode, exportParams = null, sub, tools, empty,
  }: {
    title: string; lede?: string; load: () => Promise<Photo[]>; mode: Mode;
    exportParams?: URLSearchParams | null; sub?: (p: Photo) => string;
    tools?: Snippet; empty?: Snippet;
  } = $props();

  let photos = $state<Photo[]>([]);
  let loading = $state(true);
  let open = $state(false);
  let idx = $state(0);

  $effect(() => {
    void app.version;
    const fn = load;
    loading = true;
    fn().then((p) => { photos = p; loading = false; if (idx >= p.length) open = false; })
      .catch((e) => { app.fail(e); loading = false; });
  });

  function close() {
    open = false;
    const back = idx;
    queueMicrotask(() => document.querySelectorAll<HTMLElement>(".setgrid .frame")[back]?.focus());
  }
  const caption = (p: Photo) => sub ? sub(p) : takenDate(p.taken);
</script>

<Head {title} lede={open ? "" : lede}>
  {#snippet actions()}
    {#if exportParams && photos.length && !open}
      <button class="btn quiet" onclick={() => (app.exportQuery = exportParams)}>Export ZIP</button>
    {/if}
  {/snippet}
</Head>

{#if !open}
  {@render tools?.()}
  {#if loading && !photos.length}
    <p class="muted">Loading…</p>
  {:else if !photos.length}
    {@render empty?.()}
  {:else}
    <div class="setgrid">
      <Sheet>
        {#each photos as p, i (p.id)}
          <div role="listitem">
            <Frame src={p.missing ? null : `thumb/${p.id}`} name={p.name} sub={caption(p)}
                   mark={p.reviewed && mode === "library" ? "keep" : null}
                   label="{p.name}, open" onclick={() => { idx = i; open = true; }} />
          </div>
        {/each}
      </Sheet>
    </div>
  {/if}
{:else}
  <Viewer bind:photos bind:index={idx} {mode} onclose={close}
          onchanged={() => { if (!photos.length) open = false; }} />
{/if}
