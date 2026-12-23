<script lang="ts">
  import { t } from "../lib/i18n.svelte";
  import { app } from "../lib/state.svelte";
</script>

<div class={["toast", { error: app.toast?.error }]} role="status" aria-live="polite" hidden={!app.toast}>
  {#if app.toast}
    <span>{app.toast.text}</span>
    {#if app.toast.undo}<button class="btn link" onclick={() => app.undo()}>{t("Undo")} <kbd>Z</kbd></button>{/if}
  {/if}
</div>

<style>
  .toast {
    position: fixed; left: 50%; bottom: var(--s5); translate: -50% 0; z-index: 40; max-width: min(620px, 92vw);
    display: flex; gap: var(--s4); align-items: center; padding: var(--s3) var(--s4); border-radius: 10px;
    background: var(--ink); color: var(--sheet); font-weight: 600; box-shadow: var(--shadow);
  }
  .toast[hidden] { display: none; }
  .toast.error { background: #8f1d16; color: #fff; }
</style>
