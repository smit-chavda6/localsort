<script lang="ts">
  import { plural, takenDate, thumb } from "../lib/api";
  import { mark, t } from "../lib/i18n.svelte";
  import { loadMoments, placeName, span, type Moment } from "../lib/moments";
  import { shell } from "../lib/shell.svelte";
  import { app } from "../lib/state.svelte";
  import type { Photo } from "../lib/types";

  // Photos as a PDF to print or send.
  const MOST = 400;
  let dlg: HTMLDialogElement;
  let title = $state("");
  let subtitle = $state("");
  let size = $state("a4");
  let most = $state(4);
  let dates = $state(true);
  let places = $state(true);
  let cover = $state(0);
  let busy = $state(false);
  let moments = $state<Map<number, Moment>>(new Map());

  const photos = $derived((app.booking?.photos ?? []).filter((p: Photo) => !p.missing).slice(0, MOST));
  const left = $derived((app.booking?.photos.length ?? 0) - photos.length);
  $effect(() => {
    const b = app.booking;
    if (!b || dlg.open) return;
    title = b.title;
    const days = b.photos.map((p) => p.taken?.slice(0, 10) ?? "").filter(Boolean).sort();
    subtitle = b.subtitle || (days.length ? span(days[0], days.at(-1)!) : "");
    // The first wide favourite, or a wide one from the middle, makes a good front page.
    const wide = b.photos.filter((p) => (p.width ?? 0) > (p.height ?? 0));
    cover = (wide.find((p) => p.favourite) ?? wide[wide.length >> 1] ?? b.photos[0])?.id ?? 0;
    dlg.showModal();
    loadMoments().then((m) => { moments = new Map(m.all.map((x) => [x.id, x])); }).catch((e) => app.fail(e));
  });
  function caption(p: Photo) {
    const m = moments.get(p.id);
    const day = dates && p.taken && !m?.guess ? takenDate(p.taken) : "";
    return [day, places ? placeName(m?.place ?? null) : ""].filter(Boolean).join(", ");
  }
  /** Words as a sharp picture (600 dots per inch), wrapped to the width in mm. The window
   *  joins Hindi and Gujarati letters properly on every computer. PNG, in base64. */
  function draw(text: string, mm: number, width: number, bold: boolean, colour: string): string {
    const px = Math.round((mm * 600) / 25.4);
    const most = Math.round((width * 600) / 25.4);
    const c = document.createElement("canvas");
    const g = c.getContext("2d")!;
    const font = `${bold ? 700 : 400} ${px}px ${getComputedStyle(document.body).fontFamily}`;
    g.font = font;
    const lines: string[] = [];
    let line = "";
    for (const word of text.split(/\s+/).filter(Boolean)) {
      const longer = line ? `${line} ${word}` : word;
      if (line && g.measureText(longer).width > most) { lines.push(line); line = word; } else line = longer;
    }
    lines.push(line);
    const step = Math.round(px * 1.25);
    c.width = Math.max(1, Math.min(most, Math.ceil(Math.max(...lines.map((l) => g.measureText(l).width))) + 6));
    c.height = step * lines.length + Math.round(px * 0.35);
    g.fillStyle = "#fff"; g.fillRect(0, 0, c.width, c.height);
    g.font = font; g.fillStyle = colour;
    lines.forEach((l, i) => g.fillText(l, 0, i * step + px));
    return c.toDataURL("image/png").split(",")[1];
  }
  async function drawAll(captions: string[]) {
    const all = [title, subtitle, ...captions].join(" ");
    const family = getComputedStyle(document.body).fontFamily;
    await Promise.all([document.fonts.load(`400 20px ${family}`, all), document.fonts.load(`700 20px ${family}`, all)]);
    const width = (size === "a4" ? 297 : size === "letter" ? 279.4 : 210) - 28;
    const out: Record<string, string> = {};
    for (const x of new Set(captions)) if (x) out[x] = draw(x, 3.4, width, false, "#69696e");
    if (subtitle.trim()) out[subtitle.trim()] = draw(subtitle, 4.6, width, false, "#69696e");
    if (title.trim()) out[title.trim()] = draw(title, 13, width, true, "#1c1c1e");
    return out;
  }
  async function save(e: SubmitEvent) {
    e.preventDefault();
    busy = true;
    try {
      const said = photos.map(caption);
      const r = await shell.post<{ saved: string | null }>("book", {
        drawn: await drawAll(said),
        title, subtitle, size, most, cover, dialog: t("Save the photo book"),
        photos: photos.map((p, i) => ({ id: p.id, caption: said[i] })),
      });
      if (r.saved) dlg.close();
    } catch (err) { app.fail(err); }
    busy = false;
  }
  const SIZES = [["a4", "A4"], ["letter", "Letter"], ["square", mark("Square")]];
</script>

<dialog bind:this={dlg} onclose={() => (app.booking = null)} aria-labelledby="book-title">
  <form onsubmit={save}>
    <div class="top">
      <div class="front" style:aspect-ratio={size === "square" ? "1" : size === "a4" ? "297/210" : "11/8.5"}>
        {#if cover}<img src={thumb(cover, 480)} alt={t("Front page")} />{/if}
        <b>{title}</b><span>{subtitle}</span>
      </div>
      <div class="set">
        <h2 id="book-title">{t("Photo book")}</h2>
        <p class="muted">{t("A PDF with {photos}, to print or send.", { photos: plural(photos.length, "photo") })}
          {#if left > 0}{t("A book holds {n} at most, so the last {m} are left out.", { n: MOST, m: left })}{/if}</p>
        <label class="field">{t("Title")}<input class="text" bind:value={title} maxlength="80" autocomplete="off" /></label>
        <label class="field">{t("Line below")}<input class="text" bind:value={subtitle} maxlength="120" autocomplete="off" /></label>
      </div>
    </div>
    <div class="line">
      <label>{t("Paper")} <select class="select" bind:value={size}>{#each SIZES as [v, name] (v)}<option value={v}>{t(name)}</option>{/each}</select></label>
      <label>{t("On each page")} <select class="select" bind:value={most}><option value={1}>{t("1 photo")}</option><option value={2}>{t("Up to 2")}</option><option value={4}>{t("Up to 4")}</option></select></label>
      <label class="check"><input type="checkbox" bind:checked={dates} /> {t("Print the date")}</label>
      <label class="check"><input type="checkbox" bind:checked={places} /> {t("Print the place")}</label>
    </div>
    <h3>{t("Front page")}</h3>
    <div class="strip" role="radiogroup" aria-label={t("Front page")}>
      {#each photos.slice(0, 80) as p (p.id)}
        <button type="button" role="radio" aria-checked={p.id === cover} aria-label={p.name} onclick={() => (cover = p.id)}><img src={thumb(p.id, 64)} alt="" loading="lazy" /></button>
      {/each}
    </div>
    <div class="row">
      <button type="button" class="btn quiet" onclick={() => dlg.close()}>{t("Cancel")}</button>
      <button class="btn primary" disabled={busy || shell.busy || !photos.length}>{t("Save PDF…")}</button>
    </div>
  </form>
</dialog>

<style>
  dialog { width: min(780px, 95vw); max-height: 94vh; overflow-y: auto; padding: var(--s5); border: 0; border-radius: 14px; background: var(--sheet); color: var(--ink); box-shadow: var(--shadow); }
  dialog::backdrop { background: rgba(12, 16, 19, 0.5); }
  h2 { margin: 0 0 var(--s1); font-size: var(--t-xl); } h3 { margin: var(--s4) 0 var(--s2); font-size: var(--t-md); }
  p { margin: 0 0 var(--s3); }
  .top { display: grid; grid-template-columns: minmax(0, 330px) minmax(0, 1fr); gap: var(--s5); align-items: start; }
  .set { display: grid; gap: var(--s3); } .set p { margin: 0; }
  /* The front page as it will be: always white, like paper. */
  .front { display: flex; flex-direction: column; width: 100%; padding-bottom: 6%; background: #fff; color: #1c1c1e; box-shadow: 0 1px 2px rgba(0, 0, 0, 0.35), 0 8px 22px rgba(0, 0, 0, 0.18); }
  .front img { flex: 1; min-height: 0; width: 100%; object-fit: cover; object-position: 50% 40%; margin-bottom: 3%; }
  .front b, .front span { padding: 0 6.5%; } .front b { font-size: 1.35rem; line-height: 1.15; } .front span { color: #69696e; font-size: 0.7rem; }
  .line { display: flex; flex-wrap: wrap; align-items: center; gap: var(--s2) var(--s4); margin-top: var(--s4); }
  .strip { display: flex; gap: 6px; padding: 4px; overflow-x: auto; }
  .strip button { flex: none; width: 64px; height: 64px; padding: 0; border: 0; border-radius: 6px; overflow: hidden; background: var(--sunk); }
  .strip img { width: 100%; height: 100%; object-fit: cover; display: block; }
  .strip button[aria-checked="true"] { outline: 3px solid var(--ink); outline-offset: 1px; }
  .row { display: flex; justify-content: flex-end; gap: var(--s2); margin-top: var(--s4); }
  @media (max-width: 700px) { .top { grid-template-columns: 1fr; } .front { max-width: 280px; } }
</style>
