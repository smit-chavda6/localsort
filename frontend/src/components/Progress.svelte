<script lang="ts">
  import type { Job } from "../lib/shell.svelte";

  let { job, compact = false }: { job: Job; compact?: boolean } = $props();

  const mb = (n: number) => `${Math.round(n / 1e6)} MB`;
  const fraction = $derived(job.total > 0 ? Math.min(1, job.done / job.total) : null);
  const count = $derived.by(() => {
    if (job.unit === "bytes") return job.total ? `${mb(job.done)} of ${mb(job.total)}` : "";
    return job.total ? `${job.done} of ${job.total}` : "";
  });
</script>

<div class={["progress", { compact }]} role="status" aria-live="polite">
  <div class="top">
    <span class="step">{job.step || job.title}</span>
    <span class="count">{count}</span>
  </div>
  <div class="track" aria-hidden="true">
    {#if fraction === null}<span class="sweep"></span>{:else}<span class="fill" style:width="{fraction * 100}%"></span>{/if}
  </div>
  {#if !compact && job.detail}<p class="detail">{job.detail}</p>{/if}
</div>

<style>
  .progress { min-width: 0; }
  .top { display: flex; justify-content: space-between; gap: var(--s3); font-weight: 600; }
  .count { color: var(--dim); font-weight: 400; white-space: nowrap; }
  .track { position: relative; height: 6px; margin-top: var(--s2); border-radius: 3px; background: var(--well);
           overflow: hidden; }
  .fill { display: block; height: 100%; background: var(--amber); transition: width 0.3s; }
  .sweep { position: absolute; inset: 0 auto 0 0; width: 30%; background: var(--amber); border-radius: 3px;
           animation: sweep 1.4s ease-in-out infinite; }
  @keyframes sweep { from { left: -30%; } to { left: 100%; } }
  @media (prefers-reduced-motion: reduce) { .sweep { animation: none; width: 100%; opacity: 0.5; } }
  .detail { margin: var(--s2) 0 0; color: var(--dim); font-size: var(--t-sm);
            overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .compact { width: 220px; font-size: var(--t-sm); }
  .compact .track { height: 4px; margin-top: 4px; }
</style>
