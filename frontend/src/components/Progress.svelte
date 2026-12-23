<script lang="ts">
  import Tab from "./Tab.svelte";
  import { label } from "../lib/actions";
  import { colorOf } from "../lib/colors";
  import { shell, type Job } from "../lib/shell.svelte";
  import { app } from "../lib/state.svelte";

  let { job, compact = false }: { job: Job; compact?: boolean } = $props();

  const mb = (n: number) => `${Math.round(n / 1e6)} MB`;
  const fraction = $derived(job.total > 0 ? Math.min(1, job.done / job.total) : null);
  const count = $derived(!job.total ? "" : job.unit === "bytes" ? `${mb(job.done)} of ${mb(job.total)}` : `${job.done} of ${job.total}`);
  async function stop() {
    try { await shell.post("stop"); } catch (e) { app.fail(e); }
  }
</script>

<div class={["progress", { compact }]} role="status">
  <div class="top">
    <span>{job.stopping ? "Stopping…" : job.step || job.title}</span><span class="count">{count}</span>
  </div>
  <div class="track" aria-hidden="true">
    {#if fraction === null}<span class="sweep"></span>
    {:else}<span class="fill" style:width="{fraction * 100}%" style:background={job.folder ? colorOf(job.folder) : null}></span>{/if}
  </div>
  {#if !compact}
    <div class="under">
      <p>{#if job.detail}{job.detail}{#if job.folder}{" "}went to <Tab folder={job.folder} size={15} /> <b>{label(job.folder)}</b>{/if}{/if}</p>
      {#if ["sort", "faces", "text", "refile", "ai"].includes(job.kind) && job.unit !== "bytes"}
        <button class="btn quiet" onclick={stop} disabled={job.stopping}>Stop</button>
      {/if}
    </div>
  {/if}
</div>

<style>
  .top { display: flex; justify-content: space-between; gap: var(--s3); font-weight: 700; font-size: var(--t-lg); }
  .count { color: var(--dim); font-weight: 400; white-space: nowrap; font-variant-numeric: tabular-nums; }
  .track { position: relative; height: 10px; margin-top: var(--s2); border-radius: 5px; background: var(--press); overflow: hidden; }
  .fill { display: block; height: 100%; background: var(--ink); transition: width 0.3s, background 0.3s; }
  .sweep { position: absolute; inset: 0 auto 0 0; width: 30%; background: var(--ink); border-radius: 5px; animation: sweep 1.4s ease-in-out infinite; }
  @keyframes sweep { from { left: -30%; } to { left: 100%; } }
  .under { display: flex; align-items: center; justify-content: space-between; gap: var(--s4); min-height: 40px; margin-top: var(--s2); }
  .under p { flex: 1; min-width: 0; margin: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--dim); }
  .under p :global(svg) { vertical-align: -2px; }
  .compact { width: 210px; }
  .compact .top { font-size: var(--t-sm); }
  .compact .track { height: 6px; margin-top: 4px; }
</style>
