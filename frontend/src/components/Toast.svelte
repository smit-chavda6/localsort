<script lang="ts">
  import { app } from "../lib/state.svelte";
</script>

<div class={["toast", { error: app.toast?.error }]} role="status" aria-live="polite" hidden={!app.toast}>
  {#if app.toast}
    <span>{app.toast.text}</span>
    {#if app.toast.undo}<button class="btn link" onclick={() => app.undo()}>Undo <kbd>Z</kbd></button>{/if}
  {/if}
</div>

<style>
  .toast {
    position: fixed; left: var(--s5); bottom: var(--s5); z-index: 30; max-width: min(560px, 90vw);
    display: flex; gap: var(--s4); align-items: center; padding: var(--s3) var(--s4);
    background: var(--paper); color: #202122; border-radius: 8px; font-weight: 500;
    box-shadow: 0 6px 24px rgba(0, 0, 0, 0.35);
  }
  .toast[hidden] { display: none; }
  .toast.error { background: #ffd9d1; }
  .toast .btn.link { color: #6b4300; font-weight: 650; }
  .toast kbd { background: #e2e0da; border-color: #c9c6be; color: #202122; }
</style>
