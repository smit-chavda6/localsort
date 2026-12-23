<script module lang="ts">
  const PATHS = {
    home: "M3 10.5 12 3.5l9 7V20a.5.5 0 0 1-.5.5h-5.500V14h-6v6.500H3.500A.5.5 0 0 1 3 20Z",
    check: "M4 12.500l5.500 5.500L20 6.500",
    quick: "M2.500 12.500l4.500 4.500L16 7M11.500 16.500l.8.700L21.500 7",
    photos: "M3.500 5.500h17v13h-17ZM3.500 16l5-5 4 4 3-2.500 5 4M15.500 9.500h.01",
    map: "M9 4.500 3.500 6.800v13L9 17.500l6 2.300 5.500-2.300v-13L15 6.800ZM9 4.500v13M15 6.800v13",
    timeline: "M4 5.500h16v15H4ZM4 10h16M8.500 3v4M15.500 3v4M8 14h2M14 14h2M8 17h2",
    copies: "M8.500 8.500h12v12h-12ZM15.500 5V3.500h-12v12H5",
    blur: "M12 3.500c4 4.500 6 7.500 6 10.300a6 6 0 0 1-12 0C6 11 8 8 12 3.500Z",
    trash: "M4.500 6.500h15M9.500 6.500v-3h5v3M6.500 6.500l1 14h9l1-14M10.500 10.500v6M13.500 10.500v6",
    people: "M9 11.500a3.500 3.500 0 1 0 0-7 3.500 3.500 0 0 0 0 7ZM2.500 20c.3-3.700 3-6 6.500-6s6.200 2.300 6.500 6M15.500 4.800a3.500 3.500 0 0 1 0 6.400M18 14.500c2 .8 3.300 2.700 3.500 5.500",
    lock: "M5.500 10.500h13v10h-13ZM8.500 10.500V8a3.500 3.500 0 0 1 7 0v2.500",
    settings: "M4 7.500h9M17.500 7.500H20M4 16.500h2.500M11 16.500h9M15.300 10a2.500 2.500 0 1 0 0-5 2.500 2.500 0 0 0 0 5ZM8.700 19a2.500 2.500 0 1 0 0-5 2.500 2.500 0 0 0 0 5Z",
    search: "M10.500 17.500a7 7 0 1 0 0-14 7 7 0 0 0 0 14ZM15.700 15.700l5 5",
    plus: "M12 4.500v15M4.500 12h15", minus: "M4.500 12h15",
    close: "M5.500 5.500l13 13M18.500 5.500l-13 13",
    back: "M14.500 5l-7 7 7 7", next: "M9.500 5l7 7-7 7", down: "M5.500 9l6.500 6.500L18.500 9",
    full: "M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5",
    zip: "M5 3.500h9l5 5v12H5ZM14 3.500v5h5M12 11v6M9.500 14.500 12 17l2.500-2.500",
    text: "M5 6.500V4.500h14v2M12 4.500v15M9.500 19.500h5",
    folder: "M3 5.500h6.500l2 2.500H21v11.500H3Z",
    offline: "M12 3l7.500 3v5.500c0 4.500-3 7.700-7.500 9.500-4.500-1.800-7.500-5-7.500-9.500V6ZM8.500 12l2.500 2.500 4.500-5",
  };
  export type IconName = keyof typeof PATHS;
</script>

<script lang="ts">
  let { name, size = 20 }: { name: IconName; size?: number } = $props();
</script>

<svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d={PATHS[name]} /></svg>

<style>
  svg { flex: none; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }
</style>
