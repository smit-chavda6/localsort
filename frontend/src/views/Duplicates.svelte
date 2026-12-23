<script lang="ts">
  import { untrack } from "svelte";
  import Head from "../components/Head.svelte";
  import Icon from "../components/Icon.svelte";
  import Viewer from "../components/Viewer.svelte";
  import { api, bytes, plural, takenDate, thumb } from "../lib/api";
  import { app } from "../lib/state.svelte";
  import { mark, t } from "../lib/i18n.svelte";
  import type { DuplicateGroup, Photo, Summary } from "../lib/types";

  // Near-identical shots side by side. The best one is chosen; change it with a click.
  // The same screen serves "Best shot": several shots of one moment, with what sets them apart.
  let { shots = false }: { shots?: boolean } = $props();
  type Group = DuplicateGroup & { keepIds: number[] };
  let groups = $state<Group[]>([]);
  let loaded = $state(false);
  let looking = $state<Photo[]>([]);
  let idx = $state(0);
  let busy = $state(false);

  let left = $state(0);
  let again: ReturnType<typeof setTimeout> | undefined;
  /** Sets where you changed something yourself: a new answer doesn't undo that. */
  const touched = new Set<number>();
  const keyOf = (g: DuplicateGroup) => g.images[0].id;
  async function load() {
    clearTimeout(again);
    try {
      const r = await api<{ groups: DuplicateGroup[]; left?: number }>(shots ? "api/best-shots" : "api/duplicates");
      const mine = new Map(groups.filter((g) => touched.has(keyOf(g))).map((g) => [keyOf(g), g.keepIds]));
      groups = r.groups.map((g) => ({ ...g, keepIds: mine.get(keyOf(g))?.filter((id) => g.images.some((p) => p.id === id)) ?? [g.keep] }));
      left = r.left ?? 0;
      loaded = true;
      if (left) again = setTimeout(load, 1500);
    } catch (e) { app.fail(e); }
  }
  $effect(() => { void app.version; void shots; untrack(() => void load()); });
  $effect(() => () => clearTimeout(again));
  function about(g: Group, p: Photo): string {
    const say = { eyes: t("eyes look closed"), soft: t("less sharp"), sharpest: t("sharpest") };
    const notes = (g.notes?.[p.id] ?? []).map((n) => say[n]);
    if (!shots && p.id === g.keep) notes.push(t("best quality"));
    if (p.blurry) notes.push(t("blurry"));
    return notes.join(", ");
  }

  const kept = (g: Group, id: number) => g.keepIds.includes(id);
  const extras = (g: Group) => g.images.filter((p) => !kept(g, p.id));
  const size = (list: Photo[]) => list.reduce((t, p) => t + (p.size || 0), 0);
  function toggle(g: Group, id: number) {
    touched.add(keyOf(g));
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
      app.notify(gone.length ? t("Moved {photos} to trash", { photos: plural(gone.length, "photo") }) : t("Kept them all"), {
        undo: gone.length ? { label: t("moved {photos} to trash", { photos: plural(gone.length, "photo") }),
          run: async () => { await api("api/batch", { action: "restore", ids: gone }); } } : undefined,
      });
      await app.changed(summary);
    } catch (e) { app.fail(e); await app.changed().catch(() => {}); }
    busy = false;
  }
  async function resolveAll() {
    const n = groups.reduce((t, g) => t + extras(g).length, 0);
    const yes = await app.confirm(t("Clean up all duplicates?"),
      t("In each set the marked photos stay and {photos} ({size}) move to the trash. You can restore them from there.", { photos: plural(n, "photo"), size: bytes(size(groups.flatMap(extras))) }),
      t("Move {n} to trash", { n }));
    if (yes) await resolve(groups.filter((g) => g.keepIds.length));
  }
  async function notDupes(g: Group) {
    try {
      const r = await api<{ summary: Summary }>("api/duplicates/dismiss", { ids: g.images.map((p) => p.id) });
      app.notify(shots ? t("Kept them all. They won't be listed again") : t("These won't be listed as duplicates again"));
      await app.changed(r.summary);
    } catch (e) { app.fail(e); }
  }
</script>

<Head title={shots ? t("Best shot") : t("Duplicates")} lede={!groups.length ? "" : shots
  ? t("Several shots of the same moment. LocalSort suggests the sharpest one with open eyes; you decide. Click a photo to keep or remove it. Removed ones go to the trash.")
  : t("Copies and near-identical shots. Click a photo to keep or remove it; removed ones go to the trash, so you can get them back.")}>
  {#snippet actions()}
    {#if shots && left}<p class="left" aria-live="polite">{t("Looking at sharpness and eyes, {photos} left…", { photos: plural(left, "photo") })}</p>{/if}
    {#if groups.length > 1 && !shots}<button class="btn primary" onclick={resolveAll} disabled={busy}>{t("Keep the best of each")}</button>{/if}
  {/snippet}
</Head>

{#if loaded && !groups.length && !(shots && left)}
  <div class="empty">{#if shots}<h2>{t("Nothing to choose between")}</h2><p>{t("When you take several photos of the same thing within a minute, they're shown side by side here.")}</p>
    {:else}<h2>{t("No duplicates")}</h2><p>{t("If the same picture turns up twice, or you took ten of one scene, you can tidy them up here.")}</p>{/if}</div>
{/if}

{#each groups as g (g.images[0].id)}
  <section aria-label={shots ? takenDate(g.images[0].taken) : g.kind === "exact" ? t("Exact copies") : t("Near-identical shots")}>
    <div class="row">
      {#each g.images as p, i (p.id)}
        {const k = $derived(kept(g, p.id))}
        <figure class={{ out: !k }}>
          <button class="shot" aria-pressed={k} aria-label={t(k ? mark("{name}: keep. Click to change.") : mark("{name}: remove. Click to change."), { name: p.name })} onclick={() => toggle(g, p.id)}>
            <img src={thumb(p.id, 340)} alt="" loading="lazy" style:aspect-ratio={p.width && p.height ? Math.min(2, Math.max(0.6, p.width / p.height)) : 1} />
            <span class="mark"><Icon name={k ? "check" : "trash"} size={16} /> {k ? t("Keep") : t("Remove")}</span>
          </button>
          <figcaption>
            {#if shots}<b class={{ eyes: g.notes?.[p.id]?.includes("eyes") }}>{about(g, p) || "\u00a0"}</b><span>{p.name}</span>
            {:else}<b>{p.name}</b><span>{p.width ? `${p.width} × ${p.height}, ` : ""}{bytes(p.size)}{about(g, p) ? `, ${about(g, p)}` : ""}</span>{/if}
            <button class="btn link small" onclick={() => { looking = [...g.images]; idx = i; }}>{t("Look closer")}</button>
          </figcaption>
        </figure>
      {/each}
    </div>
    <div class="foot">
      <h2>{shots ? `${takenDate(g.images[0].taken)}, ${plural(g.images.length, "shot")}` : g.kind === "exact" ? plural(g.images.length, "exact copy", "exact copies") : plural(g.images.length, "near-identical shot")}</h2>
      {#if !shots || extras(g).length}<button class="btn quiet" onclick={() => notDupes(g)} disabled={busy}>{shots ? t("Keep all") : t("Not duplicates")}</button>{/if}
      <button class="btn primary" disabled={busy || !g.keepIds.length} onclick={() => (shots && !extras(g).length ? notDupes(g) : resolve([g]))}>
        {!g.keepIds.length ? t("Keep at least one") : extras(g).length ? t("Remove {n}, free {size}", { n: extras(g).length, size: bytes(size(extras(g))) }) : t("Keep all")}
      </button>
    </div>
  </section>
{/each}

{#if looking.length}
  <Viewer bind:photos={looking} bind:index={idx} mode="look" title={shots ? t("Best shot") : t("Duplicates")} onclose={() => (looking = [])} />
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
  .left { margin: 0; color: var(--dim); }
  .eyes { color: var(--warn); }
  .empty h2 { font-size: var(--t-xl); }
</style>
