<script lang="ts">
  import Icon from "../components/Icon.svelte";
  import OnThisDay from "../components/OnThisDay.svelte";
  import Progress from "../components/Progress.svelte";
  import { api, bytes, plural, thumb } from "../lib/api";
  import { label } from "../lib/actions";
  import { colorOf } from "../lib/colors";
  import { t } from "../lib/i18n.svelte";
  import { shell } from "../lib/shell.svelte";
  import { app } from "../lib/state.svelte";
  import type { LibraryFolder, QuickGroups } from "../lib/types";

  // The whole library at a glance: one band of colour per folder, then the folders.
  let folders = $state<LibraryFolder[] | null>(null);
  $effect(() => {
    void app.version;
    void app.filling;
    api<{ folders: LibraryFolder[] }>("api/library").then((r) => (folders = steady(folders, r.folders))).catch((e) => app.fail(e));
    api<QuickGroups>("api/quick").then((r) => (quick = r)).catch(() => {});
  });
  /** Folders keep their place and pictures while you're here; new ones join at the end. */
  function steady(old: LibraryFolder[] | null, now: LibraryFolder[]): LibraryFolder[] {
    if (!old?.length) return now;
    const by = new Map(now.map((f) => [f.name, f]));
    const kept = old.flatMap((o) => {
      const f = by.get(o.name);
      by.delete(o.name);
      if (!f) return [];
      const same = o.covers.length === f.covers.length && o.total <= f.total;
      return [same ? { ...f, covers: o.covers } : f];
    });
    return [...kept, ...by.values()];
  }
  /** Look-alikes that can be confirmed a group at a time. */
  let quick = $state<QuickGroups | null>(null);
  const s = $derived(app.summary);
  const real = $derived(folders?.filter((f) => f.name !== s?.review_folder) ?? []);
  const unsure = $derived(folders?.find((f) => f.name === s?.review_folder));
  const total = $derived(folders?.reduce((n, f) => n + f.total, 0) ?? 0);
  let hover = $state<string | null>(null);

  const go = (name: string) => app.go({ kind: "folder", name });
  async function sort() {
    try { await shell.post("sort"); } catch (e) { app.fail(e); }
  }
</script>

<h1>{#if total}{t("{photos} in {folders}", { photos: plural(s?.total ?? total, "photo"), folders: plural(real.length, "folder") })}{:else}{folders ? t("Your library is empty") : " "}{/if}</h1>

{#if folders && total}
  <div class="band" role="group" aria-label={t("How your photos divide between folders")}>
    {#each folders as f (f.name)}
      <button style:--n={f.total} style:--c={colorOf(f.name)} class={{ faded: hover && hover !== f.name }}
              onclick={() => go(f.name)} onpointerenter={() => (hover = f.name)} onpointerleave={() => (hover = null)}
              title="{label(f.name)}, {plural(f.total, 'photo')}" aria-label="{label(f.name)}, {plural(f.total, 'photo')}">
        <span class="fit"><i></i><span>{label(f.name)}</span></span>
      </button>
    {/each}
  </div>
{/if}

{#if shell.busy && shell.job}
  <section class="now"><Progress job={shell.job} /></section>
{/if}

{#if s && total}
  <ul class="todo">
    {#if s.unreviewed}
      <li>
        {#if quick?.total}
          <button class="btn primary big" onclick={() => app.go({ kind: "quick" })}><Icon name="quick" /> {t("Quick check")}</button>
          <button class="btn quiet big" onclick={() => app.go({ kind: "todo" })}>{t("One by one")}</button>
          <span>{t("{photos} to check, {n} of them in {groups} of look-alikes.", { photos: plural(s.unreviewed, "photo"), n: quick.photos, groups: plural(quick.total, "group") })}</span>
        {:else}
          <button class="btn primary big" onclick={() => app.go({ kind: "todo" })}>{t("Check {photos}", { photos: plural(s.unreviewed, "photo") })}</button>
          <span>{t("LocalSort learns from every one you correct.")}</span>
        {/if}
      </li>
    {/if}
    {#if s.duplicates.groups}
      <li><button class="btn quiet" onclick={() => app.go({ kind: "duplicates" })}><Icon name="copies" size={18} />
        {t("{sets} of duplicates", { sets: plural(s.duplicates.groups, "set") })}{s.duplicates.reclaimable ? `, ${t("{size} to free", { size: bytes(s.duplicates.reclaimable) })}` : ""}</button></li>
    {/if}
    {#if s.best_shots}
      <li><button class="btn quiet" onclick={() => app.go({ kind: "best" })}><Icon name="best" size={18} /> {t("Pick the best of {moments}", { moments: plural(s.best_shots, "moment") })}</button></li>
    {/if}
    {#if s.blurry}
      <li><button class="btn quiet" onclick={() => app.go({ kind: "blurry" })}><Icon name="blur" size={18} /> {t("{n} blurry", { n: s.blurry })}</button></li>
    {/if}
  </ul>
{/if}

{#if folders && !total && !shell.busy}
  <div class="empty">
    <p>{t("Add photos to the folder you chose, or sort another folder with “Add photos”.")}</p>
    {#if shell.on}<button class="btn primary" onclick={sort}>{t("Check my photo folders")}</button>{/if}
  </div>
{/if}

{#if total && (shell.state?.settings.on_this_day ?? true)}<OnThisDay />{/if}

<div class="folders">
  {#each real as f (f.name)}
    <article style:--c={colorOf(f.name)} class={{ faded: hover && hover !== f.name }}>
      <button class="open" onclick={() => go(f.name)} aria-label="{f.name}, {plural(f.total, 'photo')}">
        <span class="tab">{f.name}</span>
        <span class={["body", `n${f.covers.length}`]}>
          {#each f.covers as id, i (id)}<img src={thumb(id, i ? 200 : 330)} alt="" loading="lazy" />{/each}
          {#if !f.covers.length}<span class="hidden">{["Documents", "Screenshots"].includes(f.name) ? t("Kept off this screen for privacy") : ""}</span>{/if}
        </span>
      </button>
      <p class="under"><b>{f.total}</b>
        {#each f.subs.slice(0, 3) as x (x.name)}<button onclick={() => go(`${f.name}/${x.name}`)}>{x.name}</button>{/each}
        {#if f.subs.length > 3}<span>+{f.subs.length - 3}</span>{/if}
      </p>
    </article>
  {/each}
  {#if unsure}
    <article style:--c={colorOf(unsure.name)} class={{ faded: hover && hover !== unsure.name }}>
      <button class="open" onclick={() => go(unsure.name)}>
        <span class="tab">{t("Unsure")}</span>
        <span class="body n0"><span class="hidden">{t("{photos} LocalSort couldn't place. You choose where they go.", { photos: plural(unsure.total, "photo") })}</span></span>
      </button>
      <p class="under"><b>{unsure.total}</b></p>
    </article>
  {/if}
</div>

<style>
  h1 { margin: 0 0 var(--s4); font-size: var(--t-xxl); min-height: 1.12em; }
  .band { display: flex; gap: 3px; height: 52px; border-radius: 10px; overflow: hidden; }
  .band button { flex: var(--n) 1 0; min-width: 7px; padding: 0 10px; border: 0; background: var(--c); color: #fff; text-align: left;
                 font-weight: 600; overflow: hidden; white-space: nowrap; transition: opacity 0.15s; }
  /* A name that doesn't fit wraps below the visible line, so it's never cut in half. */
  .fit { display: flex; flex-wrap: wrap; height: 52px; overflow: hidden; line-height: 52px; }
  .fit i { width: 0; height: 52px; }
  .band button:focus-visible { outline: 3px solid #fff; outline-offset: -5px; }
  .band .faded { opacity: 0.35; }
  .now { margin-top: var(--s5); padding: var(--s4) var(--s5) var(--s3); border-radius: 12px; background: var(--sunk); }
  .todo { display: flex; flex-wrap: wrap; align-items: center; gap: var(--s2) var(--s3); margin: var(--s4) 0 0; padding: 0; list-style: none; }
  .todo li:first-child:has(.big) { display: flex; align-items: center; gap: var(--s3); margin-right: auto; color: var(--dim); }
  .big { min-height: 46px; padding: 0 var(--s5); font-size: var(--t-lg); }

  .folders { display: grid; grid-template-columns: repeat(auto-fill, minmax(290px, 1fr)); gap: var(--s5) var(--s5); margin-top: var(--s6); }
  article { min-width: 0; transition: opacity 0.15s; }
  article.faded { opacity: 0.4; }
  /* An index tab on a folder: the shape carries the name and the colour. */
  .open { display: block; width: 100%; padding: 0; border: 0; background: none; text-align: left; }
  .tab { display: inline-block; position: relative; min-width: 96px; max-width: 80%; padding: 6px 14px 5px; border-radius: 9px 9px 0 0;
         background: var(--c); color: #fff; font-size: var(--t-lg); font-weight: 700; vertical-align: bottom;
         overflow: hidden; text-overflow: ellipsis; white-space: nowrap; transition: padding-bottom 0.14s, margin-top 0.14s; }
  .open:hover .tab { padding-bottom: 10px; margin-top: -5px; }
  .body { display: grid; gap: 4px; aspect-ratio: 16 / 10; padding: 6px; border-radius: 0 9px 9px 9px; background: var(--c); overflow: hidden; }
  .n3 { grid-template: 1fr 1fr / 2fr 1fr; } .n2 { grid-template: 1fr / 1.6fr 1fr; }
  .n3 img:first-child { grid-row: 1 / 3; }
  img { width: 100%; height: 100%; min-width: 0; min-height: 0; object-fit: cover; display: block; border-radius: 4px; background: rgba(255, 255, 255, 0.2); }
  .hidden { place-self: center; max-width: 26ch; color: #fff; text-align: center; }
  .open:focus-visible { outline-offset: 4px; border-radius: 9px; }
  .under { display: flex; flex-wrap: wrap; align-items: baseline; gap: 2px var(--s3); margin: var(--s2) 2px 0; color: var(--dim); }
  .under b { color: var(--ink); }
  .under button { padding: 0; border: 0; background: none; color: var(--dim); }
  .under button:hover { color: var(--ink); text-decoration: underline; text-underline-offset: 3px; }
</style>
