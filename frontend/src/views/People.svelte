<script lang="ts">
  import Head from "../components/Head.svelte";
  import Frame from "../components/Frame.svelte";
  import { api, plural } from "../lib/api";
  import { app } from "../lib/state.svelte";
  import type { Person } from "../lib/types";
  import { shell } from "../lib/shell.svelte";

  async function findFaces() {
    try { await shell.post("faces"); app.notify("Looking for faces. You can keep working."); }
    catch (e) { app.fail(e); }
  }

  let data = $state<{ enabled: boolean; people: Person[] } | null>(null);
  $effect(() => {
    void app.version;
    api<{ enabled: boolean; people: Person[] }>("api/people").then((r) => (data = r)).catch((e) => app.fail(e));
  });
</script>

<Head title="Faces" lede={data?.enabled ? "Photos grouped by face, on this computer. Name someone to search for them by name." : ""} />

{#if data && !data.enabled}
  <div class="empty">
    <h2>Face grouping is off</h2>
    {#if shell.on}
      <p>LocalSort can group your photos by person. Faces are compared only on this computer, and nothing about
        them ever leaves it.</p>
      <button class="btn primary" disabled={shell.busy} onclick={findFaces}>Find faces</button>
    {:else}
      <p>To group your photos by person, run this once in a terminal. Faces are compared only on this computer, and
        <code>localsort faces --forget</code> deletes all face data.</p>
      <pre>localsort faces "{app.summary?.dest}"</pre>
    {/if}
  </div>
{:else if data && !data.people.length}
  <div class="empty"><h2>No one yet</h2><p>People appear here once someone is in two or more photos.</p></div>
{:else if data}
  <div class="faces">
    {#each data.people as p (p.id)}
      <Frame src="face/{p.cover_face}" cover name={p.name ?? "Add a name"} sub={plural(p.photos, "photo")}
             label="{p.name ?? 'Unnamed person'}, {plural(p.photos, 'photo')}"
             onclick={() => app.go({ kind: "person", id: p.id })} />
    {/each}
  </div>
{/if}

<style>
  .faces { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 3px; }
  .empty { max-width: 60ch; }
  .empty h2 { margin: 0 0 var(--s2); font-size: var(--t-xl); font-weight: 750; font-stretch: var(--narrow); }
  .empty p { color: var(--dim); }
  pre { padding: var(--s3); background: var(--well); border: 1px solid var(--line); border-radius: 6px;
        white-space: pre-wrap; word-break: break-all; font: inherit; }
  code { font: inherit; color: var(--paper); }
</style>
