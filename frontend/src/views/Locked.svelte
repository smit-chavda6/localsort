<script lang="ts">
  import PhotoSet from "./PhotoSet.svelte";
  import Head from "../components/Head.svelte";
  import Icon from "../components/Icon.svelte";
  import { api, plural } from "../lib/api";
  import { shell } from "../lib/shell.svelte";
  import { app } from "../lib/state.svelte";
  import type { Photo, Summary } from "../lib/types";

  const status = $derived(app.summary?.locked);
  let error = $state("");
  let busy = $state(false);
  /** Runs a form step and shows what went wrong next to it. */
  async function attempt(work: () => Promise<void>) {
    busy = true;
    error = "";
    try { await work(); } catch (e) { error = e instanceof Error ? e.message : String(e); } finally { busy = false; }
  }

  // ---- first-time setup
  let newPass = $state("");
  let again = $state("");
  let recovery = $state("");
  let saved = $state(false);
  const matches = () => { if (newPass !== again) throw new Error("The two passphrases don't match."); };
  const setUp = (e: SubmitEvent) => { e.preventDefault(); void attempt(async () => {
    matches();
    const r = await shell.post<{ recovery_key: string }>("lock-setup", { passphrase: newPass });
    newPass = again = "";
    recovery = r.recovery_key;
  }); };
  async function copyKey() {
    try { await navigator.clipboard.writeText(recovery); app.notify("Copied. Paste it somewhere safe, not on this computer"); }
    catch { app.notify("Couldn't copy. Write it down instead", { error: true }); }
  }
  async function doneWithKey() { recovery = ""; saved = false; await app.changed(); }

  // ---- opening
  let pass = $state("");
  let input: HTMLInputElement | undefined = $state();
  $effect(() => { if (status?.set_up && !status.open) input?.focus(); });
  const unlock = (e: SubmitEvent) => { e.preventDefault(); void attempt(async () => {
    try { await api("api/vault/unlock", { passphrase: pass }); } catch (err) { input?.select(); throw err; }
    pass = "";
    await app.changed();
  }); };
  async function lockNow() {
    try { await api("api/vault/lock", {}); app.notify("Locked"); await app.changed(); } catch (e) { app.fail(e); }
  }

  // ---- new passphrase, with the old one or the recovery key
  let changing = $state<"recovery" | "passphrase" | null>(null);
  let proof = $state("");
  const change = (e: SubmitEvent) => { e.preventDefault(); void attempt(async () => {
    matches();
    const r = await api<{ summary: Summary }>("api/vault/passphrase",
      { new: newPass, ...(changing === "recovery" ? { recovery_key: proof } : { passphrase: proof }) });
    cancel();
    app.notify("Passphrase changed. Your recovery key stays the same");
    await app.changed(r.summary);
  }); };
  function cancel() { changing = null; proof = newPass = again = error = ""; }

  const load = async (): Promise<Photo[]> => (await api<{ images: Photo[] }>("api/locked")).images;
</script>

{#snippet twoFields()}
  <label class="field">New passphrase
    <input class="text" type="password" bind:value={newPass} autocomplete="new-password" required minlength="8" /></label>
  <label class="field">Type it again
    <input class="text" type="password" bind:value={again} autocomplete="new-password" required /></label>
  <p class="error" role="alert">{error}</p>
{/snippet}

{#if recovery}
  <Head title="Your recovery key" lede="This is the only time it's shown." />
  <div class="panel">
    <p class="key">{recovery}</p>
    <p>If you forget your passphrase, only this key opens your locked photos. Write it down or keep it in a password
      manager, away from this computer. If you lose both, nobody can recover the photos.</p>
    <button class="btn quiet" onclick={copyKey}>Copy</button>
    <label class="check"><input type="checkbox" bind:checked={saved} /> <span>I've saved my recovery key</span></label>
    <button class="btn primary" disabled={!saved} onclick={doneWithKey}>Done</button>
  </div>
{:else if changing}
  <Head title={changing === "recovery" ? "Set a new passphrase" : "Change the passphrase"} />
  <form class="panel" onsubmit={change}>
    <label class="field">{changing === "recovery" ? "Recovery key" : "Current passphrase"}
      <input class="text" type={changing === "recovery" ? "text" : "password"} bind:value={proof} autocomplete="off" spellcheck="false" required /></label>
    {@render twoFields()}
    <div class="line">
      <button class="btn primary" disabled={busy}>{busy ? "Changing…" : "Change passphrase"}</button>
      <button type="button" class="btn quiet" onclick={cancel}>Cancel</button>
    </div>
  </form>
{:else if !status?.set_up}
  <Head title="Locked folder" lede="Encrypt passports, ID cards and anything else that's nobody's business. Names, dates and text are encrypted too." />
  {#if shell.on}
    <form class="panel" onsubmit={setUp}>
      <p>Choose a passphrase. A few unrelated words work well, like <i>velvet tractor ocean lamp</i>.</p>
      {@render twoFields()}
      <div><button class="btn primary" disabled={busy || !newPass}>{busy ? "Setting up…" : "Set up the locked folder"}</button></div>
    </form>
  {:else}
    <div class="panel"><p>Set it up once with <b>localsort lock-setup "{app.summary?.dest}"</b>. You'll choose a passphrase and get a recovery key.</p></div>
  {/if}
{:else if !status.open}
  <Head title="Locked folder" lede="{plural(status.count, 'encrypted photo')}." />
  <form class="panel" onsubmit={unlock}>
    <label class="field">Passphrase
      <input class="text" type="password" bind:this={input} bind:value={pass} autocomplete="current-password" required /></label>
    <p class="error" role="alert">{error}</p>
    <div class="line">
      <button class="btn primary" disabled={busy}>{busy ? "Opening…" : "Open"}</button>
      <button type="button" class="btn link" onclick={() => { error = ""; changing = "recovery"; }}>Forgot your passphrase?</button>
    </div>
  </form>
{:else}
  <PhotoSet title="Locked folder" mode="locked" {load}
            lede="Open. It locks itself after {status.auto_lock_minutes} minutes without use. Nothing decrypted is saved to disk.">
    {#snippet tools()}
      <div class="line tools">
        <button class="btn primary" onclick={lockNow}><Icon name="lock" size={18} /> Lock now</button>
        <button class="btn quiet" onclick={() => (changing = "passphrase")}>Change passphrase</button>
      </div>
    {/snippet}
    {#snippet empty()}<div class="empty"><p>Nothing is locked yet. Open any photo and choose Lock, or select several at once.</p></div>{/snippet}
  </PhotoSet>
{/if}

<style>
  .panel { display: flex; flex-direction: column; align-items: flex-start; gap: var(--s4); max-width: 520px; }
  .panel p { margin: 0; }
  .field { width: min(400px, 100%); }
  .field input { min-height: 44px; }
  .error:empty { display: none; }
  .line { display: flex; flex-wrap: wrap; align-items: center; gap: var(--s4); }
  .tools { gap: var(--s2); margin-bottom: var(--s5); }
  .key { align-self: stretch; padding: var(--s4); border-radius: 10px; background: #ffe27a; color: #14181b; font-size: var(--t-xl); font-weight: 700; word-break: break-all; user-select: all; }
</style>
