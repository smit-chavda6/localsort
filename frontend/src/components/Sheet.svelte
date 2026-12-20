<script lang="ts">
  import type { Snippet } from "svelte";

  // A contact sheet: frames packed edge to edge. Arrow keys move between them.
  let { children, min = 176 }: { children: Snippet; min?: number } = $props();
  let grid: HTMLDivElement;

  // Arrow keys move focus between the frames (each frame is a button).
  $effect(() => {
    grid.addEventListener("keydown", onkeydown);
    return () => grid.removeEventListener("keydown", onkeydown);
  });

  function onkeydown(e: KeyboardEvent) {
    const frames = [...grid.querySelectorAll<HTMLElement>(":scope > * > .frame, :scope > .frame")];
    const i = frames.indexOf(document.activeElement as HTMLElement);
    if (i < 0) return;
    const cols = getComputedStyle(grid).gridTemplateColumns.split(" ").length;
    const step = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: cols, ArrowUp: -cols }[e.key];
    if (step === undefined) return;
    e.preventDefault();
    frames[Math.max(0, Math.min(frames.length - 1, i + step))]?.focus();
  }
</script>

<div class={["sheet", { small: min < 160 }]} bind:this={grid} role="list">
  {@render children()}
</div>

<style>
  .sheet { display: grid; grid-template-columns: repeat(auto-fill, minmax(176px, 1fr)); gap: 3px; }
  .sheet.small { grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); }
  @media (max-width: 720px) { .sheet { grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); } }
</style>
