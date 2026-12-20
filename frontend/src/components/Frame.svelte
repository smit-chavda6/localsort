<script lang="ts">
  import Mark from "./Mark.svelte";
  import type { Snippet } from "svelte";

  // One photo in a contact sheet: the whole frame, contained (never cropped),
  // so what you see is what's in the file.
  let {
    src, name, sub = "", label, mark = null, current = false, cover = false, dim = false,
    onclick, extra,
  }: {
    src: string | null; name: string; sub?: string; label?: string;
    mark?: "keep" | "remove" | null; current?: boolean; cover?: boolean; dim?: boolean;
    onclick?: (e: MouseEvent) => void; extra?: Snippet;
  } = $props();
</script>

<button class={["frame", { dim }]} aria-current={current ? "true" : undefined}
        aria-label={label ?? name} {onclick}>
  <span class="well">
    {#if src}
      <img class={{ cover }} {src} alt="" loading="lazy" decoding="async" />
    {:else}
      <span class="missing">File missing</span>
    {/if}
    {#if mark}<Mark kind={mark} />{/if}
  </span>
  <span class="cap">
    <span class="name">{name}</span>
    {#if sub}<span class="sub">{sub}</span>{/if}
    {@render extra?.()}
  </span>
</button>

<style>
  .frame {
    position: relative; display: block; width: 100%; margin: 0; padding: 0; border: 0;
    background: var(--well); text-align: left; color: var(--paper);
  }
  .well { position: relative; display: block; aspect-ratio: 1; }
  img { display: block; width: 100%; height: 100%; object-fit: contain; }
  img.cover { object-fit: cover; }
  .dim img { opacity: 0.5; }
  .missing { display: grid; place-items: center; height: 100%; color: var(--dim); font-size: var(--t-sm); }
  .cap { display: block; padding: 6px var(--s2) var(--s2); font-size: var(--t-sm); line-height: 1.35; }
  .name, .sub { display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .sub { color: var(--dim); }
  .frame:hover { outline: 1px solid var(--dim); outline-offset: -1px; }
  .frame:focus-visible, .frame[aria-current="true"] { outline: 2px solid var(--amber); outline-offset: -2px; }
</style>
