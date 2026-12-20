<script lang="ts">
  import type { Snippet } from "svelte";
  import { app } from "../lib/state.svelte";

  let { title, lede = "", actions }: { title: string; lede?: string; actions?: Snippet } = $props();
</script>

<div class="head">
  <div class="text">
    <h1>{title}</h1>
    {#if lede}<p class="lede">{lede}</p>{/if}
  </div>
  <div class="actions">
    {#if app.newPhotos > 0}
      <button class="btn quiet" onclick={() => app.changed()}>
        {app.newPhotos} new {app.newPhotos === 1 ? "photo" : "photos"} sorted. Show
      </button>
    {/if}
    {@render actions?.()}
  </div>
</div>

<style>
  .head { display: flex; align-items: flex-start; gap: var(--s4); margin-bottom: var(--s5); }
  .text { flex: 1; min-width: 0; }
  h1 {
    margin: 0; font-size: var(--t-xxl); line-height: 1.05; font-weight: 800;
    font-stretch: var(--narrow); letter-spacing: 0.005em; overflow-wrap: anywhere;
  }
  .lede { margin: var(--s2) 0 0; color: var(--dim); max-width: 68ch; }
  .actions { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: var(--s2); padding-top: var(--s1); }
  @media (max-width: 720px) { h1 { font-size: var(--t-xl); } .head { flex-direction: column; } }
</style>
