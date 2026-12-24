<script lang="ts">
  import { untrack } from "svelte";
  import Head from "../components/Head.svelte";
  import Icon from "../components/Icon.svelte";
  import Viewer from "../components/Viewer.svelte";
  import { batch, label } from "../lib/actions";
  import { api, plural, thumb } from "../lib/api";
  import { colorOf } from "../lib/colors";
  import { subOf } from "../lib/folders";
  import { t } from "../lib/i18n.svelte";
  import { rowHeight } from "../lib/rows";
  import { app } from "../lib/state.svelte";
  import type { Photo, QuickGroup, QuickGroups } from "../lib/types";

  // Look-alikes that went to the same folder, one group at a time. Take out any
  // that don't belong, then one click settles the rest.
  let groups = $state<QuickGroup[]>([]);
  let more = $state(0);
  let loading = $state(true);
  let out = $state<number[]>([]);
  let busy = $state(false);
  let checked = $state(0);
  /** Photos already shown here: decided, set aside or waiting in `groups`. */
  const seen = new Set<number>();
  /** Groups you skipped, the last one at the end. */
  let skipped = $state<QuickGroup[]>([]);
  // Coming back goes on where you were: skipped groups stay skipped, the open one is first again.
  const kept = app.kept;
  const here = kept.photo;
  const wasOut = kept.out ?? [];
  for (const id of kept.passed ?? []) seen.add(id);

  const group = $derived<QuickGroup | undefined>(groups[0]);
  const unsure = $derived(group?.category === app.summary?.review_folder);
  const chosen = $derived(group?.images.filter((p) => !out.includes(p.id)) ?? []);
  const place = $derived(group ? subOf(group.category) ?? label(group.category) : "");
  /** Numbered folders. For a filed group, 1 is where it already is. */
  const choices = $derived(group?.choices ?? []);

  let asking = false;
  async function fetchMore() {
    if (asking || groups.length >= 10) return;
    asking = true;
    try {
      const r = await api<QuickGroups>("api/quick", { skip: [...seen] });
      const fresh = r.groups.filter((g) => !g.images.some((p) => seen.has(p.id)));
      for (const p of fresh.flatMap((g) => g.images)) seen.add(p.id);
      if (loading && here) {
        fresh.sort((a, b) => Number(b.images.some((p) => p.id === here)) - Number(a.images.some((p) => p.id === here)));
        const ids = fresh[0]?.images.map((p) => p.id) ?? [];
        if (!groups.length && ids.includes(here)) out = wasOut.filter((id) => ids.includes(id));
      }
      groups.push(...fresh);
      more = r.total - r.groups.length;
    } catch (e) { app.fail(e); }
    asking = false;
    loading = false;
  }
  $effect(() => {
    if (!group) return;
    kept.photo = group.images[0].id;
    kept.out = $state.snapshot(out);
    kept.passed = [...(kept.passed ?? []).filter((id) => !group.images.some((p) => p.id === id)), ...skipped.flatMap((g) => g.images.map((p) => p.id))]
      .filter((id, i, all) => all.indexOf(id) === i);
  });
  $effect(() => { void app.version; untrack(() => void fetchMore()); });

  function next() {
    groups.shift();
    out = [];
    if (!groups.length && more) loading = true;
    void fetchMore();
  }
  function skip() {
    if (!group || busy) return;
    skipped.push($state.snapshot(group) as QuickGroup);
    next();
  }
  function unskip() {
    const g = skipped.pop();
    if (!g || busy) return;
    kept.passed = kept.passed?.filter((id) => !g.images.some((p) => p.id === id));
    groups.unshift(g);
    out = [];
  }
  async function decide(category: string | null) {
    if (!group || busy || !ready) return;
    if (!chosen.length) { next(); return; }
    busy = true;
    const was = group;
    const left = [...out];
    const n = chosen.length;
    const target = category === was.category ? null : category;
    const ok = await batch("file", chosen.map((p) => p.id), target, () => {
      // Undo brings the whole group back, as it was.
      groups.unshift(was);
      out = left;
      checked -= n;
    });
    if (ok) { checked += n; next(); }
    busy = false;
  }
  async function other() {
    if (!group || busy || !ready || !chosen.length) return;
    const name = await app.pickFolder(chosen.length === 1 ? t("Move this photo to") : t("Move {photos} to", { photos: plural(chosen.length, "photo") }), unsure ? null : group.category);
    if (name) await decide(name);
  }
  function toggle(id: number) {
    out = out.includes(id) ? out.filter((x) => x !== id) : [...out, id];
  }

  // Nothing can be confirmed before you could have seen it.
  let shown = $state<Record<number, boolean>>({});
  const ready = $derived(group?.images.every((p) => p.missing || shown[p.id]) ?? false);

  // ---- every photo of the group on screen at once, as big as they'll go
  let area = $state<HTMLDivElement>();
  let width = $state(0);
  let windowHeight = $state(window.innerHeight);
  let top = $state(260);
  $effect(() => {
    void group; void width; void windowHeight;
    if (area) top = area.getBoundingClientRect().top + (document.getElementById("main")?.scrollTop ?? 0);
  });
  const GAP = 8;
  const shape = (p: Photo) => (p.width && p.height ? Math.min(2.6, Math.max(0.5, p.width / p.height)) : 1);
  const height = $derived(rowHeight(group?.images.map(shape) ?? [], width || 800, windowHeight - top - 28, GAP));
  const src = (p: Photo) => thumb(p.id, height * Math.max(1, shape(p)));
  /** Fetched ahead, so the next group is there the moment you decide. */
  const upcoming = $derived(groups[1]?.images.filter((p) => !p.missing) ?? []);

  let looking = $state<Photo[]>([]);
  let idx = $state(0);

  function onkeydown(e: KeyboardEvent) {
    const t = e.target as HTMLElement;
    if (looking.length || ["INPUT", "SELECT", "TEXTAREA"].includes(t.tagName) || document.querySelector("dialog[open]")) return;
    if (e.metaKey || e.ctrlKey || e.altKey || e.repeat || !group) return;
    const k = e.key.toLowerCase();
    // Enter on a photo still means "yes"; Space is what takes a photo out.
    if (k === "enter" && !unsure && (t.tagName !== "BUTTON" || t.classList.contains("shot"))) void decide(null);
    else if (/^[1-9]$/.test(k) && choices[Number(k) - 1]) void decide(choices[Number(k) - 1].category);
    else if (k === "m") void other();
    else if (k === "s") skip();
    else return;
    e.preventDefault();
  }
  /** After a click, Enter should answer the question, not press the same button again. */
  function letGo(e: MouseEvent) {
    if (e.detail > 0) (document.activeElement as HTMLElement | null)?.blur();
  }
</script>

<svelte:window {onkeydown} bind:innerHeight={windowHeight} />

{#if group}
  <!-- svelte-ignore a11y_no_static_element_interactions, a11y_click_events_have_key_events -->
  <div inert={looking.length > 0} onclick={letGo} style:--c={colorOf(group.category)}>
    <Head title={unsure ? t("Where do these go?") : t("Do these belong in {folder}?", { folder: label(group.category) })} folder={group.category}
          lede={unsure ? t("LocalSort wasn't sure, but they look alike. Click a photo to leave it out.")
                       : t("They look alike and went to the same folder. Click any that don't belong, to leave them out.")}>
      {#snippet actions()}
        <p class="left" aria-live="polite">{checked ? `${t("{n} checked", { n: checked })}, ` : ""}{t("{groups} left", { groups: plural(groups.length + more, "group") })}</p>
      {/snippet}
    </Head>

    <div class="answer">
      {#if !unsure}
        <button class="btn filed yes" disabled={busy || !ready || !chosen.length} onclick={() => decide(null)}>
          <Icon name="check" /> {!chosen.length ? t("All left out") : out.length ? t("Yes, keep {n} in {folder}", { n: chosen.length, folder: place }) : t("Yes, all {n} in {folder}", { n: chosen.length, folder: place })} <kbd>Enter</kbd>
        </button>
      {/if}
      {#each choices as c, i (c.category)}
        {#if unsure || i}
          <button class="btn pick" style:--c={colorOf(c.category)} disabled={busy || !ready || !chosen.length} onclick={() => decide(c.category)}>
            <b>{i + 1}</b>{label(c.category)}
          </button>
        {/if}
      {/each}
      <button class="btn quiet" disabled={busy || !ready || !chosen.length} onclick={other}><Icon name="folder" size={18} /> {t("Another folder…")} <kbd>M</kbd></button>
      <button class="btn quiet" disabled={busy} onclick={skip}>{t("Skip")} <kbd>S</kbd></button>
      {#if skipped.length}<button class="btn quiet" disabled={busy} onclick={unskip}><Icon name="back" size={18} /> {t("Previous group")}</button>{/if}
    </div>

    <div class="photos" bind:this={area} bind:clientWidth={width} style:--h="{height}px">
      {#each group.images as p, i (p.id)}
        {const isOut = $derived(out.includes(p.id))}
        {const doubt = $derived(group.doubtful.includes(p.id))}
        <div class={["photo", { out: isOut, doubt }]} style:--r={shape(p)}>
          <button class="shot" aria-pressed={!isOut} title={p.name}
                  aria-label="{p.name}{doubt ? `, ${t('look twice')}` : ''}: {isOut ? t('left out') : t('included')}" onclick={() => toggle(p.id)}>
            {#if p.missing}<span class="gone">{t("File missing")}<br />{p.name}</span>
            {:else}<img src={src(p)} alt="" draggable="false" onload={() => (shown[p.id] = true)} onerror={() => (shown[p.id] = true)} />{/if}
          </button>
          {#if isOut}<span class="note">{t("Left out")}</span>
          {:else if doubt}<span class="note" title={t("Photos like this one are mostly in other folders")}>{t("Look twice")}</span>{/if}
          <button class="zoom" aria-label={t("Open {name}", { name: p.name })} title={t("Open")} onclick={() => { looking = [...group.images]; idx = i; }}><Icon name="full" size={18} /></button>
        </div>
      {/each}
    </div>
    <div class="ahead" aria-hidden="true">{#each upcoming as p (p.id)}<img src={src(p)} alt="" />{/each}</div>
  </div>
{:else if !loading}
  <Head title={checked ? t("Quick check is done") : t("No look-alikes to check")} />
  <div class="empty">
    <p>{checked ? t("You checked {photos}.", { photos: plural(checked, "photo") }) + " " : ""}{app.summary?.unreviewed
      ? t("{photos} left to look at one by one.", { photos: plural(app.summary.unreviewed, "photo") })
      : t("Everything in your library is checked.")}</p>
    {#if app.summary?.unreviewed}
      <button class="btn primary" onclick={() => app.go({ kind: "todo" })}>{t("Check them one by one")}</button>
    {:else}<button class="btn primary" onclick={() => app.go({ kind: "home" })}>{t("Go to your library")}</button>{/if}
  </div>
{/if}

{#if looking.length}
  <Viewer bind:photos={looking} bind:index={idx} mode="look" title={t("Quick check")} onclose={() => (looking = [])} />
{/if}

<style>
  .left { margin: 0; color: var(--dim); }
  .answer { display: flex; flex-wrap: wrap; gap: var(--s2); margin-bottom: var(--s4); }
  .yes { min-height: 46px; padding: 0 var(--s5); font-size: var(--t-lg); }
  .answer .btn:not(.yes) { min-height: 46px; }
  .pick { padding-left: 0; overflow: hidden; }
  .pick b { display: grid; place-items: center; align-self: stretch; width: 34px; margin-right: 2px; background: var(--c); color: #fff; }
  .photos { display: flex; flex-wrap: wrap; gap: 8px; }
  .photo { position: relative; width: calc(var(--r) * var(--h)); max-width: 100%; height: var(--h); }
  .shot { display: block; width: 100%; height: 100%; padding: 0; border: 0; border-radius: 6px; overflow: hidden; background: var(--sunk); }
  .shot img { display: block; width: 100%; height: 100%; object-fit: cover; }
  .doubt .shot { box-shadow: 0 0 0 3px #ffd84d; }
  .out .shot { box-shadow: inset 0 0 0 2px var(--line); }
  .out img { opacity: 0.22; }
  .note { position: absolute; left: 8px; top: 8px; padding: 2px 9px; border-radius: 5px; background: #ffe27a; color: #14181b;
          font-size: var(--t-sm); font-weight: 600; pointer-events: none; }
  .out .note { background: var(--ink); color: var(--sheet); }
  .zoom { position: absolute; right: 6px; bottom: 6px; display: grid; place-items: center; width: 32px; height: 32px; padding: 0; border: 0;
          border-radius: 6px; background: rgba(12, 14, 16, 0.66); color: #fff; opacity: 0; }
  .photo:hover .zoom, .zoom:focus-visible { opacity: 1; }
  @media (hover: none) { .zoom { opacity: 1; } }
  .gone { display: grid; place-content: center; height: 100%; padding: var(--s2); color: var(--dim); font-size: var(--t-sm); overflow-wrap: anywhere; }
  .ahead { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
</style>
