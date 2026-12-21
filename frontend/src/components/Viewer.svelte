<script module lang="ts">
  export type Mode = "review" | "library" | "blurry" | "trash" | "locked" | "person";
</script>

<script lang="ts">
  import { folderLabel, groupFolders } from "../lib/folders";
  import Mark from "./Mark.svelte";
  import { app } from "../lib/state.svelte";
  import { bytes, pct, takenDate } from "../lib/api";
  import * as act from "../lib/actions";
  import type { Photo } from "../lib/types";

  // One photo at a time, like culling on a light table: look, decide, next.
  let {
    photos = $bindable(), index = $bindable(0), mode, onclose, onchanged,
  }: {
    photos: Photo[]; index?: number; mode: Mode;
    onclose?: () => void; onchanged?: () => void;
  } = $props();

  const photo = $derived(photos[index]);
  let busy = $state(false);
  let drawing = $state<"keep" | "remove" | null>(null);
  let loaded = $state(false);
  /** Decisions made in this session, shown on the filmstrip. */
  let decided = $state<Record<number, "keep" | "remove">>({});
  let stripEl: HTMLDivElement | undefined = $state();

  const review = $derived(app.summary?.review_folder ?? "_Review");
  const isUnsure = $derived(photo?.category === review);

  /** Every folder, with the AI's score, best first. Number keys follow this order. */
  const choices = $derived.by(() => {
    if (!photo || !app.summary) return [];
    const scores = new Map((photo.scores ?? photo.top).map((s) => [s.category, s.score]));
    const names = new Set([...app.summary.categories, photo.category]);
    names.delete(review);
    return [...names]
      .map((c) => ({ category: c, score: scores.get(c) ?? 0 }))
      .sort((a, b) => b.score - a.score || a.category.localeCompare(b.category));
  });
  const keyed = $derived(choices.slice(0, 9));
  const others = $derived(groupFolders(choices.slice(9).map((c) => [c.category, c] as [string, typeof c])));

  // Show the small thumbnail at once, then swap in the full photo when it arrives.
  $effect(() => {
    void photo?.id;
    loaded = false;
    const next = photos[index + 1];
    if (next && !next.locked) new Image().src = `image/${next.id}`;
  });
  // Keep the current photo in view on the filmstrip, scrolling only the strip
  // (scrollIntoView would also scroll the whole page).
  $effect(() => {
    void index;
    const strip = stripEl;
    const cur = strip?.querySelector<HTMLElement>('[aria-current="true"]');
    if (!strip || !cur) return;
    const target = cur.offsetLeft - strip.clientWidth / 2 + cur.clientWidth / 2;
    strip.scrollTo({ left: Math.max(0, target), behavior: "smooth" });
  });

  function advance(removed: boolean) {
    if (removed) {
      photos.splice(index, 1);
      if (index >= photos.length) index = Math.max(0, photos.length - 1);
    } else if (index < photos.length - 1) {
      index++;
    }
  }

  /** Run a decision: draw the mark, then move on. */
  async function decide(kind: "keep" | "remove", run: () => Promise<Photo | void>, leaves: boolean) {
    if (busy || !photo) return;
    busy = true;
    const current = photo;
    try {
      const updated = await run();
      decided[current.id] = kind;
      drawing = kind;
      await new Promise((r) => setTimeout(r, matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 420));
      drawing = null;
      if (updated && !leaves) photos[index] = updated;
      advance(leaves);
      onchanged?.();
    } catch (e) {
      app.fail(e);
    } finally {
      busy = false;
    }
  }

  const leavesOnFile = $derived(mode === "review");
  function fileTo(category: string | null) {
    if (!photo) return;
    if (category === null && isUnsure) { app.notify("Choose a folder for this one first"); return; }
    const moved = category !== null && category !== photo.category;
    const leaves = leavesOnFile || (mode === "library" && moved && app.view.kind === "folder");
    decide("keep", () => act.file(photo, category), leaves);
  }
  async function otherFolder(value: string) {
    if (value === "__new__") {
      const name = await app.askNewFolder();
      if (name) fileTo(name);
    } else if (value) {
      fileTo(value);
    }
  }
  const toTrash = () => photo && decide("remove", () => act.trash(photo), true);
  const toRestore = () => photo && decide("keep", () => act.restore(photo), true);
  const keepSharp = () => photo && decide("keep", () => act.keepSharp(photo), true);
  const toLock = () => photo && decide("keep", () => act.lock(photo), true);
  const moveOut = () => photo && decide("keep", () => act.moveOutOfLocked(photo), true);
  const notThem = () => photo && decide("remove", () => act.notThisPerson(photo), true);

  function onkeydown(e: KeyboardEvent) {
    const t = e.target as HTMLElement;
    if (["INPUT", "SELECT", "TEXTAREA"].includes(t.tagName) || document.querySelector("dialog[open]")) return;
    if (e.metaKey || e.ctrlKey || e.altKey || !photo) return;
    const k = e.key;
    if (k === "ArrowRight") index = Math.min(photos.length - 1, index + 1);
    else if (k === "ArrowLeft") index = Math.max(0, index - 1);
    else if (k === "Escape" && onclose) onclose();
    else if (k.toLowerCase() === "z") app.undo();
    else if (k.toLowerCase() === "t" && photo.has_text) app.textPhoto = photo;
    else if (k === "?") app.keysOpen = true;
    else if (mode === "review" || mode === "library" || mode === "person") {
      if (/^[1-9]$/.test(k) && keyed[Number(k) - 1]) fileTo(keyed[Number(k) - 1].category);
      else if (k === "Enter" && t.tagName !== "BUTTON") fileTo(null);
      else if (k.toLowerCase() === "x") toTrash();
      else return;
    } else if (mode === "blurry" && k.toLowerCase() === "x") toTrash();
    else if (mode === "blurry" && k === "Enter" && t.tagName !== "BUTTON") keepSharp();
    else if (mode === "trash" && k === "Enter" && t.tagName !== "BUTTON") toRestore();
    else return;
    e.preventDefault();
  }

  const facts = $derived.by(() => {
    if (!photo) return [];
    const rows: [string, string][] = [];
    const when = takenDate(photo.taken);
    // From the camera's data when there is some, otherwise the file's date.
    if (when) rows.push(["Date", when]);
    if (photo.folder) rows.push(["Folder", photo.folder.replace(review, "Unsure")]);
    if (photo.width) rows.push(["Size", `${photo.width} × ${photo.height}, ${bytes(photo.size)}`]);
    return rows;
  });
</script>

<svelte:window {onkeydown} />

{#if photo}
  <div class="viewer">
    <div class="stage">
      {#if photo.missing}
        <p class="missing">This file is missing from the folder.</p>
      {:else}
        {#if !loaded}<img class="placeholder" src="thumb/{photo.id}" alt="" />{/if}
        <img class={["full", { loaded }]} src="image/{photo.id}" alt={photo.name}
             onload={() => (loaded = true)} />
      {/if}
      {#if drawing}<Mark kind={drawing} draw size="stage" />{/if}
      {#if index > 0}
        <button class="hit prev" aria-label="Previous photo" onclick={() => index--}>‹</button>
      {/if}
      {#if index < photos.length - 1}
        <button class="hit next" aria-label="Next photo" onclick={() => index++}>›</button>
      {/if}
      <span class="position">{index + 1} of {photos.length}</span>
    </div>

    <aside class="panel" aria-label="About this photo">
      <div>
        <h2>{photo.name}</h2>
        {#if facts.length}
          <dl class="facts">
            {#each facts as [k, v]}<dt>{k}</dt><dd>{v}</dd>{/each}
          </dl>
        {/if}
      </div>

      {#if photo.filed_by_text && !photo.reviewed}
        <p class="note">Filed under {folderLabel(photo.category)} because it's mostly text.</p>
      {/if}
      {#if photo.no_text && !photo.reviewed}
        <p class="note">Looked like a document, but there's no text in it, so it went to {folderLabel(photo.category)}.</p>
      {/if}
      {#if photo.learned}<p class="note">Filed like a similar photo you sorted before.</p>{/if}
      {#if photo.corrected_from && photo.reviewed}
        <p class="note">You moved this from {act.folderLabel(photo.corrected_from)}.</p>
      {/if}
      {#if photo.blurry}<p class="note warn">Looks out of focus or shaky.</p>{/if}

      {#if mode === "review" || mode === "library" || mode === "person"}
        <div>
          <p class="choices-title">
            {#if isUnsure}LocalSort isn't sure. Which folder?{:else}Folder, and how sure LocalSort is{/if}
          </p>
          <ul class="choices">
            {#each keyed as c, i (c.category)}
              <li>
                <button class={["choice", { current: c.category === photo.category }]}
                        onclick={() => fileTo(c.category === photo.category ? null : c.category)}
                        disabled={busy}
                        aria-label="{c.category === photo.category ? 'Keep in' : 'Move to'} {c.category}, {pct(c.score)}">
                  <kbd>{i + 1}</kbd>
                  <span class="label">{folderLabel(c.category)}</span>
                  <span class="track"><span class="fill" style:width={pct(c.score)}></span></span>
                  <span class="pct">{pct(c.score)}</span>
                </button>
              </li>
            {/each}
          </ul>
          <div class="more">
            <select class="select" aria-label="Move to another folder" disabled={busy}
                    onchange={(e) => { const v = e.currentTarget.value; e.currentTarget.value = ""; otherFolder(v); }}>
              <option value="">Another folder…</option>
              {#each others as g (g.main)}
                <optgroup label={g.main}>
                  {#if g.own}<option value={g.main}>{g.main}</option>{/if}
                  {#each g.subs as c (c.name)}<option value={c.name}>{c.sub}</option>{/each}
                </optgroup>
              {/each}
              <option value="__new__">New folder…</option>
            </select>
          </div>
        </div>
        <div class="actions">
          <button class="btn primary" onclick={() => fileTo(null)} disabled={busy || isUnsure}
                  title={isUnsure ? undefined : `Keep in ${folderLabel(photo.category)}`}
                  aria-label={isUnsure ? undefined : `${photo.reviewed ? "Keep" : "Looks right"}: keep in ${folderLabel(photo.category)}`}>
            {#if isUnsure}Choose a folder above{:else}{photo.reviewed ? "Keep here" : "Looks right"} <kbd>Enter</kbd>{/if}
          </button>
          {#if photo.has_text}<button class="btn" onclick={() => (app.textPhoto = photo)}>Text <kbd>T</kbd></button>{/if}
          {#if app.summary?.locked.set_up}<button class="btn" onclick={toLock} disabled={busy}>Lock</button>{/if}
          {#if mode === "person"}<button class="btn" onclick={notThem} disabled={busy}>Not this person</button>{/if}
          <button class="btn danger" onclick={toTrash} disabled={busy}>Trash <kbd>X</kbd></button>
        </div>
      {:else if mode === "blurry"}
        <div class="actions">
          <button class="btn primary" onclick={keepSharp} disabled={busy}>Keep it <kbd>Enter</kbd></button>
          <button class="btn danger" onclick={toTrash} disabled={busy}>Trash <kbd>X</kbd></button>
        </div>
      {:else if mode === "trash"}
        <div class="actions">
          <button class="btn primary" onclick={toRestore} disabled={busy}>Restore <kbd>Enter</kbd></button>
        </div>
        <p class="hint">Stays here until you run <code>localsort empty-trash</code>.</p>
      {:else if mode === "locked"}
        <div class="actions">
          {#if photo.has_text}<button class="btn" onclick={() => (app.textPhoto = photo)}>Text <kbd>T</kbd></button>{/if}
          <button class="btn" onclick={moveOut} disabled={busy}>Move out of locked folder</button>
        </div>
      {/if}

      <p class="hint">
        {#if onclose}<button class="btn link" onclick={onclose}>Back to the grid</button> or press <kbd>Esc</kbd>.{/if}
        <button class="btn link" onclick={() => (app.keysOpen = true)}>Keyboard shortcuts</button>
      </p>
    </aside>

    <div class="strip" bind:this={stripEl} aria-label="Photos in this set">
      {#each photos as p, i (p.id)}
        <button class="thumb" aria-current={i === index ? "true" : undefined}
                aria-label="{p.name}{decided[p.id] ? ', done' : ''}" onclick={() => (index = i)}>
          <img src="thumb/{p.id}" alt="" loading="lazy" />
          {#if decided[p.id]}<Mark kind={decided[p.id]} size="strip" />{/if}
        </button>
      {/each}
    </div>
  </div>
{/if}

<style>
  .viewer { display: grid; grid-template-columns: minmax(0, 1fr) 320px; gap: var(--s5); }
  .stage {
    position: relative; display: grid; place-items: center; overflow: hidden;
    min-height: 360px; height: calc(100vh - var(--bar-h) - 250px); background: var(--well);
  }
  /* The small preview and the full photo occupy exactly the same box. */
  .stage img { grid-area: 1 / 1; width: 100%; height: 100%; object-fit: contain; display: block; }
  .placeholder { filter: blur(1.5px); }
  .full { opacity: 0; transition: opacity 0.15s; }
  .full.loaded { opacity: 1; }
  .missing { color: var(--dim); }
  .hit {
    position: absolute; top: 0; bottom: 0; width: 14%; border: 0; background: none;
    color: var(--paper); font-size: 2.5rem; opacity: 0;
  }
  .hit:hover, .hit:focus-visible { opacity: 0.85; background: rgba(0, 0, 0, 0.18); }
  .prev { left: 0; } .next { right: 0; }
  .position {
    position: absolute; left: var(--s3); bottom: var(--s3); padding: 2px var(--s2); border-radius: 4px;
    background: rgba(20, 20, 20, 0.7); color: var(--paper); font-size: var(--t-sm);
  }

  .panel { display: flex; flex-direction: column; gap: var(--s4); min-width: 0; }
  h2 { margin: 0 0 var(--s2); font-size: var(--t-xl); line-height: 1.1; font-weight: 750;
       font-stretch: var(--narrow); overflow-wrap: anywhere; }
  .facts { display: grid; grid-template-columns: auto 1fr; gap: 2px var(--s3); margin: 0; font-size: var(--t-sm); }
  .facts dt { color: var(--dim); }
  .facts dd { margin: 0; overflow-wrap: anywhere; }
  .note { margin: 0; padding-left: var(--s3); border-left: 2px solid var(--amber); font-size: var(--t-sm); }
  .note.warn { border-color: var(--red); }

  .choices-title { margin: 0 0 var(--s2); font-size: var(--t-sm); color: var(--dim); }
  .choices { display: flex; flex-direction: column; gap: 1px; margin: 0 0 var(--s2); padding: 0; list-style: none; }
  .choice {
    display: grid; grid-template-columns: 28px minmax(0, 1fr) 72px 40px; align-items: center; gap: var(--s2);
    width: 100%; padding: 5px var(--s2); border: 0; border-radius: 5px; background: none; text-align: left;
  }
  .choice:hover:not(:disabled) { background: var(--raised); }
  .choice kbd { background: none; border-color: var(--line); color: var(--dim); }
  .label { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .track { height: 4px; background: var(--line); border-radius: 2px; overflow: hidden; }
  .fill { display: block; height: 100%; background: var(--dim); }
  .pct { color: var(--dim); font-size: var(--t-sm); text-align: right; }
  .choice.current { background: var(--raised); box-shadow: inset 3px 0 0 var(--amber); }
  .choice.current .fill { background: var(--amber); }
  .choice.current .label { font-weight: 650; }
  .more .select { width: 100%; }

  .actions { display: flex; flex-wrap: wrap; gap: var(--s2); }
  .actions .primary { flex: 1 1 100%; min-width: 0; white-space: normal; }
  .hint { margin: 0; color: var(--dim); font-size: var(--t-sm); }
  .hint .btn.link { font-size: inherit; }
  code { font: inherit; color: var(--paper); }

  .strip { grid-column: 1 / -1; display: flex; gap: 3px; overflow-x: auto; padding-bottom: var(--s2); }
  .thumb { position: relative; flex: 0 0 76px; height: 76px; padding: 0; border: 0; background: var(--well); }
  .thumb img { width: 100%; height: 100%; object-fit: contain; display: block; }
  .thumb[aria-current="true"] { outline: 2px solid var(--amber); outline-offset: -2px; }

  @media (max-width: 960px) {
    .viewer { grid-template-columns: 1fr; }
    .stage { height: 52vh; }
  }
</style>
