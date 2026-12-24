<script lang="ts">
  import Icon from "./Icon.svelte";
  import Progress from "./Progress.svelte";
  import { label } from "../lib/actions";
  import { chooseFolder } from "../lib/folderpick";
  import { t } from "../lib/i18n.svelte";
  import { shell } from "../lib/shell.svelte";
  import { app } from "../lib/state.svelte";
  import type { View } from "../lib/types";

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

  // ---- back
  function nameOf(v: View): string {
    switch (v.kind) {
      case "folder": return label(v.name);
      case "some": return v.title;
      case "search": return v.query ? `“${v.query}”` : t("Search");
      case "todo": return t("To check");
      case "quick": return t("Quick check");
      case "all": return t("All photos");
      case "favourites": return t("Favourites");
      case "timeline": return t("Timeline");
      case "trips": case "trip": return t("Trips");
      case "map": return t("Map");
      case "duplicates": return t("Duplicates");
      case "best": return t("Best shot");
      case "blurry": return t("Blurry");
      case "ai": return t("Made with AI?");
      case "trash": return t("Trash");
      case "people": case "person": return t("Faces");
      case "locked": return t("Locked folder");
      case "settings": return t("Settings");
      default: return t("Home");
    }
  }
  const before = $derived(app.past.at(-1)?.view);
  /** Alt+← and the mouse's own back button. An open photo closes first. */
  function goBack() {
    if (document.querySelector("dialog[open]")) return;
    if (app.viewing) (document.activeElement ?? document.body).dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true }));
    else app.back();
  }
  function onmouse(e: MouseEvent) {
    if (e.button !== 3) return;
    e.preventDefault(); // a browser would leave LocalSort
    if (e.type === "mouseup") goBack();
  }

  function onkeydown(e: KeyboardEvent) {
    if (e.key === "ArrowLeft" && e.altKey && !e.ctrlKey && !e.shiftKey) { e.preventDefault(); if (!e.repeat) goBack(); return; }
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

<svelte:window {onkeydown} {onpointerdown} onmousedown={onmouse} onmouseup={onmouse} />

<header class="bar" inert={app.viewing}>
  <button class="btn quiet back" disabled={!before} onclick={() => app.back()}
          title={before ? t("Back to {place}", { place: nameOf(before) }) + " (Alt+←)" : undefined}><Icon name="back" size={18} /> <span>{t("Back")}</span></button>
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
  .back { flex: none; min-height: 44px; padding: 0 var(--s4) 0 var(--s3); }
  form { position: relative; flex: 0 1 560px; margin-right: auto; }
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
  @media (max-width: 860px) { .bar { gap: var(--s2); padding: 0 var(--s3); } .back { padding: 0 var(--s2); } .back span { display: none; } }
</style>
