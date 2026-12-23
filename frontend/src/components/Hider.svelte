<script lang="ts">
  import Icon from "./Icon.svelte";
  import { api } from "../lib/api";
  import { editOf } from "../lib/boxes";
  import { mark, plural, t } from "../lib/i18n.svelte";
  import { shell } from "../lib/shell.svelte";
  import { app } from "../lib/state.svelte";
  import type { Edit, Hidden, Photo } from "../lib/types";

  // Cover a face, an address or a number before sharing. Draw over it; the saved
  // picture has nothing left under the cover, and the original is kept in the library.
  let { photo, busy, onsave, onclose }:
    { photo: Photo; busy: boolean; onsave: (e: Edit | null) => void; onclose: () => void } = $props();

  type Part = { x: number; y: number; w: number; h: number; how: "blur" | "solid" };
  // svelte-ignore state_referenced_locally
  const was = photo.edited ?? null;
  const turn = was?.turn ?? 0;
  let parts = $state<Part[]>((was?.hide ?? []).map(([x, y, w, h, how]) => ({ x, y, w, h, how })));
  let at = $state(-1);
  let how = $state<Part["how"]>("solid");
  let nw = $state(0);
  let nh = $state(0);
  let failed = $state(false);
  let looking = $state(false);
  let W = $state(0);
  let H = $state(0);
  const PAD = 26;
  const side = turn % 180 !== 0;
  const rw = $derived(side ? nh : nw);
  const rh = $derived(side ? nw : nh);
  const fit = $derived(rw && W ? Math.min((W - PAD * 2) / rw, (H - PAD * 2) / rh, 2) : 0);
  const w = $derived(rw * fit);
  const h = $derived(rh * fit);
  const crop = was?.crop ?? null;

  function choose(kind: Part["how"]) { how = kind; if (parts[at]) parts[at].how = kind; }
  function remove(i = at) { if (parts[i]) { parts.splice(i, 1); at = -1; root?.focus({ preventScroll: true }); } }

  // ---- drawing, moving, resizing
  let frame: HTMLDivElement | undefined = $state();
  let drag: { what: "new" | "move" | "size"; px: number; py: number; from: Part } | null = null;
  const inside = (v: number, most = 1) => Math.min(most, Math.max(0, v));
  function spot(e: PointerEvent) {
    const r = frame!.getBoundingClientRect();
    return [inside((e.clientX - r.left) / r.width), inside((e.clientY - r.top) / r.height)];
  }
  function draw(e: PointerEvent) {
    if (e.button || !fit) return;
    const [x, y] = spot(e);
    parts.push({ x, y, w: 0, h: 0, how });
    at = parts.length - 1;
    drag = { what: "new", px: x, py: y, from: { ...parts[at] } };
    frame!.setPointerCapture(e.pointerId);
  }
  function take(e: PointerEvent, i: number, what: "move" | "size") {
    if (e.button) return;
    e.stopPropagation();
    at = i; how = parts[i].how;
    const [x, y] = spot(e);
    drag = { what, px: x, py: y, from: { ...parts[i] } };
    frame!.setPointerCapture(e.pointerId);
  }
  function move(e: PointerEvent) {
    if (!drag || !parts[at]) return;
    const [x, y] = spot(e);
    const p = parts[at];
    const f = drag.from;
    if (drag.what === "new") { p.x = Math.min(x, drag.px); p.y = Math.min(y, drag.py); p.w = Math.abs(x - drag.px); p.h = Math.abs(y - drag.py); }
    else pull(drag.what, f, x - drag.px, y - drag.py);
  }
  function pull(what: "move" | "size", f: Part, dx: number, dy: number) {
    const p = parts[at];
    if (what === "move") { p.x = inside(f.x + dx, 1 - f.w); p.y = inside(f.y + dy, 1 - f.h); }
    else { p.w = Math.max(8 / w, Math.min(1 - f.x, f.w + dx)); p.h = Math.max(8 / h, Math.min(1 - f.y, f.h + dy)); }
  }
  function drop() {
    const made = drag?.what === "new";
    drag = null;
    // A click that wasn't a drag only lets go of the chosen part.
    if (made && parts[at] && (parts[at].w * w < 6 || parts[at].h * h < 6)) { parts.splice(at, 1); at = -1; }
  }
  function keys(e: KeyboardEvent, i: number, what: "move" | "size") {
    const [dx, dy] = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key] ?? [0, 0];
    if (!dx && !dy) return;
    e.preventDefault(); e.stopPropagation();
    at = i;
    const step = e.shiftKey ? 10 : 2;
    pull(what, { ...parts[i] }, (dx * step) / w, (dy * step) / h);
  }
  /** For the keyboard: a part in the middle, to move with the arrow keys. */
  function middle() { parts.push({ x: 0.4, y: 0.4, w: 0.2, h: 0.2, how }); at = parts.length - 1; }

  async function faces() {
    looking = true;
    try {
      const r = await api<{ faces: [number, number, number, number][] }>(`api/images/${photo.id}/faces`, {});
      const fresh = r.faces.filter(([x, y, bw, bh]) => !parts.some((p) => {
        const cx = x + bw / 2, cy = y + bh / 2;
        return cx > p.x && cx < p.x + p.w && cy > p.y && cy < p.y + p.h;
      }));
      parts.push(...fresh.map(([x, y, bw, bh]) => ({ x, y, w: bw, h: bh, how: "blur" as const })));
      at = -1;
      app.notify(!r.faces.length ? t("No faces found. Draw over them yourself.") : fresh.length ? t("Covered {faces}. Check that none was missed", { faces: plural(fresh.length, "face") }) : t("Those faces are covered already"));
    } catch (e) { app.fail(e); }
    looking = false;
    root?.focus({ preventScroll: true }); // the button was off meanwhile, so the keys had nowhere to go
  }

  // ---- saving
  const hide = $derived<Hidden[]>(parts.map((p) => [p.x, p.y, p.w, p.h, p.how]));
  const same = (a: Hidden[], b: Hidden[]) => a.length === b.length
    && a.every((p, i) => p[4] === b[i][4] && p.every((v, k) => k === 4 || Math.abs((v as number) - (b[i][k] as number)) < 0.0005));
  const changed = $derived(!same(hide, was?.hide ?? []));
  const save = () => { if (changed && !busy) onsave(editOf(turn, crop, $state.snapshot(hide) as Hidden[])); };
  let root: HTMLDivElement | undefined = $state();
  $effect(() => { root?.focus({ preventScroll: true }); });
  function onkeydown(e: KeyboardEvent) {
    if (document.querySelector("dialog[open]") || e.ctrlKey || e.metaKey || e.altKey) return;
    const onButton = (e.target as HTMLElement).closest(".tools") !== null;
    if (e.key === "Escape") { if (at >= 0) at = -1; else onclose(); }
    else if ((e.key === "Delete" || e.key === "Backspace") && at >= 0) remove();
    else if (e.key === "Enter" && !onButton) save();
    else return;
    e.preventDefault();
    e.stopPropagation();
  }
  const HOW = [["solid", mark("Solid")], ["blur", mark("Blur")]] as const;
</script>

<!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
<div class="hider" bind:this={root} role="region" aria-label={t("Hide details")} tabindex="-1" {onkeydown}>
  <div class="area" bind:clientWidth={W} bind:clientHeight={H}>
    {#if failed}<p class="muted">{t("This picture can't be opened. The file may be damaged.")}</p>{/if}
    <!-- svelte-ignore a11y_no_static_element_interactions -->
    <div class="frame" bind:this={frame} style:width="{w}px" style:height="{h}px"
         onpointerdown={draw} onpointermove={move} onpointerup={drop} onpointercancel={drop}>
      <img src="image/{photo.id}?original=1" alt={photo.name} draggable="false" onerror={() => (failed = true)}
           onload={(e) => { nw = (e.currentTarget as HTMLImageElement).naturalWidth; nh = (e.currentTarget as HTMLImageElement).naturalHeight; }}
           style:width="{nw * fit}px" style:height="{nh * fit}px" style:transform="translate(-50%, -50%) rotate({turn}deg)" />
      {#if fit}
        {#if crop}<i class="crop" style:left="{crop[0] * 100}%" style:top="{crop[1] * 100}%" style:width="{crop[2] * 100}%" style:height="{crop[3] * 100}%"></i>{/if}
        {#each parts as p, i (i)}
          <div class={["part", p.how, { on: i === at }]} style:left="{p.x * 100}%" style:top="{p.y * 100}%" style:width="{p.w * 100}%" style:height="{p.h * 100}%"
               style:--b="{Math.max(6, (Math.max(p.w * w, p.h * h)) / 6)}px">
            <button class="hold" aria-label={t("Hidden part {n}. Arrow keys move it, Delete removes it.", { n: i + 1 })} aria-pressed={i === at}
                    onpointerdown={(e) => take(e, i, "move")} onfocus={() => { if (!drag) { at = i; how = p.how; } }} onkeydown={(e) => keys(e, i, "move")}></button>
            {#if i === at}
              <button class="grip" aria-label={t("Change the size")} onpointerdown={(e) => take(e, i, "size")} onkeydown={(e) => keys(e, i, "size")}></button>
            {/if}
          </div>
        {/each}
      {/if}
    </div>
  </div>

  <div class="tools">
    <div class="line">
      <div class="kinds" role="radiogroup" aria-label={t("How to hide it")}>
        {#each HOW as [value, name] (value)}
          <button role="radio" aria-checked={how === value} onclick={() => choose(value)}>{t(name)}</button>
        {/each}
      </div>
      {#if shell.state?.faces_ready || !shell.on}
        <button class="btn" disabled={looking || !fit} onclick={faces}><Icon name="people" size={18} /> {looking ? t("Looking…") : t("Find faces")}</button>
      {/if}
      <button class="btn" disabled={!fit} onclick={middle}><Icon name="plus" size={18} /> {t("Add a part")}</button>
      <button class="btn danger" disabled={at < 0} onclick={() => remove()}><Icon name="trash" size={18} /> {t("Remove this part")}</button>
    </div>
    <p class="tip">{parts.length ? how === "blur" ? t("Use Solid for numbers and addresses: a blur can sometimes be guessed.") : t("The saved picture has nothing left under these parts.") : t("Drag over what nobody should see.")}</p>
    <div class="line end">
      <button class="btn quiet" onclick={onclose}>{t("Cancel")}</button>
      <button class="btn primary" disabled={!changed || busy || !fit} onclick={save}>{busy ? t("Saving…") : t("Save")}</button>
    </div>
  </div>
</div>

<style>
  .hider { position: absolute; inset: 0; display: grid; grid-template-rows: minmax(0, 1fr) auto; outline: none; background: var(--ground); }
  .area { position: relative; display: grid; place-items: center; min-height: 0; overflow: hidden; }
  .frame { position: relative; overflow: hidden; cursor: crosshair; touch-action: none; }
  img { position: absolute; left: 50%; top: 50%; max-width: none; user-select: none; }
  .crop { position: absolute; box-shadow: 0 0 0 9999px color-mix(in srgb, var(--ground) 60%, transparent); pointer-events: none; }
  .part { position: absolute; }
  .part.solid { background: #18181a; }
  .part.blur { backdrop-filter: blur(var(--b)); }
  .part.on { outline: 2px solid #fff; box-shadow: 0 0 0 4px rgba(0, 0, 0, 0.55); z-index: 1; }
  .hold { position: absolute; inset: 0; width: 100%; padding: 0; border: 0; background: none; cursor: move; }
  .grip { position: absolute; right: -11px; bottom: -11px; width: 22px; height: 22px; padding: 0; border: 2px solid #18181a; border-radius: 50%; background: #fff; cursor: nwse-resize; }
  .tools { display: flex; flex-wrap: wrap; align-items: center; gap: var(--s2) var(--s4); padding: var(--s3) var(--s4); background: var(--sheet); }
  .line { display: flex; flex-wrap: wrap; align-items: center; gap: var(--s2); }
  /* Always there and one line high: the photo must not change size while you draw on it. */
  .tip { order: 1; flex: 1 0 100%; margin: 0; min-height: 1.4em; color: var(--dim); font-size: var(--t-sm); }
  .end { margin-left: auto; }
  .kinds { display: flex; gap: 2px; padding: 3px; border-radius: 9px; background: var(--sunk); }
  .kinds button { min-height: 34px; padding: 0 12px; border: 0; border-radius: 7px; background: none; color: var(--dim); }
  .kinds button:hover { color: var(--ink); }
  .kinds button[aria-checked="true"] { background: var(--ink); color: var(--sheet); font-weight: 600; }
</style>
