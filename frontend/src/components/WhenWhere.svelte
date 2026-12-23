<script lang="ts">
  import Icon from "./Icon.svelte";
  import { api, plural } from "../lib/api";
  import { mark, t } from "../lib/i18n.svelte";
  import { placeName } from "../lib/moments";
  import { app } from "../lib/state.svelte";
  import type { Photo, Place } from "../lib/types";

  // Correct when and where photos were taken: old scans, photos from chat apps, a camera
  // with the wrong clock. It's kept in the library; the files don't change.
  type Found = Place & { lat: number; lon: number };
  let dlg: HTMLDialogElement;
  let when = $state<"keep" | "day" | "shift">("keep");
  let day = $state("");
  let sign = $state<1 | -1>(1);
  let days = $state(0);
  let hours = $state(0);
  let minutes = $state(0);
  let where = $state<"keep" | "place" | "none">("keep");
  let q = $state("");
  let found = $state<Found[]>([]);
  let place = $state<Found | null>(null);
  let busy = $state(false);

  const ids = $derived(app.fixing?.ids ?? []);
  $effect(() => {
    const f = app.fixing;
    if (!f || dlg.open) return;
    when = f.start === "place" ? "keep" : "day";
    where = f.start === "place" ? "place" : "keep";
    day = f.taken?.slice(0, 10) ?? "";
    sign = 1; days = hours = minutes = 0;
    q = ""; found = []; place = null;
    dlg.showModal();
  });

  let timer: ReturnType<typeof setTimeout> | undefined;
  function look() {
    place = null;
    clearTimeout(timer);
    const asked = q.trim();
    if (asked.length < 2) { found = []; return; }
    timer = setTimeout(async () => {
      try {
        const r = await api<{ places: Found[] }>(`api/places?q=${encodeURIComponent(asked)}`);
        if (asked === q.trim()) found = r.places;
      } catch (e) { app.fail(e); }
    }, 120);
  }
  const full = (p: Place) => [p.town, p.region !== p.town ? p.region : "", p.country].filter(Boolean).join(", ");
  function choose(p: Found) { place = p; q = full(p); found = []; }

  const shift = $derived(sign * ((days || 0) * 1440 + (hours || 0) * 60 + (minutes || 0)));
  const can = $derived((when === "day" && Boolean(day)) || (when === "shift" && shift !== 0)
    || (where === "place" && place !== null) || where === "none");
  const waiting = $derived((when === "day" && !day) || (when === "shift" && !shift) || (where === "place" && !place));

  async function save(e: SubmitEvent) {
    e.preventDefault();
    if (!can || waiting || busy) return;
    busy = true;
    const done = app.fixing?.done;
    try {
      const r = await api<{ changed: number; undo: string; image?: Photo }>("api/when-where", {
        ids, ...(when === "day" ? { day } : when === "shift" ? { shift } : {}),
        ...(where === "place" ? { place: [place!.lat, place!.lon] } : where === "none" ? { place: "none" } : {}),
      });
      app.notify(t("Saved for {photos}", { photos: plural(r.changed, "photo") }), {
        undo: { label: t("the date and place"), run: async () => (await api<{ image?: Photo }>("api/when-where", { undo: r.undo })).image },
      });
      dlg.close();
      done?.(r.image);
      await app.changed();
    } catch (err) { app.fail(err); }
    busy = false;
  }
  const PARTS = [["days", mark("days")], ["hours", mark("hours")], ["minutes", mark("minutes")]] as const;
</script>

<dialog bind:this={dlg} onclose={() => (app.fixing = null)} aria-labelledby="ww-title">
  <form onsubmit={save}>
    <h2 id="ww-title">{t("Date and place of {photos}", { photos: plural(ids.length, "photo") })}</h2>
    <fieldset>
      <legend>{t("When")}</legend>
      <label class="check"><input type="radio" bind:group={when} value="keep" /> {t("Leave as it is")}</label>
      <label class="check"><input type="radio" bind:group={when} value="day" /> {t("Taken on this day")}</label>
      {#if when === "day"}
        <div class="in"><input class="text" type="date" aria-label={t("Day")} bind:value={day} min="1826-01-01" max="2100-12-31" />
          <p class="muted small">{t("A photo that knows its time keeps it.")}</p></div>
      {/if}
      <label class="check"><input type="radio" bind:group={when} value="shift" /> {t("The camera's clock was wrong")}</label>
      {#if when === "shift"}
        <div class="in shift">
          <select class="select" aria-label={t("Earlier or later")} bind:value={sign}><option value={1}>{t("Make later by")}</option><option value={-1}>{t("Make earlier by")}</option></select>
          {#each PARTS as [key, name] (key)}
            <label><input class="text" type="number" min="0" max={key === "days" ? 20000 : key === "hours" ? 23 : 59}
              bind:value={() => (key === "days" ? days : key === "hours" ? hours : minutes),
                          (v) => { const n = Math.max(0, Math.round(v ?? 0)); if (key === "days") days = n; else if (key === "hours") hours = n; else minutes = n; }} /> {t(name)}</label>
          {/each}
        </div>
      {/if}
    </fieldset>
    <fieldset>
      <legend>{t("Where")}</legend>
      <label class="check"><input type="radio" bind:group={where} value="keep" /> {t("Leave as it is")}</label>
      <label class="check"><input type="radio" bind:group={where} value="place" /> {t("Taken in this place")}</label>
      {#if where === "place"}
        <div class="in">
          <div class="find"><Icon name={place ? "check" : "search"} size={18} />
            <input class="text" bind:value={q} oninput={look} {@attach (el) => el.focus()} autocomplete="off" spellcheck="false" maxlength="80"
                   aria-label={t("Town, region or country")} placeholder={t("Town, region or country")} /></div>
          {#if found.length}
            <ul>
              {#each found as p (`${p.lat} ${p.lon}`)}
                <li><button type="button" onclick={() => choose(p)}><b>{placeName(p)}</b> <span>{[p.region !== p.town ? p.region : "", p.country].filter(Boolean).join(", ")}</span></button></li>
              {/each}
            </ul>
          {:else if q.trim().length > 1 && !place}<p class="muted small">{t("Choose a place from the list. If yours isn't there, type the nearest town.")}</p>{/if}
        </div>
      {/if}
      <label class="check"><input type="radio" bind:group={where} value="none" /> {t("Take the place away")}</label>
    </fieldset>
    <p class="muted small">{t("Trips, Timeline, Map and Search use this. It's saved in your library; the photo files don't change.")}</p>
    <div class="row">
      <button type="button" class="btn quiet" onclick={() => dlg.close()}>{t("Cancel")}</button>
      <button class="btn primary" disabled={!can || waiting || busy}>{busy ? t("Saving…") : t("Save")}</button>
    </div>
  </form>
</dialog>

<style>
  dialog { width: min(560px, 94vw); max-height: 92vh; overflow-y: auto; padding: var(--s5); border: 0; border-radius: 14px; background: var(--sheet); color: var(--ink); box-shadow: var(--shadow); }
  dialog::backdrop { background: rgba(12, 16, 19, 0.5); }
  h2 { margin: 0 0 var(--s4); font-size: var(--t-xl); }
  fieldset { margin: 0 0 var(--s4); padding: 0; border: 0; min-width: 0; }
  legend { padding: 0; font-weight: 700; font-size: var(--t-lg); }
  .in { margin: 0 0 var(--s2) 32px; }
  .in p { margin: var(--s2) 0 0; }
  .shift { display: flex; flex-wrap: wrap; align-items: center; gap: var(--s2) var(--s3); }
  .shift label { display: inline-flex; align-items: center; gap: 6px; }
  .shift input { width: 60px; padding: 0 6px; }
  .find { position: relative; }
  .find > :global(svg) { position: absolute; left: 12px; top: 11px; color: var(--dim); }
  .find input { width: 100%; padding-left: 38px; }
  ul { margin: var(--s2) 0 0; padding: 4px; list-style: none; border: 1px solid var(--line); border-radius: 10px; }
  li button { width: 100%; padding: 8px 10px; border: 0; border-radius: 7px; background: none; text-align: left; }
  li button:hover, li button:focus-visible { background: var(--sunk); }
  li span { color: var(--dim); }
  .row { display: flex; justify-content: flex-end; gap: var(--s2); margin-top: var(--s4); }
</style>
