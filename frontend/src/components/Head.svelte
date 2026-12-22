<script lang="ts">
  import type { Snippet } from "svelte";
  import Tab from "./Tab.svelte";

  let { title, lede = "", folder = null, actions }:
    { title: string; lede?: string; folder?: string | null; actions?: Snippet } = $props();
</script>

<header class="head">
  <div class="text">
    <h1>{#if folder}<Tab {folder} size={34} />{/if}<span>{title}</span></h1>
    {#if lede}<p class="lede">{lede}</p>{/if}
  </div>
  {#if actions}<div class="actions">{@render actions()}</div>{/if}
</header>

<style>
  .head { display: flex; flex-wrap: wrap; align-items: flex-end; gap: var(--s3) var(--s5); margin-bottom: var(--s5); }
  .text { flex: 1 1 320px; min-width: 0; }
  h1 { display: flex; align-items: center; gap: var(--s3); margin: 0; font-size: var(--t-xxl); }
  h1 span { min-width: 0; overflow-wrap: anywhere; }
  .lede { margin: var(--s2) 0 0; color: var(--dim); max-width: 68ch; }
  .actions { display: flex; flex-wrap: wrap; gap: var(--s2); }
</style>
