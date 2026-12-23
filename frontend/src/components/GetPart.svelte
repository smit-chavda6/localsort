<script lang="ts">
  import Icon from "./Icon.svelte";
  import Progress from "./Progress.svelte";
  import { t } from "../lib/i18n.svelte";
  import { shell } from "../lib/shell.svelte";
  import { app } from "../lib/state.svelte";

  // A part of LocalSort that isn't in the installer, because not everyone uses it.
  let { part }: { part: "faces" | "ai" } = $props();
  const mb = $derived(part === "faces" ? 39 : 181);
  const mine = $derived(shell.busy && shell.job?.kind === "download"
    && shell.job.title === (part === "faces" ? "Downloading face grouping" : "Downloading the AI-picture check"));
  async function get() {
    try { await shell.post("download", { part }); } catch (e) { app.fail(e); }
  }
</script>

<div class="get">
  {#if mine && shell.job}
    <Progress job={shell.job} />
  {:else}
    <button class="btn primary" disabled={shell.busy} onclick={get}>
      <Icon name="zip" size={18} /> {part === "faces" ? t("Download face grouping ({n} MB)", { n: mb }) : t("Download the AI-picture check ({n} MB)", { n: mb })}</button>
    <p class="muted small">{t("It's fetched once from huggingface.co, only when you press this. Nothing about you or your photos is sent, and afterwards it works offline.")}</p>
  {/if}
</div>

<style>
  .get { max-width: 60ch; }
  p { margin: var(--s2) 0 0; }
</style>
