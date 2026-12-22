<script lang="ts">
  import { colorOf } from "../lib/colors";
  // A little folder in its own colour.
  let { folder, size = 18 }: { folder: string; size?: number } = $props();
</script>

<svg width={size} height={size} viewBox="0 0 18 18" aria-hidden="true" focusable="false" style:color={colorOf(folder)}>
  <path d="M1 4.200C1 3.500 1.500 3 2.200 3h4.300c.4 0 .7.100.9.400L8.800 5h7c.7 0 1.200.5 1.200 1.200v7.600c0 .7-.5 1.200-1.200 1.200H2.200C1.500 15 1 14.500 1 13.800Z" />
</svg>

<style>
  svg { flex: none; fill: currentColor; }
</style>
