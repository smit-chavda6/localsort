<script module lang="ts">
  export type Mode = "review" | "library" | "blurry" | "trash" | "locked" | "person" | "look";
</script>

<script lang="ts">
  import { tick } from "svelte";
  import Cropper from "./Cropper.svelte";
  import Hider from "./Hider.svelte";
  import Icon from "./Icon.svelte";
  import Stage from "./Stage.svelte";
  import Tab from "./Tab.svelte";
  import { aiSays, checkPhoto } from "../lib/ai";
  import { bytes, pct, plural, takenDate, thumb } from "../lib/api";
  import * as act from "../lib/actions";
  import { editOf, rightBox, turnHidden } from "../lib/boxes";
  import { colorOf } from "../lib/colors";
  import { mainOf, subOf } from "../lib/folders";
  import { mark, t } from "../lib/i18n.svelte";
  import { shell } from "../lib/shell.svelte";
  import { app } from "../lib/state.svelte";
  import { stampOf } from "../lib/stamps.svelte";
  import type { Edit, Photo } from "../lib/types";

  // One photo, the whole window. Decide, and it goes to its folder; the next one appears.
  let {
    photos = $bindable(), index = $bindable(0), mode, title, stays = () => true, onclose,
  }: {
    photos: Photo[]; index?: number; mode: Mode; title: string;
    /** After a move, does the photo still belong in this list? */
    stays?: (p: Photo) => boolean;
    onclose: () => void;
  } = $props();

  const photo = $derived(photos[index]);
  let busy = $state(false);
  let percent = $state(100);
  let stage: Stage | undefined = $state();
  let panel: HTMLElement | undefined = $state();
  let done = $state(0);

  $effect(() => { app.viewing = true; return () => { app.viewing = false; }; });
  // The last photo was dealt with: back to the list. (Review shows its own ending.)
  $effect(() => { if (!photo) onclose(); });
  // Undo brings the photo back into view.
  $effect(() => {
    const u = app.undone;
    if (!u) return;
    app.undone = null;
    const at = photos.findIndex((p) => p.id === u.photo.id);
    if (at >= 0) { photos[at] = { ...photos[at], ...u.photo }; index = at; }
    else { photos.splice(index, 0, u.photo); if (done) done--; }
  });

  const unsureName = $derived(app.summary?.review_folder ?? "_Review");
  const unsure = $derived(photo?.category === unsureName);
  const files = $derived(mode === "review" || mode === "library" || mode === "person");

  /** The likely folders first, then ones you used lately. Number keys follow this order. */
  const choices = $derived.by(() => {
    if (!photo || !files) return [];
    const all = (photo.scores ?? photo.top).filter((s) => s.category !== unsureName);
    const scored = all.filter((s, i) => i < 4 || s.score >= 0.02).slice(0, 7);
    const names = new Set(scored.map((s) => s.category));
    const out = scored.map((s) => ({ category: s.category, score: s.score as number | null }));
    if (!unsure && !names.has(photo.category)) {
      out.unshift({ category: photo.category, score: null });
      names.add(photo.category);
    }
    // The folder you used last comes right after the best three.
    const last = app.recent[0];
    if (last && !out.slice(0, TOP).some((c) => c.category === last)) {
      const at = out.findIndex((c) => c.category === last);
      out.splice(TOP, 0, at < 0 ? { category: last, score: null } : out.splice(at, 1)[0]);
      names.add(last);
    }
    for (const r of app.recent) {
      if (out.length >= 9) break;
      if (!names.has(r)) { out.push({ category: r, score: null }); names.add(r); }
    }
    return out.slice(0, 9);
  });

  /** The best three are big buttons; the rest wait behind "More folders". */
  let more = $state(false);
  const TOP = 3;
  const few = $derived(app.recent[0] && choices[TOP]?.category === app.recent[0] ? TOP + 1 : TOP);
  const shown = $derived(more ? choices : choices.slice(0, few));

  /** Only the photos near this one are on the strip, so huge folders stay quick. */
  const from = $derived(Math.max(0, index - 30));
  const near = $derived(photos.slice(from, index + 31));
  let strip: HTMLDivElement | undefined = $state();
  $effect(() => {
    void index; void photos.length;
    tick().then(() => {
      const cur = strip?.querySelector<HTMLElement>('[aria-current="true"]');
      if (strip && cur) strip.scrollTo({ left: cur.offsetLeft - strip.clientWidth / 2 + cur.clientWidth / 2 });
    });
  });

  const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  /** Send the picture to the folder it was filed in. */
  async function fly(target: Element | null | undefined) {
    const el = stage?.element();
    if (!el || calm()) return;
    const a = el.getBoundingClientRect();
    const b = (target ?? panel)?.getBoundingClientRect();
    if (!b) return;
    const dx = b.left + 30 - (a.left + a.width / 2);
    const dy = b.top + b.height / 2 - (a.top + a.height / 2);
    await el.animate(
      [{ transform: el.style.transform, opacity: 1 }, { transform: `translate(${dx}px, ${dy}px) scale(0.05)`, opacity: 0.5 }],
      { duration: 260, easing: "cubic-bezier(.5,0,.8,.4)" },
    ).finished.catch(() => {});
  }

  async function decide(run: () => Promise<Photo | void>, target?: string) {
    if (busy || !photo) return;
    busy = true;
    const id = photo.id;
    try {
      const updated = await run();
      await fly(target ? panel?.querySelector(`[data-to="${CSS.escape(target)}"]`) : panel?.querySelector("[data-main]"));
      const at = photos.findIndex((p) => p.id === id);
      done++;
      if (at < 0) return;
      const keeps = updated && mode !== "review" && mode !== "blurry" && mode !== "trash" && !updated.trashed && stays(updated);
      if (keeps) {
        photos[at] = { ...photos[at], ...updated };
        if (at < photos.length - 1) index = at + 1;
      } else {
        photos.splice(at, 1);
        if (index >= photos.length) index = Math.max(0, photos.length - 1);
      }
    } catch (e) {
      app.fail(e);
    } finally {
      busy = false;
    }
  }

  function fileTo(category: string | null) {
    if (!photo) return;
    if (category === null && unsure) { app.notify(t("Choose a folder for this one first")); return; }
    const p = photo;
    decide(() => act.file(p, category === p.category ? null : category), category ?? p.category);
  }
  async function other() {
    const name = await app.pickFolder(t("Move this photo to"), unsure ? null : photo?.category);
    if (name) fileTo(name);
  }
  /** Change the photo in place, without moving on to the next one. */
  async function inPlace(run: (p: Photo) => Promise<Photo>): Promise<boolean> {
    if (busy || !photo) return false;
    busy = true;
    const id = photo.id;
    let ok = true;
    try {
      const got = await run(photo);
      const at = photos.findIndex((p) => p.id === id);
      if (at >= 0) photos[at] = { ...photos[at], ...got };
    } catch (e) { app.fail(e); ok = false; }
    busy = false;
    return ok;
  }
  const alsoIn = (category: string, on: boolean) => inPlace((p) => act.also(p, category, on));

  // ---- favourite, turn, crop
  const own = $derived(mode !== "trash" && mode !== "locked" && !photo?.missing);
  const heart = () => inPlace((p) => act.favourite(p, !p.favourite));
  let cropping = $state(false);
  let hiding = $state(false);
  /** A tool lies over the photo; the rest waits. */
  const working = $derived(cropping || hiding);
  $effect(() => { void photo?.id; cropping = hiding = false; });
  function putAway() { cropping = hiding = false; root?.focus({ preventScroll: true }); }
  function fixDate() {
    const id = photo.id;
    app.fixing = { ids: [id], taken: photo.taken, done: (p) => {
      const at = photos.findIndex((x) => x.id === id);
      if (at >= 0 && p) photos[at] = { ...photos[at], taken: p.taken };
      root?.focus({ preventScroll: true });
    } };
  }
  /** Turn it clockwise, keeping the part you chose before. */
  function turn() {
    void inPlace((p) => {
      const e = p.edited;
      return act.edit(p, editOf(((e?.turn ?? 0) + 90) % 360, e?.crop ? rightBox(e.crop) : null, turnHidden(e?.hide ?? [], 1)));
    });
  }
  async function saveEdit(e: Edit | null) {
    if (await inPlace((p) => act.edit(p, e))) putAway();
  }
  async function addAlso() {
    const name = await app.pickFolder(t("Also show this photo in"), photo?.category);
    if (name && name !== photo?.category) await alsoIn(name, true);
  }
  const run = (fn: (p: Photo) => Promise<Photo | void>) => { const p = photo; if (p) decide(() => fn(p)); };
  const toTrash = () => run(act.trash);

  let root: HTMLDivElement | undefined = $state();
  // Keys belong to the photo: after opening it or clicking any button, Enter means
  // "keep", not "press that button again". (Tabbing to a button still works.)
  $effect(() => { root?.focus({ preventScroll: true }); });
  function takeKeys(e: MouseEvent) {
    if (e.detail > 0 && !working && !document.querySelector("dialog[open]")) root?.focus({ preventScroll: true });
  }
  function fullscreen() {
    if (document.fullscreenElement) void document.exitFullscreen();
    else root?.requestFullscreen?.().catch(() => app.notify(t("This window can't go full screen"), { error: true }));
  }

  function onkeydown(e: KeyboardEvent) {
    const t = e.target as HTMLElement;
    if (["INPUT", "SELECT", "TEXTAREA"].includes(t.tagName) || document.querySelector("dialog[open]")) return;
    const k = e.key.length === 1 ? e.key.toLowerCase() : e.key;
    const undo = k === "z" && (e.ctrlKey || e.metaKey) && !e.shiftKey;
    if (((e.metaKey || e.ctrlKey) && !undo) || e.altKey || !photo || working) return;
    const enter = k === "Enter" && t.tagName !== "BUTTON";
    if (k === "ArrowRight") index = Math.min(photos.length - 1, index + 1);
    else if (k === "ArrowLeft") index = Math.max(0, index - 1);
    else if (k === "Home") index = 0;
    else if (k === "End") index = photos.length - 1;
    else if (k === "Escape") onclose();
    else if (k === "+" || k === "=") stage?.zoomIn();
    else if (k === "-") stage?.zoomOut();
    else if (k === "0") stage?.reset();
    else if (k === "f") fullscreen();
    else if (own && k === "h") void heart();
    else if (own && k === "r") turn();
    else if (own && k === "c") cropping = true;
    else if (own && k === "b") hiding = true;
    else if (k === "z") { e.preventDefault(); void app.undo(); }
    else if (k === "t" && photo.has_text) app.textPhoto = photo;
    else if (k === "?") app.keysOpen = true;
    else if (files && /^[1-9]$/.test(k)) { const c = shown[Number(k) - 1]; if (c) fileTo(c.category); }
    else if (files && enter) fileTo(null);
    else if (files && k === "m") other();
    else if ((files || mode === "blurry") && (k === "x" || k === "Delete")) toTrash();
    else if (mode === "blurry" && enter) run(act.keepSharp);
    else if (mode === "trash" && enter) run(act.restore);
    else return;
    e.preventDefault();
  }

  const facts = $derived.by(() => {
    if (!photo) return "";
    return [takenDate(photo.taken), photo.width ? `${photo.width} × ${photo.height}` : "", photo.size ? bytes(photo.size) : ""]
      .filter(Boolean).join(", ");
  });
  let asking = $state<number | null>(null);
  async function askAi() {
    const id = photo.id;
    asking = id;
    try {
      const got = await checkPhoto(photo);
      const at = photos.findIndex((p) => p.id === id);
      if (at >= 0) photos[at] = { ...photos[at], ai: got.ai };
    } catch (e) { app.fail(e); }
    asking = null;
  }
  async function reveal() {
    try { await shell.post("reveal", { image_id: photo.id }); } catch (e) { app.fail(e); }
  }
</script>

<svelte:window {onkeydown} />

{#if photo}
<!-- svelte-ignore a11y_no_noninteractive_element_interactions, a11y_click_events_have_key_events -->
<div class={["viewer", { cropping: working }]} bind:this={root} role="region" aria-label={t("Photo")} tabindex="-1" onclick={takeKeys}>
  <div class="bar">
    <button class="btn quiet" onclick={onclose}><Icon name="back" size={18} /> {title}</button>
    <p class="where">
      {#if mode === "review"}{t("{photos} left", { photos: plural(photos.length, "photo") })}{#if done}, {t("{n} checked", { n: done })}{/if}{:else}{t("{a} of {b}", { a: index + 1, b: photos.length })}{/if}
    </p>
    {#if own}
      <div class="zoom">
        <button class={["btn icon", { loved: photo.favourite }]} aria-pressed={Boolean(photo.favourite)} disabled={busy} onclick={heart}
                aria-label={t("Favourite")} title="{photo.favourite ? t('Take out of Favourites') : t('Add to Favourites')} (H)"><Icon name="heart" solid={Boolean(photo.favourite)} /></button>
        <button class="btn icon" aria-label={t("Turn right")} title="{t('Turn right')} (R)" disabled={busy || working} onclick={turn}><Icon name="turn" /></button>
        <button class="btn icon" aria-label={t("Turn and crop")} title="{t('Turn and crop')} (C)" aria-pressed={cropping} disabled={busy || hiding} onclick={() => (cropping = !cropping)}><Icon name="crop" /></button>
        <button class="btn icon" aria-label={t("Hide details")} title="{t('Hide details')} (B)" aria-pressed={hiding} disabled={busy || cropping} onclick={() => (hiding = !hiding)}><Icon name="cover" /></button>
      </div>
    {/if}
    <div class="zoom" role="group" aria-label={t("Zoom")}>
      <button class="btn icon" aria-label={t("Zoom out")} title="{t('Zoom out')} (-)" disabled={working} onclick={() => stage?.zoomOut()}><Icon name="minus" /></button>
      <button class="btn amount" title="{t('Fit to window')} (0)" disabled={working} onclick={() => stage?.reset()}>{percent}%</button>
      <button class="btn icon" aria-label={t("Zoom in")} title="{t('Zoom in')} (+)" disabled={working} onclick={() => stage?.zoomIn()}><Icon name="plus" /></button>
    </div>
    <button class="btn icon" aria-label={t("Full screen")} title="{t('Full screen')} (F)" onclick={fullscreen}><Icon name="full" /></button>
  </div>

  <div class="stage">
    {#key `${photo.id} ${stampOf(photo.id)}`}<Stage bind:this={stage} {photo} bind:percent />{/key}
    {#if cropping}<Cropper {photo} {busy} onsave={saveEdit} onclose={putAway} />{/if}
    {#if hiding}<Hider {photo} {busy} onsave={saveEdit} onclose={putAway} />{/if}
    {#if index > 0 && !working}
      <button class="step prev" aria-label={t("Previous photo")} onclick={() => index--}><Icon name="back" size={26} /></button>
    {/if}
    {#if index < photos.length - 1 && !working}
      <button class="step next" aria-label={t("Next photo")} onclick={() => index++}><Icon name="next" size={26} /></button>
    {/if}
  </div>

  <aside class="panel" aria-label={t("About this photo")} inert={working} bind:this={panel}>
    <div>
      <h2 title={photo.name}>{photo.name}</h2>
      <p class="facts">{facts}</p>
      {#if photo.folder && mode !== "locked"}
        {#if shell.on && shell.state?.pickers}
          <button class="btn link small" onclick={reveal}>{t("Show in its folder")}</button>
        {/if}
      {/if}
      {#if own}<button class="btn link small" onclick={fixDate}>{t("Change date and place")}</button>{/if}
    </div>

    {#if photo.edited && own}
      <p class="note">{t("You changed this photo. The original is kept.")}
        <button class="btn link small" disabled={busy} onclick={() => saveEdit(null)}>{t("Back to the original")}</button></p>
    {/if}
    {#if photo.filed_by_text && !photo.reviewed}
      <p class="note">{t("Filed in {folder} because it's mostly text.", { folder: act.label(photo.category) })}</p>
    {:else if photo.no_text && !photo.reviewed}
      <p class="note">{t("It looked like a document but has no text, so it went to {folder}.", { folder: act.label(photo.category) })}</p>
    {:else if photo.learned && !photo.reviewed}
      <p class="note">{t("Filed like a similar photo you sorted before.")}</p>
    {:else if photo.together && !photo.reviewed && !unsure}
      <p class="note">{t("Filed with the photos taken around the same time.")}</p>
    {:else if photo.corrected_from && photo.reviewed}
      <p class="note">{t("You moved this here from {folder}.", { folder: act.label(photo.corrected_from) })}</p>
    {/if}
    {#if photo.blurry && mode !== "blurry"}<p class="note warn">{t("The photo itself is out of focus or shaky.")}</p>{/if}

    {#if mode !== "locked" && mode !== "trash"}
      {#if photo.ai}
        {#each [aiSays(photo.ai)] as says}<p class="note"><b>{says.title}.</b> {says.more}</p>{/each}
      {:else if !shell.on || shell.state?.ai_ready}
        <button class="btn link small ask" disabled={asking !== null} onclick={askAi}>{asking === photo.id ? t("Looking, a few seconds…") : t("Was this made with AI?")}</button>
      {/if}
    {/if}

    {#if files}
      <div class="choose">
        <h3>{unsure ? t("Where does this one go?") : photo.reviewed ? t("Checked. In this folder:") : t("Is this the right folder?")}</h3>
        <ul>
          {#each shown as c, i (c.category)}
            {const here = $derived(c.category === photo.category)}
            <li>
              <button class={["choice", { here, top: i < TOP }]} style:--c={colorOf(c.category)} disabled={busy} data-to={c.category}
                      onclick={() => fileTo(here ? null : c.category)}
                      aria-label={t(here ? mark("Keep in {folder}") : mark("Move to {folder}"), { folder: act.label(c.category) }) + (c.score === null ? "" : `, ${t("{n} sure", { n: pct(c.score) })}`)}>
                <span class="key">{i + 1}</span>
                <span class="name">{#if i < TOP && subOf(c.category)}<small>{mainOf(c.category)}</small>{subOf(c.category)}{:else}{act.label(c.category)}{/if}</span>
                <span class="sure">{c.score === null ? (here ? "" : t("recent")) : pct(c.score)}</span>
                <span class="level" style:width={pct(c.score ?? 0)}></span>
              </button>
            </li>
          {/each}
        </ul>
        <div class="rest">
          {#if choices.length > few}
            <button class="btn quiet" aria-expanded={more} onclick={() => (more = !more)}>{more ? t("Fewer folders") : t("{n} more", { n: choices.length - few })}</button>
          {/if}
          <button class="btn quiet" onclick={other} disabled={busy}><Icon name="folder" size={18} /> {t("Another folder…")} <kbd>M</kbd></button>
        </div>
      </div>
      {#if !unsure}
        <div class="also">
          {#if photo.also?.length}
            <span>{t("Also shown in")}</span>
            {#each photo.also as c (c)}
              <button class="chip" style:--c={colorOf(c)} disabled={busy} onclick={() => alsoIn(c, false)}
                      aria-label={t("Stop showing in {folder}", { folder: act.label(c) })} title={t("Stop showing in {folder}", { folder: act.label(c) })}><i></i>{act.label(c)}<Icon name="close" size={14} /></button>
            {/each}
          {/if}
          <button class="btn link small" onclick={addAlso} disabled={busy}>{photo.also?.length ? t("Add another") : t("Also show it in another folder")}</button>
        </div>
      {/if}
      <div class="actions">
        {#if !unsure}
          <button class="btn filed main" data-main style:--c={colorOf(photo.category)} onclick={() => fileTo(null)} disabled={busy}>
            <Icon name="check" size={18} /> {t(photo.reviewed ? mark("Keep in {folder}") : mark("Yes, keep in {folder}"), { folder: act.label(photo.category).split(" › ").at(-1)! })} <kbd>Enter</kbd>
          </button>
        {/if}
        <button class="btn danger" onclick={toTrash} disabled={busy}>{t("Trash")} <kbd>X</kbd></button>
        {#if app.summary?.locked.set_up}
          <button class="btn" onclick={() => run(act.lock)} disabled={busy}><Icon name="lock" size={18} /> {t("Lock")}</button>
        {/if}
        {#if photo.has_text}<button class="btn" onclick={() => (app.textPhoto = photo)}>{t("Text")} <kbd>T</kbd></button>{/if}
        {#if mode === "person"}<button class="btn" onclick={() => run(act.notThisPerson)} disabled={busy}>{t("Not this person")}</button>{/if}
      </div>
    {:else if mode === "blurry"}
      <div class="actions">
        <button class="btn primary main" data-main onclick={() => run(act.keepSharp)} disabled={busy}>{t("Keep it")} <kbd>Enter</kbd></button>
        <button class="btn danger" onclick={toTrash} disabled={busy}>{t("Trash")} <kbd>X</kbd></button>
      </div>
    {:else if mode === "trash"}
      <div class="actions">
        <button class="btn primary main" data-main onclick={() => run(act.restore)} disabled={busy}>{t("Restore")} <kbd>Enter</kbd></button>
      </div>
      <p class="muted small"><Tab folder={photo.category} size={14} /> {t("Goes back to {folder}.", { folder: act.label(photo.category) })}</p>
    {:else if mode === "locked"}
      <div class="actions">
        {#if photo.has_text}<button class="btn" onclick={() => (app.textPhoto = photo)}>{t("Text")} <kbd>T</kbd></button>{/if}
        <button class="btn" data-main onclick={() => run(act.moveOutOfLocked)} disabled={busy}>{t("Move out of the locked folder")}</button>
      </div>
    {/if}
    <button class="btn link small keys" onclick={() => (app.keysOpen = true)}>{t("Keyboard shortcuts")}</button>
  </aside>

  <div class="strip" bind:this={strip} aria-label={t("Photos nearby")} inert={working}>
    {#each near as p, i (p.id)}
      <button aria-current={from + i === index ? "true" : undefined} aria-label={p.name} onclick={() => (index = from + i)}>
        {#if !p.missing}<img src={thumb(p.id, 110)} alt="" />{/if}
      </button>
    {/each}
  </div>
</div>
{/if}

<style>
  .viewer {
    position: fixed; inset: 0; z-index: 20; outline: none; display: grid; background: var(--ground);
    grid-template: "bar panel" auto "stage panel" minmax(0, 1fr) "strip panel" auto / minmax(0, 1fr) 348px;
  }
  .bar { grid-area: bar; display: flex; align-items: center; gap: var(--s4); padding: var(--s3) var(--s4); min-width: 0; }
  .bar .btn { background: none; border-color: transparent; }
  .bar .btn:hover { background: var(--press); }
  .where { flex: 1; margin: 0; color: var(--dim); white-space: nowrap; }
  .zoom { display: flex; }
  .loved { color: #c2385a !important; }
  .bar .btn[aria-pressed="true"]:not(.loved) { background: var(--ink); color: var(--sheet); }
  .amount { width: 64px; padding: 0; font-variant-numeric: tabular-nums; }

  .stage { grid-area: stage; position: relative; min-height: 0; }
  .step {
    position: absolute; top: 50%; translate: 0 -50%; display: grid; place-items: center; width: 48px; height: 72px;
    border: 0; border-radius: 10px; background: var(--sheet); opacity: 0; transition: opacity 0.12s;
  }
  .stage:hover .step, .step:focus-visible { opacity: 0.88; }
  .stage .step:hover { opacity: 1; }
  .prev { left: var(--s4); }
  .next { right: var(--s4); }
  @media (hover: none) { .step { opacity: 0.88; } }

  .panel {
    grid-area: panel; display: flex; flex-direction: column; gap: var(--s5); padding: var(--s5); overflow-y: auto;
    background: var(--sheet);
  }
  h2 { margin: 0; font-size: var(--t-lg); overflow-wrap: anywhere; }
  .facts { margin: var(--s1) 0; color: var(--dim); font-size: var(--t-sm); }
  .note { margin: calc(-1 * var(--s2)) 0 0; padding: var(--s2) var(--s3); border-radius: 8px; background: var(--sunk); font-size: var(--t-sm); }
  .ask { align-self: flex-start; }
  .note.warn { color: var(--warn); }
  h3 { margin: 0 0 var(--s3); font-size: var(--t-lg); }
  ul { display: flex; flex-direction: column; gap: var(--s1); margin: 0 0 var(--s2); padding: 0; list-style: none; }
  .choice {
    position: relative; display: flex; align-items: center; gap: var(--s3); width: 100%; min-height: 40px;
    padding: 0 var(--s3) 0 0; border: 0; border-radius: 8px; overflow: hidden; background: var(--sunk); text-align: left;
  }
  .choice > span:not(.level) { position: relative; z-index: 1; }
  .key { align-self: stretch; display: grid; place-items: center; width: 34px; background: var(--c); color: #fff; font-weight: 700; }
  .name { flex: 1; min-width: 0; padding: 6px 0; line-height: 1.2; }
  .sure { color: var(--dim); font-size: var(--t-sm); font-variant-numeric: tabular-nums; }
  .level { position: absolute; inset: 0 auto 0 0; background: var(--c); opacity: 0.17; }
  .choice:hover:not(:disabled) { background: color-mix(in srgb, var(--c) 26%, var(--sheet)); }
  .choice.here { box-shadow: inset 0 0 0 2px var(--c); }
  .choice.here .name { font-weight: 700; }
  .choice:disabled { cursor: default; }
  .choice.top { min-height: 60px; }
  .choice.top .key { width: 44px; font-size: var(--t-lg); }
  .choice.top .name { font-size: var(--t-lg); font-weight: 600; }
  .choice.top small { display: block; color: var(--dim); font-size: var(--t-sm); font-weight: 400; }
  .rest { display: flex; gap: var(--s2); }
  .rest .btn { flex: 1 1 auto; padding-inline: var(--s3); }
  .also { display: flex; flex-wrap: wrap; align-items: center; gap: var(--s2); margin-top: calc(-1 * var(--s2)); font-size: var(--t-sm); color: var(--dim); }
  .chip { display: inline-flex; align-items: center; gap: 6px; min-height: 30px; padding: 0 var(--s2); border: 1px solid var(--line); border-radius: 6px; background: none; color: var(--ink); }
  .chip:hover:not(:disabled) { background: var(--press); }
  .chip i { width: 12px; height: 12px; border-radius: 3px; background: var(--c); }
  .actions { display: flex; flex-wrap: wrap; gap: var(--s2); }
  .actions .btn { flex: 1 1 auto; }
  .main { flex-basis: 100% !important; min-height: 48px; min-width: 0; white-space: normal; }
  .keys { align-self: flex-start; margin-top: auto; color: var(--dim); }

  .strip { grid-area: strip; display: flex; gap: 6px; overflow-x: auto; padding: var(--s3) var(--s4); scrollbar-width: thin; }
  .strip button { position: relative; flex: 0 0 64px; height: 64px; padding: 0; border: 0; border-radius: 6px; overflow: hidden; background: var(--press); }
  .strip img { width: 100%; height: 100%; object-fit: cover; display: block; opacity: 0.62; }
  .strip button:hover img { opacity: 1; }
  .strip button[aria-current="true"] { outline: 3px solid var(--ink); outline-offset: 1px; }
  .strip button[aria-current="true"] img { opacity: 1; }

  @media (max-width: 860px) {
    .viewer { grid-template: "bar" auto "stage" minmax(0, 1fr) "panel" minmax(0, auto) / 1fr; }
    .strip { display: none; }
    .panel { max-height: 48vh; padding: var(--s4); gap: var(--s3); }
    .cropping .panel { display: none; }
    .bar { gap: var(--s2); padding: var(--s2); }
  }
</style>
