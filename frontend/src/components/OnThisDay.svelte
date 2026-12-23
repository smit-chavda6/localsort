<script lang="ts">
  import { untrack } from "svelte";
  import { plural, thumb } from "../lib/api";
  import { language, t } from "../lib/i18n.svelte";
  import { covers, loadMoments, placeName, placesIn, span, type Moment } from "../lib/moments";
  import { app } from "../lib/state.svelte";

  // Photos from this date in earlier years. Only dates the camera wrote count.
  let all = $state.raw<Moment[]>([]);
  let today = $state(new Date());
  async function load() {
    today = new Date();
    try { all = (await loadMoments()).all.filter((m) => m.at && !m.guess); } catch { /* the rest of Home still works */ }
  }
  $effect(() => { void app.version; void load(); });
  $effect(() => { void app.filling; untrack(() => { if (!all.length) void load(); }); });

  const DAY = 86400000;
  /** Days between this photo and the same date in its year. */
  function off(m: Moment): number {
    const d = new Date(Number(m.at.slice(0, 4)), Number(m.at.slice(5, 7)) - 1, Number(m.at.slice(8, 10)));
    const near = (y: number) => Math.abs(d.getTime() - new Date(y, today.getMonth(), today.getDate()).getTime()) / DAY;
    return Math.round(Math.min(near(d.getFullYear()), near(d.getFullYear() + 1), near(d.getFullYear() - 1)));
  }
  const found = $derived.by(() => {
    const past = all.filter((m) => today.getTime() - new Date(m.at.slice(0, 10)).getTime() > 300 * DAY);
    const exact = past.filter((m) => off(m) === 0);
    const list = exact.some((m) => !m.hidden) ? exact : past.filter((m) => off(m) <= 3);
    const by = new Map<number, Moment[]>();
    // A few days around New Year belong to one memory, whichever year they're in.
    for (const m of list) {
      const ago = Math.round((today.getTime() - new Date(m.at.slice(0, 10)).getTime()) / (365.25 * DAY));
      (by.get(ago) ?? by.set(ago, []).get(ago)!).push(m);
    }
    return { exact: list === exact, years: [...by].map(([ago, photos]) => ({ ago, photos, faces: covers(photos) }))
      .filter((y) => y.faces.length).sort((a, b) => a.ago - b.ago).slice(0, 8) };
  });
  const title = $derived(found.exact ? t("On this day") : t("Around this day"));
  const date = $derived(today.toLocaleDateString(language.locale, { day: "numeric", month: "long" }));
  const ago = (n: number) => (n === 1 ? t("A year ago") : t("{n} years ago", { n }));
  function open(y: { ago: number; photos: Moment[] }) {
    const days = y.photos.map((m) => m.at.slice(0, 10)).sort();
    app.go({ kind: "some", title: ago(y.ago), lede: span(days[0], days[days.length - 1]), ids: y.photos.map((m) => m.id), from: "home" });
  }
</script>

{#if found.years.length}
  <section aria-labelledby="otd">
    <h2 id="otd">{title}<span>{date}</span></h2>
    <div class="years">
      {#each found.years as y (y.ago)}
        {const where = $derived(placesIn(y.photos).slice(0, 1).map((x) => placeName(x.place)).join(""))}
        <button onclick={() => open(y)} aria-label="{ago(y.ago)}, {plural(y.photos.length, 'photo')}{where ? `, ${where}` : ''}">
          <span class="pics">{#each y.faces as m (m.id)}<img src={thumb(m.id, 200)} alt="" loading="lazy" draggable="false" />{/each}</span>
          <b>{ago(y.ago)}</b><span class="where">{where || y.photos[0].at.slice(0, 4)}</span>
        </button>
      {/each}
    </div>
  </section>
{/if}

<style>
  section { margin-top: var(--s6); }
  h2 { margin: 0 0 var(--s3); font-size: var(--t-xl); }
  h2 span { margin-left: var(--s3); color: var(--dim); font-weight: 400; }
  .years { display: flex; gap: var(--s4); padding: 4px 4px var(--s2); margin: -4px; overflow-x: auto; scrollbar-width: thin; }
  button { flex: none; padding: 0; border: 0; background: none; text-align: left; }
  .pics { display: flex; gap: 3px; height: 150px; margin-bottom: var(--s2); border-radius: 10px; overflow: hidden; }
  img { height: 100%; width: 118px; object-fit: cover; display: block; }
  img:only-child { width: 200px; }
  button b { margin-right: var(--s2); }
  button:hover b { text-decoration: underline; text-underline-offset: 3px; text-decoration-thickness: 2px; }
  .where { color: var(--dim); }
</style>
