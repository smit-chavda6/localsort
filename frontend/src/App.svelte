<script lang="ts">
  import { folderLabel } from "./lib/folders";
  import TopBar from "./components/TopBar.svelte";
  import Sidebar from "./components/Sidebar.svelte";
  import Toast from "./components/Toast.svelte";
  import Dialogs from "./components/Dialogs.svelte";
  import Review from "./views/Review.svelte";
  import PhotoSet from "./views/PhotoSet.svelte";
  import Search from "./views/Search.svelte";
  import Duplicates from "./views/Duplicates.svelte";
  import People from "./views/People.svelte";
  import PersonView from "./views/PersonView.svelte";
  import Locked from "./views/Locked.svelte";
  import Settings from "./views/Settings.svelte";
  import Setup from "./views/Setup.svelte";
  import { shell } from "./lib/shell.svelte";
  import { api, bytes, plural } from "./lib/api";
  import { app } from "./lib/state.svelte";
  import type { Photo } from "./lib/types";

  let ready = $state(false);
  /** First run of the desktop app: choose folders before anything else. */
  let setup = $state(false);
  $effect(() => {
    shell.load()
      .then(async () => {
        if (shell.state && !shell.state.library) setup = true;
        else await app.refresh();
        ready = true;
      })
      .catch((e) => app.fail(e));
    const t = setInterval(() => app.checkForNew(), 15000);
    return () => clearInterval(t);
  });

  const images = (q: string) => () => api<{ images: Photo[] }>(`api/images?${q}`).then((r) => r.images);
  const list = (path: string) => () => api<{ images: Photo[] }>(path).then((r) => r.images);
  const v = $derived(app.view);

  async function emptyTrash() {
    const n = app.summary?.trash.count ?? 0;
    const yes = await app.confirm("Empty the trash?",
      `${plural(n, "photo")} will be deleted from this computer for good. This can't be undone.`, "Delete for good", true);
    if (!yes) return;
    try {
      const r = await shell.post<{ deleted: number }>("empty-trash");
      app.notify(`Deleted ${plural(r.deleted, "file")}`);
      await app.changed();
    } catch (e) { app.fail(e); }
  }
  const unsure = $derived(v.kind === "folder" && v.name === app.summary?.review_folder);
</script>

{#if setup}
  {#if ready}<Setup ondone={async () => { await app.refresh(); setup = false; app.go({ kind: "todo" }); }} />{/if}
{:else}
<TopBar />
<div class="shell">
  <Sidebar />
  <main id="main" tabindex="-1">
    {#if ready}
      {#if v.kind === "todo"}
        <Review />
      {:else if v.kind === "all"}
        <PhotoSet title="All photos" mode="library" load={images("view=all")}
                  lede="Everything in your sorted library. Click a photo to look at it closely or move it."
                  exportParams={new URLSearchParams()} />
      {:else if v.kind === "folder"}
        {#key v.name}
          <PhotoSet title={unsure ? "Unsure" : folderLabel(v.name)} mode="library"
                    load={images(`view=category&category=${encodeURIComponent(v.name)}`)}
                    lede={unsure ? "LocalSort wasn't confident about these. Open one and pick its folder." : ""}
                    exportParams={unsure ? null : new URLSearchParams({ folder: v.name })} />
        {/key}
      {:else if v.kind === "search"}
        <Search query={v.query} />
      {:else if v.kind === "duplicates"}
        <Duplicates />
      {:else if v.kind === "blurry"}
        <PhotoSet title="Blurry" mode="blurry" load={list("api/blurry")}
                  lede="Out of focus or shaky, blurriest first. Keep the ones you like; the rest can go to the trash."
                  sub={(p) => `Sharpness ${Math.round(p.sharpness ?? 0)}`}>
          {#snippet empty()}<p class="muted">No blurry photos.</p>{/snippet}
        </PhotoSet>
      {:else if v.kind === "trash"}
        <PhotoSet title="Trash" mode="trash" load={list("api/trash")}
                  lede={app.summary?.trash.count
                    ? `${plural(app.summary.trash.count, "photo")}, ${bytes(app.summary.trash.bytes)}. ${shell.on
                        ? "Nothing is deleted until you empty the trash." : "Nothing is deleted until you run localsort empty-trash."}`
                    : ""}>
          {#snippet tools()}
            {#if shell.on && app.summary?.trash.count}
              <div class="tools"><button class="btn danger" onclick={emptyTrash}>Empty trash…</button></div>
            {/if}
          {/snippet}
          {#snippet empty()}<p class="muted">The trash is empty. Photos you remove wait here so you can change your mind.</p>{/snippet}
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
  </main>
</div>
{/if}
<Dialogs />
<Toast />

<style>
  .shell { display: grid; grid-template-columns: 216px 1fr; min-height: calc(100vh - var(--bar-h)); }
  .tools { display: flex; justify-content: flex-end; margin-bottom: var(--s3); }
  main { min-width: 0; padding: var(--s5) var(--s6) var(--s7); outline: none; }
  @media (max-width: 720px) {
    .shell { grid-template-columns: 1fr; align-content: start; }
    main { padding: var(--s4) var(--s3) var(--s6); }
  }
</style>
