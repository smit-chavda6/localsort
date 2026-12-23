<script lang="ts">
  import Icon from "./Icon.svelte";
  import { editOf, turnHidden } from "../lib/boxes";
  import { mark, t } from "../lib/i18n.svelte";
  import type { Edit, Photo } from "../lib/types";

  // Turn a photo and choose the part to keep. Works on the original every time, so
  // nothing gets worse however often you change your mind.
  let { photo, busy, onsave, onclose }:
    { photo: Photo; busy: boolean; onsave: (e: Edit | null) => void; onclose: () => void } = $props();

  type Box = { x: number; y: number; w: number; h: number };
  const ALL: Box = { x: 0, y: 0, w: 1, h: 1 };
  // svelte-ignore state_referenced_locally
  const was = photo.edited ?? null;
  /** Degrees, going past 360 so that it always turns the way you asked. */
  let angle = $state(was?.turn ?? 0);
  let box = $state<Box>(was?.crop ? { x: was.crop[0], y: was.crop[1], w: was.crop[2], h: was.crop[3] } : { ...ALL });
  let nw = $state(0);
  let nh = $state(0);
  let failed = $state(false);

  let W = $state(0);
  let H = $state(0);
  const PAD = 34;
  const turn = $derived(((angle % 360) + 360) % 360);
  const side = $derived(turn % 180 !== 0);
  const rw = $derived(side ? nh : nw);
  const rh = $derived(side ? nw : nh);
  const fit = $derived(rw && W ? Math.min((W - PAD * 2) / rw, (H - PAD * 2) / rh, 2) : 0);
  const w = $derived(rw * fit);
  const h = $derived(rh * fit);

  /** Width divided by height to hold on to, or null for any shape. */
  let shape = $state<string>("free");
  let tall = $state(false);
  const SHAPES = [["free", mark("Any shape")], ["same", mark("Same shape")], ["1", mark("Square")], ["4:3", "4:3"], ["3:2", "3:2"], ["16:9", "16:9"]];
  const ratio = $derived.by(() => {
    if (shape === "free") return null;
    if (shape === "same") return rw / rh;
    if (shape === "1") return 1;
    const [a, b] = shape.split(":").map(Number);
    return tall ? b / a : a / b;
  });
  /** The largest box of this shape around the middle of the one there is. */
  function reshape(from: Box = box) {
    if (!ratio) return;
    const r = (ratio * rh) / rw; // in fractions of the photo
    let bw = Math.max(from.w, from.h * r);
    let bh = bw / r;
    const k = Math.min(1, 1 / bw, 1 / bh);
    bw *= k; bh *= k;
    const cx = from.x + from.w / 2;
    const cy = from.y + from.h / 2;
    box = { x: Math.min(1 - bw, Math.max(0, cx - bw / 2)), y: Math.min(1 - bh, Math.max(0, cy - bh / 2)), w: bw, h: bh };
  }
  function choose(s: string) { tall = shape === "free" ? rh > rw : tall; shape = s; reshape(); }
  function flip() { tall = !tall; reshape(); }
  function turnBy(quarter: 1 | -1) {
    angle += quarter * 90;
    const b = box;
    box = quarter > 0 ? { x: 1 - b.y - b.h, y: b.x, w: b.h, h: b.w } : { x: b.y, y: 1 - b.x - b.w, w: b.h, h: b.w };
    tall = !tall;
  }
  function again() { angle = Math.round(angle / 360) * 360; box = { ...ALL }; shape = "free"; }

  // ---- dragging
  const LEAST = 28; // screen pixels
  let area: HTMLDivElement | undefined = $state();
  let drag: { how: string; px: number; py: number; from: Box } | null = $state(null);
  function down(e: PointerEvent, how: string) {
    if (e.button) return;
    e.stopPropagation();
    area!.setPointerCapture(e.pointerId);
    drag = { how, px: e.clientX, py: e.clientY, from: { ...box } };
  }
  function move(e: PointerEvent) {
    if (drag) pull(drag.how, drag.from, (e.clientX - drag.px) / w, (e.clientY - drag.py) / h);
  }
  function pull(how: string, b: Box, dx: number, dy: number) {
    if (how === "move") {
      box = { ...b, x: Math.min(1 - b.w, Math.max(0, b.x + dx)), y: Math.min(1 - b.h, Math.max(0, b.y + dy)) };
      return;
    }
    const least = { w: Math.min(b.w, LEAST / w), h: Math.min(b.h, LEAST / h) };
    let [l, u, r, d] = [b.x, b.y, b.x + b.w, b.y + b.h];
    if (how.includes("w")) l = Math.max(0, Math.min(r - least.w, l + dx));
    if (how.includes("e")) r = Math.min(1, Math.max(l + least.w, r + dx));
    if (how.includes("n")) u = Math.max(0, Math.min(d - least.h, u + dy));
    if (how.includes("s")) d = Math.min(1, Math.max(u + least.h, d + dy));
    if (ratio) {
      // Keep the shape: the opposite corner (or the middle of the opposite edge) stays put.
      const k = (ratio * rh) / rw;
      let bw = how.length === 1 && "ns".includes(how) ? (d - u) * k : how.length === 1 ? r - l : Math.max(r - l, (d - u) * k);
      const ax = how.includes("w") ? r : how.includes("e") ? l : (l + r) / 2;
      const ay = how.includes("n") ? d : how.includes("s") ? u : (u + d) / 2;
      const roomX = how.includes("w") ? ax : how.includes("e") ? 1 - ax : 2 * Math.min(ax, 1 - ax);
      const roomY = how.includes("n") ? ay : how.includes("s") ? 1 - ay : 2 * Math.min(ay, 1 - ay);
      bw = Math.min(bw, roomX, roomY * k);
      const bh = bw / k;
      l = how.includes("w") ? ax - bw : how.includes("e") ? ax : ax - bw / 2;
      u = how.includes("n") ? ay - bh : how.includes("s") ? ay : ay - bh / 2;
      r = l + bw; d = u + bh;
    }
    box = { x: l, y: u, w: r - l, h: d - u };
  }
  function keys(e: KeyboardEvent) {
    const [dx, dy] = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key] ?? [0, 0];
    if (!dx && !dy) return;
    e.preventDefault();
    const step = e.shiftKey ? 10 : 2;
    pull((e.currentTarget as HTMLElement).dataset.how!, { ...box }, (dx * step) / w, (dy * step) / h);
  }
  const NAMES: Record<string, string> = { nw: mark("top left corner"), n: mark("top edge"), ne: mark("top right corner"), e: mark("right edge"),
    se: mark("bottom right corner"), s: mark("bottom edge"), sw: mark("bottom left corner"), w: mark("left edge") };

  // ---- saving
  const whole = $derived(box.x < 0.002 && box.y < 0.002 && box.w > 0.996 && box.h > 0.996);
  /** Hidden parts stay where they are on the photo. */
  const hide = $derived(turnHidden(was?.hide ?? [], (turn - (was?.turn ?? 0)) / 90));
  const result = $derived<Edit | null>(editOf(turn, whole ? null : [box.x, box.y, box.w, box.h], hide));
  const near = (a: Edit | null, b: Edit | null) => (a?.turn ?? 0) === (b?.turn ?? 0)
    && (a?.crop ?? [0, 0, 1, 1]).every((v, i) => Math.abs(v - (b?.crop ?? [0, 0, 1, 1])[i]) < 0.002);
  const changed = $derived(!near(result, was));
  /** The preview can be smaller than the photo itself. */
  const scale = $derived.by(() => {
    if (!was && photo.width && photo.height && nw) return Math.max(photo.width, photo.height) / Math.max(nw, nh);
    return 1;
  });
  const size = $derived(`${Math.round(rw * box.w * scale)} × ${Math.round(rh * box.h * scale)}`);
  const small = $derived(!was && nw > 0);
  let root: HTMLDivElement | undefined = $state();
  $effect(() => { root?.focus({ preventScroll: true }); });
  function onkeydown(e: KeyboardEvent) {
    if (document.querySelector("dialog[open]") || e.ctrlKey || e.metaKey || e.altKey) return;
    const onButton = (e.target as HTMLElement).tagName === "BUTTON" && !(e.target as HTMLElement).dataset.how;
    if (e.key === "Escape") onclose();
    else if (e.key === "Enter" && !onButton) { if (changed && !busy) onsave(result); }
    else if (e.key.toLowerCase() === "r") turnBy(e.shiftKey ? -1 : 1);
    else return;
    e.preventDefault();
    e.stopPropagation();
  }
</script>

<!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
<div class="cropper" bind:this={root} role="region" aria-label={t("Turn and crop")} tabindex="-1" {onkeydown}>
  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <div class="area" bind:this={area} bind:clientWidth={W} bind:clientHeight={H}
       onpointermove={move} onpointerup={() => (drag = null)} onpointercancel={() => (drag = null)}>
    {#if failed}<p class="muted">{t("This picture can't be opened. The file may be damaged.")}</p>{/if}
    <div class="frame" style:width="{w}px" style:height="{h}px">
      <img src="image/{photo.id}?original=1" alt={photo.name} draggable="false" onerror={() => (failed = true)}
           onload={(e) => { nw = (e.currentTarget as HTMLImageElement).naturalWidth; nh = (e.currentTarget as HTMLImageElement).naturalHeight; }}
           style:width="{nw * fit}px" style:height="{nh * fit}px" style:transform="translate(-50%, -50%) rotate({angle}deg)" />
      {#if fit}
        {#each hide as [x, y, bw, bh], i (i)}<i class="covered" style:left="{x * 100}%" style:top="{y * 100}%" style:width="{bw * 100}%" style:height="{bh * 100}%"></i>{/each}
        <div class={["keep", { moving: drag }]} style:left="{box.x * 100}%" style:top="{box.y * 100}%" style:width="{box.w * 100}%" style:height="{box.h * 100}%">
          <button class="hold" data-how="move" aria-label={t("The part to keep. Arrow keys move it.")} onpointerdown={(e) => down(e, "move")} onkeydown={keys}></button>
          <i class="v1"></i><i class="v2"></i><i class="h1"></i><i class="h2"></i>
          {#each Object.entries(NAMES) as [how, name] (how)}
            <button class={["grip", how]} data-how={how} aria-label={t(name)} onpointerdown={(e) => down(e, how)} onkeydown={keys}></button>
          {/each}
        </div>
      {/if}
    </div>
  </div>

  <div class="tools">
    <div class="line">
      <button class="btn" onclick={() => turnBy(-1)}><Icon name="turnleft" size={18} /> {t("Turn left")}</button>
      <button class="btn" onclick={() => turnBy(1)}><Icon name="turn" size={18} /> {t("Turn right")} <kbd>R</kbd></button>
      <div class="shapes" role="radiogroup" aria-label={t("Shape")}>
        {#each SHAPES as [value, name] (value)}
          <button role="radio" aria-checked={shape === value} onclick={() => choose(value)}>{t(name)}</button>
        {/each}
      </div>
      {#if shape.includes(":")}<button class="btn" onclick={flip}>{tall ? t("Make it wide") : t("Make it tall")}</button>{/if}
      {#if small}<span class="size">{size}</span>{/if}
    </div>
    <div class="line end">
      {#if was}<button class="btn quiet" disabled={busy} onclick={() => onsave(null)}>{t("Back to the original")}</button>
      {:else if result}<button class="btn quiet" onclick={again}>{t("Start again")}</button>{/if}
      <button class="btn quiet" onclick={onclose}>{t("Cancel")}</button>
      <button class="btn primary" disabled={!changed || busy || !fit} onclick={() => onsave(result)}>{busy ? t("Saving…") : t("Save")}</button>
    </div>
  </div>
</div>

<style>
  .cropper { position: absolute; inset: 0; display: grid; grid-template-rows: minmax(0, 1fr) auto; outline: none; background: var(--ground); }
  .area { position: relative; display: grid; place-items: center; min-height: 0; overflow: hidden; touch-action: none; }
  .frame { position: relative; }
  img { position: absolute; left: 50%; top: 50%; max-width: none; user-select: none; transition: transform 0.22s ease-out; }
  .keep { position: absolute; box-shadow: 0 0 0 9999px color-mix(in srgb, var(--ground) 74%, transparent); outline: 2px solid #fff; }
  .covered { position: absolute; background: #18181a; }
  .hold { position: absolute; inset: 0; border: 0; padding: 0; background: none; cursor: move; }
  .keep i { position: absolute; background: rgba(255, 255, 255, 0.55); opacity: 0; pointer-events: none; }
  .moving i { opacity: 1; }
  .v1, .v2 { top: 0; bottom: 0; width: 1px; } .v1 { left: 33.33%; } .v2 { left: 66.66%; }
  .h1, .h2 { left: 0; right: 0; height: 1px; } .h1 { top: 33.33%; } .h2 { top: 66.66%; }
  /* Drawn as brackets on the corners and bars on the edges; easier to hit than to see. */
  .grip { position: absolute; width: 34px; height: 34px; padding: 0; border: 0; background: none; translate: -50% -50%; }
  .grip::after { content: ""; position: absolute; inset: 9px; border: 0 solid #fff; filter: drop-shadow(0 0 2px rgba(0, 0, 0, 0.6)); }
  .n { left: 50%; top: 0; cursor: ns-resize; } .s { left: 50%; top: 100%; cursor: ns-resize; }
  .e { left: 100%; top: 50%; cursor: ew-resize; } .w { left: 0; top: 50%; cursor: ew-resize; }
  .nw { left: 0; top: 0; cursor: nwse-resize; } .se { left: 100%; top: 100%; cursor: nwse-resize; }
  .ne { left: 100%; top: 0; cursor: nesw-resize; } .sw { left: 0; top: 100%; cursor: nesw-resize; }
  .n::after, .s::after { inset: 14px 5px; background: #fff; border-radius: 3px; }
  .e::after, .w::after { inset: 5px 14px; background: #fff; border-radius: 3px; }
  .nw::after { inset: 14px 0 0 14px; border-width: 5px 0 0 5px; } .ne::after { inset: 14px 14px 0 0; border-width: 5px 5px 0 0; }
  .sw::after { inset: 0 0 14px 14px; border-width: 0 0 5px 5px; } .se::after { inset: 0 14px 14px 0; border-width: 0 5px 5px 0; }
  .tools { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: var(--s2) var(--s4); padding: var(--s3) var(--s4); background: var(--sheet); }
  .line { display: flex; flex-wrap: wrap; align-items: center; gap: var(--s2); }
  .end { margin-left: auto; }
  .shapes { display: flex; gap: 2px; padding: 3px; border-radius: 9px; background: var(--sunk); }
  .shapes button { min-height: 34px; padding: 0 10px; border: 0; border-radius: 7px; background: none; color: var(--dim); white-space: nowrap; }
  .shapes button:hover { color: var(--ink); }
  .shapes button[aria-checked="true"] { background: var(--ink); color: var(--sheet); font-weight: 600; }
  .size { color: var(--dim); font-size: var(--t-sm); font-variant-numeric: tabular-nums; }
  @media (prefers-reduced-motion: reduce) { img { transition: none; } }
</style>
