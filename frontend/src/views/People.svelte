<script lang="ts">
  import Head from "../components/Head.svelte";
  import GetPart from "../components/GetPart.svelte";
  import PersonCard from "../components/PersonCard.svelte";
  import { api } from "../lib/api";
  import { t } from "../lib/i18n.svelte";
  import { shell } from "../lib/shell.svelte";
  import { app } from "../lib/state.svelte";
  import type { Person } from "../lib/types";

  async function findFaces() {
    try { await shell.post("faces"); app.notify(t("Looking for faces. You can keep working")); }
    catch (e) { app.fail(e); }
  }
  let data = $state<{ enabled: boolean; people: Person[] } | null>(null);
  $effect(() => {
    void app.version;
    api<{ enabled: boolean; people: Person[] }>("api/people").then((r) => (data = r)).catch((e) => app.fail(e));
  });
</script>

<Head title={t("Faces")} lede={data?.enabled && data.people.length ? t("Grouped by face, on this computer. Name someone and you can search for them.") : ""} />

{#if data && !data.enabled}
  <div class="empty">
    <h2>{t("See photos by person")}</h2>
    <p>{t("LocalSort can compare the faces in your photos and group the ones that match. It happens only on this computer, and you can delete all face data in Settings at any time.")}</p>
    {#if shell.on}
      {#if shell.state?.faces_ready}<button class="btn primary" disabled={shell.busy} onclick={findFaces}>{t("Find faces")}</button>
      {:else}<GetPart part="faces" />{/if}
    {:else}
      <p>Run <b>localsort faces "{app.summary?.dest}"</b> once to turn it on.</p>
    {/if}
  </div>
{:else if data && !data.people.length}
  <div class="empty"><h2>{t("No one yet")}</h2><p>{t("Someone appears here once they're in two or more photos.")}</p></div>
{:else if data}
  <div class="faces">{#each data.people as p (p.id)}<PersonCard person={p} />{/each}</div>
{/if}

<style>
  .faces { display: flex; flex-wrap: wrap; gap: var(--s5); }
</style>
