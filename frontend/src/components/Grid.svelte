<script lang="ts">
  import Icon from "./Icon.svelte";
  import { thumb } from "../lib/api";
  import { t } from "../lib/i18n.svelte";
  import { colorOf } from "../lib/colors";
  import type { Photo } from "../lib/types";

  // Photos at their true shape, in even rows. Click to open, tick to select,
  // drag onto a folder in the sidebar to move.
  let {
    photos, height = 220, picked = $bindable([]), selectable = true, colours = false, caption, onopen, start = 0, onheart,
  }: {
    photos: Photo[]; height?: number; picked?: number[]; selectable?: boolean;
    /** Show each photo's folder colour (mixed lists). */
    colours?: boolean; caption?: (p: Photo) => string; onopen: (i: number) => void;
    /** Position of the first of these photos in the whole list. */
    start?: number;
    /** Show hearts; called when one is pressed. */
    onheart?: (p: Photo) => void;
  } = $props();

  let grid: HTMLDivElement;
  let last = -1;
  const chosen = $derived(new Set(picked));
  // Very wide or tall photos are cropped in the grid only; the viewer shows all of them.
  const shape = (p: Photo) => (p.width && p.height ? Math.min(2.6, Math.max(0.56, p.width / p.height)) : 1);
  const side = (p: Photo) => height * Math.max(1, shape(p)) * 1.15;

  function toggle(i: number, range: boolean) {
    const id = photos[i].id;
    if (range && last >= 0 && last < photos.length) {
      const [a, b] = [Math.min(i, last), Math.max(i, last)];
      picked = [...new Set([...picked, ...photos.slice(a, b + 1).map((p) => p.id)])];
    } else {
      picked = chosen.has(id) ? picked.filter((x) => x !== id) : [...picked, id];
    }
    last = i;
  }
  function click(e: MouseEvent, i: number) {
    if (selectable && (picked.length || e.ctrlKey || e.metaKey || e.shiftKey)) toggle(i, e.shiftKey);
    else onopen(start + i);
  }
  function onkeydown(e: KeyboardEvent) {
    const tiles = [...grid.querySelectorAll<HTMLElement>(".open")];
    const i = tiles.indexOf(document.activeElement as HTMLElement);
    if (i < 0) return;
    if (e.key === " " && selectable) { e.preventDefault(); toggle(i, false); return; }
    let to = -1;
    if (e.key === "ArrowRight") to = i + 1;
    else if (e.key === "ArrowLeft") to = i - 1;
    else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      // The closest photo in the next row over.
      const r = tiles[i].getBoundingClientRect();
      const x = r.left + r.width / 2;
      const down = e.key === "ArrowDown";
      let best = Infinity;
      for (const [j, t] of tiles.entries()) {
        const q = t.getBoundingClientRect();
        const dy = down ? q.top - r.top : r.top - q.top;
        if (dy < 10) continue;
        const score = dy * 10 + Math.abs(q.left + q.width / 2 - x);
        if (score < best) { best = score; to = j; }
      }
    } else return;
    e.preventDefault();
    tiles[Math.max(0, Math.min(tiles.length - 1, to < 0 ? i : to))]?.focus();
  }
  $effect(() => {
    grid.addEventListener("keydown", onkeydown);
    return () => grid.removeEventListener("keydown", onkeydown);
  });
  function dragstart(e: DragEvent, p: Photo) {
    const ids = chosen.has(p.id) ? picked : [p.id];
    e.dataTransfer!.setData("application/x-localsort", JSON.stringify(ids));
    e.dataTransfer!.effectAllowed = "move";
  }
  let broken = $state<Record<number, boolean>>({});
</script>

<div class={["grid", { picking: picked.length }]} bind:this={grid} role="list" style:--h="{height}px">
  {#each photos as p, i (p.id)}
    <div class={["tile", { on: chosen.has(p.id) }]} role="listitem" style:--r={shape(p)} style:--c={colorOf(p.category ?? "")}>
      <button class="open" aria-label={p.reviewed ? t("{name}, checked", { name: p.name }) : p.name} title={p.name}
              draggable={selectable} ondragstart={(e) => dragstart(e, p)} onclick={(e) => click(e, i)}>
        {#if p.missing || broken[p.id]}
          <span class="gone">{p.missing ? t("File missing") : t("Can't open this file")}<br />{p.name}</span>
        {:else}
          <img src={thumb(p.id, side(p))} alt="" loading="lazy" decoding="async" draggable="false"
               onerror={() => (broken[p.id] = true)} />
        {/if}
        {#if caption}<span class="cap">{caption(p)}</span>{/if}
      </button>
      {#if colours}<span class="tab"></span>{/if}
      {#if onheart}
        <button class={["heart", { loved: p.favourite }]} aria-pressed={Boolean(p.favourite)} tabindex="-1"
                aria-label={t("Favourite: {name}", { name: p.name })} title={p.favourite ? t("Take out of Favourites") : t("Add to Favourites")}
                onclick={() => onheart(p)}><Icon name="heart" size={18} solid={Boolean(p.favourite)} /></button>
      {/if}
      {#if selectable}
        <button class="tick" aria-pressed={chosen.has(p.id)} aria-label={t("Select {name}", { name: p.name })} tabindex="-1"
                onclick={(e) => toggle(i, e.shiftKey)}><Icon name="check" size={16} /></button>
      {/if}
    </div>
  {/each}
</div>

<style>
  .grid { display: flex; flex-wrap: wrap; gap: 6px; }
  /* Takes up the rest of the last row, so its photos keep their size. */
  .grid::after { content: ""; flex: 1e6 1 0; }
  .tile { position: relative; flex: var(--r) 1 calc(var(--r) * var(--h)); aspect-ratio: var(--r); max-height: calc(var(--h) * 1.7); min-width: 0; }
  .open { display: block; width: 100%; height: 100%; padding: 0; border: 0; border-radius: 4px; overflow: hidden; background: var(--sunk); }
  img { display: block; width: 100%; height: 100%; object-fit: cover; }
  .open:focus-visible { outline-offset: 1px; }
  .gone { display: grid; place-content: center; height: 100%; padding: var(--s2); color: var(--dim); font-size: var(--t-sm); overflow-wrap: anywhere; }
  .cap { position: absolute; left: 6px; bottom: 6px; max-width: calc(100% - 12px); padding: 2px 8px; border-radius: 5px;
         background: rgba(12, 14, 16, 0.76); color: #fff; font-size: var(--t-sm); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .tab { position: absolute; left: 10px; top: 0; width: 26px; height: 7px; border-radius: 0 0 4px 4px; background: var(--c); }
  .tick {
    position: absolute; right: 6px; top: 6px; display: grid; place-items: center; width: 30px; height: 30px; padding: 0;
    border: 2px solid #fff; border-radius: 50%; background: rgba(12, 14, 16, 0.45); color: #fff; opacity: 0;
  }
  .tick :global(svg) { opacity: 0; stroke-width: 3; }
  .tile:hover .tick, .tick:focus-visible, .picking .tick { opacity: 1; }
  .tick:hover :global(svg) { opacity: 0.7; }
  .heart { position: absolute; right: 6px; bottom: 6px; display: grid; place-items: center; width: 30px; height: 30px; padding: 0; border: 0;
           border-radius: 50%; background: rgba(12, 14, 16, 0.45); color: #fff; opacity: 0; }
  .tile:hover .heart, .heart:focus-visible, .loved { opacity: 1; }
  .heart:hover { background: rgba(12, 14, 16, 0.8); }
  .loved { background: #fff; color: #c2385a; }
  .loved:hover { background: #ffe3ea; }
  .on .open { outline: 4px solid var(--ink); outline-offset: -1px; }
  .on img { opacity: 0.8; }
  .on .tick { background: var(--ink); color: var(--sheet); border-color: var(--sheet); }
  .on .tick :global(svg) { opacity: 1; }
</style>
