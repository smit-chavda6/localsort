<script lang="ts">
  import Icon from "./Icon.svelte";
  import Rich from "./Rich.svelte";
  import Tab from "./Tab.svelte";
  import { label } from "../lib/actions";
  import { t } from "../lib/i18n.svelte";
  import { app } from "../lib/state.svelte";

  // Type a few letters, press Enter. A name that doesn't exist yet makes a new folder.
  let dlg: HTMLDialogElement;
  let input: HTMLInputElement | undefined = $state();
  let list: HTMLUListElement | undefined = $state();
  let q = $state("");
  let at = $state(0);

  $effect(() => {
    if (app.picking && !dlg.open) { q = ""; at = 0; dlg.showModal(); input?.focus(); }
  });
  const norm = (s: string) => s.toLowerCase().replace(/\s*[›>/]\s*/g, "/").trim();
  const all = $derived((app.summary?.categories ?? []).filter((c) => c !== app.picking?.current));
  const options = $derived.by(() => {
    const want = norm(q);
    const words = want.split(/[\s/]+/).filter(Boolean);
    if (!words.length) {
      const recent = app.recent.filter((r) => all.includes(r));
      return [...recent, ...all.filter((c) => !recent.includes(c))].map((name) => ({ name, fresh: false }));
    }
    const hits = all.filter((c) => words.every((w) => norm(c).includes(w)))
      .sort((a, b) => Number(!norm(a).split("/").at(-1)!.startsWith(words[0])) - Number(!norm(b).split("/").at(-1)!.startsWith(words[0])))
      .map((name) => ({ name, fresh: false }));
    const typed = q.trim().split(/\s*[›>/]\s*/).filter(Boolean).slice(0, 2).join("/");
    const exists = (app.summary?.categories ?? []).some((c) => norm(c) === want);
    return typed && !exists ? [...hits, { name: typed, fresh: true }] : hits;
  });
  $effect(() => { void q; at = 0; });
  $effect(() => { list?.children[at]?.scrollIntoView({ block: "nearest" }); });

  function answer(name: string | null) {
    app.picking?.answer(name);
    app.picking = null;
    if (dlg.open) dlg.close();
  }
  function onkeydown(e: KeyboardEvent) {
    if (e.key === "ArrowDown") at = Math.min(options.length - 1, at + 1);
    else if (e.key === "ArrowUp") at = Math.max(0, at - 1);
    else if (e.key === "Enter") { if (options[at]) answer(options[at].name); }
    else return;
    e.preventDefault();
  }
</script>

<dialog bind:this={dlg} onclose={() => answer(null)} aria-labelledby="pick-title">
  <h2 id="pick-title">{app.picking?.title}</h2>
  <div class="find">
    <Icon name="search" size={18} />
    <input class="text" bind:this={input} bind:value={q} {onkeydown} maxlength="121" autocomplete="off" spellcheck="false"
           aria-label={t("Find or name a folder")} placeholder={t("Find a folder, or type a new name")} />
  </div>
  <ul bind:this={list}>
    {#each options as o, i (o.name + o.fresh)}
      <li>
        <button class={{ at: i === at }} onclick={() => answer(o.name)} onpointermove={() => (at = i)}>
          <Tab folder={o.name} />
          {#if o.fresh}<span><Rich text={"Create **{folder}**"} params={{ folder: label(o.name) }} /></span>{:else}<span>{label(o.name)}</span>{/if}
          <span class="n">{o.fresh ? "" : app.summary?.counts[o.name]?.total || ""}</span>
        </button>
      </li>
    {/each}
  </ul>
  <div class="foot">
    <p class="muted small">{t("For a subfolder type both names: Travel/Road trips. Later sorts use your folders too.")}</p>
    <button class="btn quiet" onclick={() => answer(null)}>{t("Cancel")}</button>
  </div>
</dialog>

<style>
  dialog { width: min(500px, 94vw); padding: var(--s5); border: 0; border-radius: 14px; background: var(--sheet); color: var(--ink); box-shadow: var(--shadow); }
  dialog::backdrop { background: rgba(12, 16, 19, 0.5); }
  h2 { margin: 0 0 var(--s4); font-size: var(--t-xl); }
  .find { position: relative; }
  .find :global(svg) { position: absolute; left: 12px; top: 12px; color: var(--dim); }
  .find input { width: 100%; min-height: 44px; padding-left: 38px; }
  ul { height: min(380px, 46vh); margin: var(--s3) 0; padding: 0; overflow-y: auto; list-style: none; }
  li button { display: flex; align-items: center; gap: var(--s3); width: 100%; min-height: 38px; padding: 0 var(--s3); border: 0; border-radius: 8px; background: none; text-align: left; }
  li button.at { background: var(--press); }
  .n { margin-left: auto; color: var(--dim); font-size: var(--t-sm); }
  .foot { display: flex; align-items: center; justify-content: space-between; gap: var(--s4); }
  .foot p { margin: 0; }
</style>
