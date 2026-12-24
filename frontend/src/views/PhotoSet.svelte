<script module lang="ts">
  /** Which order you like, kept while the window is open. */
  type Order = "new" | "old" | "sure" | "name";
  /** A trip is a story: it starts at the beginning. */
  const chosen = $state<{ list: Order; story: Order }>({ list: "new", story: "old" });
</script>

<script lang="ts">
  import { untrack, type Snippet } from "svelte";
  import Grid from "../components/Grid.svelte";
  import Head from "../components/Head.svelte";
  import Icon, { type IconName } from "../components/Icon.svelte";
  import Slideshow from "../components/Slideshow.svelte";
  import Viewer, { type Mode } from "../components/Viewer.svelte";
  import { batch, favourite, type BatchAction } from "../lib/actions";
  import { plural } from "../lib/api";
  import { mainOf } from "../lib/folders";
  import { language, t } from "../lib/i18n.svelte";
  import { dayName } from "../lib/moments";
  import { shell } from "../lib/shell.svelte";
  import { app } from "../lib/state.svelte";
  import type { Photo } from "../lib/types";

  // A list of photos in rows. Opening one shows it in the viewer; ticking some
  // brings up what you can do with all of them.
  let {
    title, lede = "", folder = null, load, mode, exportParams = null, caption, tools, empty, by = "auto", extra, story = false, book = false, fix,
  }: {
    title: string; lede?: string; folder?: string | null; load: () => Promise<Photo[]>; mode: Mode;
    exportParams?: URLSearchParams | null; caption?: (p: Photo) => string; tools?: Snippet; empty?: Snippet;
    /** Headings: by day (inside one month), or by month or year when that suits. */
    by?: "auto" | "day";
    story?: boolean;
    /** Offer to make a photo book of it. */
    book?: boolean;
    /** Opened to correct this about these photos. */
    fix?: "day" | "place";
    /** One more thing to do with the ticked photos. */
    extra?: { label: string; icon: IconName; run: (ids: number[]) => Promise<void> };
  } = $props();

  const order = $derived(story ? chosen.story : chosen.list);
  let photos = $state<Photo[]>([]);
  let loading = $state(true);
  let open = $state(false);
  let idx = $state(0);
  /** Coming back shows as many photos as before, with the same ones ticked. */
  const kept = app.kept;
  let picked = $state<number[]>(kept.picked ?? []);
  let shown = $state(kept.shown ?? 150);
  $effect(() => { kept.shown = shown; kept.picked = $state.snapshot(picked); });
  let busy = $state(false);

  const sortable = $derived(mode === "library" || mode === "person");
  function arrange(list: Photo[]) {
    if (!sortable) return list;
    const when = (p: Photo) => p.taken ?? "";
    const by = {
      new: (a: Photo, b: Photo) => when(b).localeCompare(when(a)),
      old: (a: Photo, b: Photo) => when(a).localeCompare(when(b)),
      sure: (a: Photo, b: Photo) => Number(a.reviewed) - Number(b.reviewed) || a.confidence - b.confidence,
      name: (a: Photo, b: Photo) => a.name.localeCompare(b.name, undefined, { numeric: true }),
    }[order];
    return [...list].sort(by);
  }

  $effect(() => {
    void app.version;
    const fn = load;
    // While a photo is open the list keeps still; closing it reloads.
    if (open) return;
    fn().then((p) => {
      if (open) return;
      photos = arrange(p);
      const ids = new Set(p.map((x) => x.id));
      picked = picked.filter((id) => ids.has(id));
      loading = false;
    }).catch((e) => { app.fail(e); loading = false; });
  });
  // An empty list fills as soon as a sort finds something for it.
  $effect(() => {
    void app.filling;
    untrack(() => {
      if (photos.length || loading || open) return;
      load().then((p) => { if (!photos.length && !open) photos = arrange(p); }).catch(() => {});
    });
  });
  $effect(() => { void order; untrack(() => { photos = arrange(photos); }); });

  /** Split by month or year, but only when that gives decent-sized groups. */
  const groups = $derived.by(() => {
    const list = photos.slice(0, shown);
    const plain = [{ key: "", start: 0, list }];
    if (!sortable || !["new", "old"].includes(order)) return plain;
    if (by === "day") {
      const out: typeof plain = [];
      for (const [i, p] of list.entries()) {
        const key = p.taken ? dayName(p.taken) : t("No date");
        if (out.at(-1)?.key !== key) out.push({ key, start: i, list: [] });
        out.at(-1)!.list.push(p);
      }
      return out;
    }
    for (const [len, form] of [[7, { month: "long", year: "numeric" }], [4, { year: "numeric" }]] as const) {
      const keys = new Set(photos.map((p) => (p.taken ?? "").slice(0, len)));
      if (keys.size < 2 || photos.length / keys.size < 7) continue;
      const out: typeof plain = [];
      for (const [i, p] of list.entries()) {
        const k = (p.taken ?? "").slice(0, len);
        const d = new Date(p.taken ?? "");
        const key = k && !Number.isNaN(d.getTime()) ? d.toLocaleDateString(language.locale, form) : t("No date");
        if (out.at(-1)?.key !== key) out.push({ key, start: i, list: [] });
        out.at(-1)!.list.push(p);
      }
      return out;
    }
    return plain;
  });

  function more(node: HTMLElement) {
    const o = new IntersectionObserver((e) => { if (e[0].isIntersecting) shown += 150; }, { rootMargin: "1200px" });
    o.observe(node);
    return () => o.disconnect();
  }

  function close() {
    open = false;
    const back = photos[idx]?.id;
    setTimeout(() => {
      const at = photos.findIndex((p) => p.id === back);
      document.querySelectorAll<HTMLElement>("main .tile .open")[at]?.focus();
    }, 60);
  }
  /** After moving a photo from here: is it still part of this list? */
  const stays = (p: Photo) => !folder || [p.category, ...(p.also ?? [])].some((c) => c === folder || (!folder.includes("/") && mainOf(c) === folder));

  // ---- many at once
  let size = $state(220);
  const height = $derived(shell.state?.settings.tile ?? size);
  let saving: ReturnType<typeof setTimeout> | undefined;
  function resize(v: number) {
    size = v;
    if (!shell.state) return;
    shell.state.settings.tile = v;
    clearTimeout(saving);
    saving = setTimeout(() => shell.post("settings", { tile: v }).catch(() => {}), 500);
  }
  const files = $derived(mode === "library" || mode === "person");
  const unchecked = $derived(photos.filter((p) => !p.reviewed && p.category !== app.summary?.review_folder).map((p) => p.id));
  const selectable = $derived(mode !== "locked" && mode !== "look");

  async function all(action: BatchAction, ids = picked, category: string | null = null) {
    if (busy) return;
    busy = true;
    if (await batch(action, [...ids], category)) picked = [];
    busy = false;
  }
  async function moveTo() {
    const name = await app.pickFolder(t("Move {photos} to", { photos: plural(picked.length, "photo") }));
    if (name) await all("file", picked, name);
  }
  async function confirmAll() {
    const yes = unchecked.length < 2 || await app.confirm(t("All in the right place?"),
      t("{photos} will be marked as checked and stay where they are. LocalSort learns from them, so take out any that don't belong first.", { photos: plural(unchecked.length, "photo") }),
      t("Confirm {n}", { n: unchecked.length }));
    if (yes) await all("file", unchecked);
  }
  async function trashAll() {
    const yes = await app.confirm(t("Move all to the trash?"), t("{photos} will move to the trash. You can restore them from there.", { photos: plural(photos.length, "photo") }), t("Move to trash"), true);
    if (yes) await all("trash", photos.map((p) => p.id));
  }
  const hearts = $derived(mode === "library" || mode === "person");
  async function heart(p: Photo) {
    try {
      const got = await favourite(p, !p.favourite);
      const at = photos.findIndex((x) => x.id === p.id);
      if (at >= 0) photos[at].favourite = got.favourite;
    } catch (e) { app.fail(e); }
  }
  /** Ticked photos that are all favourites already: the button takes the hearts off. */
  const allLoved = $derived(picked.length > 0 && photos.filter((p) => picked.includes(p.id)).every((p) => p.favourite));
  async function doExtra() {
    busy = true;
    try { await extra!.run(picked); picked = []; } catch (e) { app.fail(e); }
    busy = false;
  }
  // ---- showing them
  let show = $state<Photo[] | null>(null);
  const chosenOnes = () => photos.filter((p) => picked.includes(p.id));
  const makeBook = (list: Photo[]) => (app.booking = { photos: $state.snapshot(list) as Photo[], title: title.trim(), subtitle: "" });
  function fixDates(ids = picked) {
    const first = photos.find((p) => ids.includes(p.id));
    app.fixing = { ids: [...ids], taken: ids.length === 1 ? first?.taken : null, start: fix, done: () => (picked = []) };
  }
  let menu = $state(false);
  function shut(e: Event) { if (menu && !(e.target as HTMLElement).closest(".more-menu")) menu = false; }
  $effect(() => { if (!picked.length) menu = false; });

  function onkeydown(e: KeyboardEvent) {
    const t = e.target as HTMLElement;
    if (e.key === "Escape" && menu) { menu = false; return; }
    if (open || show || !selectable || ["INPUT", "SELECT", "TEXTAREA"].includes(t.tagName) || document.querySelector("dialog[open]")) return;
    if (e.key === "a" && (e.ctrlKey || e.metaKey)) picked = photos.map((p) => p.id);
    else if (e.key === "Escape" && picked.length) picked = [];
    else if (picked.length && !e.ctrlKey && !e.metaKey && files && e.key === "m") void moveTo();
    else if (picked.length && !e.ctrlKey && !e.metaKey && mode !== "trash" && (e.key === "x" || e.key === "Delete")) void all("trash");
    else return;
    e.preventDefault();
  }
</script>

<svelte:window {onkeydown} onclick={shut} />

<div inert={open || show !== null}>
<Head {title} {lede} {folder}>
  {#snippet actions()}
    {#if files && unchecked.length}
      <button class="btn quiet" onclick={confirmAll} disabled={busy}><Icon name="check" size={18} /> {t("All correct")}</button>
    {/if}
    {#if mode === "blurry" && photos.length > 1}
      <button class="btn quiet danger" onclick={trashAll} disabled={busy}>{t("Move all to trash")}</button>
    {/if}
    {#if sortable && photos.length > 1}
      <button class="btn quiet" onclick={() => (show = $state.snapshot(photos) as Photo[])}><Icon name="play" size={18} /> {t("Slideshow")}</button>
    {/if}
    {#if book && shell.on && photos.length}
      <button class="btn quiet" onclick={() => makeBook(photos)}><Icon name="book" size={18} /> {t("Photo book")}</button>
    {/if}
    {#if fix && photos.length}
      <button class="btn primary" onclick={() => fixDates(photos.map((p) => p.id))}><Icon name="when" size={18} /> {t("Set for all {n}", { n: photos.length })}</button>
    {/if}
    {#if exportParams && photos.length}
      <button class="btn quiet" onclick={() => (app.exportQuery = exportParams)}><Icon name="zip" size={18} /> {t("Export ZIP")}</button>
    {/if}
  {/snippet}
</Head>

{@render tools?.()}

{#if photos.length}
  <div class="view">
    <span class="muted">{plural(photos.length, "photo")}</span>
    {#if sortable}
      <label><span class="sr">{t("Order")}</span>
        <select class="select" value={order} onchange={(e) => (chosen[story ? "story" : "list"] = e.currentTarget.value as Order)}>
          <option value="new">{t("Newest first")}</option><option value="old">{t("Oldest first")}</option>
          <option value="sure">{t("Least certain first")}</option><option value="name">{t("By name")}</option>
        </select></label>
    {/if}
    <label class="size"><span>{t("Size")}</span>
      <input type="range" min="110" max="420" step="10" value={height} oninput={(e) => resize(e.currentTarget.valueAsNumber)} /></label>
  </div>
  {#each groups as g (g.key + g.start)}
    {#if g.key}<h2>{g.key}</h2>{/if}
    <Grid photos={g.list} start={g.start} {height} bind:picked {selectable} {caption} colours={!folder && mode !== "locked"} onheart={hearts ? heart : undefined}
          onopen={(i) => { idx = i; open = true; }} />
  {/each}
  {#if photos.length > shown}{#key shown}<div {@attach more} class="more"></div>{/key}{/if}
{:else if loading}
  <p class="muted">{t("Loading…")}</p>
{:else if empty}
  {@render empty()}
{:else}
  <div class="empty"><p>{t("No photos here any more.")}</p></div>
{/if}

{#if picked.length}
  <div class="selection" role="region" aria-label={t("Selected photos")}>
    <b>{t("{n} selected", { n: picked.length })}</b>
    {#if files}
      <button class="btn" onclick={moveTo} disabled={busy}><Icon name="folder" size={18} /> {t("Move to…")}</button>
      <button class="btn" onclick={() => all("file")} disabled={busy}><Icon name="check" size={18} /> {t("Correct here")}</button>
      <button class="btn" onclick={() => all(allLoved ? "unfavourite" : "favourite")} disabled={busy}><Icon name="heart" size={18} solid={allLoved} /> {allLoved ? t("Take out of Favourites") : t("Favourite")}</button>
      {#if extra}<button class="btn" onclick={doExtra} disabled={busy}><Icon name={extra.icon} size={18} /> {extra.label}</button>{/if}
      <button class="btn" onclick={() => fixDates()} disabled={busy}><Icon name="when" size={18} /> {t("Date and place")}</button>
      <span class="more-menu">
        <button class="btn icon" aria-label={t("More")} title={t("More")} aria-haspopup="menu" aria-expanded={menu} onclick={() => (menu = !menu)}><Icon name="more" size={18} /></button>
        {#if menu}
          <span class="menu" role="menu">
            <button role="menuitem" onclick={() => { menu = false; show = $state.snapshot(chosenOnes()) as Photo[]; }}><Icon name="play" size={18} /> {t("Slideshow")}</button>
            {#if shell.on}<button role="menuitem" onclick={() => { menu = false; makeBook(chosenOnes()); }}><Icon name="book" size={18} /> {t("Photo book")}</button>{/if}
            {#if app.summary?.locked.set_up}<button role="menuitem" onclick={() => { menu = false; void all("lock"); }}><Icon name="lock" size={18} /> {t("Lock")}</button>{/if}
          </span>
        {/if}
      </span>
    {:else if mode === "blurry"}
      <button class="btn" onclick={() => all("sharp")} disabled={busy}><Icon name="check" size={18} /> {t("Keep")}</button>
    {:else if mode === "trash"}
      <button class="btn" onclick={() => all("restore")} disabled={busy}>{t("Restore")}</button>
    {/if}
    {#if mode !== "trash"}<button class="btn danger" onclick={() => all("trash")} disabled={busy}><Icon name="trash" size={18} /> {t("Trash")}</button>{/if}
    <button class="btn icon" aria-label={t("Clear selection")} onclick={() => (picked = [])}><Icon name="close" size={18} /></button>
  </div>
{/if}

</div>

{#if open}
  <Viewer bind:photos bind:index={idx} {mode} {title} {stays} onclose={close} />
{/if}

{#if show}<Slideshow photos={show} {title} onclose={() => (show = null)} />{/if}

<style>
  .more-menu { position: relative; }
  .menu { position: absolute; right: 0; bottom: calc(100% + 10px); display: grid; min-width: 180px; padding: 5px; border: 1px solid var(--line); border-radius: 10px; background: var(--sheet); box-shadow: var(--shadow); }
  .menu button { display: flex; align-items: center; gap: var(--s2); min-height: 40px; padding: 0 var(--s3); border: 0; border-radius: 7px; background: none; text-align: left; white-space: nowrap; }
  .menu button:hover { background: var(--sunk); }
  .view { display: flex; flex-wrap: wrap; align-items: center; gap: var(--s2) var(--s4); margin-bottom: var(--s3); }
  .view .muted { margin-right: auto; }
  .size { display: flex; align-items: center; gap: var(--s2); color: var(--dim); }
  .size input { width: 130px; accent-color: var(--ink); }
  h2 { margin: var(--s5) 0 var(--s2); font-size: var(--t-xl); }
  .view + h2 { margin-top: 0; }
  .more { height: 1px; }
  .selection {
    position: sticky; bottom: var(--s4); z-index: 9; display: flex; flex-wrap: wrap; align-items: center; gap: var(--s2);
    width: fit-content; max-width: 100%; margin: var(--s5) auto 0; padding: var(--s2) var(--s2) var(--s2) var(--s4);
    border: 1px solid var(--line); border-radius: 12px; background: var(--sheet); box-shadow: var(--shadow);
  }
  .selection b { margin-right: var(--s2); }
</style>
