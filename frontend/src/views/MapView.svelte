<script module lang="ts">
  import type { Box, Camera } from "../lib/worldmap";
  import type { Moment } from "../lib/moments";

  /** Where you were on the map, kept while the window is open. */
  const kept: { cam: Camera | null; range: [string, string] | null; chosen: { title: string; ids: number[] } | null } =
    { cam: null, range: null, chosen: null };
</script>

<script lang="ts">
  import { untrack } from "svelte";
  import Grid from "../components/Grid.svelte";
  import Icon from "../components/Icon.svelte";
  import TimeStrip from "../components/TimeStrip.svelte";
  import Viewer from "../components/Viewer.svelte";
  import { api, plural, thumb } from "../lib/api";
  import { colorOf } from "../lib/colors";
  import { t } from "../lib/i18n.svelte";
  import { cover, loadMoments, monthName, placeName, placesIn } from "../lib/moments";
  import { app } from "../lib/state.svelte";
  import type { Photo } from "../lib/types";
  import { MAX_Z, MIN_Z, scale, toX, toY, WorldMap, worldPx } from "../lib/worldmap";

  let all = $state.raw<Moment[]>([]);
  let total = $state(0);
  let nowhere = $state.raw<number[]>([]);
  let waiting = $state(0);
  let loading = $state(true);
  let map = $state.raw<WorldMap | null>(null);
  let range = $state(kept.range);
  let chosen = $state.raw(kept.chosen);
  let cam = $state.raw<Camera>(kept.cam ?? { x: 0.5, y: 0.4, z: 1.5 });
  let w = $state(0);
  let h = $state(0);
  $effect(() => { kept.range = range; });
  $effect(() => { kept.chosen = chosen; });

  // ---- photos
  let again: ReturnType<typeof setTimeout> | undefined;
  async function load() {
    clearTimeout(again);
    try {
      const m = await loadMoments();
      total = m.all.length;
      const before = all.length;
      all = m.all.filter((p) => p.place);
      nowhere = m.all.filter((p) => !p.place && !p.hidden).map((p) => p.id);
      waiting = m.waiting;
      if (waiting) again = setTimeout(load, 1500);
      if (!kept.cam && all.length && !before) untrack(() => fit(all, false));
    } catch (e) { app.fail(e); }
    loading = false;
  }
  let viewing = $state(false);
  $effect(() => { void app.version; if (!viewing) void load(); });
  $effect(() => { void app.filling; untrack(() => { if (!all.length && !loading) void load(); }); });
  $effect(() => () => { clearTimeout(again); cancelAnimationFrame(flight); });
  $effect(() => { WorldMap.load().then((m) => (map = m)).catch((e) => app.fail(e)); });

  const photos = $derived(range ? all.filter((p) => { const k = p.at.slice(0, 7); return k >= range![0] && k <= range![1]; }) : all);

  // ---- camera
  const TOP = toY(84);
  const BOTTOM = toY(-62);
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  function clamp(c: Camera): Camera {
    const z = Math.max(Math.max(MIN_Z, Math.log2(Math.max(1, h) / 256)), Math.min(MAX_Z, c.z));
    // Nobody needs the empty ends of the world: stop at the Arctic and at Cape Horn when there's room.
    const half = h / 2 / worldPx(z);
    const [a, b] = [TOP + half, BOTTOM - half];
    return { x: ((c.x % 1) + 1) % 1, y: a < b ? Math.max(a, Math.min(b, c.y)) : Math.max(half, Math.min(1 - half, (TOP + BOTTOM) / 2)), z };
  }
  function look(c: Camera) { cam = clamp(c); kept.cam = cam; }
  let flight = 0;
  function fly(to: Camera, animate = true) {
    cancelAnimationFrame(flight);
    const end = clamp(to);
    if (!animate || reduced) { look(end); return; }
    const from = cam;
    let dx = end.x - from.x;
    if (Math.abs(dx) > 0.5) dx -= Math.sign(dx);
    const start = performance.now();
    const step = (now: number) => {
      const t = Math.min(1, (now - start) / 450);
      const e = 1 - (1 - t) ** 3;
      const z = from.z + (end.z - from.z) * e;
      // Move so that the target stays steady while the scale changes.
      const s = Math.abs(end.z - from.z) < 0.01 ? e : (1 - 2 ** (from.z - z)) / (1 - 2 ** (from.z - end.z));
      look({ x: from.x + dx * s, y: from.y + (end.y - from.y) * s, z });
      if (t < 1) flight = requestAnimationFrame(step);
    };
    flight = requestAnimationFrame(step);
  }
  function bounds(list: Moment[]) {
    const xs = list.map((p) => toX(p.lon));
    const ys = list.map((p) => toY(p.lat));
    const span = (v: number[]) => v.reduce(([a, b], x) => [Math.min(a, x), Math.max(b, x)], [Infinity, -Infinity]);
    return { x: span(xs), y: span(ys) };
  }
  function fit(list: Moment[], animate = true) {
    if (!list.length || !w) return;
    const b = bounds(list);
    const z = Math.min(Math.log2((w - 140) / 256 / Math.max(1e-9, b.x[1] - b.x[0])), Math.log2((h - 150) / 256 / Math.max(1e-9, b.y[1] - b.y[0])), 11);
    fly({ x: (b.x[0] + b.x[1]) / 2, y: (b.y[0] + b.y[1]) / 2, z }, animate);
  }
  function zoomAt(px: number, py: number, dz: number, animate = false) {
    const z = clamp({ ...cam, z: cam.z + dz }).z;
    const a = worldPx(cam.z);
    const b = worldPx(z);
    const to = { x: cam.x + (px - w / 2) * (1 / a - 1 / b), y: cam.y + (py - h / 2) * (1 / a - 1 / b), z };
    if (animate) fly(to); else { cancelAnimationFrame(flight); look(to); }
  }

  let box: HTMLDivElement | undefined = $state();
  const touches = new Map<number, { x: number; y: number }>();
  let grabbing = $state(false);
  const local = (e: MouseEvent) => { const r = box!.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top }; };
  function down(e: PointerEvent) {
    if (e.button || (e.target as HTMLElement).closest("button")) return;
    cancelAnimationFrame(flight);
    box!.setPointerCapture(e.pointerId);
    touches.set(e.pointerId, local(e));
    grabbing = true;
  }
  function move(e: PointerEvent) {
    const was = touches.get(e.pointerId);
    if (!was) return;
    const now = local(e);
    const other = [...touches].find(([id]) => id !== e.pointerId)?.[1];
    const px = worldPx(cam.z);
    if (other) {
      const d = (p: { x: number; y: number }) => Math.hypot(p.x - other.x, p.y - other.y);
      zoomAt((now.x + other.x) / 2, (now.y + other.y) / 2, Math.log2(Math.max(1, d(now)) / Math.max(1, d(was))));
    } else look({ ...cam, x: cam.x - (now.x - was.x) / px, y: cam.y - (now.y - was.y) / px });
    touches.set(e.pointerId, now);
  }
  function up(e: PointerEvent) { touches.delete(e.pointerId); grabbing = touches.size > 0; }
  $effect(() => {
    if (!box) return;
    const el = box;
    const wheel = (e: WheelEvent) => {
      e.preventDefault();
      const p = local(e);
      zoomAt(p.x, p.y, -Math.max(-80, Math.min(80, e.deltaMode ? e.deltaY * 30 : e.deltaY)) / (e.ctrlKey ? 60 : 220));
    };
    el.addEventListener("wheel", wheel, { passive: false });
    return () => el.removeEventListener("wheel", wheel);
  });
  function keys(e: KeyboardEvent) {
    if (e.target !== box) return;
    const step = 90 / worldPx(cam.z);
    if (e.key === "ArrowLeft") look({ ...cam, x: cam.x - step });
    else if (e.key === "ArrowRight") look({ ...cam, x: cam.x + step });
    else if (e.key === "ArrowUp") look({ ...cam, y: cam.y - step });
    else if (e.key === "ArrowDown") look({ ...cam, y: cam.y + step });
    else if (e.key === "+" || e.key === "=") zoomAt(w / 2, h / 2, 1, true);
    else if (e.key === "-") zoomAt(w / 2, h / 2, -1, true);
    else if (e.key === "0") fit(photos);
    else return;
    e.preventDefault();
  }

  // ---- drawing
  let canvas: HTMLCanvasElement | undefined = $state();
  let theme = $state(0);
  $effect(() => {
    const o = new MutationObserver(() => theme++);
    o.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    void document.fonts.ready.then(() => theme++);
    return () => o.disconnect();
  });
  $effect(() => {
    void theme;
    if (!canvas || !map || !w || !h) return;
    const dpr = Math.min(3, window.devicePixelRatio || 1);
    const [cw, ch] = [Math.round(w * dpr), Math.round(h * dpr)];
    if (canvas.width !== cw || canvas.height !== ch) { canvas.width = cw; canvas.height = ch; }
    map.draw(canvas.getContext("2d")!, w, h, dpr, cam, getComputedStyle(canvas), covered);
  });
  const bar = $derived(scale(cam));

  // ---- photos on the map: ones that would overlap share a marker
  interface Pile { x: number; y: number; photos: Moment[]; key: number }
  const level = $derived(Math.round(cam.z * 2) / 2);
  const piles = $derived.by(() => {
    const px = worldPx(level);
    const reach = 66;
    const cells = new Map<string, (Pile & { sx: number; sy: number })[]>();
    const out: (Pile & { sx: number; sy: number })[] = [];
    for (const p of photos) {
      const x = toX(p.lon);
      const y = toY(p.lat);
      const cx = Math.floor((x * px) / reach);
      const cy = Math.floor((y * px) / reach);
      let near: (typeof out)[number] | null = null;
      let best = reach;
      for (let i = -1; i <= 1; i++) for (let j = -1; j <= 1; j++) for (const q of cells.get(`${cx + i},${cy + j}`) ?? []) {
        const d = Math.hypot(q.x - x, q.y - y) * px;
        if (d < best) { best = d; near = q; }
      }
      if (near) { near.photos.push(p); near.sx += x; near.sy += y; continue; }
      const fresh = { x, y, sx: x, sy: y, photos: [p], key: p.id };
      out.push(fresh);
      const k = `${cx},${cy}`;
      (cells.get(k) ?? cells.set(k, []).get(k)!).push(fresh);
    }
    return out.map((q) => ({ key: q.key, photos: q.photos, x: q.sx / q.photos.length, y: q.sy / q.photos.length, face: cover(q.photos) }));
  });
  const seen = $derived.by(() => {
    const px = worldPx(cam.z);
    const out: ((typeof piles)[number] & { left: number; top: number; size: number })[] = [];
    for (const q of piles) {
      let dx = q.x - cam.x;
      dx -= Math.round(dx);
      const left = w / 2 + dx * px;
      const top = h / 2 + (q.y - cam.y) * px;
      if (left < -40 || left > w + 40 || top < -40 || top > h + 40) continue;
      out.push({ ...q, left, top, size: Math.min(74, 46 + 9 * Math.log10(q.photos.length)) });
    }
    return out.sort((a, b) => a.top - b.top);
  });

  // What the markers hide, with their count and (from zoom 5) their name below.
  const covered = $derived(seen.flatMap((q): Box[] => {
    const r = q.size / 2;
    const name = Math.min(150, named(q.photos).length * 8) / 2;
    const marker: Box = [q.left - r, q.top - r - 10, q.left + r + 10, q.top + r];
    return cam.z >= 5 ? [marker, [q.left - name, q.top + r, q.left + name, q.top + r + 22]] : [marker];
  }));

  // ---- the list beside the map
  const inView = $derived.by(() => {
    const px = worldPx(cam.z);
    return photos.filter((p) => {
      let dx = toX(p.lon) - cam.x;
      dx -= Math.round(dx);
      return Math.abs(dx) * px <= w / 2 && Math.abs(toY(p.lat) - cam.y) * px <= h / 2;
    });
  });
  const countries = $derived.by(() => {
    const by = new Map<string, ReturnType<typeof placesIn>>();
    for (const x of placesIn(inView)) {
      const c = x.place.country || t("At sea");
      (by.get(c) ?? by.set(c, []).get(c)!).push(x);
    }
    return [...by].map(([name, places]) => ({ name, places, n: places.reduce((s, x) => s + x.photos.length, 0) })).sort((a, b) => b.n - a.n);
  });
  function named(list: Moment[]): string {
    const found = placesIn(list);
    if (found.length < 2) return placeName(found[0]?.place ?? null);
    const lands = new Set(found.map((x) => x.place.country));
    return lands.size > 1 || !found[0].place.town ? t("{place} and {others}", { place: placeName(found[0].place), others: plural(found.length - 1, "other place") })
      : t("{place} and around", { place: found[0].place.town });
  }
  function choose(list: Moment[], title = named(list)) {
    chosen = { title, ids: list.map((p) => p.id) };
    fit(list);
  }
  // The chosen photos, less any that a changed time range or a move to the trash took away.
  const chosenIds = $derived.by(() => {
    if (!chosen) return [];
    const have = new Set(photos.map((p) => p.id));
    return chosen.ids.filter((id) => have.has(id));
  });
  const chosenSet = $derived(new Set(chosenIds));
  let list = $state<Photo[]>([]);
  let idx = $state(0);
  $effect(() => {
    void app.version;
    const ids = chosenIds;
    if (viewing) return;
    if (!ids.length) { list = []; return; }
    let stale = false;
    api<{ images: Photo[] }>("api/some", { ids: ids.slice(0, 120) })
      .then((r) => { if (!stale) list = r.images; }).catch((e) => app.fail(e));
    return () => { stale = true; };
  });
  const when = $derived.by(() => {
    const months = photos.filter((p) => chosenSet.has(p.id) && p.at).map((p) => p.at.slice(0, 7));
    if (!months.length) return "";
    const [a, b] = [months[0], months[months.length - 1]];
    return a === b ? monthName(a) : t("{a} to {b}", { a: monthName(a), b: monthName(b) });
  });
</script>

<div class="view" inert={viewing}>
  <div class="map" bind:clientWidth={w} bind:clientHeight={h}>
    <!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions -->
    <div class={["box", { grabbing }]} bind:this={box} role="application" tabindex="0"
         aria-label={t("Map of your photos. Arrow keys move, plus and minus zoom, 0 shows all photos.")}
         onpointerdown={down} onpointermove={move} onpointerup={up} onpointercancel={up} onkeydown={keys}
         ondblclick={(e) => { if (!(e.target as HTMLElement).closest("button")) { const p = local(e); zoomAt(p.x, p.y, 1.5, true); } }}>
      <canvas bind:this={canvas}></canvas>
      {#each seen as q (q.key)}
        <button class={["pin", { one: q.photos.length === 1, on: q.photos.some((p) => chosenSet.has(p.id)) }]}
                style:--x="{q.left}px" style:--y="{q.top}px" style:--size="{q.size}px" style:--c={colorOf((q.face ?? q.photos[0]).main)}
                aria-label="{named(q.photos)}: {plural(q.photos.length, 'photo')}" title={named(q.photos)} onclick={() => choose(q.photos)}>
          {#if q.face}<img src={thumb(q.face.id, 100)} alt="" draggable="false" />{:else}<span class="closed"><Icon name="folder" size={22} /></span>{/if}
          {#if q.photos.length > 1}<b>{q.photos.length}</b>{/if}
          {#if cam.z >= 5}<em>{named(q.photos)}</em>{/if}
        </button>
      {/each}
    </div>
    {#if all.length}
      <div class="zoom">
        <button class="btn icon" aria-label={t("Zoom in")} onclick={() => zoomAt(w / 2, h / 2, 1, true)}><Icon name="plus" /></button>
        <button class="btn icon" aria-label={t("Zoom out")} onclick={() => zoomAt(w / 2, h / 2, -1, true)}><Icon name="minus" /></button>
        <button class="btn icon" aria-label={t("Show all photos")} title={t("Show all photos")} onclick={() => fit(photos)}><Icon name="full" /></button>
      </div>
      <div class="scale" style:width="{bar.px}px">{bar.text}</div>
    {:else if !loading}
      <div class="none">
        <h2>{waiting ? t("Finding out where your photos were taken") : t("No photo here says where it was taken")}</h2>
        <p>{waiting ? t("{photos} left to read. Places appear as they're found.", { photos: plural(waiting, "photo") })
          : t("Phones store the place inside each photo when location is on for the camera. Photos sent through chat apps usually lose it, so the originals from your phone work best.")}</p>
      </div>
    {/if}
  </div>

  <aside aria-label={t("Places")}>
    {#if chosen && chosenIds.length}
      <button class="btn link back" onclick={() => (chosen = null)}><Icon name="back" size={16} /> {t("All places")}</button>
      <h1>{chosen.title}</h1>
      <p class="muted">{plural(chosenIds.length, "photo")}{when ? `, ${when}` : ""}</p>
      <button class="btn quiet" onclick={() => app.go({ kind: "some", title: chosen!.title, lede: when, ids: chosenIds, from: "map" })}>
        <Icon name="photos" size={18} /> {t("Open all")}</button>
      <div class="photos">
        <Grid photos={list} height={92} selectable={false} colours onopen={(i) => { idx = i; viewing = true; }} />
        {#if chosenIds.length > 120}<p class="muted small">{t("The first 120 are shown here.")}</p>{/if}
      </div>
    {:else}
      <h1>{t("Map")}</h1>
      <p class="muted">{all.length ? t("{n} of {photos} say where they were taken.", { n: all.length, photos: plural(total, "photo") }) : loading ? t("Loading…") : t("The map is part of LocalSort and works offline.")}
        {#if all.length && waiting} {t("{photos} still to read.", { photos: plural(waiting, "photo") })}{/if}</p>
      {#each countries as c (c.name)}
        <h2>{c.name}<span>{c.n}</span></h2>
        <ul>
          {#each c.places as x (x.place)}
            <li><button onclick={() => choose(x.photos, placeName(x.place))}>
              {#each [cover(x.photos)] as face}{#if face}<img src={thumb(face.id, 48)} alt="" loading="lazy" />{:else}<span class="closed" style:--c={colorOf(x.photos[0].main)}><Icon name="folder" size={18} /></span>{/if}{/each}
              <span class="name">{placeName(x.place)}{#if x.place.region && x.place.region !== x.place.town}<small>{x.place.region}</small>{/if}</span>
              <span class="n">{x.photos.length}</span></button></li>
          {/each}
        </ul>
      {:else}
        {#if all.length}<p>{range ? t("No photos in this part of the map from that time.") : t("No photos in this part of the map.")}
          <button class="btn link" onclick={() => { range = null; fit(all); }}>{t("Show all photos")}</button></p>{/if}
      {/each}
      {#if nowhere.length && !waiting && !loading}
        <p class="nowhere">{t("{photos} don't say where they were taken.", { photos: plural(nowhere.length, "photo") })}
          <button class="btn link" onclick={() => app.go({ kind: "some", title: t("Photos without a place"), lede: t("Tick photos from the same place and choose “Date and place”."), ids: nowhere, from: "map", fix: "place" })}>{t("Give them a place")}</button></p>
      {/if}
      {#if all.length}<p class="muted small credit">{t("Names are of the nearest town. Map: Natural Earth. Towns: GeoNames, CC BY 4.0.")}</p>{/if}
    {/if}
  </aside>

  {#if all.length}<div class="strip"><TimeStrip photos={all} bind:range /></div>{/if}
</div>

{#if viewing}
  <Viewer bind:photos={list} bind:index={idx} mode="library" title={chosen?.title ?? t("Map")} onclose={() => (viewing = false)} />
{/if}

<style>
  .view {
    display: grid; grid-template: "map side" minmax(0, 1fr) "strip side" auto / minmax(0, 1fr) 340px;
    height: calc(100vh - var(--bar-h)); margin: calc(-1 * var(--s4)) calc(-1 * var(--s6)) calc(-1 * var(--s7));
  }
  .map { grid-area: map; position: relative; min-height: 0; overflow: hidden; }
  .box { position: absolute; inset: 0; overflow: hidden; cursor: grab; touch-action: none; user-select: none; }
  .box:focus-visible { outline-offset: -3px; }
  .grabbing { cursor: grabbing; }
  canvas { display: block; width: 100%; height: 100%; }
  .pin {
    position: absolute; left: 0; top: 0; width: var(--size); height: var(--size); margin: calc(var(--size) / -2); padding: 0;
    transform: translate(var(--x), var(--y)); border: 3px solid #fff; border-radius: 10px; background: var(--c); color: #fff;
    box-shadow: 0 1px 5px rgba(20, 28, 34, 0.45);
  }
  .pin:hover, .pin:focus-visible { z-index: 2; }
  .pin:hover img { filter: brightness(1.08); }
  .pin img { display: block; width: 100%; height: 100%; object-fit: cover; border-radius: 7px; }
  .pin b {
    position: absolute; right: -10px; top: -10px; min-width: 24px; padding: 0 6px; border: 2px solid #fff; border-radius: 12px;
    background: var(--c); color: #fff; font-size: var(--t-sm); line-height: 20px;
  }
  .pin em {
    position: absolute; left: 50%; top: calc(100% + 3px); translate: -50% 0; max-width: 150px; color: var(--map-ink);
    font-size: var(--t-sm); font-style: normal; font-weight: 600; line-height: 1.15; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
    text-shadow: 0 0 2px var(--land), 0 0 2px var(--land), 0 0 3px var(--land), 0 0 4px var(--land);
  }
  .pin.on { border-color: var(--ink); z-index: 1; }
  .closed { display: grid; place-items: center; width: 100%; height: 100%; }
  .zoom { position: absolute; left: var(--s4); top: var(--s4); display: grid; gap: 1px; border-radius: 9px; overflow: hidden; box-shadow: 0 1px 5px rgba(20, 28, 34, 0.35); }
  .zoom .btn { border-radius: 0; background: var(--sheet); }
  .zoom .btn:active { transform: none; }
  .scale { position: absolute; left: var(--s4); bottom: var(--s3); border: solid var(--map-ink); border-width: 0 2px 2px; color: var(--map-ink); font-size: var(--t-sm); text-align: center; pointer-events: none; }
  .none { position: absolute; inset: auto var(--s5) var(--s5); max-width: 56ch; padding: var(--s4) var(--s5); border-radius: 12px; background: var(--sheet); box-shadow: var(--shadow); }
  .none h2 { margin: 0 0 var(--s2); font-size: var(--t-xl); }
  .none p { margin: 0; color: var(--dim); }
  .strip { grid-area: strip; border-top: 1px solid var(--line); }

  aside { grid-area: side; min-height: 0; overflow-y: auto; padding: var(--s4) var(--s4) var(--s5); border-left: 1px solid var(--line); }
  h1 { margin: 0 0 var(--s1); font-size: var(--t-xl); overflow-wrap: anywhere; }
  aside > .muted { margin: 0 0 var(--s3); }
  .back { margin-bottom: var(--s3); gap: var(--s1); }
  aside h2 { display: flex; justify-content: space-between; margin: var(--s5) 0 var(--s1); font-size: var(--t-lg); }
  aside h2 span, .n { color: var(--dim); font-weight: 400; font-size: var(--t-md); }
  ul { margin: 0; padding: 0; list-style: none; }
  li button { display: flex; align-items: center; gap: var(--s3); width: calc(100% + 2 * var(--s2)); margin: 0 calc(-1 * var(--s2)); padding: 6px var(--s2); border: 0; border-radius: 8px; background: none; text-align: left; }
  li button:hover { background: var(--sunk); }
  li img, li .closed { flex: none; width: 44px; height: 44px; border-radius: 6px; object-fit: cover; }
  li .closed { background: var(--c); color: #fff; }
  .name { flex: 1; min-width: 0; overflow-wrap: anywhere; }
  .name small { display: block; color: var(--dim); font-size: var(--t-sm); }
  .photos { margin-top: var(--s4); }
  aside > .credit { margin-top: var(--s5); }
  @media (max-width: 1080px) { .view { grid-template-columns: minmax(0, 1fr) 280px; } }
  @media (max-width: 860px) {
    .view { grid-template: "map" 56vh "strip" auto "side" auto / minmax(0, 1fr); height: auto; margin: calc(-1 * var(--s2)) calc(-1 * var(--s3)) 0; }
    aside { border-left: 0; border-top: 1px solid var(--line); overflow: visible; }
  }
</style>
