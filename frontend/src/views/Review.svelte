<script lang="ts">
  import Head from "../components/Head.svelte";
  import Viewer from "../components/Viewer.svelte";
  import { api, plural } from "../lib/api";
  import { app } from "../lib/state.svelte";
  import type { Photo } from "../lib/types";

  // The main job: go through what LocalSort sorted, least certain first.
  let photos = $state<Photo[]>([]);
  let index = $state(0);
  let loading = $state(true);

  $effect(() => {
    void app.version;
    loading = true;
    api<{ images: Photo[] }>("api/images?view=todo")
      .then((r) => { photos = r.images; index = Math.min(index, Math.max(0, r.images.length - 1)); loading = false; })
      .catch((e) => { app.fail(e); loading = false; });
  });

  const lede = $derived(photos.length
    ? `${plural(photos.length, "photo")} to check, least certain first. Pick the right folder for each one, or confirm LocalSort's choice.`
    : "");
</script>

<Head title="To review" {lede} />

{#if loading && !photos.length}
  <p class="muted">Loading…</p>
{:else if photos.length}
  <Viewer bind:photos bind:index mode="review" />
{:else}
  <div class="empty">
    <h2>{app.summary?.total ? "You've checked everything" : "No photos yet"}</h2>
    {#if app.summary?.total}
      <p>New photos appear here after LocalSort sorts them. Your corrections teach it to sort similar photos the same way.</p>
      <button class="btn" onclick={() => app.go({ kind: "all" })}>See all photos</button>
    {:else}
      <p>Add photos to the folder you chose, then open LocalSort again. It sorts them and brings you back here.</p>
    {/if}
  </div>
{/if}

<style>
  .empty { max-width: 56ch; padding: var(--s5) 0; }
  .empty h2 { margin: 0 0 var(--s2); font-size: var(--t-xl); font-weight: 750; font-stretch: var(--narrow); }
  .empty p { margin: 0 0 var(--s4); color: var(--dim); }
</style>
