<script lang="ts">
  import { chooseFolder } from "../lib/folderpick";

  let { folders = $bindable(), start }: { folders: string[]; start?: string } = $props();

  async function add() {
    const path = await chooseFolder("Add a photo folder",
      "Type the full path of a folder with photos, for example C:\\Users\\you\\Pictures or /home/you/Pictures.",
      start);
    if (path && !folders.includes(path)) folders = [...folders, path];
  }
</script>

<ul class="list">
  {#each folders as f (f)}
    <li>
      <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M1.5 3.5h5l1.5 1.5h6.5v8h-13z" /></svg>
      <span class="path" title={f}>{f}</span>
      <button type="button" class="btn quiet x" aria-label="Remove {f}"
              onclick={() => (folders = folders.filter((x) => x !== f))}>Remove</button>
    </li>
  {/each}
</ul>
<button type="button" class="btn" onclick={add}>Add folder…</button>

<style>
  .list { list-style: none; margin: 0 0 var(--s2); padding: 0; }
  li { display: flex; align-items: center; gap: var(--s2); padding: var(--s1) 0 var(--s1) var(--s2);
       border-bottom: 1px solid var(--line); }
  li:first-child { border-top: 1px solid var(--line); }
  svg { flex: none; width: 16px; height: 16px; fill: none; stroke: var(--amber); stroke-width: 1.3; }
  .path { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .x { height: 30px; padding: 0 var(--s2); color: var(--dim); }
</style>
