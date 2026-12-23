<script lang="ts">
  import { t, type Params } from "../lib/i18n.svelte";
  /** A translated text in which **these words** are bold. */
  let { text, params }: { text: string; params?: Params } = $props();
</script>

{#each t(text, params).split("**") as part, i}{#if i % 2}<b>{part}</b>{:else}{part}{/if}{/each}
