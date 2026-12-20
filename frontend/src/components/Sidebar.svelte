<script lang="ts">
  import { app } from "../lib/state.svelte";
  import type { View } from "../lib/types";

  const s = $derived(app.summary);
  const reviewed = $derived(s && s.total ? (s.total - s.unreviewed) / s.total : 0);
  const folders = $derived.by(() => {
    if (!s) return [];
    return Object.entries(s.counts)
      .filter(([name]) => name !== s.review_folder)
      .sort(([a], [b]) => a.localeCompare(b));
  });
  const unsure = $derived(s?.counts[s.review_folder]);

  function is(kind: View["kind"], name?: string) {
    const v = app.view;
    if (v.kind !== kind) return kind === "people" && v.kind === "person";
    return v.kind === "folder" ? v.name === name : true;
  }
</script>

{#snippet item(label: string, count: number | string | undefined, view: View, current: boolean)}
  <button class="nav" aria-current={current ? "page" : undefined} onclick={() => app.go(view)}>
    <span>{label}</span><span class="n">{count || ""}</span>
  </button>
{/snippet}

<nav class="side" aria-label="Sections">
  {@render item("To review", s?.unreviewed, { kind: "todo" }, is("todo"))}
  {#if s && s.total}
    <div class="meter" role="img" aria-label="{Math.round(reviewed * 100)}% reviewed">
      <span style:width="{reviewed * 100}%"></span>
    </div>
  {/if}

  <p class="label">Library</p>
  {@render item("All photos", s?.total, { kind: "all" }, is("all"))}
  {#if unsure && unsure.total}
    {@render item("Unsure", unsure.total, { kind: "folder", name: s!.review_folder }, is("folder", s!.review_folder))}
  {/if}
  {#each folders as [name, c] (name)}
    {@render item(name, c.total, { kind: "folder", name }, is("folder", name))}
  {/each}

  <p class="label">Tidy up</p>
  {@render item("Duplicates", s?.duplicates.groups, { kind: "duplicates" }, is("duplicates"))}
  {@render item("Blurry", s?.blurry, { kind: "blurry" }, is("blurry"))}
  {@render item("Trash", s?.trash.count, { kind: "trash" }, is("trash"))}

  <p class="label">Private</p>
  {@render item("Faces", s?.people, { kind: "people" }, is("people"))}
  {@render item("Locked folder", s?.locked.count, { kind: "locked" }, is("locked"))}
</nav>

<style>
  .side { padding: var(--s4) var(--s3) var(--s6); border-right: 1px solid var(--line); }
  .label { margin: var(--s5) var(--s2) var(--s1); color: var(--dim); font-size: var(--t-sm); font-weight: 500; }
  .nav {
    display: flex; justify-content: space-between; align-items: baseline; width: 100%;
    padding: 6px var(--s2); border: 0; border-radius: 5px; background: none; text-align: left;
  }
  .nav:hover { background: var(--raised); }
  .nav[aria-current="page"] { background: var(--raised); box-shadow: inset 3px 0 0 var(--amber); }
  .nav:first-child { font-weight: 650; }
  .n { color: var(--dim); font-size: var(--t-sm); }
  .meter { height: 3px; margin: var(--s1) var(--s2) 0; background: var(--line); border-radius: 2px; overflow: hidden; }
  .meter span { display: block; height: 100%; background: var(--amber); transition: width 0.4s; }
  @media (max-width: 720px) {
    .side { display: flex; gap: 2px; overflow-x: auto; padding: var(--s2); border-right: 0; border-bottom: 1px solid var(--line); }
    .label, .meter { display: none; }
    .nav { width: auto; white-space: nowrap; gap: var(--s2); }
  }
</style>
