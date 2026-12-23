<script lang="ts">
  import { tick, untrack } from "svelte";
  import Head from "../components/Head.svelte";
  import Icon from "../components/Icon.svelte";
  import { plural, thumb } from "../lib/api";
  import { colorOf } from "../lib/colors";
  import { t } from "../lib/i18n.svelte";
  import { covers, loadMoments, monthName, monthShort, placeName, placesIn, type Moment } from "../lib/moments";
  import { app } from "../lib/state.svelte";

  // Every year is a sheet of twelve months, like a wall calendar. Empty months keep
  // their place, so gaps and busy summers are easy to see.
  let all = $state.raw<Moment[]>([]);
  let waiting = $state(0);
  let loading = $state(true);
  let again: ReturnType<typeof setTimeout> | undefined;
  async function load() {
    clearTimeout(again);
    try {
      const m = await loadMoments();
      all = m.all;
      waiting = m.waiting;
      if (waiting) again = setTimeout(load, 1500);
    } catch (e) { app.fail(e); }
    const first = loading;
    loading = false;
    if (first && app.lastMonth) {
      await tick();
      document.getElementById(`m${app.lastMonth}`)?.scrollIntoView({ block: "center" });
      document.getElementById(`m${app.lastMonth}`)?.focus({ preventScroll: true });
      app.lastMonth = null;
    }
  }
  $effect(() => { void app.version; void load(); });
  $effect(() => { void app.filling; untrack(() => { if (!all.length && !loading) void load(); }); });
  $effect(() => () => clearTimeout(again));

  const guessed = $derived(all.filter((p) => p.at && p.guess));
  const undated = $derived(all.filter((p) => !p.at));
  const years = $derived.by(() => {
    const by = new Map<string, Moment[][]>();
    for (const p of all) {
      if (!p.at) continue;
      const y = p.at.slice(0, 4);
      const months = by.get(y) ?? by.set(y, Array.from({ length: 12 }, () => [])).get(y)!;
      months[Number(p.at.slice(5, 7)) - 1].push(p);
    }
    return [...by].sort((a, b) => b[0].localeCompare(a[0])).map(([year, months]) => ({
      year, n: months.reduce((s, m) => s + m.length, 0),
      months: months.map((photos, m) => ({ key: `${year}-${String(m + 1).padStart(2, "0")}`, m, photos, faces: covers(photos),
        where: placesIn(photos).slice(0, 2).map((x) => placeName(x.place)).join(", ") })),
    }));
  });
  function open(m: { key: string; photos: Moment[]; where: string }) {
    app.lastMonth = m.key;
    app.go({ kind: "some", title: monthName(m.key), lede: m.where, ids: m.photos.map((p) => p.id), from: "timeline", month: m.key });
  }
  /** Arrow keys walk through the months that have photos. */
  function keys(e: KeyboardEvent) {
    const step = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: 6, ArrowUp: -6 }[e.key];
    if (!step) return;
    const list = [...document.querySelectorAll<HTMLElement>(".month")];
    const i = list.indexOf(document.activeElement as HTMLElement);
    if (i < 0) return;
    e.preventDefault();
    const d = Math.sign(step);
    let to = i + step;
    while (list[to] && list[to].tagName !== "BUTTON") to += d;
    (list[to] as HTMLButtonElement | undefined)?.focus();
  }
  const jump = (y: string) => document.getElementById(`y${y}`)?.scrollIntoView({ block: "start" });
</script>

<Head title={t("Timeline")} lede={waiting ? t("Reading dates from {photos}…", { photos: plural(waiting, "photo") })
  : guessed.length ? t("{photos} without a date inside, so the date of the file is used.", { photos: plural(guessed.length, "photo") }) : ""} />

{#if guessed.length && !waiting}
  <p class="fix"><button class="btn link" onclick={() => app.go({ kind: "some", title: t("Dates to check"), lede: t("Tick photos from the same day and choose “Date and place”."), ids: guessed.map((p) => p.id), from: "timeline", fix: "day" })}>{t("Correct these dates")}</button></p>
{/if}
{#if years.length}
  <div class="wrap">
    <!-- svelte-ignore a11y_no_static_element_interactions -->
    <div class="years" onkeydown={keys}>
      {#each years as y (y.year)}
        <section aria-labelledby="y{y.year}">
          <h2 id="y{y.year}">{y.year}<span>{plural(y.n, "photo")}</span></h2>
          <div class="months">
            {#each y.months as m (m.key)}
              {#if m.photos.length}
                <button class="month" id="m{m.key}" style:--c={colorOf((m.faces[0] ?? m.photos[0]).main)} onclick={() => open(m)}
                        aria-label="{monthName(m.key)}: {plural(m.photos.length, 'photo')}{m.where ? `, ${m.where}` : ''}">
                  <span class={["pic", `n${m.faces.length}`]}>{#each m.faces as p (p.id)}<img src={thumb(p.id, m.faces.length === 1 ? 230 : 160)} alt="" loading="lazy" decoding="async" draggable="false" />
                    {:else}<Icon name="folder" size={34} />{/each}</span>
                  <span class="cap"><b>{monthShort(m.m)}</b><span class="n">{m.photos.length}</span></span>
                  {#if m.where}<span class="where">{m.where}</span>{/if}
                </button>
              {:else}
                <div class="month blank">{monthShort(m.m)}</div>
              {/if}
            {/each}
          </div>
        </section>
      {/each}
      {#if undated.length}
        <p>{t("{photos} without any date.", { photos: plural(undated.length, "photo") })} <button class="btn link" onclick={() => app.go({ kind: "some", title: t("No date"), lede: "", ids: undated.map((p) => p.id), from: "timeline" })}>{t("Show")}</button></p>
      {/if}
    </div>
    {#if years.length > 1}
      <nav aria-label={t("Years")}>{#each years as y (y.year)}<button onclick={() => jump(y.year)}>{y.year}</button>{/each}</nav>
    {/if}
  </div>
{:else if !loading}
  <div class="empty"><p>{t("No photos yet. Choose “Add photos” to sort some.")}</p></div>
{/if}

<style>
  .fix { margin: calc(-1 * var(--s3)) 0 var(--s4); }
  .wrap { display: flex; align-items: flex-start; gap: var(--s5); }
  .years { flex: 1; min-width: 0; }
  section + section { margin-top: var(--s6); }
  h2 { display: flex; align-items: baseline; gap: var(--s3); margin: 0 0 var(--s3); font-size: var(--t-xxl); scroll-margin-top: calc(var(--bar-h) + var(--s3)); }
  h2 span { color: var(--dim); font-size: var(--t-md); font-weight: 400; letter-spacing: 0; }
  .months { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: var(--s4) var(--s3); }
  .month { display: block; align-self: start; min-width: 0; padding: 0; border: 0; background: none; text-align: left; border-radius: 8px; }
  .pic { display: grid; place-items: center; aspect-ratio: 1; border-radius: 8px; overflow: hidden; background: var(--c); color: #fff; }
  /* Several photos: a small group, not just one of them. */
  .n2, .n3, .n4 { grid-template: 1fr 1fr / 1fr 1fr; gap: 2px; place-items: stretch; background: var(--ground); }
  .n2 img { grid-row: span 2; }
  .n3 img:first-child { grid-row: span 2; }
  .pic img { min-width: 0; min-height: 0; }
  .pic img { display: block; width: 100%; height: 100%; object-fit: cover; }
  button.month:hover .pic img { filter: brightness(1.08); }
  button.month:hover b { text-decoration: underline; text-underline-offset: 3px; }
  .cap { display: flex; justify-content: space-between; gap: var(--s2); padding-top: 6px; }
  .n { color: var(--dim); }
  .where { display: block; color: var(--dim); font-size: var(--t-sm); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .blank { padding-top: 6px; border-top: 1px solid var(--line); border-radius: 0; color: var(--dim); }
  nav { position: sticky; top: calc(var(--bar-h) + var(--s3)); display: grid; max-height: calc(100vh - var(--bar-h) - var(--s6)); overflow-y: auto; }
  nav button { padding: 5px var(--s2); border: 0; border-radius: 6px; background: none; color: var(--dim); }
  nav button:hover { background: var(--sunk); color: var(--ink); }
  @media (min-width: 1700px) { .months { grid-template-columns: repeat(12, minmax(0, 1fr)); } }
  @media (max-width: 860px) { .months { grid-template-columns: repeat(4, minmax(0, 1fr)); } nav { display: none; } }
  @media (max-width: 520px) { .months { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
</style>
