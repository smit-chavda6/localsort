<script lang="ts">
  import { thumb } from "../lib/api";
  import { t } from "../lib/i18n.svelte";
  import { picture } from "../lib/stamps.svelte";
  import type { Photo } from "../lib/types";

  // One photo, never shown larger than its real pixels unless you zoom in.
  // The preview stays underneath until the real picture has drawn over it, so
  // nothing has to be switched and it can't get stuck on the preview.
  let { photo, percent = $bindable(100) }: { photo: Photo; percent?: number } = $props();

  const dpr = window.devicePixelRatio || 1;
  let W = $state(0);
  let H = $state(0);
  /** Real size in pixels: from the library, or from the picture once it loads. */
  // svelte-ignore state_referenced_locally
  let w = $state(photo.width ?? 0);
  // svelte-ignore state_referenced_locally
  let h = $state(photo.height ?? 0);
  let zoom = $state(1); // 1 = fits the window
  let x = $state(0);
  let y = $state(0);
  let failed = $state(false);
  let sharp = $state(false); // every pixel requested (big photos, once zoomed in)
  let box: HTMLDivElement | undefined = $state();
  let photoEl: HTMLDivElement | undefined = $state();

  const PAD = 20;
  const fit = $derived(w && h && W && H ? Math.min(1 / dpr, (W - PAD * 2) / w, (H - PAD * 2) / h) : 0);
  const most = $derived(fit ? Math.max(4, 3 / dpr / fit) : 4);
  $effect(() => { percent = Math.round(fit * zoom * dpr * 100); });

  function set(z: number, cx = 0, cy = 0) {
    const next = Math.min(most, Math.max(1, z));
    // Keep the point under the pointer where it is.
    x = cx - ((cx - x) * next) / zoom;
    y = cy - ((cy - y) * next) / zoom;
    zoom = next;
    if (zoom > 1.02) sharp = true;
    clamp();
  }
  function clamp() {
    const mx = Math.max(0, (w * fit * zoom - W) / 2 + PAD);
    const my = Math.max(0, (h * fit * zoom - H) / 2 + PAD);
    x = zoom === 1 ? 0 : Math.min(mx, Math.max(-mx, x));
    y = zoom === 1 ? 0 : Math.min(my, Math.max(-my, y));
  }
  const actual = () => (fit ? 1 / dpr / fit : 1);
  export function zoomIn() { set(zoom * 1.5); }
  export function zoomOut() { set(zoom / 1.5); }
  export function reset() { set(1); }
  /** The picture's element, so a decision can send it to its folder. */
  export function element() { return photoEl; }

  function at(e: MouseEvent): [number, number] {
    const r = box!.getBoundingClientRect();
    return [e.clientX - r.left - r.width / 2, e.clientY - r.top - r.height / 2];
  }
  function onwheel(e: WheelEvent) {
    e.preventDefault();
    set(zoom * Math.exp(-Math.sign(e.deltaY) * Math.min(60, Math.abs(e.deltaY)) * 0.004), ...at(e));
  }
  function ondblclick(e: MouseEvent) {
    if (zoom > 1) set(1);
    else set(Math.max(actual(), 2), ...at(e));
  }
  let drag: { px: number; py: number; x: number; y: number } | null = $state(null);
  function onpointerdown(e: PointerEvent) {
    if (e.button !== 0 || zoom === 1) return;
    drag = { px: e.clientX, py: e.clientY, x, y };
    box!.setPointerCapture(e.pointerId);
  }
  function onpointermove(e: PointerEvent) {
    if (!drag) return;
    x = drag.x + e.clientX - drag.px;
    y = drag.y + e.clientY - drag.py;
    clamp();
  }
  // Svelte's own wheel listeners are passive; zooming must stop the page scroll.
  $effect(() => {
    const el = box!;
    el.addEventListener("wheel", onwheel, { passive: false });
    return () => el.removeEventListener("wheel", onwheel);
  });
  function measured(e: Event) {
    const im = e.currentTarget as HTMLImageElement;
    // Also right for photos that were rotated or edited since they were sorted.
    if (!w || !h || Math.abs(im.naturalWidth / im.naturalHeight - w / h) > 0.02) {
      w = im.naturalWidth;
      h = im.naturalHeight;
    }
  }
</script>

<!-- svelte-ignore a11y_no_static_element_interactions -->
<div class={["box", { grab: zoom > 1, grabbing: drag }]} bind:this={box} bind:clientWidth={W} bind:clientHeight={H}
     {ondblclick} {onpointerdown} {onpointermove} onpointerup={() => (drag = null)} onpointercancel={() => (drag = null)}>
  {#if photo.missing}
    <p class="note">{t("This file isn't in its folder any more. It may have been moved or deleted outside LocalSort.")}</p>
  {:else if failed}
    <p class="note">{t("This picture can't be opened. The file may be damaged.")}</p>
  {:else}
    <div class="photo" bind:this={photoEl} style:width="{w * fit}px" style:height="{h * fit}px"
         style:transform="translate({x}px, {y}px) scale({zoom})">
      <img src={thumb(photo.id, 800 / dpr)} alt="" draggable="false" />
      <img class="real" src={picture(photo.id)} alt={photo.name} draggable="false" onload={measured} onerror={() => (failed = true)} />
      {#if sharp && Math.max(w, h) > 2560}
        <img src={picture(photo.id, true)} alt="" draggable="false" />
      {/if}
    </div>
  {/if}
</div>

<style>
  .box { position: absolute; inset: 0; display: grid; place-items: center; overflow: hidden; touch-action: none; }
  .grab { cursor: grab; }
  .grabbing { cursor: grabbing; }
  .photo { position: relative; flex: none; }
  img { position: absolute; inset: 0; width: 100%; height: 100%; display: block; user-select: none; }
  .note { max-width: 40ch; color: var(--dim); text-align: center; }
</style>
