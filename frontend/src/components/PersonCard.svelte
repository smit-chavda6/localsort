<script lang="ts">
  import { plural } from "../lib/api";
  import { t } from "../lib/i18n.svelte";
  import { app } from "../lib/state.svelte";
  import type { Person } from "../lib/types";
  let { person }: { person: Person } = $props();
</script>

<button onclick={() => app.go({ kind: "person", id: person.id })} aria-label="{person.name ?? t('Unnamed person')}, {plural(person.photos, 'photo')}">
  <img src="face/{person.cover_face}" alt="" loading="lazy" />
  <b class={{ unnamed: !person.name }}>{person.name ?? t("Add a name")}</b>
  <span>{plural(person.photos, "photo")}</span>
</button>

<style>
  button { display: flex; flex-direction: column; align-items: center; width: 148px; padding: 0; border: 0; border-radius: 12px; background: none; }
  img { width: 148px; height: 148px; margin-bottom: var(--s2); border-radius: 50%; object-fit: cover; background: var(--sunk); }
  button:hover img { outline: 4px solid var(--ink); outline-offset: -1px; }
  b { max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .unnamed { font-weight: 400; text-decoration: underline; text-underline-offset: 3px; }
  span { color: var(--dim); font-size: var(--t-sm); }
</style>
