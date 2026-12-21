<script lang="ts">
  import { app } from "../lib/state.svelte";
  import { shell } from "../lib/shell.svelte";
  import { chooseFolder } from "../lib/folderpick";
  import Progress from "./Progress.svelte";

  let menu: HTMLDetailsElement | undefined = $state();
  async function sortNow() {
    menu?.removeAttribute("open");
    try { await shell.post("sort"); } catch (e) { app.fail(e); }
  }
  async function sortOther() {
    menu?.removeAttribute("open");
    const folder = await chooseFolder("Sort another folder",
      "Type the full path of a folder with photos. LocalSort sorts it once.", shell.state?.defaults.photos);
    if (!folder) return;
    try { await shell.post("sort", { folder }); } catch (e) { app.fail(e); }
  }

  let query = $state("");
  let input: HTMLInputElement;

  function onsubmit(e: SubmitEvent) {
    e.preventDefault();
    const q = query.trim();
    if (q) app.go({ kind: "search", query: q });
  }
  $effect(() => { if (app.view.kind !== "search") query = ""; });

  function onkeydown(e: KeyboardEvent) {
    const t = e.target as HTMLElement;
    if (e.key === "/" && !["INPUT", "TEXTAREA", "SELECT"].includes(t.tagName) && !document.querySelector("dialog[open]")) {
      e.preventDefault();
      input.focus();
    }
  }
</script>

<svelte:window {onkeydown} />

<header class="bar">
  <button class="brand" onclick={() => app.go({ kind: "todo" })}>LocalSort</button>
  <form class="search" role="search" {onsubmit}>
    <label class="sr" for="search">Search your photos</label>
    <input id="search" class="text" type="search" bind:this={input} bind:value={query}
           autocomplete="off" maxlength="200" placeholder="Search: beach, receipt, a name…" />
  </form>
  {#if shell.on && shell.state?.library}
    {#if shell.busy && shell.job}
      <button class="job" onclick={() => app.go({ kind: "settings" })} title="See progress">
        <Progress job={shell.job} compact />
      </button>
    {:else}
      <details class="add" bind:this={menu}>
        <summary class="btn primary">Add photos</summary>
        <div class="menu" role="menu">
          <button role="menuitem" onclick={sortNow} disabled={!shell.state.settings.sources.length}>
            Check my photo folders now</button>
          <button role="menuitem" onclick={sortOther}>Sort another folder…</button>
        </div>
      </details>
    {/if}
  {/if}
  <p class="offline" title="LocalSort runs only on this computer. This page loads nothing from the internet.">
    <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4.5 7V5a3.5 3.5 0 0 1 7 0v2h.5a1 1 0 0 1 1 1v6a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V8a1 1 0 0 1 1-1h.5Zm1.5 0h4V5a2 2 0 1 0-4 0v2Z" /></svg>
    Offline. Your photos stay on this computer.
  </p>
</header>

<style>
  .bar {
    position: sticky; top: 0; z-index: 10; display: flex; align-items: center; gap: var(--s5);
    height: var(--bar-h); padding: 0 var(--s5); background: var(--surround); border-bottom: 1px solid var(--line);
  }
  .brand {
    padding: 0; border: 0; background: none; color: var(--paper);
    font-weight: 800; font-stretch: var(--narrow); font-size: 1.375rem; letter-spacing: 0.01em;
  }
  .search { flex: 0 1 420px; }
  .search input { width: 100%; }
  .search input::placeholder { color: var(--dim); }
  .offline { display: flex; align-items: center; gap: 6px; margin: 0 0 0 auto; color: var(--dim);
             font-size: var(--t-sm); white-space: nowrap; }
  .offline svg { width: 12px; height: 12px; fill: currentColor; }
  .job { padding: 0; border: 0; background: none; text-align: left; }
  .add { position: relative; }
  .add summary { list-style: none; }
  .add summary::-webkit-details-marker { display: none; }
  .menu { position: absolute; top: calc(100% + 6px); left: 0; z-index: 20; min-width: 240px; padding: var(--s1);
          background: var(--raised); border: 1px solid var(--line); border-radius: 8px;
          box-shadow: 0 8px 24px rgba(0, 0, 0, 0.4); }
  .menu button { display: block; width: 100%; padding: var(--s2) var(--s3); border: 0; border-radius: 5px;
                 background: none; text-align: left; }
  .menu button:hover:not(:disabled) { background: var(--surround); }
  .menu button:disabled { color: var(--dim); cursor: default; }
  @media (max-width: 720px) {
    .bar { gap: var(--s3); padding: 0 var(--s3); }
    .offline { display: none; }
  }
</style>
