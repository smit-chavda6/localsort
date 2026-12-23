<script lang="ts">
  import { t } from "../lib/i18n.svelte";
  import { monthName } from "../lib/moments";
  import type { Moment } from "../lib/moments";

  // Bars for how many photos each month (or year) has. Drag across them to pick a stretch of time.
  let { photos, range = $bindable(null) }: { photos: Moment[]; range?: [string, string] | null } = $props();

  const index = (key: string) => Number(key.slice(0, 4)) * 12 + Number(key.slice(5, 7)) - 1;
  const key = (i: number) => `${Math.floor(i / 12)}-${String((i % 12) + 1).padStart(2, "0")}`;
  const bars = $derived.by(() => {
    const n = new Map<number, number>();
    let a = Infinity;
    let b = -Infinity;
    for (const p of photos) {
      if (!p.at) continue;
      const i = index(p.at);
      n.set(i, (n.get(i) ?? 0) + 1);
      a = Math.min(a, i);
      b = Math.max(b, i);
    }
    if (a > b) return [];
    a -= a % 12;
    b += 11 - (b % 12);
    const step = b - a > 240 ? 12 : 1;
    const out: { from: number; to: number; n: number }[] = [];
    for (let i = a; i <= b; i += step) {
      let sum = 0;
      for (let j = i; j < i + step; j++) sum += n.get(j) ?? 0;
      out.push({ from: i, to: i + step - 1, n: sum });
    }
    return out;
  });
  const top = $derived(Math.max(1, ...bars.map((b) => b.n)));
  const years = $derived.by(() => {
    const list = [...new Set(bars.map((b) => Math.floor(b.from / 12)))];
    const every = Math.ceil(list.length / 14);
    return list.map((y, i) => ({ y, shown: i % every === 0 }));
  });
  const on = (b: { from: number; to: number }) => !range || (b.from <= index(range[1]) && b.to >= index(range[0]));
  const year = (y: number): [string, string] => [`${y}-01`, `${y}-12`];
  const isYear = (y: number) => range?.[0] === `${y}-01` && range[1] === `${y}-12`;

  let strip: HTMLDivElement | undefined = $state();
  let anchor = -1;
  function at(e: PointerEvent) {
    const r = strip!.getBoundingClientRect();
    return Math.max(0, Math.min(bars.length - 1, Math.floor(((e.clientX - r.left) / r.width) * bars.length)));
  }
  function stretch(i: number) {
    range = [key(bars[Math.min(anchor, i)].from), key(bars[Math.max(anchor, i)].to)];
  }
  function down(e: PointerEvent) {
    if (e.button) return;
    strip!.setPointerCapture(e.pointerId);
    anchor = at(e);
    stretch(anchor);
  }
  const said = $derived(!range ? "" : range[0] === range[1] ? monthName(range[0])
    : range[0].slice(5) === "01" && range[1].slice(5) === "12"
      ? (range[0].slice(0, 4) === range[1].slice(0, 4) ? range[0].slice(0, 4) : t("{a} to {b}", { a: range[0].slice(0, 4), b: range[1].slice(0, 4) }))
      : t("{a} to {b}", { a: monthName(range[0]), b: monthName(range[1]) }));
</script>

{#if bars.length}
  <div class="time">
    <div class="said" aria-live="polite">
      {#if range}<b>{said}</b><button class="btn link" onclick={() => (range = null)}>{t("Show all dates")}</button>
      {:else}<span class="muted">{t("Drag across the bars to see one stretch of time")}</span>{/if}
    </div>
    <div class="bars" bind:this={strip} role="presentation" onpointerdown={down}
         onpointermove={(e) => { if (anchor >= 0) stretch(at(e)); }} onpointerup={() => (anchor = -1)} onpointercancel={() => (anchor = -1)}>
      {#each bars as b (b.from)}
        <i class={{ off: !on(b), none: !b.n }} style:height="{b.n ? 8 + 92 * Math.sqrt(b.n / top) : 0}%"
           title="{b.from === b.to ? monthName(key(b.from)) : Math.floor(b.from / 12)}: {b.n}"></i>
      {/each}
    </div>
    <div class="years">
      {#each years as { y, shown } (y)}
        {#if shown}<button aria-pressed={isYear(y)} onclick={() => (range = isYear(y) ? null : year(y))}>{y}</button>{:else}<span></span>{/if}
      {/each}
    </div>
  </div>
{/if}

<style>
  .time { padding: var(--s2) var(--s4) var(--s2); user-select: none; }
  .said { display: flex; gap: var(--s3); min-height: 24px; font-size: var(--t-sm); }
  .said .btn { font-size: inherit; }
  .bars { display: flex; align-items: flex-end; gap: 1px; height: 48px; touch-action: none; cursor: ew-resize; border-bottom: 1px solid var(--line); }
  i { flex: 1 1 0; min-width: 0; border-radius: 2px 2px 0 0; background: var(--ink); }
  i.off { background: var(--line); }
  .years { display: flex; }
  .years > * { flex: 1 1 0; min-width: 0; }
  .years button { padding: 4px 0; border: 0; border-radius: 0 0 6px 6px; background: none; color: var(--dim); font-size: var(--t-sm); text-align: left; overflow: visible; white-space: nowrap; }
  .years button:hover { color: var(--ink); text-decoration: underline; text-underline-offset: 3px; }
  .years button[aria-pressed="true"] { color: var(--ink); font-weight: 700; }
</style>
