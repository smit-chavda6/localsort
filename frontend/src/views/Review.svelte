<script lang="ts">
  import Viewer from "../components/Viewer.svelte";
  import Head from "../components/Head.svelte";
  import { api } from "../lib/api";
  import { t } from "../lib/i18n.svelte";
  import { app } from "../lib/state.svelte";
  import type { Photo } from "../lib/types";

  // The main job: go through what LocalSort sorted, least certain first.
  let photos = $state<Photo[]>([]);
  let index = $state(0);
  let loading = $state(true);
  const seen = new Set<number>();

  $effect(() => {
    void app.version;
    // Photos sorted while you're checking join the end; your place never moves.
    api<{ images: Photo[] }>("api/images?view=todo")
      .then((r) => {
        const fresh = r.images.filter((p) => !seen.has(p.id));
        for (const p of fresh) seen.add(p.id);
        photos.push(...fresh);
        loading = false;
      })
      .catch((e) => { app.fail(e); loading = false; });
  });
</script>

{#if photos.length}
  <Viewer bind:photos bind:index mode="review" title={t("Home")}
          onclose={() => { if (photos.length) app.go({ kind: "home" }); }} />
{:else if !loading}
  <Head title={app.summary?.total ? t("Everything is checked") : t("Nothing to check yet")} />
  <div class="empty">
    <p>{app.summary?.total
      ? t("New photos show up here after LocalSort sorts them. What you corrected helps it sort similar photos the same way.")
      : t("Once LocalSort has sorted some photos, you can check its choices here.")}</p>
    <button class="btn primary" onclick={() => app.go({ kind: "home" })}>{t("Go to your library")}</button>
  </div>
{/if}
