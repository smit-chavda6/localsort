<script lang="ts">
  import PhotoSet from "./PhotoSet.svelte";
  import { api } from "../lib/api";
  import { app } from "../lib/state.svelte";
  import type { Photo } from "../lib/types";

  let { id }: { id: number } = $props();
  let person = $state<{ id: number; name: string | null; images: Photo[]; others: { id: number; name: string | null }[] } | null>(null);
  let name = $state("");

  async function load(): Promise<Photo[]> {
    const p = await api<NonNullable<typeof person>>(`api/people/${id}`);
    person = p;
    name = p.name ?? "";
    return p.images;
  }
  async function save(e: SubmitEvent) {
    e.preventDefault();
    try {
      await api(`api/people/${id}/name`, { name });
      app.notify(name.trim() ? `Named ${name.trim()}` : "Name removed");
      await app.changed();
    } catch (err) { app.fail(err); }
  }
  async function merge(into: number) {
    try {
      await api(`api/people/${id}/merge`, { into });
      app.notify("Joined the two groups");
      await app.refresh();
      app.go({ kind: "person", id: into });
    } catch (err) { app.fail(err); }
  }
</script>

{#key id}
  <PhotoSet title={person?.name || "Unnamed person"} mode="person"
            lede="Open a photo to remove it if it isn't this person."
            {load} exportParams={new URLSearchParams({ person: String(id) })}>
    {#snippet tools()}
      <div class="tools">
        <form onsubmit={save}>
          <label class="sr" for="pname">Name</label>
          <input id="pname" class="text" bind:value={name} maxlength="80" placeholder="Who is this?" autocomplete="off" />
          <button class="btn primary">Save name</button>
        </form>
        {#if person?.others.length}
          <select class="select" aria-label="Same person as another group"
                  onchange={(e) => { const v = Number(e.currentTarget.value); if (v) merge(v); }}>
            <option value="">Same person as…</option>
            {#each person.others as o (o.id)}<option value={o.id}>{o.name ?? `Unnamed person ${o.id}`}</option>{/each}
          </select>
        {/if}
        <button class="btn quiet" onclick={() => app.go({ kind: "people" })}>All faces</button>
      </div>
    {/snippet}
  </PhotoSet>
{/key}

<style>
  .tools { display: flex; flex-wrap: wrap; gap: var(--s2); align-items: center; margin-bottom: var(--s4); }
  form { display: flex; gap: var(--s2); }
  form input { min-width: 240px; }
</style>
