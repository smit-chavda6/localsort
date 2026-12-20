<script lang="ts">
  import Head from "../components/Head.svelte";
  import Frame from "../components/Frame.svelte";
  import { api, bytes, plural } from "../lib/api";
  import { app } from "../lib/state.svelte";
  import type { DuplicateGroup, Summary } from "../lib/types";

  // Near-identical shots side by side. Circled: keep. Crossed: goes to the trash.
  let groups = $state<(DuplicateGroup & { keepIds: number[] })[]>([]);
  let loaded = $state(false);

  $effect(() => {
    void app.version;
    api<{ groups: DuplicateGroup[] }>("api/duplicates")
      .then((r) => { groups = r.groups.map((g) => ({ ...g, keepIds: [g.keep] })); loaded = true; })
      .catch((e) => app.fail(e));
  });

  const kept = (g: (typeof groups)[number], id: number) => g.keepIds.includes(id);
  const removingOf = (g: (typeof groups)[number]) => g.images.filter((p) => !kept(g, p.id));

  function toggle(g: (typeof groups)[number], id: number) {
    g.keepIds = g.keepIds.includes(id) ? g.keepIds.filter((k) => k !== id) : [...g.keepIds, id];
  }
  async function resolve(g: (typeof groups)[number]) {
    const remove = g.images.filter((p) => !g.keepIds.includes(p.id)).map((p) => p.id);
    try {
      const r = await api<{ summary: Summary }>("api/duplicates/resolve", { keep: g.keepIds, remove });
      app.notify(remove.length ? `Moved ${plural(remove.length, "photo")} to the trash` : "Kept them all", {
        undo: remove.length ? {
          label: "duplicates moved to the trash",
          run: async () => { for (const id of remove) await api(`api/images/${id}/restore`, {}); },
        } : undefined,
      });
      await app.changed(r.summary);
    } catch (e) { app.fail(e); }
  }
  async function notDupes(g: (typeof groups)[number]) {
    try {
      const r = await api<{ summary: Summary }>("api/duplicates/dismiss", { ids: g.images.map((p) => p.id) });
      app.notify("These won't be shown as duplicates again");
      await app.changed(r.summary);
    } catch (e) { app.fail(e); }
  }
  const lede = $derived(app.summary?.duplicates.groups
    ? `Removing the extras frees ${bytes(app.summary.duplicates.reclaimable)}. Click a photo to keep or remove it. Removed photos go to the trash, so you can restore them.`
    : "");
</script>

<Head title="Duplicates" {lede} />

{#if loaded && !groups.length}
  <div class="empty"><h2>No duplicates</h2><p>Copies and near-identical shots will show up here.</p></div>
{/if}

<div class="groups">
  {#each groups as g (g.images[0].id)}
    <section aria-label="{g.kind === 'exact' ? 'Exact copies' : 'Near-identical shots'}">
      <h2>{g.kind === "exact" ? `${g.images.length} exact copies` : `${g.images.length} near-identical shots`}</h2>
      <div class="row">
        {#each g.images as p (p.id)}
          <div class="cell">
            <Frame src="thumb/{p.id}" name={p.name}
                   sub="{p.width ? `${p.width} × ${p.height}, ` : ''}{bytes(p.size)}{p.id === g.keep ? ', best' : ''}{p.blurry ? ', blurry' : ''}"
                   mark={kept(g, p.id) ? "keep" : "remove"} dim={!kept(g, p.id)}
                   label="{p.name}: {kept(g, p.id) ? 'keep' : 'remove'}. Click to change."
                   onclick={() => toggle(g, p.id)} />
          </div>
        {/each}
      </div>
      <div class="foot">
        <span class="muted small">{removingOf(g).length ? `Frees ${bytes(removingOf(g).reduce((t, p) => t + (p.size || 0), 0))}` : ""}</span>
        <button class="btn quiet" onclick={() => notDupes(g)}>Not duplicates</button>
        <button class="btn primary" disabled={!g.keepIds.length} onclick={() => resolve(g)}>
          {!g.keepIds.length ? "Keep at least one" : removingOf(g).length ? `Move ${removingOf(g).length} to trash` : "Keep all"}
        </button>
      </div>
    </section>
  {/each}
</div>

<style>
  .groups { display: flex; flex-direction: column; gap: var(--s6); }
  h2 { margin: 0 0 var(--s2); font-size: var(--t-lg); font-weight: 700; font-stretch: 85%; }
  .row { display: flex; gap: 3px; overflow-x: auto; }
  .cell { flex: 0 0 220px; }
  .foot { display: flex; align-items: center; gap: var(--s2); margin-top: var(--s3); }
  .foot .muted { margin-right: auto; }
  .empty h2 { font-size: var(--t-xl); font-stretch: var(--narrow); font-weight: 750; }
  .empty p { color: var(--dim); }
  @media (max-width: 720px) { .cell { flex-basis: 46%; } .foot { flex-wrap: wrap; } }
</style>
