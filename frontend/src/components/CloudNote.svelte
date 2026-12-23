<script lang="ts">
  import Rich from "./Rich.svelte";
  import { api } from "../lib/api";
  // Warns when a sync program would upload the folder LocalSort files photos into.
  let { path }: { path: string } = $props();
  let cloud = $state<string | null>(null);
  $effect(() => {
    const p = path;
    const t = setTimeout(() => {
      api<{ cloud: string | null }>("api/app/check-folder", { path: p }).then((r) => { if (p === path) cloud = r.cloud; }).catch(() => {});
    }, 200);
    return () => clearTimeout(t);
  });
</script>

{#if cloud}
  <p role="alert"><Rich params={{ cloud }}
    text="**{cloud} uploads this folder.** LocalSort itself uploads nothing, but {cloud} would copy your sorted photos to its servers. Choose a folder outside {cloud} to keep them only on this computer." /></p>
{/if}

<style>
  p { margin: var(--s3) 0 0; padding: var(--s3) var(--s4); border-radius: 10px; background: #ffe27a; color: #14181b; }
</style>
