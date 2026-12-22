<script lang="ts">
  import Head from "../components/Head.svelte";
  import Icon from "../components/Icon.svelte";
  import Viewer from "../components/Viewer.svelte";
  import { api, bytes, plural, thumb } from "../lib/api";
  import { app } from "../lib/state.svelte";
  import type { DuplicateGroup, Photo, Summary } from "../lib/types";

  // Near-identical shots side by side. The best one is chosen; change it with a click.
  type Group = DuplicateGroup & { keepIds: number[] };
  let groups = $state<Group[]>([]);
  let loaded = $state(false);
  let looking = $state<Photo[]>([]);
  let idx = $state(0);
  let busy = $state(false);

  $effect(() => {
    void app.version;
    api<{ groups: DuplicateGroup[] }>("api/duplicates")
      .then((r) => { groups = r.groups.map((g) => ({ ...g, keepIds: [g.keep] })); loaded = true; })
      .catch((e) => app.fail(e));
  });

  const kept = (g: Group, id: number) => g.keepIds.includes(id);
  const extras = (g: Group) => g.images.filter((p) => !kept(g, p.id));
  const size = (list: Photo[]) => list.reduce((t, p) => t + (p.size || 0), 0);
  function toggle(g: Group, id: number) {
    g.keepIds = kept(g, id) ? g.keepIds.filter((k) => k !== id) : [...g.keepIds, id];
  }
  async function resolve(list: Group[]) {
    if (busy) return;
    busy = true;
    const gone: number[] = [];
    try {
      let summary: Summary | undefined;
      for (const g of list) {
        const remove = extras(g).map((p) => p.id);
        summary = (await api<{ summary: Summary }>("api/duplicates/resolve", { keep: g.keepIds, remove })).summary;
        gone.push(...remove);
      }
      app.notify(gone.length ? `Moved ${plural(gone.length, "photo")} to trash` : "Kept them all", {
        undo: gone.length ? { label: `moved ${plural(gone.length, "photo")} to trash`,
          run: async () => { await api("api/batch", { action: "restore", ids: gone }); } } : undefined,
      });
      await app.changed(summary);
    } catch (e) { app.fail(e); await app.changed().catch(() => {}); }
    busy = false;
  }
  async function resolveAll() {
    const n = groups.reduce((t, g) => t + extras(g).length, 0);
    const yes = await app.confirm("Clean up all duplicates?",
      `In each set the marked photos stay and ${plural(n, "extra")} (${bytes(size(groups.flatMap(extras)))}) move to the trash. You can restore them from there.`,
      `Move ${n} to trash`);
    if (yes) await resolve(groups.filter((g) => g.keepIds.length));
  }
  async function notDupes(g: Group) {
    try {
      const r = await api<{ summary: Summary }>("api/duplicates/dismiss", { ids: g.images.map((p) => p.id) });
      app.notify("These won't be listed as duplicates again");
      await app.changed(r.summary);
    } catch (e) { app.fail(e); }
  }
</script>

<Head title="Duplicates" lede={groups.length ? "Copies and near-identical shots. Click a photo to keep or remove it; removed ones go to the trash, so you can get them back." : ""}>
  {#snippet actions()}
    {#if groups.length > 1}<button class="btn primary" onclick={resolveAll} disabled={busy}>Keep the best of each</button>{/if}
  {/snippet}
</Head>

{#if loaded && !groups.length}
  <div class="empty"><h2>No duplicates</h2><p>If the same picture turns up twice, or you took ten of one scene, you can tidy them up here.</p></div>
{/if}

{#each groups as g (g.images[0].id)}
  <section aria-label={g.kind === "exact" ? "Exact copies" : "Near-identical shots"}>
    <div class="row">
      {#each g.images as p, i (p.id)}
        {const k = $derived(kept(g, p.id))}
        <figure class={{ out: !k }}>
          <button class="shot" aria-pressed={k} aria-label="{p.name}: {k ? 'keep' : 'remove'}. Click to change." onclick={() => toggle(g, p.id)}>
            <img src={thumb(p.id, 340)} alt="" loading="lazy" style:aspect-ratio={p.width && p.height ? Math.min(2, Math.max(0.6, p.width / p.height)) : 1} />
            <span class="mark"><Icon name={k ? "check" : "trash"} size={16} /> {k ? "Keep" : "Remove"}</span>
          </button>
          <figcaption>
            <b>{p.name}</b>
            <span>{p.width ? `${p.width} × ${p.height}, ` : ""}{bytes(p.size)}{p.id === g.keep ? ", best quality" : ""}{p.blurry ? ", blurry" : ""}</span>
            <button class="btn link small" onclick={() => { looking = [...g.images]; idx = i; }}>Look closer</button>
          </figcaption>
        </figure>
      {/each}
    </div>
    <div class="foot">
      <h2>{g.images.length} {g.kind === "exact" ? "exact copies" : "near-identical shots"}</h2>
      <button class="btn quiet" onclick={() => notDupes(g)} disabled={busy}>Not duplicates</button>
      <button class="btn primary" disabled={busy || !g.keepIds.length} onclick={() => resolve([g])}>
        {!g.keepIds.length ? "Keep at least one" : extras(g).length ? `Remove ${extras(g).length}, free ${bytes(size(extras(g)))}` : "Keep all"}
      </button>
    </div>
  </section>
{/each}

{#if looking.length}
  <Viewer bind:photos={looking} bind:index={idx} mode="look" title="Duplicates" onclose={() => (looking = [])} />
{/if}

<style>
  section { margin-bottom: var(--s6); padding-bottom: var(--s5); border-bottom: 1px solid var(--line); }
  .row { display: flex; gap: var(--s4); overflow-x: auto; padding: 4px 4px var(--s2); }
  figure { flex: 0 0 auto; width: min-content; margin: 0; }
  .shot { position: relative; display: block; padding: 0; border: 0; border-radius: 8px; overflow: hidden; background: var(--sunk); outline: 4px solid #2b7a39; }
  .shot:focus-visible { outline: 4px solid var(--ink); outline-offset: 2px; }
  img { display: block; height: 250px; width: auto; object-fit: cover; }
  .mark { position: absolute; left: 0; bottom: 0; display: flex; align-items: center; gap: 6px; padding: 5px 12px 5px 9px; border-radius: 0 8px 0 0; background: #2b7a39; color: #fff; font-weight: 600; }
  .out .shot { outline: 1px solid var(--line); }
  .out img { opacity: 0.42; }
  .out .mark { background: #b3261e; }
  figcaption { min-width: 170px; margin-top: var(--s3); }
  figcaption b, figcaption span { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  figcaption span { color: var(--dim); font-size: var(--t-sm); }
  .foot { display: flex; flex-wrap: wrap; align-items: center; gap: var(--s2); margin-top: var(--s4); }
  h2 { flex: 1; margin: 0; font-size: var(--t-lg); }
  .empty h2 { font-size: var(--t-xl); }
</style>
