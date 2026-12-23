<script lang="ts">
  import BookMaker from "./components/BookMaker.svelte";
  import Dialogs from "./components/Dialogs.svelte";
  import FolderPicker from "./components/FolderPicker.svelte";
  import Sidebar from "./components/Sidebar.svelte";
  import Teach from "./components/Teach.svelte";
  import Toast from "./components/Toast.svelte";
  import TopBar from "./components/TopBar.svelte";
  import WhenWhere from "./components/WhenWhere.svelte";
  import AiPictures from "./views/AiPictures.svelte";
  import Duplicates from "./views/Duplicates.svelte";
  import Home from "./views/Home.svelte";
  import Locked from "./views/Locked.svelte";
  import MapView from "./views/MapView.svelte";
  import People from "./views/People.svelte";
  import PersonView from "./views/PersonView.svelte";
  import PhotoSet from "./views/PhotoSet.svelte";
  import QuickCheck from "./views/QuickCheck.svelte";
  import Review from "./views/Review.svelte";
  import Search from "./views/Search.svelte";
  import TripView from "./views/TripView.svelte";
  import Trips from "./views/Trips.svelte";
  import Settings from "./views/Settings.svelte";
  import Setup from "./views/Setup.svelte";
  import Timeline from "./views/Timeline.svelte";
  import Icon from "./components/Icon.svelte";
  import { label } from "./lib/actions";
  import { api, bytes, plural } from "./lib/api";
  import { mainOf } from "./lib/folders";
  import { language, t } from "./lib/i18n.svelte";
  import { shell } from "./lib/shell.svelte";
  import { app } from "./lib/state.svelte";
  import { applyTheme } from "./lib/theme";
  import type { Photo } from "./lib/types";

  let ready = $state(false);
  /** First run of the desktop app: choose folders before anything else. */
  let setup = $state(false);
  let failed = $state("");
  async function begin() {
    failed = "";
    try {
      await shell.load();
      applyTheme(shell.state?.settings.theme ?? "system");
      if (shell.state && !shell.state.library) setup = true;
      else await app.refresh();
      ready = true;
    } catch (e) { failed = e instanceof Error ? e.message : String(e); }
  }
  $effect(() => { document.documentElement.lang = language.now; });
  $effect(() => {
    void begin();
    const t = setInterval(() => app.checkForNew(), 15000);
    return () => clearInterval(t);
  });

  const images = (q: string) => () => api<{ images: Photo[] }>(`api/images?${q}`).then((r) => r.images);
  const list = (path: string) => () => api<{ images: Photo[] }>(path).then((r) => r.images);
  const v = $derived(app.view);
  const unsure = $derived(v.kind === "folder" && v.name === app.summary?.review_folder);
  // One loader per folder, so a list reloads when it should and not on every change around it.
  const loadFolder = $derived(v.kind === "folder" ? images(`view=category&category=${encodeURIComponent(v.name)}`) : null);
  const loadAll = images("view=all");
  const loadSome = $derived.by(() => {
    if (v.kind !== "some") return null;
    const ids = $state.snapshot(v.ids);
    return () => api<{ images: Photo[] }>("api/some", { ids }).then((r) => r.images);
  });
  const loadFavourites = images("view=favourites");
  const loadBlurry = list("api/blurry");
  const loadTrash = list("api/trash");
  const siblings = $derived.by(() => {
    if (v.kind !== "folder" || !app.summary || unsure) return [];
    const main = mainOf(v.name);
    return Object.entries(app.summary.counts).filter(([n]) => n.startsWith(main + "/"))
      .map(([name, c]) => ({ name, sub: name.slice(main.length + 1), n: c.total })).sort((a, b) => a.sub.localeCompare(b.sub));
  });

  async function emptyTrash() {
    const n = app.summary?.trash.count ?? 0;
    const yes = await app.confirm(t("Empty the trash?"),
      t("{photos} will be deleted from the library for good. This can't be undone.", { photos: plural(n, "photo") }), t("Delete for good"), true);
    if (!yes) return;
    try {
      const r = await shell.post<{ deleted: number }>("empty-trash");
      app.notify(t("Deleted {photos}", { photos: plural(r.deleted, "photo") }));
      await app.changed();
    } catch (e) { app.fail(e); }
  }
</script>

{#if setup}
  {#if ready}<Setup ondone={async () => { await app.refresh(); setup = false; app.go({ kind: "home" }); }} />{/if}
{:else if failed}
  <div class="failed"><h1>{t("LocalSort couldn't open your library")}</h1><p>{failed}</p><button class="btn primary" onclick={begin}>{t("Try again")}</button></div>
{:else}
<div class="shell">
  <Sidebar />
  <main id="main" tabindex="-1">
    <TopBar />
    <div class="page">
    {#if ready}
      {#if v.kind === "home"}
        <Home />
      {:else if v.kind === "todo"}
        <Review />
      {:else if v.kind === "quick"}
        <QuickCheck />
      {:else if v.kind === "all"}
        <PhotoSet title={t("All photos")} mode="library" load={loadAll} exportParams={new URLSearchParams()}>
          {#snippet empty()}<div class="empty"><p>{t("No photos yet. Choose “Add photos” to sort some.")}</p></div>{/snippet}
        </PhotoSet>
      {:else if v.kind === "favourites"}
        <PhotoSet title={t("Favourites")} mode="library" load={loadFavourites} book exportParams={new URLSearchParams({ fav: "1" })}>
          {#snippet empty()}<div class="empty"><h2>{t("No favourites yet")}</h2><p>{t("Press the heart on a photo, or H while it's open, and it's listed here. It stays in its folder too.")}</p></div>{/snippet}
        </PhotoSet>
      {:else if v.kind === "trips"}
        <Trips />
      {:else if v.kind === "trip"}
        {#key v.id}<TripView id={v.id} />{/key}
      {:else if v.kind === "map"}
        <MapView />
      {:else if v.kind === "timeline"}
        <Timeline />
      {:else if v.kind === "some" && loadSome}
        <button class="btn link back" onclick={() => app.go({ kind: v.from })}><Icon name="back" size={16} /> {v.from === "map" ? t("Map") : v.from === "home" ? t("Home") : t("Timeline")}</button>
        {#key v.ids}
          <PhotoSet title={v.title} lede={v.lede} mode="library" load={loadSome} book fix={v.fix} by={v.month ? "day" : "auto"} />
        {/key}
      {:else if v.kind === "folder" && loadFolder}
        {#key v.name}
          <PhotoSet title={label(v.name)} folder={v.name} mode="library" load={loadFolder}
                    lede={unsure ? t("LocalSort wasn't confident about these. Select some and move them, or open one and choose its folder.") : ""}
                    exportParams={unsure ? null : new URLSearchParams({ folder: v.name })}>
            {#snippet tools()}
              {#if siblings.length > 1}
                <div class="subs" role="group" aria-label={t("Subfolders")}>
                  <button aria-pressed={!v.name.includes("/")} onclick={() => app.go({ kind: "folder", name: mainOf(v.name) })}>{t("All")}</button>
                  {#each siblings as x (x.name)}
                    <button aria-pressed={x.name === v.name} onclick={() => app.go({ kind: "folder", name: x.name })}>{x.sub} <span>{x.n}</span></button>
                  {/each}
                </div>
              {/if}
            {/snippet}
          </PhotoSet>
        {/key}
      {:else if v.kind === "search"}
        <Search view={v} />
      {:else if v.kind === "duplicates"}
        <Duplicates />
      {:else if v.kind === "best"}
        <Duplicates shots />
      {:else if v.kind === "blurry"}
        <PhotoSet title={t("Blurry")} mode="blurry" load={loadBlurry} lede={t("Photos that were taken out of focus or shaken, worst first.")}>
          {#snippet empty()}<div class="empty"><h2>{t("Nothing blurry")}</h2><p>{t("Photos taken out of focus or with a shaky hand are listed here.")}</p></div>{/snippet}
        </PhotoSet>
      {:else if v.kind === "ai"}
        <AiPictures />
      {:else if v.kind === "trash"}
        <PhotoSet title={t("Trash")} mode="trash" load={loadTrash}
                  lede={app.summary?.trash.count ? `${bytes(app.summary.trash.bytes)}. ${t("Nothing is deleted until you empty the trash.")}` : ""}>
          {#snippet tools()}
            {#if shell.on && app.summary?.trash.count}
              <div class="tools"><button class="btn quiet danger" onclick={emptyTrash}>{t("Empty trash…")}</button></div>
            {/if}
          {/snippet}
          {#snippet empty()}<div class="empty"><h2>{t("The trash is empty")}</h2><p>{t("Photos you remove wait here, so you can change your mind.")}</p></div>{/snippet}
        </PhotoSet>
      {:else if v.kind === "people"}
        <People />
      {:else if v.kind === "person"}
        <PersonView id={v.id} />
      {:else if v.kind === "locked"}
        <Locked />
      {:else if v.kind === "settings" && shell.on}
        <Settings />
      {/if}
    {/if}
    </div>
  </main>
</div>
{/if}
<FolderPicker />
<Dialogs />
<WhenWhere />
<BookMaker />
<Teach />
<Toast />

<style>
  .shell { display: grid; grid-template-columns: 264px minmax(0, 1fr); height: 100vh; }
  /* Room for the scrollbar is always kept. Otherwise it can come and go for ever where
     photos are sized to fit: bar, smaller photos, no bar, bigger photos, bar... */
  main { min-width: 0; height: 100vh; overflow-y: auto; scrollbar-gutter: stable; background: var(--sheet); outline: none; }
  .page { padding: var(--s4) var(--s6) var(--s7); }
  .back { gap: var(--s1); margin-bottom: var(--s3); }
  .tools { margin-bottom: var(--s4); }
  .subs { display: flex; flex-wrap: wrap; gap: 6px; margin: calc(-1 * var(--s2)) 0 var(--s4); }
  .subs button { min-height: 34px; padding: 0 var(--s3); border: 0; border-radius: 8px; background: var(--sunk); }
  .subs button:hover { background: var(--press); }
  .subs button[aria-pressed="true"] { background: var(--ink); color: var(--sheet); font-weight: 600; }
  .subs span { opacity: 0.7; font-size: var(--t-sm); }
  .failed { max-width: 60ch; margin: 20vh auto; padding: var(--s5); }
  @media (max-width: 860px) {
    .shell { grid-template-columns: minmax(0, 1fr); grid-template-rows: auto minmax(0, 1fr); }
    main { height: auto; }
    .page { padding: var(--s2) var(--s3) var(--s6); }
  }
</style>
