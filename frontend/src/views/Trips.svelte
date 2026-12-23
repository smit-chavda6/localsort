<script module lang="ts">
  /** Where you were in the list, to come back to. */
  let last: string | null = null;
</script>

<script lang="ts">
  import { tick } from "svelte";
  import Head from "../components/Head.svelte";
  import Icon from "../components/Icon.svelte";
  import { api, plural, thumb } from "../lib/api";
  import { t } from "../lib/i18n.svelte";
  import { app } from "../lib/state.svelte";
  import { changeTrip, tripName, tripSize, tripWhen } from "../lib/trips";
  import type { Trip } from "../lib/types";

  // Trips and big days, found by date and place. Like prints from one journey kept together.
  let all = $state.raw<Trip[]>([]);
  let waiting = $state(0);
  let loading = $state(true);
  let hidden = $state(false);
  let picking = $state(false);
  let picked = $state<string[]>([]);
  let again: ReturnType<typeof setTimeout> | undefined;
  async function load() {
    clearTimeout(again);
    try {
      const r = await api<{ trips: Trip[]; waiting: number }>("api/trips");
      all = r.trips;
      waiting = r.waiting;
      if (waiting) again = setTimeout(load, 1500);
    } catch (e) { app.fail(e); }
    if (loading && last) { await tick(); document.getElementById(`t-${last}`)?.scrollIntoView({ block: "center" }); last = null; }
    loading = false;
  }
  $effect(() => { void app.version; void app.filling; void load(); });
  $effect(() => () => clearTimeout(again));

  const gone = $derived(all.filter((x) => x.hidden).length);
  const years = $derived.by(() => {
    const by = new Map<string, Trip[]>();
    for (const x of all) if (x.hidden === hidden) (by.get(x.start.slice(0, 4)) ?? by.set(x.start.slice(0, 4), []).get(x.start.slice(0, 4))!).push(x);
    return [...by].sort((a, b) => b[0].localeCompare(a[0]));
  });
  $effect(() => { if (hidden && !gone) hidden = false; });
  function press(x: Trip) {
    if (!picking) { last = x.id; app.go({ kind: "trip", id: x.id }); return; }
    picked = picked.includes(x.id) ? picked.filter((i) => i !== x.id) : [...picked, x.id];
  }
  async function act(what: "join" | "hide" | "show") {
    const said = { join: t("Joined into one"), hide: t("Hidden"), show: t("Shown again") }[what];
    try { await changeTrip({ what, trips: [...picked] }, said, said.toLowerCase()); picked = []; picking = false; }
    catch (e) { app.fail(e); }
  }
</script>

<Head title={hidden ? t("Hidden trips and events") : t("Trips and events")}
      lede={waiting ? t("Reading dates and places from {photos}…", { photos: plural(waiting, "photo") })
        : all.length && !hidden ? t("Found by when and where the photos were taken. Open one to give it a name.") : ""}>
  {#snippet actions()}
    {#if gone || hidden}<button class="btn quiet" onclick={() => { hidden = !hidden; picked = []; }}>{hidden ? t("Back to all") : t("Show {n} hidden", { n: gone })}</button>{/if}
    {#if all.length > 1 || picking}
      <button class="btn quiet" aria-pressed={picking} onclick={() => { picking = !picking; picked = []; }}>{picking ? t("Cancel") : hidden ? t("Select") : t("Join or hide")}</button>
    {/if}
  {/snippet}
</Head>

{#each years as [year, list] (year)}
  <section aria-labelledby="ty{year}">
    <h2 id="ty{year}">{year}</h2>
    <div class="trips">
      {#each list as x (x.id)}
        <button class={["trip", { on: picked.includes(x.id) }]} id="t-{x.id}" aria-pressed={picking ? picked.includes(x.id) : undefined} onclick={() => press(x)}>
          <span class={["pics", `n${x.covers.length}`]}>
            {#each x.covers as id (id)}<img src={thumb(id, x.covers.length < 3 ? 380 : 260)} alt="" loading="lazy" draggable="false" />{:else}<Icon name="trip" size={36} />{/each}
            {#if picking}<span class="tick"><Icon name="check" size={18} /></span>{/if}
          </span>
          <b>{tripName(x)}</b>
          <span class="when">{tripWhen(x)}<span>{tripSize(x)}</span></span>
        </button>
      {/each}
    </div>
  </section>
{:else}
  {#if !loading && !waiting}
    <div class="empty">
      <h2>{t("No trips yet")}</h2>
      <p>{t("LocalSort groups photos taken away from home, and days with many photos. It needs the date and place that phones and cameras store in the originals.")}</p>
    </div>
  {/if}
{/each}

{#if picking}
  <div class="selection" role="region" aria-label={t("Selected trips")}>
    <b>{t("{n} selected", { n: picked.length })}</b>
    {#if hidden}
      <button class="btn" disabled={!picked.length} onclick={() => act("show")}>{t("Show again")}</button>
    {:else}
      <button class="btn" disabled={picked.length < 2} onclick={() => act("join")}><Icon name="join" size={18} /> {t("Join into one")}</button>
      <button class="btn" disabled={!picked.length} onclick={() => act("hide")}><Icon name="hide" size={18} /> {t("Hide")}</button>
    {/if}
  </div>
{/if}

<style>
  section { margin-bottom: var(--s6); }
  h2 { margin: 0 0 var(--s3); font-size: var(--t-xl); }
  .trips { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: var(--s5) var(--s4); }
  .trip { min-width: 0; padding: 0; border: 0; background: none; text-align: left; }
  .pics { position: relative; display: grid; gap: 3px; aspect-ratio: 3 / 2; margin-bottom: var(--s2); border-radius: 10px; overflow: hidden; background: var(--sunk); color: var(--dim); }
  .pics > :global(svg) { place-self: center; }
  .n2 { grid-template-columns: 1.5fr 1fr; }
  .n3 { grid-template: 1fr 1fr / 1.8fr 1fr; } .n3 img:first-child { grid-row: 1 / 3; }
  .n4 { grid-template: 1fr 1fr 1fr / 2.2fr 1fr; } .n4 img:first-child { grid-row: 1 / 4; }
  img { width: 100%; height: 100%; min-width: 0; min-height: 0; object-fit: cover; display: block; }
  .trip b { display: block; font-size: var(--t-lg); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .trip:hover b { text-decoration: underline; text-underline-offset: 3px; text-decoration-thickness: 2px; }
  .when { display: flex; justify-content: space-between; gap: var(--s3); color: var(--dim); }
  .tick { position: absolute; right: 10px; top: 10px; display: grid; place-items: center; width: 34px; height: 34px; border: 2px solid #fff; border-radius: 50%; background: rgba(12, 14, 16, 0.45); color: #fff; }
  .tick :global(svg) { opacity: 0; stroke-width: 3; }
  .on .pics { outline: 4px solid var(--ink); outline-offset: 2px; }
  .on .tick { background: var(--ink); color: var(--sheet); } .on .tick :global(svg) { opacity: 1; }
  .selection { position: sticky; bottom: var(--s4); z-index: 9; display: flex; flex-wrap: wrap; align-items: center; gap: var(--s2); width: fit-content; margin: 0 auto;
               padding: var(--s2) var(--s2) var(--s2) var(--s4); border: 1px solid var(--line); border-radius: 12px; background: var(--sheet); box-shadow: var(--shadow); }
</style>
