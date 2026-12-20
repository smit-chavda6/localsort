<script lang="ts">
  import { app } from "../lib/state.svelte";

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
  @media (max-width: 720px) {
    .bar { gap: var(--s3); padding: 0 var(--s3); }
    .offline { display: none; }
  }
</style>
