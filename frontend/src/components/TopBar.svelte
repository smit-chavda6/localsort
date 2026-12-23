<script lang="ts">
  import Icon from "./Icon.svelte";
  import Progress from "./Progress.svelte";
  import { chooseFolder } from "../lib/folderpick";
  import { t } from "../lib/i18n.svelte";
  import { shell } from "../lib/shell.svelte";
  import { app } from "../lib/state.svelte";

  let menu: HTMLDetailsElement | undefined = $state();
  async function sort(body: object = {}) {
    try { await shell.post("sort", body); app.go({ kind: "home" }); } catch (e) { app.fail(e); }
  }
  function sortNow() { menu?.removeAttribute("open"); void sort(); }
  async function sortOther() {
    menu?.removeAttribute("open");
    const folder = await chooseFolder(t("Sort another folder"),
      t("Type the full path of a folder with photos. LocalSort sorts it once."), shell.state?.defaults.photos ?? undefined);
    if (folder) await sort({ folder });
  }

  let query = $state("");
  let input: HTMLInputElement;
  function onsubmit(e: SubmitEvent) {
    e.preventDefault();
    const q = query.trim();
    // Filters you chose stay while you try other words.
    const v = app.view;
    const filters = v.kind === "search" ? v.filters : undefined;
    if (q || filters) app.go({ kind: "search", query: q, filters });
  }
  $effect(() => { query = app.view.kind === "search" ? app.view.query : ""; });

  function onkeydown(e: KeyboardEvent) {
    const t = e.target as HTMLElement;
    if (["INPUT", "TEXTAREA", "SELECT"].includes(t.tagName) || app.viewing || document.querySelector("dialog[open]")) return;
    if (e.key === "/" || (e.key === "f" && (e.ctrlKey || e.metaKey))) { e.preventDefault(); input.focus(); input.select(); }
    else if (e.key === "z" && !e.altKey && app.canUndo) { e.preventDefault(); void app.undo(); }
    else if (e.key === "?") app.keysOpen = true;
  }
  function onpointerdown(e: PointerEvent) {
    if (menu?.open && !menu.contains(e.target as Node)) menu.open = false;
  }
</script>

<svelte:window {onkeydown} {onpointerdown} />

<header class="bar" inert={app.viewing}>
  <form role="search" {onsubmit}>
    <Icon name="search" />
    <label class="sr" for="search">{t("Search your photos")}</label>
    <input id="search" class="text" type="search" bind:this={input} bind:value={query} autocomplete="off" maxlength="200"
           placeholder={t("Search: beach with Asha 2024, a receipt, a name")} />
    <button type="button" class="btn icon" aria-label={t("Search with filters")} title={t("Search with filters")}
            onclick={() => { if (app.view.kind !== "search") app.go({ kind: "search", query: query.trim(), plain: true }); else input.focus(); }}><Icon name="filter" /></button>
  </form>
  {#if shell.on && shell.state?.library}
    {#if shell.busy && shell.job}
      <button class="job" onclick={() => app.go({ kind: "home" })} title={t("See progress")}><Progress job={shell.job} compact /></button>
    {:else}
      <details bind:this={menu}>
        <summary class="btn primary"><Icon name="plus" size={18} /> {t("Add photos")}</summary>
        <div class="menu">
          <button onclick={sortNow} disabled={!shell.state.settings.sources.length}>
            <b>{t("Check my photo folders")}</b><span>{t("Sort anything new in them")}</span></button>
          <button onclick={sortOther}><b>{t("Sort another folder…")}</b><span>{t("A USB stick, a download, an old backup")}</span></button>
        </div>
      </details>
    {/if}
  {/if}
</header>

<style>
  .bar { position: sticky; top: 0; z-index: 10; display: flex; align-items: center; justify-content: space-between; gap: var(--s4);
         height: var(--bar-h); padding: 0 var(--s6); background: var(--sheet); }
  form { position: relative; flex: 0 1 560px; }
  form > :global(svg) { position: absolute; left: 13px; top: 12px; color: var(--dim); pointer-events: none; }
  form input { width: 100%; min-height: 44px; padding: 0 48px 0 42px; border-color: transparent; border-radius: 10px; }
  form input:hover { border-color: var(--line); }
  form .btn { position: absolute; right: 2px; top: 2px; background: none; border-color: transparent; }
  form .btn:hover { background: var(--press); }
  .job { padding: 0; border: 0; background: none; text-align: left; }
  details { position: relative; }
  summary { list-style: none; cursor: pointer; }
  summary::-webkit-details-marker { display: none; }
  .menu { position: absolute; top: calc(100% + 6px); right: 0; z-index: 20; width: 300px; padding: var(--s2); border-radius: 12px;
          background: var(--sheet); border: 1px solid var(--line); box-shadow: var(--shadow); }
  .menu button { display: block; width: 100%; padding: var(--s2) var(--s3); border: 0; border-radius: 8px; background: none; text-align: left; }
  .menu button:hover:not(:disabled) { background: var(--sunk); }
  .menu button:disabled { opacity: 0.5; }
  .menu span { display: block; color: var(--dim); font-size: var(--t-sm); }
  @media (max-width: 860px) { .bar { padding: 0 var(--s3); } }
</style>
