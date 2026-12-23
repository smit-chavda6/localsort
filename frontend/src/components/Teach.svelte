<script lang="ts">
  import Tab from "./Tab.svelte";
  import { label } from "../lib/actions";
  import { plural } from "../lib/api";
  import { mark, t } from "../lib/i18n.svelte";
  import { shell, type OldFolder } from "../lib/shell.svelte";
  import { app } from "../lib/state.svelte";

  // What LocalSort saw in folders you sorted yourself, and what to learn from each.
  let dlg: HTMLDialogElement;
  const SKIP = "\u0000skip";
  let to = $state<Record<string, string>>({});
  let busy = $state(false);
  let again = $state(true);
  const list = $derived<OldFolder[]>(app.teaching?.folders ?? []);
  $effect(() => {
    if (!app.teaching || dlg.open) return;
    to = Object.fromEntries(app.teaching.folders.map((f) => [f.name, f.to ?? SKIP]));
    again = true;
    dlg.showModal();
  });
  const WHY: Record<OldFolder["why"], string> = {
    name: mark("LocalSort has a folder with this name."),
    looks: mark("LocalSort would put most of these there."),
    yours: mark("One kind of photo, and LocalSort has no folder for it."),
    mixed: mark("Many different kinds of photos, so there's nothing to learn from it."),
    occasion: mark("One event or year. New photos wouldn't belong in it."),
    few: mark("Too few photos to learn from."),
  };
  const known = $derived((app.summary?.categories ?? []).filter((c) => c !== app.summary?.review_folder));
  /** Its own name, if that isn't a folder yet. */
  const own = (f: OldFolder) => {
    const name = f.name.trim();
    return known.some((k) => k.toLowerCase() === name.toLowerCase()) ? null : name;
  };
  const chosen = $derived(Object.entries(to).filter(([, v]) => v !== SKIP));
  async function save(e: SubmitEvent) {
    e.preventDefault();
    busy = true;
    try {
      const r = await shell.post<{ photos: number; folders: number }>("learn", { choices: Object.fromEntries(chosen) });
      dlg.close();
      app.notify(t("Learned {folders} from {photos}", { folders: plural(r.folders, "folder"), photos: plural(r.photos, "photo") }));
      await app.changed();
      if (again) await shell.post("refile");
    } catch (err) { app.fail(err); }
    busy = false;
  }
</script>

<dialog bind:this={dlg} onclose={() => (app.teaching = null)} aria-labelledby="teach-title">
  <form onsubmit={save}>
    <h2 id="teach-title">{t("What should LocalSort learn?")}</h2>
    <p class="muted">{t("New photos that clearly look like the ones in your folder go where you choose here. Nothing in your old folders is moved, copied or changed.")}</p>
    <ul>
      {#each list as f (f.name)}
        <li class={{ off: to[f.name] === SKIP }}>
          <div><b>{f.name}</b> <span class="muted">{plural(f.photos, "photo")}</span><p>{t(WHY[f.why])}</p></div>
          <span class="goes">
            {#if to[f.name] !== SKIP}<Tab folder={to[f.name] ?? ""} size={18} />{/if}
            <select class="select" aria-label={t("Photos like the ones in {folder} go to", { folder: f.name })} disabled={f.why === "few"} bind:value={to[f.name]}>
              <option value={SKIP}>{t("Don't learn")}</option>
              {#if own(f)}<option value={own(f)}>{t("New folder: {name}", { name: own(f)! })}</option>{/if}
              {#if f.to && f.to !== own(f) && !known.includes(f.to)}<option value={f.to}>{label(f.to)}</option>{/if}
              {#each known as k (k)}<option value={k}>{label(k)}</option>{/each}
            </select>
          </span>
        </li>
      {:else}<li><p>{t("No photos found in this folder.")}</p></li>{/each}
    </ul>
    <label class="check"><input type="checkbox" bind:checked={again} /> {t("Then sort the photos I haven't checked again")}</label>
    <div class="row">
      <button type="button" class="btn quiet" onclick={() => dlg.close()}>{t("Cancel")}</button>
      <button class="btn primary" disabled={busy || !chosen.length}>{chosen.length ? t("Learn {folders}", { folders: plural(chosen.length, "folder") }) : t("Learn")}</button>
    </div>
  </form>
</dialog>

<style>
  dialog { width: min(760px, 95vw); padding: var(--s5); border: 0; border-radius: 14px; background: var(--sheet); color: var(--ink); box-shadow: var(--shadow); }
  dialog::backdrop { background: rgba(12, 16, 19, 0.5); }
  h2 { margin: 0 0 var(--s2); font-size: var(--t-xl); }
  p { margin: 0 0 var(--s3); }
  ul { max-height: 50vh; margin: 0 0 var(--s3); padding: 0; overflow-y: auto; list-style: none; border-block: 1px solid var(--line); }
  li { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 270px); align-items: center; gap: var(--s3); padding: var(--s3) var(--s2) var(--s3) 0; }
  li + li { border-top: 1px solid var(--line); }
  li p { margin: 2px 0 0; color: var(--dim); font-size: var(--t-sm); }
  li b { overflow-wrap: anywhere; }
  .off b { font-weight: 400; }
  .goes { display: flex; align-items: center; justify-content: flex-end; gap: var(--s2); min-width: 0; }
  select { width: 235px; min-width: 0; }
  .row { display: flex; justify-content: flex-end; gap: var(--s2); margin-top: var(--s4); }
  @media (max-width: 620px) { li { grid-template-columns: 1fr; } .goes { justify-content: flex-start; } }
</style>
