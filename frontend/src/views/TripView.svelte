<script lang="ts">
  import PhotoSet from "./PhotoSet.svelte";
  import Icon from "../components/Icon.svelte";
  import { api, plural } from "../lib/api";
  import { t } from "../lib/i18n.svelte";
  import { app } from "../lib/state.svelte";
  import { changeTrip, tripName, tripSize, tripWhen } from "../lib/trips";
  import type { Photo, Trip } from "../lib/types";

  let { id }: { id: string } = $props();
  type Info = Omit<Trip, "covers">;
  // svelte-ignore state_referenced_locally
  let now = id; // changing a trip gives it a new id; it's still the same page
  let trip = $state<Info | null>(null);
  let naming = $state(false);
  let name = $state("");
  let input: HTMLInputElement | undefined = $state();

  async function load(): Promise<Photo[]> {
    void app.version;
    try {
      const r = await api<{ trip: Info; images: Photo[] }>(`api/trip?id=${encodeURIComponent(now)}`);
      trip = r.trip;
      return r.images;
    } catch (e) {
      // Undo gives it back its first id.
      if (now !== id) { now = id; return load(); }
      app.go({ kind: "trips" });
      throw e;
    }
  }
  async function rename(e: SubmitEvent) {
    e.preventDefault();
    try {
      await changeTrip({ what: "rename", trips: [now], name }, name.trim() ? t("Named {name}", { name: name.trim() }) : t("Name removed"), t("the new name"), (i) => (now = i));
      naming = false;
    } catch (err) { app.fail(err); }
  }
  function startNaming() { name = trip?.name ?? ""; naming = true; setTimeout(() => input?.focus()); }
  async function hide() {
    try {
      await changeTrip({ what: trip!.hidden ? "show" : "hide", trips: [now] }, trip!.hidden ? t("Shown again") : t("Hidden"), trip!.hidden ? t("shown again") : t("hidden"));
      app.go({ kind: "trips" });
    } catch (e) { app.fail(e); }
  }
  const takeOut = $derived({ label: t("Take out of this trip"), icon: "minus" as const, run: async (ids: number[]) => {
    if (ids.length === trip?.photos) app.go({ kind: "trips" });
    await changeTrip({ what: "take-out", trips: [now], photos: ids }, t("Took {photos} out. They stay in their folders", { photos: plural(ids.length, "photo") }), t("photos taken out"), (i) => (now = i));
  } });
  const params = $derived.by(() => { void trip; return new URLSearchParams({ trip: now }); });
</script>

<button class="btn link back" onclick={() => app.go({ kind: "trips" })}><Icon name="back" size={16} /> {t("Trips and events")}</button>
<PhotoSet title={trip ? tripName(trip) : " "} lede={trip ? `${tripWhen(trip)}, ${tripSize(trip)}` : ""} mode="library" {load} by="day" story book exportParams={params} extra={takeOut}>
  {#snippet tools()}
    <div class="tools">
      {#if naming}
        <form onsubmit={rename}>
          <label class="sr" for="tname">{t("Name")}</label>
          <input id="tname" class="text" bind:this={input} bind:value={name} maxlength="80" placeholder={t("Asha's wedding")} autocomplete="off"
                 onkeydown={(e) => { if (e.key === "Escape") naming = false; }} />
          <button class="btn primary">{t("Save name")}</button>
          <button type="button" class="btn quiet" onclick={() => (naming = false)}>{t("Cancel")}</button>
        </form>
      {:else if trip}
        <button class="btn quiet" onclick={startNaming}><Icon name="pen" size={18} /> {trip.name ? t("Change the name") : t("Give it a name")}</button>
        <button class="btn quiet" onclick={hide}><Icon name="hide" size={18} /> {trip.hidden ? t("Show again") : t("Hide")}</button>
      {/if}
    </div>
  {/snippet}
</PhotoSet>

<style>
  .back { gap: var(--s1); margin-bottom: var(--s3); }
  .tools, form { display: flex; flex-wrap: wrap; gap: var(--s2); }
  .tools { margin-bottom: var(--s4); }
  form input { width: min(320px, 100%); }
</style>
