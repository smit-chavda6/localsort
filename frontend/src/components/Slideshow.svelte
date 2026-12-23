<script module lang="ts">
  /** How you like it, kept while the window is open. */
  const like = $state({ seconds: 5, shuffle: false });
</script>

<script lang="ts">
  import Icon from "./Icon.svelte";
  import { takenDate } from "../lib/api";
  import { t } from "../lib/i18n.svelte";
  import { app } from "../lib/state.svelte";
  import { stampOf } from "../lib/stamps.svelte";
  import type { Photo } from "../lib/types";

  // Photos one after another on the whole screen. The controls leave when the mouse rests.
  let { photos, title, onclose }: { photos: Photo[]; title: string; onclose: () => void } = $props();

  let step = $state(0);
  let playing = $state(true);
  let calm = $state(false);
  let root: HTMLDivElement | undefined = $state();

  function mixed(n: number) {
    const a = Array.from({ length: n }, (_, i) => i);
    for (let i = n - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; }
    return a;
  }
  const list = $derived(photos.filter((p) => !p.missing && !p.trashed));
  const order = $derived(like.shuffle ? mixed(list.length) : list.map((_, i) => i));
  const at = (n: number) => list[order[((n % list.length) + list.length) % list.length]];
  const photo = $derived(at(step));
  const address = (p: Photo) => `image/${p.id}?${stampOf(p.id)}`;

  /** Two layers: the next picture is loaded before it's shown, so nothing flashes. */
  let layers = $state<{ key: number; src: string; name: string }[]>([]);
  let key = 0;
  $effect(() => {
    const p = photo;
    if (!p) return;
    const im = new Image();
    let dropped = false;
    const show = () => { if (!dropped) layers = [...layers.slice(-1), { key: ++key, src: im.src, name: p.name }]; };
    im.onload = show;
    im.onerror = () => { if (!dropped && list.length > 1) go(1); };
    im.src = address(p);
    const ahead = new Image();
    ahead.src = address(at(step + 1));
    return () => { dropped = true; };
  });
  function go(by: number) { step += by; }
  $effect(() => {
    void layers; // the wait starts once a picture is on the screen
    if (!playing || list.length < 2) return;
    const timer = setTimeout(() => go(1), like.seconds * 1000);
    return () => clearTimeout(timer);
  });

  let rest: ReturnType<typeof setTimeout> | undefined;
  function wake() {
    calm = false;
    clearTimeout(rest);
    rest = setTimeout(() => (calm = true), 2600);
  }
  $effect(() => {
    app.viewing = true;
    wake();
    root?.focus();
    root?.requestFullscreen?.().catch(() => {}); // fills the window instead
    // Leaving full screen with Esc ends the show.
    let was = false;
    const left = () => { if (document.fullscreenElement) was = true; else if (was) onclose(); };
    document.addEventListener("fullscreenchange", left);
    return () => {
      app.viewing = false;
      clearTimeout(rest);
      document.removeEventListener("fullscreenchange", left);
      if (document.fullscreenElement) void document.exitFullscreen().catch(() => {});
    };
  });
  function onkeydown(e: KeyboardEvent) {
    const onButton = ["BUTTON", "SELECT"].includes((e.target as HTMLElement).tagName);
    if (e.key === "Escape") onclose();
    else if (e.key === "ArrowRight") go(1);
    else if (e.key === "ArrowLeft") go(-1);
    else if (e.key === " " && !onButton) playing = !playing;
    else { wake(); return; }
    wake();
    e.preventDefault();
    e.stopPropagation();
  }
</script>

<!-- svelte-ignore a11y_no_noninteractive_element_interactions, a11y_no_noninteractive_tabindex -->
<div class={["show", { calm: calm && playing }]} bind:this={root} role="region" aria-label={t("Slideshow")} tabindex="0" {onkeydown} onpointermove={wake} onpointerdown={wake}>
  {#each layers as l, i (l.key)}<img src={l.src} alt={l.name} class={{ last: i === layers.length - 1 && layers.length > 1 }} />{/each}
  <div class="bar">
    <p><b>{title}</b> {photo ? takenDate(photo.taken) : ""} <span>{t("{a} of {b}", { a: (((step % list.length) + list.length) % list.length) + 1, b: list.length })}</span></p>
    <button aria-label={t("Previous photo")} onclick={() => go(-1)}><Icon name="back" size={24} /></button>
    <button aria-label={playing ? t("Pause") : t("Play")} onclick={() => (playing = !playing)}><Icon name={playing ? "pause" : "play"} size={24} /></button>
    <button aria-label={t("Next photo")} onclick={() => go(1)}><Icon name="next" size={24} /></button>
    <label class="time"><span class="sr">{t("Time for each photo")}</span>
      <select bind:value={like.seconds}>{#each [3, 5, 8, 12] as s (s)}<option value={s}>{t("{n} seconds", { n: s })}</option>{/each}</select></label>
    <button class="word" aria-pressed={like.shuffle} onclick={() => { like.shuffle = !like.shuffle; step = 0; }}>{t("Mix")}</button>
    <button class="word" onclick={onclose}>{t("End")} <kbd>Esc</kbd></button>
  </div>
</div>

<style>
  .show { position: fixed; inset: 0; z-index: 60; overflow: hidden; background: #000; color: #fff; outline: none; }
  .calm { cursor: none; }
  img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; background: #000; }
  .last { animation: come 0.9s ease both; }
  @keyframes come { from { opacity: 0; } }
  .bar {
    position: absolute; left: 0; right: 0; bottom: 0; display: flex; flex-wrap: wrap; align-items: center; gap: var(--s2);
    padding: var(--s7) var(--s5) var(--s4); background: linear-gradient(transparent, rgba(0, 0, 0, 0.78)); transition: opacity 0.3s;
  }
  .calm .bar:not(:focus-within) { opacity: 0; }
  p { flex: 1 1 200px; margin: 0; } p b { margin-right: var(--s2); font-size: var(--t-lg); } p span { margin-left: var(--s2); opacity: 0.75; }
  button, select { min-height: 44px; min-width: 44px; padding: 0 10px; border: 0; border-radius: 8px; background: none; color: #fff; }
  button { display: inline-flex; align-items: center; justify-content: center; gap: var(--s2); }
  button:hover, select:hover { background: rgba(255, 255, 255, 0.18); }
  option { background: #18181a; color: #fff; }
  button[aria-pressed="true"] { background: #fff; color: #000; }
  :focus-visible { outline-color: #fff; }
  .show:focus-visible { outline: none; }
</style>
