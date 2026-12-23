<script lang="ts">
  import Grid from "../components/Grid.svelte";
  import Head from "../components/Head.svelte";
  import Icon from "../components/Icon.svelte";
  import PersonCard from "../components/PersonCard.svelte";
  import Tab from "../components/Tab.svelte";
  import Viewer from "../components/Viewer.svelte";
  import { api, plural, thumb } from "../lib/api";
  import { favourite, label } from "../lib/actions";
  import { mainOf, subOf } from "../lib/folders";
  import { t } from "../lib/i18n.svelte";
  import { shell } from "../lib/shell.svelte";
  import { app } from "../lib/state.svelte";
  import type { FilterOptions, Filters, Photo, SearchResults, View } from "../lib/types";

  let { view }: { view: Extract<View, { kind: "search" }> } = $props();
  const NONE: Filters = { people: [], place: "", year: null, folder: "", favourite: false };
  let res = $state<SearchResults | null>(null);
  let all = $state<Photo[]>([]);
  let open = $state(false);
  let idx = $state(0);
  let looking = $state(true);
  let options = $state<FilterOptions | null>(null);

  /** The address of a search: words, and filters you chose or that are read from the words. */
  function params(q: string, f: Filters | undefined, plain?: boolean) {
    const p = new URLSearchParams();
    if (q) p.set("q", q);
    for (const id of f?.people ?? []) p.append("person", String(id));
    if (f?.place) p.set("place", f.place);
    if (f?.year) p.set("year", String(f.year));
    if (f?.folder) p.set("folder", f.folder);
    if (f?.favourite) p.set("fav", "1");
    if (!f && !plain) p.set("read", "1");
    return p;
  }
  const some = (f?: Filters | null) => Boolean(f && (f.people.length || f.place || f.year || f.folder || f.favourite));
  const address = $derived(params(view.query, some(view.filters) ? view.filters : undefined, view.plain).toString());
  const blank = $derived(!view.query && !some(view.filters));

  let asked = "";
  $effect(() => {
    void app.version;
    const a = address;
    if (a !== asked) { looking = true; open = false; asked = a; }
    if (open) return;
    if (blank) { res = null; all = []; looking = false; return; }
    api<SearchResults>(`api/search?${a}`)
      .then((r) => { if (a === address && !open) { res = r; all = [...r.text, ...r.pictures, ...r.maybe]; } })
      .catch((e) => app.fail(e))
      .finally(() => { if (a === address) looking = false; });
  });
  $effect(() => { void app.version; api<FilterOptions>("api/filters").then((r) => (options = r)).catch((e) => app.fail(e)); });

  // ---- the filters in use
  const now = $derived<Filters>((some(view.filters) ? view.filters : blank ? null : res?.filters) ?? NONE);
  const words = $derived(some(view.filters) || blank || !res ? view.query : res.words);
  /** LocalSort read the filters from what you typed. */
  const guessed = $derived(!some(view.filters) && !looking && some(res?.filters));
  function change(part: Partial<Filters>) {
    const next = { ...now, ...part };
    app.go({ kind: "search", query: words, filters: some(next) ? next : undefined, plain: !some(next) });
  }
  const cover = (id: number) => options?.people.find((p) => p.id === id)?.cover_face;
  const person = (id: number) => options?.people.find((p) => p.id === id)?.name ?? "…";
  const free = $derived(options?.people.filter((p) => !now.people.includes(p.id)) ?? []);
  const folders = $derived.by(() => {
    const s = app.summary;
    if (!s) return [];
    const names = new Set(Object.keys(s.counts).filter((c) => c !== s.review_folder));
    for (const c of [...names]) names.add(mainOf(c));
    return [...names].sort((a, b) => a.localeCompare(b));
  });

  const total = $derived(res ? res.text.length + res.pictures.length + res.maybe.length : 0);
  const saved = $derived.by(() => {
    if (!guessed || !res?.filters) return new URLSearchParams(address.replace(/(^|&)read=1/, ""));
    return params(res.words, res.filters);
  });
  async function readAll() {
    try { await shell.post("read-text"); app.notify(t("Reading text in your photos. You can keep working")); }
    catch (e) { app.fail(e); }
  }
  async function heart(p: Photo) {
    try {
      const got = await favourite(p, !p.favourite);
      for (const list of [res?.text, res?.pictures, res?.maybe, all]) for (const x of list ?? []) if (x.id === p.id) x.favourite = got.favourite;
    } catch (e) { app.fail(e); }
  }
</script>

<Head title={view.query ? `“${view.query}”` : t("Search")}
      lede={looking ? t("Looking…") : res && total ? t("{photos} found.", { photos: plural(total, "photo") }) : ""}>
  {#snippet actions()}
    {#if total}
      <button class="btn quiet" onclick={() => (app.exportQuery = saved)}><Icon name="zip" size={18} /> {t("Export ZIP")}</button>
    {/if}
  {/snippet}
</Head>

<div class="filters" role="group" aria-label={t("Filters")}>
  {#each now.people as id (id)}
    <button class="pill set" onclick={() => change({ people: now.people.filter((x) => x !== id) })} aria-label={t("Remove the filter {name}", { name: person(id) })}>
      {#if cover(id)}<img src="face/{cover(id)}" alt="" onerror={(e) => ((e.currentTarget as HTMLElement).hidden = true)} />{/if}{person(id)}<Icon name="close" size={14} /></button>
  {/each}
  {#if free.length && now.people.length < 5}
    <span class="pill"><Icon name="people" size={16} />{now.people.length ? t("And who else?") : t("Person")}
      <select aria-label={t("Person")} value="" onchange={(e) => change({ people: [...now.people, Number(e.currentTarget.value)] })}>
        <option value="" disabled></option>
        {#each free as p (p.id)}<option value={p.id}>{p.name} ({p.photos})</option>{/each}
      </select></span>
  {/if}
  {#if options?.places.length || now.place}
    <span class={["pill", { set: now.place }]}><Icon name="map" size={16} />{now.place ? now.place.split("|").find(Boolean) : t("Place")}
      <select aria-label={t("Place")} value={now.place} onchange={(e) => change({ place: e.currentTarget.value })}>
        <option value="">{t("Any place")}</option>
        {#each options?.places ?? [] as p (p.key)}<option value={p.key}>{p.town ? `    ${p.town}` : p.region ? `  ${p.region}` : p.country} ({p.photos})</option>{/each}
      </select></span>
  {/if}
  {#if options?.years.length}
    <span class={["pill", { set: now.year }]}><Icon name="timeline" size={16} />{now.year ?? t("Year")}
      <select aria-label={t("Year")} value={now.year ?? ""} onchange={(e) => change({ year: Number(e.currentTarget.value) || null })}>
        <option value="">{t("Any year")}</option>
        {#each options.years as y (y.year)}<option value={y.year}>{y.year} ({y.photos})</option>{/each}
      </select></span>
  {/if}
  <span class={["pill", { set: now.folder }]}>{#if now.folder}<Tab folder={now.folder} size={16} />{label(now.folder)}{:else}<Icon name="folder" size={16} />{t("Folder")}{/if}
    <select aria-label={t("Folder")} value={now.folder} onchange={(e) => change({ folder: e.currentTarget.value })}>
      <option value="">{t("Any folder")}</option>
      {#each folders as f (f)}<option value={f}>{subOf(f) ? `    ${subOf(f)}` : f}</option>{/each}
    </select></span>
  {#if options?.favourites || now.favourite}
    <button class={["pill", { set: now.favourite }]} aria-pressed={now.favourite} onclick={() => change({ favourite: !now.favourite })}>
      <Icon name="heart" size={16} solid={now.favourite} />{t("Favourites")}</button>
  {/if}
  {#if some(now)}<button class="btn link small" onclick={() => app.go({ kind: "search", query: words, plain: true })}>{t("Clear filters")}</button>{/if}
</div>
{#if res?.english && !looking && !guessed}
  <p class="read">{t("LocalSort looked for “{words}”.", { words: res.english })}</p>
{/if}
{#if res?.unknown.length && !looking}
  <p class="read">{t("No picture word for {words} yet, so it was only looked for in names and text.", { words: res.unknown.map((w) => `“${w}”`).join(", ") })}</p>
{/if}
{#if guessed && res}
  <p class="read">{res.words ? t("LocalSort looked for “{words}” with these filters.", { words: res.words }) : t("LocalSort read these filters from your words.")}
    <button class="btn link" onclick={() => app.go({ kind: "search", query: view.query, plain: true })}>{t("Search for the words instead")}</button></p>
{/if}

{#if blank}
  <div class="empty"><p>{t("Type what you're looking for at the top, choose filters, or do both: “beach” with a person and a year.")}</p></div>
{:else if res && !looking}
  {#if res.people.length}
    <h2>{t("People")}</h2>
    <div class="people">{#each res.people as p (p.id)}<PersonCard person={p} />{/each}</div>
  {/if}
  {#if res.text.length}
    <h2>{t("Words in the photo or its name")}</h2>
    <ul>
      {#each res.text as p, i (p.id)}
        <li><button onclick={() => { idx = i; open = true; }}>
          <img src={thumb(p.id, 110)} alt="" loading="lazy" />
          <span class="what"><b>{p.name}</b>
            {#if p.snippet}<span>{p.snippet.before}<mark>{p.snippet.match}</mark>{p.snippet.after}</span>{:else}<span>{label(p.category)}</span>{/if}
          </span>
        </button></li>
      {/each}
    </ul>
  {/if}
  {#if res.pictures.length}
    {#if res.words}<h2>{t("Looks like “{words}”", { words: res.words })}</h2>{:else if res.people.length}<h2>{t("Photos")}</h2>{/if}
    <Grid photos={res.pictures} start={res.text.length} height={210} selectable={false} colours onheart={heart} onopen={(i) => { idx = i; open = true; }} />
  {/if}
  {#if res.maybe.length}
    <h2>{t("Might also match")}</h2>
    <Grid photos={res.maybe} start={res.text.length + res.pictures.length} height={130} selectable={false} colours
          onopen={(i) => { idx = i; open = true; }} />
  {/if}
  {#if !total && !res.people.length}
    <div class="empty">
      <h2>{t("Nothing found")}</h2>
      {#if some(now)}
        <p>{t("No photo fits all of this. Take away a filter or a word.")}</p>
      {:else}
        <p>{t("Try fewer or different words, such as “dog”, “receipt” or someone's name.")}
          {#if !res.picture_search}{shell.on ? t("Searching by what's in a picture needs the AI model, which you can download in Settings.") : t("Searching by what's in a picture needs the AI model.")}{/if}</p>
      {/if}
      {#if shell.on && shell.state?.ocr_ready}
        <p>{t("LocalSort reads text in documents, screenshots and unsure photos. It can read signs and labels in all the others too.")}</p>
        <button class="btn quiet" onclick={readAll} disabled={shell.busy}><Icon name="text" size={18} /> {t("Read text in all photos")}</button>
      {/if}
    </div>
  {/if}
{/if}

{#if open}
  <Viewer bind:photos={all} bind:index={idx} mode="library" title={t("Search")} onclose={() => (open = false)} />
{/if}

<style>
  .filters { display: flex; flex-wrap: wrap; align-items: center; gap: var(--s2); margin-bottom: var(--s4); }
  /* The list of choices is the computer's own, laid invisibly over the pill. */
  .pill { position: relative; display: inline-flex; align-items: center; gap: 7px; min-height: 38px; padding: 0 var(--s3); border: 1px solid var(--line); border-radius: 19px; background: var(--sheet); white-space: nowrap; }
  .pill:hover { background: var(--sunk); }
  .pill.set { border-color: var(--ink); background: var(--ink); color: var(--sheet); font-weight: 600; }
  .pill select { position: absolute; inset: 0; width: 100%; height: 100%; opacity: 0; cursor: pointer; }
  .pill:has(select:focus-visible) { outline: 3px solid var(--ink); outline-offset: 2px; }
  .pill select option { color: var(--ink); background: var(--sheet); font-weight: 400; }
  .pill img { width: 26px; height: 26px; margin-left: -6px; border-radius: 50%; object-fit: cover; }
  .read { margin: calc(-1 * var(--s2)) 0 var(--s4); color: var(--dim); }
  h2 { margin: var(--s6) 0 var(--s3); font-size: var(--t-xl); }
  .filters + h2, .read + h2 { margin-top: 0; }
  .people { display: flex; flex-wrap: wrap; gap: var(--s5); }
  ul { display: grid; grid-template-columns: repeat(auto-fill, minmax(340px, 1fr)); gap: var(--s2); margin: 0; padding: 0; list-style: none; }
  li button { display: flex; gap: var(--s3); width: 100%; height: 100%; padding: var(--s2); border: 0; border-radius: 10px; background: var(--sunk); text-align: left; }
  li button:hover { background: var(--press); }
  li img { flex: none; width: 88px; height: 88px; object-fit: cover; border-radius: 6px; }
  .what { min-width: 0; padding-top: 2px; overflow: hidden; }
  .what b { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .what span { display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; color: var(--dim); font-size: var(--t-sm); }
</style>
