<script lang="ts">
  import Icon, { type IconName } from "./Icon.svelte";
  import Tab from "./Tab.svelte";
  import { batch } from "../lib/actions";
  import { colorOf } from "../lib/colors";
  import { groupFolders, mainOf } from "../lib/folders";
  import { t } from "../lib/i18n.svelte";
  import { shell } from "../lib/shell.svelte";
  import { app } from "../lib/state.svelte";
  import type { View } from "../lib/types";

  const s = $derived(app.summary);
  const groups = $derived.by(() => {
    if (!s) return [];
    return groupFolders(Object.entries(s.counts).filter(([name]) => name !== s.review_folder))
      .map((g) => ({ ...g, total: s.mains[g.main] ?? 0 }));
  });
  const fresh = $derived(new Set(s?.new_folders ?? []));
  const unsure = $derived(s?.counts[s.review_folder]?.total ?? 0);
  let open = $state<Record<string, boolean>>({});
  // Going to a folder (from anywhere) shows its subfolders.
  $effect(() => {
    const v = app.view;
    if (v.kind === "folder") open[mainOf(v.name)] = true;
  });

  function current(view: View): "page" | undefined {
    const v = app.view;
    if (v.kind === "some") return v.from === view.kind ? "page" : undefined;
    if (view.kind === "people" && v.kind === "person") return "page";
    if (view.kind === "trips" && v.kind === "trip") return "page";
    if (v.kind !== view.kind) return undefined;
    return v.kind === "folder" && view.kind === "folder" && v.name !== view.name ? undefined : "page";
  }

  // ---- drop photos on a folder
  let over = $state<string | null>(null);
  const TYPE = "application/x-localsort";
  function dragover(e: DragEvent, name: string) {
    if (!e.dataTransfer?.types.includes(TYPE)) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = "move";
    over = name;
  }
  function drop(e: DragEvent, name: string) {
    e.preventDefault();
    over = null;
    const ids = JSON.parse(e.dataTransfer?.getData(TYPE) || "[]") as number[];
    if (name === "#trash") void batch("trash", ids);
    else if (name === "#favourites") void batch("favourite", ids);
    else void batch("file", ids, name);
  }
</script>

{#snippet item(icon: IconName, label: string, count: number | undefined, view: View, dropTo?: string)}
  <button class={["nav", { over: dropTo && over === dropTo }]} aria-current={current(view)} onclick={() => app.go(view)}
          ondragover={dropTo ? (e) => dragover(e, dropTo) : undefined} ondragleave={() => (over = null)}
          ondrop={dropTo ? (e) => drop(e, dropTo) : undefined}>
    <Icon name={icon} /><span class="label">{label}</span><span class="n">{count || ""}</span>
  </button>
{/snippet}

<nav class="side" aria-label={t("Sections")} inert={app.viewing}>
  <button class="brand" onclick={() => app.go({ kind: "home" })}>
    <svg viewBox="0 0 34 30" width="34" height="30" aria-hidden="true">
      <path class="a" d="M8 3h7l2 2.500h11V16H8Z" /><path class="b" d="M4.500 9h7l2 2.500h11V22h-20Z" /><path class="c" d="M1 15h7l2 2.500h14V28H1Z" />
    </svg>
    LocalSort
  </button>

  <div class="group">
    {@render item("home", t("Home"), undefined, { kind: "home" })}
    {@render item("check", t("To check"), s?.unreviewed, { kind: "todo" })}
    {@render item("quick", t("Quick check"), undefined, { kind: "quick" })}
    {@render item("photos", t("All photos"), s?.total, { kind: "all" })}
    {@render item("heart", t("Favourites"), s?.favourites, { kind: "favourites" }, "#favourites")}
    {@render item("timeline", t("Timeline"), undefined, { kind: "timeline" })}
    {@render item("trip", t("Trips"), undefined, { kind: "trips" })}
    {@render item("map", t("Map"), undefined, { kind: "map" })}
  </div>

  <h2>{t("Folders")}</h2>
  <div class="group">
    {#each groups as g (g.main)}
      <div class="row">
        <button class={["nav", { over: over === g.main }]} style:--c={colorOf(g.main)}
                aria-current={current({ kind: "folder", name: g.main })}
                onclick={() => app.go({ kind: "folder", name: g.main })}
                ondragover={(e) => dragover(e, g.main)} ondragleave={() => (over = null)} ondrop={(e) => drop(e, g.main)}>
          <Tab folder={g.main} size={20} /><span class="label">{g.main}</span>{#if fresh.has(g.main)}<em>{t("new")}</em>{/if}<span class="n">{g.total}</span>
        </button>
        {#if g.subs.length}
          <button class="more" aria-expanded={!!open[g.main]} aria-label={t("Subfolders of {folder}", { folder: g.main })} onclick={() => (open[g.main] = !open[g.main])}>
            <Icon name="down" size={16} /></button>
        {/if}
      </div>
      {#if open[g.main] && g.subs.length}
        <div class="subs" style:--c={colorOf(g.main)}>
          {#each g.subs as x (x.name)}
            <button class={["nav", { over: over === x.name }]} aria-current={current({ kind: "folder", name: x.name })}
                    onclick={() => app.go({ kind: "folder", name: x.name })}
                    ondragover={(e) => dragover(e, x.name)} ondragleave={() => (over = null)} ondrop={(e) => drop(e, x.name)}>
              <span class="label">{x.sub}</span>{#if fresh.has(x.name)}<i title={t("A new folder LocalSort made")}><span class="sr">{t("new")}</span></i>{/if}<span class="n">{x.item.total}</span>
            </button>
          {/each}
        </div>
      {/if}
    {/each}
    {#if unsure && s}
      <button class="nav" aria-current={current({ kind: "folder", name: s.review_folder })}
              onclick={() => app.go({ kind: "folder", name: s.review_folder })}>
        <Tab folder={s.review_folder} size={20} /><span class="label">{t("Unsure")}</span><span class="n">{unsure}</span>
      </button>
    {/if}
  </div>

  <h2>{t("Tidy up")}</h2>
  <div class="group">
    {@render item("copies", t("Duplicates"), s?.duplicates.groups, { kind: "duplicates" })}
    {@render item("best", t("Best shot"), s?.best_shots, { kind: "best" })}
    {@render item("blur", t("Blurry"), s?.blurry, { kind: "blurry" })}
    {@render item("ai", t("Made with AI?"), undefined, { kind: "ai" })}
    {@render item("trash", t("Trash"), s?.trash.count, { kind: "trash" }, "#trash")}
  </div>

  <h2>{t("Private")}</h2>
  <div class="group">
    {@render item("people", t("Faces"), s?.people, { kind: "people" })}
    {@render item("lock", t("Locked folder"), s?.locked.count, { kind: "locked" })}
  </div>

  <div class="end">
    {#if shell.on}{@render item("settings", t("Settings"), undefined, { kind: "settings" })}{/if}
    <p class="offline"><Icon name="offline" size={18} /> {t("Offline. Your photos stay on this computer.")}</p>
  </div>
</nav>

<style>
  .side { position: relative; display: flex; flex-direction: column; height: 100vh; padding: var(--s4) var(--s3) var(--s3); overflow-y: auto; scrollbar-width: thin; }
  .brand { display: flex; align-items: center; gap: var(--s3); margin: 0 0 var(--s4); padding: var(--s1) var(--s2); border: 0; border-radius: 8px;
           background: none; font-size: 1.375rem; font-weight: 700; letter-spacing: -0.02em; }
  .brand .a { fill: #2b7a39; } .brand .b { fill: #0b70b0; } .brand .c { fill: #c2385a; }
  .brand path { stroke: var(--ground); stroke-width: 1.5; }
  h2 { margin: var(--s5) var(--s2) var(--s1); color: var(--dim); font-size: var(--t-sm); font-weight: 600; letter-spacing: 0; }
  .group { display: flex; flex-direction: column; gap: 1px; }
  .nav { display: flex; align-items: center; gap: var(--s3); width: 100%; min-width: 0; min-height: 36px; padding: 4px var(--s2);
         border: 0; border-radius: 8px; background: none; text-align: left; }
  .nav:hover { background: var(--press); }
  .nav[aria-current="page"] { background: var(--sheet); font-weight: 700; }
  .nav.over { background: var(--c, var(--ink)); color: #fff; }
  .nav.over :global(svg) { color: #fff !important; }
  .nav.over .n { color: #fff; }
  :global([data-theme="dark"]) .nav.over { background: var(--c, #6a7178); }
  .label { flex: 0 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .n { margin-left: auto; color: var(--dim); font-size: var(--t-sm); font-weight: 400; font-variant-numeric: tabular-nums; }
  em { flex: none; margin-left: -4px; padding: 0 6px; border-radius: 4px; background: #ffe27a; color: #14181b; font-size: 0.75rem; font-style: normal; font-weight: 600; }
  .row { display: flex; align-items: center; }
  .more { display: grid; place-items: center; width: 28px; height: 36px; padding: 0; border: 0; border-radius: 8px; background: none; color: var(--dim); }
  .more:hover { background: var(--press); }
  .more :global(svg) { transition: transform 0.15s; }
  .more[aria-expanded="false"] :global(svg) { transform: rotate(-90deg); }
  .subs i { flex: none; width: 8px; height: 8px; border-radius: 50%; background: #e0a800; }
  .subs { margin: 0 28px 4px 17px; padding-left: 13px; border-left: 3px solid var(--c); border-radius: 2px; }
  .subs .nav { gap: var(--s2); min-height: 31px; font-size: 0.9375rem; }
  .end { margin-top: auto; padding-top: var(--s5); }
  .offline { display: flex; gap: var(--s2); margin: var(--s2) 0 0; padding: var(--s2); color: var(--dim); font-size: var(--t-sm); line-height: 1.3; }
  @media (max-width: 860px) {
    .side { flex-direction: row; align-items: center; height: auto; padding: var(--s2); overflow-x: auto; }
    .brand { margin: 0; } h2, .more, .subs, .offline { display: none; }
    .group { flex-direction: row; } .end { margin: 0; padding: 0; }
    .nav { width: auto; white-space: nowrap; }
  }
</style>
