<script lang="ts">
  import Icon from "./Icon.svelte";
  import { t } from "../lib/i18n.svelte";
  import { chooseFolder } from "../lib/folderpick";

  let { folders = $bindable(), start }: { folders: string[]; start?: string } = $props();

  async function add() {
    const path = await chooseFolder(t("Add a photo folder"),
      t("Type the full path of a folder with photos, for example C:\\Users\\you\\Pictures or /home/you/Pictures."),
      start);
    if (path && !folders.includes(path)) folders = [...folders, path];
  }
</script>

{#if folders.length}
  <ul>
    {#each folders as f (f)}
      <li>
        <Icon name="folder" size={18} />
        <span class="path" title={f}>{f}</span>
        <button type="button" class="btn icon" aria-label={t("Remove {name}", { name: f })} title={t("Remove")} onclick={() => (folders = folders.filter((x) => x !== f))}>
          <Icon name="close" size={16} /></button>
      </li>
    {/each}
  </ul>
{/if}
<button type="button" class="btn quiet" onclick={add}><Icon name="plus" size={18} /> {t("Add a folder…")}</button>

<style>
  ul { list-style: none; margin: 0 0 var(--s2); padding: 0; }
  li { display: flex; align-items: center; gap: var(--s2); margin-bottom: var(--s1); padding-left: var(--s3); border-radius: 8px; background: var(--sunk); }
  .path { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
