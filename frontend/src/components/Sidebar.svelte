<script lang="ts">
  import { app } from "../lib/state.svelte";
  import type { View } from "../lib/types";
  import { groupFolders, mainOf } from "../lib/folders";
  import { shell } from "../lib/shell.svelte";

  const s = $derived(app.summary);
  const reviewed = $derived(s && s.total ? (s.total - s.unreviewed) / s.total : 0);
  const groups = $derived.by(() => {
    if (!s) return [];
    return groupFolders(Object.entries(s.counts).filter(([name]) => name !== s.review_folder))
      .map((g) => ({ ...g, total: (g.own?.total ?? 0) + g.subs.reduce((n, x) => n + x.item.total, 0) }));
  });
  const fresh = $derived(new Set(s?.new_folders ?? []));
  /** Main folders whose subfolders are showing. */
  let open = $state<Record<string, boolean>>({});
  // Opening a folder (from anywhere) shows its main folder's subfolders.
  $effect(() => {
    const v = app.view;
    if (v.kind === "folder") open[mainOf(v.name)] = true;
  });
  function toggle(main: string) {
    const v = app.view;
    const here = v.kind === "folder" && v.name === main;
    if (here) open[main] = !open[main];
    else { open[main] = true; app.go({ kind: "folder", name: main }); }
  }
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
  {#each groups as g (g.main)}
    {#if g.subs.length}
      <button class="nav main" aria-current={is("folder", g.main) ? "page" : undefined}
              aria-expanded={!!open[g.main]} onclick={() => toggle(g.main)}>
        <span><svg class="chev" viewBox="0 0 10 10" aria-hidden="true"><path d="M3 2 L7 5 L3 8" /></svg>{g.main}</span>
        <span class="n">{g.total || ""}</span>
      </button>
      {#if open[g.main]}
        <div class="subs">
          {#each g.subs as x (x.name)}
            <button class="nav" aria-current={is("folder", x.name) ? "page" : undefined}
                    onclick={() => app.go({ kind: "folder", name: x.name })}>
              <span>{x.sub}{#if fresh.has(x.name)} <em class="new" title="LocalSort made this folder for photos that fit no other">new</em>{/if}</span>
              <span class="n">{x.item.total || ""}</span>
            </button>
          {/each}
        </div>
      {/if}
    {:else}
      <button class="nav flat" aria-current={is("folder", g.main) ? "page" : undefined}
              onclick={() => app.go({ kind: "folder", name: g.main })}>
        <span>{g.main}{#if fresh.has(g.main)} <em class="new" title="LocalSort made this folder for photos that fit no other">new</em>{/if}</span>
        <span class="n">{g.total || ""}</span>
      </button>
    {/if}
  {/each}

  <p class="label">Tidy up</p>
  {@render item("Duplicates", s?.duplicates.groups, { kind: "duplicates" }, is("duplicates"))}
  {@render item("Blurry", s?.blurry, { kind: "blurry" }, is("blurry"))}
  {@render item("Trash", s?.trash.count, { kind: "trash" }, is("trash"))}

  <p class="label">Private</p>
  {@render item("Faces", s?.people, { kind: "people" }, is("people"))}
  {@render item("Locked folder", s?.locked.count, { kind: "locked" }, is("locked"))}
  {#if shell.on}
    <p class="label">LocalSort</p>
    {@render item("Settings", "", { kind: "settings" }, is("settings"))}
  {/if}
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
  .side > .nav:first-child { font-weight: 650; }
  .n { color: var(--dim); font-size: var(--t-sm); }
  .chev { width: 10px; height: 10px; margin-right: 6px; fill: none; stroke: var(--dim); stroke-width: 1.5;
    transition: transform 0.15s; vertical-align: -1px; }
  .flat { padding-left: calc(var(--s2) + 16px); }
  .main[aria-expanded="true"] .chev { transform: rotate(90deg); }
  .subs { margin-left: 16px; border-left: 1px solid var(--line); padding-left: 2px; }
  .subs .nav { padding-top: 4px; padding-bottom: 4px; font-size: var(--t-sm); }
  .new { font-style: normal; font-size: 11px; color: var(--amber); margin-left: 4px; }
  .meter { height: 3px; margin: var(--s1) var(--s2) 0; background: var(--line); border-radius: 2px; overflow: hidden; }
  .meter span { display: block; height: 100%; background: var(--amber); transition: width 0.4s; }
  @media (max-width: 720px) {
    .side { display: flex; gap: 2px; overflow-x: auto; padding: var(--s2); border-right: 0; border-bottom: 1px solid var(--line); }
    .label, .meter, .chev { display: none; }
    .flat { padding-left: var(--s2); }
    .subs { display: contents; }
    .nav { width: auto; white-space: nowrap; gap: var(--s2); }
  }
</style>
