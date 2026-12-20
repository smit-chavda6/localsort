<script lang="ts">
  import PhotoSet from "./PhotoSet.svelte";
  import Head from "../components/Head.svelte";
  import { api } from "../lib/api";
  import { app } from "../lib/state.svelte";
  import type { Photo } from "../lib/types";

  let pass = $state("");
  let error = $state("");
  let busy = $state(false);
  let input: HTMLInputElement | undefined = $state();
  const status = $derived(app.summary?.locked);

  $effect(() => { if (status && status.set_up && !status.open) input?.focus(); });

  async function unlock(e: SubmitEvent) {
    e.preventDefault();
    if (!pass) return;
    busy = true;
    error = "";
    try {
      await api("api/vault/unlock", { passphrase: pass });
      pass = "";
      await app.changed();
    } catch (err) {
      error = err instanceof Error ? err.message : String(err);
      input?.select();
    } finally { busy = false; }
  }
  async function lockNow() {
    await api("api/vault/lock", {});
    app.notify("Locked");
    await app.changed();
  }
  async function load(): Promise<Photo[]> {
    const r = await api<{ open: boolean; images: Photo[] }>("api/locked");
    return r.images;
  }
</script>

{#if !status?.set_up}
  <Head title="Locked folder" lede="Encrypt passports, ID cards and other private photos with a passphrase." />
  <div class="panel">
    <p>Set it up once in a terminal. You'll choose a passphrase and get a recovery key to keep somewhere safe:</p>
    <pre>localsort lock-setup "{app.summary?.dest}"</pre>
    <p class="muted">Then open a photo and choose Lock, or lock everything in Documents with <code>localsort lock --sensitive</code>.</p>
  </div>
{:else if !status.open}
  <Head title="Locked folder"
        lede={status.count === 1 ? "1 encrypted photo. Its name, date and text are encrypted too."
          : `${status.count} encrypted photos. Their names, dates and text are encrypted too.`} />
  <form class="panel unlock" onsubmit={unlock}>
    <label for="pass">Passphrase</label>
    <div class="line">
      <input id="pass" class="text" type="password" bind:this={input} bind:value={pass} autocomplete="current-password" />
      <button class="btn primary" disabled={busy}>{busy ? "Unlocking…" : "Unlock"}</button>
    </div>
    <p class="error" role="alert">{error}</p>
    <p class="muted small">Forgot it? Run <code>localsort lock-passphrase --recovery</code> with your recovery key.</p>
  </form>
{:else}
  {#key app.version}
    <PhotoSet title="Locked folder" mode="locked" {load}
              lede="Open. It locks again after {status.auto_lock_minutes} minutes without activity. Nothing decrypted is saved to disk.">
      {#snippet tools()}
        <div class="bar"><button class="btn" onclick={lockNow}>Lock now</button></div>
      {/snippet}
      {#snippet empty()}<p class="muted">No photos are locked yet.</p>{/snippet}
    </PhotoSet>
  {/key}
{/if}

<style>
  .panel { max-width: 560px; }
  .panel p { margin: 0 0 var(--s3); }
  .unlock label { display: block; margin-bottom: var(--s2); color: var(--dim); }
  .line { display: flex; gap: var(--s2); }
  .line input { flex: 1; height: 40px; }
  .error { color: var(--red-text); min-height: 1.4em; margin: var(--s2) 0; }
  .bar { display: flex; justify-content: flex-end; margin-bottom: var(--s3); }
  pre { padding: var(--s3); background: var(--well); border: 1px solid var(--line); border-radius: 6px;
        white-space: pre-wrap; word-break: break-all; font: inherit; }
  code { font: inherit; color: var(--paper); }
</style>
