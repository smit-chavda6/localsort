<script lang="ts">
  import PhotoSet from "./PhotoSet.svelte";
  import { api } from "../lib/api";
  import { app } from "../lib/state.svelte";
  import type { Photo } from "../lib/types";

  let { id }: { id: number } = $props();
  let person = $state<{ id: number; name: string | null; images: Photo[]; others: { id: number; name: string | null }[] } | null>(null);
  let name = $state("");
  let typing = false;

  async function load(): Promise<Photo[]> {
    const p = await api<NonNullable<typeof person>>(`api/people/${id}`);
    person = p;
    if (!typing) name = p.name ?? "";
    return p.images;
  }
  async function save(e: SubmitEvent) {
    e.preventDefault();
    try {
      await api(`api/people/${id}/name`, { name });
      typing = false;
      app.notify(name.trim() ? `Named ${name.trim()}` : "Name removed");
      await app.changed();
    } catch (err) { app.fail(err); }
  }
  async function merge(into: number) {
    const other = person?.others.find((o) => o.id === into);
    const yes = await app.confirm("Are they the same person?",
      `All photos here join ${other?.name ?? "the other group"}. This can't be undone.`, "Join them");
    if (!yes) return;
    try {
      await api(`api/people/${id}/merge`, { into });
      app.go({ kind: "person", id: into });
      app.notify("Joined the two groups");
      await app.changed();
    } catch (err) { app.fail(err); }
  }
</script>

{#key id}
  <PhotoSet title={person?.name || "Unnamed person"} mode="person" {load} exportParams={new URLSearchParams({ person: String(id) })}
            lede="If a photo isn't this person, open it and choose “Not this person”.">
    {#snippet tools()}
      <div class="tools">
        <form onsubmit={save}>
          <label class="sr" for="pname">Name</label>
          <input id="pname" class="text" bind:value={name} oninput={() => (typing = true)} maxlength="80" placeholder="Who is this?" autocomplete="off" />
          <button class="btn primary" disabled={name.trim() === (person?.name ?? "")}>Save name</button>
        </form>
        {#if person?.others.length}
          <select class="select" aria-label="Same person as another group"
                  onchange={(e) => { const v = Number(e.currentTarget.value); e.currentTarget.value = ""; if (v) merge(v); }}>
            <option value="">Same person as…</option>
            {#each person.others as o, i (o.id)}<option value={o.id}>{o.name ?? `Unnamed person ${i + 1}`}</option>{/each}
          </select>
        {/if}
        <button class="btn quiet" onclick={() => app.go({ kind: "people" })}>All faces</button>
      </div>
    {/snippet}
  </PhotoSet>
{/key}

<style>
  .tools { display: flex; flex-wrap: wrap; gap: var(--s2); align-items: center; margin-bottom: var(--s5); }
  form { display: flex; gap: var(--s2); }
  form input { width: 240px; }
</style>
