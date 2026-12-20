<script lang="ts">
  // A grease-pencil mark: a loose hand-drawn circle (keep) or cross (remove).
  let { kind, draw = false, size = "frame" }:
    { kind: "keep" | "remove"; draw?: boolean; size?: "frame" | "stage" | "strip" } = $props();
</script>

<svg class={["mark", kind, size, { draw }]} viewBox="0 0 100 100" aria-hidden="true" focusable="false">
  {#if kind === "keep"}
    <path d="M58 9C30 5 9 24 10 50c1 25 21 42 44 41 24-1 38-20 37-42C90 27 74 11 50 12 37 13 28 18 22 26" />
  {:else}
    <path d="M18 16C38 38 62 62 84 86M82 14C60 36 38 62 16 86" />
  {/if}
</svg>

<style>
  .mark { position: absolute; pointer-events: none; fill: none; stroke-linecap: round; stroke-linejoin: round; }
  .keep { stroke: var(--amber); }
  .remove { stroke: var(--red); }
  .frame { inset: 12%; width: 76%; height: 76%; stroke-width: 4.5; }
  .strip { inset: 8%; width: 84%; height: 84%; stroke-width: 8; }
  .stage { left: 50%; top: 50%; width: min(44%, 420px); aspect-ratio: 1; height: auto; translate: -50% -50%; stroke-width: 3.2; }
  .draw path { stroke-dasharray: 320; stroke-dashoffset: 320; animation: draw 0.36s ease-out forwards; }
  @keyframes draw { to { stroke-dashoffset: 0; } }
</style>
