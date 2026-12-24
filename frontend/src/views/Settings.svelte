<script lang="ts">
  import CloudNote from "../components/CloudNote.svelte";
  import FolderList from "../components/FolderList.svelte";
  import GetPart from "../components/GetPart.svelte";
  import Head from "../components/Head.svelte";
  import Icon from "../components/Icon.svelte";
  import Rich from "../components/Rich.svelte";
  import { label } from "../lib/actions";
  import { plural } from "../lib/api";
  import { chooseFolder } from "../lib/folderpick";
  import { LANGS, say, t, type LangChoice } from "../lib/i18n.svelte";
  import { shell, type Settings } from "../lib/shell.svelte";
  import { app } from "../lib/state.svelte";
  import { applyTheme } from "../lib/theme";

  const s = $derived(shell.state!);
  let sources = $state<string[]>([...(shell.state?.settings.sources ?? [])]);
  // Save folder changes as soon as they're made.
  $effect(() => {
    const now = $state.snapshot(sources);
    const saved = shell.state?.settings.sources ?? [];
    if (JSON.stringify(now) !== JSON.stringify(saved)) void save({ sources: now });
  });

  async function save(change: Partial<Settings>) {
    try { await shell.post("settings", change); }
    catch (e) { app.fail(e); sources = [...(shell.state?.settings.sources ?? [])]; }
  }
  async function run(what: string, body: object = {}) {
    try { await shell.post(what, body); return true; } catch (e) { app.fail(e); return false; }
  }
  async function theme(t: Settings["theme"]) { applyTheme(t); await save({ theme: t }); }
  async function otherLibrary() {
    const path = await chooseFolder(t("Open another library"),
      t("Type the full path of a LocalSort library, or of a new folder to start one."), s.library ?? undefined);
    if (!path || !await run("library", { path })) return;
    app.go({ kind: "home" });
    app.forget(); // those screens showed the other library
    await app.changed();
  }
  // ---- folders sorted before
  interface Lesson { source: string; folders: string[]; photos: number }
  let lessons = $state<Lesson[]>([]);
  $effect(() => {
    void app.version;
    shell.post<{ learned: Lesson[] }>("learned").then((r) => (lessons = r.learned)).catch(() => {});
  });
  async function teach() {
    const path = await chooseFolder(t("Choose the folder that holds your sorted folders"),
      t("Type the full path of the folder that holds the folders you sorted."), s.defaults.photos ?? undefined);
    if (path) await run("learn-look", { folder: path });
  }
  async function unlearn(source: string) {
    try { lessons = (await shell.post<{ learned: Lesson[] }>("learned", { forget: source })).learned; app.notify(t("Forgotten")); }
    catch (e) { app.fail(e); }
  }

  // ---- updates, only when you ask
  let asking = $state(false);
  let update = $state<{ latest: string; newer: boolean } | null>(null);
  async function check() {
    asking = true;
    try { update = await shell.post("check-update"); } catch (e) { app.fail(e); }
    asking = false;
  }

  async function forgetFaces() {
    const yes = await app.confirm(t("Delete all face data?"),
      t("The groups and the names you gave people are deleted from this library, and new photos aren't checked for faces. Your photos stay."), t("Delete face data"), true);
    if (!yes || !await run("forget-faces")) return;
    await shell.load();
    app.notify(t("Deleted all face data"));
    await app.changed();
  }
</script>

<Head title={t("Settings")} />

<div class="rows">
  <section>
    <h2>{t("Photo folders")}</h2>
    <div>
      <p>{t("LocalSort sorts the photos in these folders.")} {s.settings.move ? t("They're moved out into the library.") : t("Your originals stay where they are.")}</p>
      <FolderList bind:folders={sources} start={s.defaults.photos ?? undefined} />
      <label class="check"><input type="checkbox" checked={s.settings.watch} onchange={(e) => save({ watch: e.currentTarget.checked })} />
        <span>{t("Sort new photos by itself while LocalSort is open")}
          {#if s.watching && s.watch_note}<br /><span class="muted small">{say(s.watch_note)}</span>{/if}</span></label>
      <button class="btn quiet" disabled={shell.busy || !s.settings.sources.length} onclick={() => run("sort")}>{t("Check for new photos now")}</button>
    </div>
  </section>

  <section>
    <h2>{t("Sorting")}</h2>
    <div>
      <label class="check"><input type="radio" name="how" checked={!s.settings.move} onchange={() => save({ move: false })} />
        <span><Rich text="**Copy** photos into the library and leave the originals alone" /></span></label>
      <label class="check"><input type="radio" name="how" checked={s.settings.move} onchange={() => save({ move: true })} />
        <span><Rich text="**Move** photos into the library, to save space" /></span></label>
      <label class="check"><input type="checkbox" checked={s.settings.new_folders} onchange={(e) => save({ new_folders: e.currentTarget.checked })} />
        <span>{t("Make new folders for photos that fit none of the others")}</span></label>
      <label class="check"><input type="checkbox" checked={s.settings.learn} onchange={(e) => save({ learn: e.currentTarget.checked })} />
        <span>{t("Learn from the photos I check")}
          <br /><span class="muted small">{t("Starts after 50 checked photos, or 3 in a folder you made. The more you check, the better it sorts yours.")}</span></span></label>
      <label class="check"><input type="checkbox" checked={s.settings.together} onchange={(e) => save({ together: e.currentTarget.checked })} />
        <span>{t("Use photos taken around the same time")}
          <br /><span class="muted small">{t("An unsure photo goes with the ones taken within an hour of it, if most of those are in one folder.")}</span></span></label>
      <label class="check"><input type="checkbox" checked={s.settings.two_folders} onchange={async (e) => { await save({ two_folders: e.currentTarget.checked }); await app.changed(); }} />
        <span>{t("Show a photo in two folders when both fit")}
          <br /><span class="muted small">{t("A bridge over a river shows in Bridges and in Water. The file is only saved once.")}</span></span></label>
      <p class="then">{t("After an update that sorts better, or once you've corrected some photos, sort the rest again. Photos you checked, and documents and screenshots, stay where they are.")}</p>
      <button class="btn quiet" disabled={shell.busy || !s.library} onclick={() => run("refile")}>{t("Sort unchecked photos again")}</button>
    </div>
  </section>

  <section>
    <h2>{t("Folders you sorted before")}</h2>
    <div>
      <p>{t("Show LocalSort folders you sorted yourself, and it files new photos that look like them your way. It only looks; those folders stay as they are.")}</p>
      {#each lessons as l (l.source)}
        <div class="lesson"><div><b>{l.source}</b><p class="muted small">{t("{photos} for {folders}", { photos: plural(l.photos, "photo"), folders: l.folders.map(label).join(", ") })}</p></div>
          <button class="btn quiet" onclick={() => unlearn(l.source)}>{t("Forget")}</button></div>
      {/each}
      <button class="btn quiet" disabled={shell.busy || !s.library} onclick={teach}><Icon name="learn" size={18} /> {lessons.length ? t("Learn from another folder…") : t("Learn from my folders…")}</button>
    </div>
  </section>

  <section>
    <h2>{t("Library")}</h2>
    <div>
      <p class="path">{s.library}</p>
      {#if s.library}<CloudNote path={s.library} />{/if}
      <div class="line">
        <button class="btn quiet" onclick={() => run("reveal")}>{t("Open in file manager")}</button>
        <button class="btn quiet" onclick={otherLibrary} disabled={shell.busy}>{t("Use another library…")}</button>
      </div>
    </div>
  </section>

  <section>
    <h2>{t("Language")}</h2>
    <div>
      <div class="segments" role="radiogroup" aria-label={t("Language")}>
        {#each [["auto", t("Same as computer")], ...LANGS] as [code, name] (code)}
          <label><input type="radio" name="lang" checked={s.settings.language === code} onchange={() => save({ language: code as LangChoice })} /><span lang={code === "auto" ? undefined : code}>{name}</span></label>
        {/each}
      </div>
      <p class="muted small under">{t("Folders keep the names they have on your disk. You can search in Hindi and Gujarati too, whatever you choose here.")}</p>
    </div>
  </section>

  <section>
    <h2>{t("Look")}</h2>
    <div>
    <div class="segments" role="radiogroup" aria-label={t("Colours")}>
      {#each [["system", t("Same as computer")], ["light", t("Light")], ["dark", t("Dark")]] as const as [value, text] (value)}
        <label><input type="radio" name="theme" checked={s.settings.theme === value} onchange={() => theme(value)} /><span>{text}</span></label>
      {/each}
    </div>
      <label class="check under"><input type="checkbox" checked={s.settings.on_this_day} onchange={(e) => save({ on_this_day: e.currentTarget.checked })} />
        <span>{t("Show photos from this day in past years on Home")}</span></label>
    </div>
  </section>

  <section>
    <h2>{t("Search")}</h2>
    <div>
      {#if s.ocr_ready}
        <p>{t("Words in documents, screenshots and unsure photos are read as they're sorted. You can also read signs and labels in all other photos.")}</p>
        <button class="btn quiet" disabled={shell.busy} onclick={() => run("read-text")}>{t("Read text in all photos")}</button>
      {:else}<p>{t("Reading text isn't available in this copy of LocalSort.")}</p>{/if}
    </div>
  </section>

  <section>
    <h2>{t("Faces")}</h2>
    <div>
      {#if !s.faces_ready}<GetPart part="faces" />{:else}
      <label class="check"><input type="checkbox" checked={s.settings.faces} onchange={(e) => save({ faces: e.currentTarget.checked })} />
        <span>{t("Group new photos by face, only on this computer")}</span></label>
      <div class="line">
        <button class="btn quiet" disabled={shell.busy} onclick={() => run("faces")}>{t("Find faces in all photos")}</button>
        <button class="btn quiet danger" disabled={shell.busy} onclick={forgetFaces}>{t("Delete all face data…")}</button>
      </div>{/if}
    </div>
  </section>

  <section>
    <h2>{t("Made with AI?")}</h2>
    <div>
      {#if s.ai_ready}<p>{t("The AI-picture check is installed and works offline.")}</p>
      {:else}<GetPart part="ai" />{/if}
    </div>
  </section>

  <section>
    <h2>{t("Updates")}</h2>
    <div>
      <p>{t("You have LocalSort {version}.", { version: s.version })}
        {#if s.store}{t("The Microsoft Store updates it.")}
        {:else if update}<b>{update.newer ? t("Version {version} is out.", { version: update.latest }) : t("That's the newest one.")}</b>{/if}</p>
      {#if !s.store}
        {#if update?.newer}
          <button class="btn primary" onclick={() => run("get-update")}>{t("Open the download page")}</button>
          <p class="muted small under">{t("It opens in your browser. Install the new version over this one; your library and settings stay.")}</p>
        {:else}
          <button class="btn quiet" disabled={asking} onclick={check}>{asking ? t("Asking…") : t("Check for a new version")}</button>
          <p class="muted small under">{t("LocalSort never checks by itself. This asks GitHub for the newest version number and sends nothing about you or your photos.")}</p>
        {/if}
      {/if}
    </div>
  </section>

  <section>
    <h2>{t("Privacy")}</h2>
    <div>
      <p>{t("LocalSort blocks its own network connections. Your photos, folder names and the text read from them stay in your library folder. Only the buttons here that say Download or “Check for a new version” go online, for a program file or a version number, and never send your photos.")}</p>
      {#if !s.model_ready}
        <p>{t("The AI model that sorts photos isn't installed yet (about 214 MB).")}</p>
        <button class="btn primary" disabled={shell.busy} onclick={() => run("download")}>{t("Download the AI model")}</button>
      {/if}
    </div>
  </section>
</div>

<style>
  .lesson { display: flex; align-items: center; justify-content: space-between; gap: var(--s3); margin-bottom: var(--s3); padding: var(--s2) var(--s2) var(--s2) var(--s3); border-radius: 8px; background: var(--sunk); overflow-wrap: anywhere; }
  .lesson p { margin: 0; }
  .under { margin-top: var(--s3); }
  .rows { max-width: 900px; }
  section { display: grid; grid-template-columns: 180px minmax(0, 1fr); gap: var(--s2) var(--s5); padding: var(--s5) 0; border-top: 1px solid var(--line); }
  h2 { margin: 0; font-size: var(--t-lg); }
  p { margin: 0 0 var(--s3); max-width: 64ch; }
  .then { margin-top: var(--s4); }
  .path { width: fit-content; max-width: 100%; padding: var(--s2) var(--s3); border-radius: 8px; background: var(--sunk); overflow-wrap: anywhere; }
  .line { display: flex; flex-wrap: wrap; gap: var(--s2); margin-top: var(--s3); }
  .segments { display: flex; width: fit-content; padding: 4px; border-radius: 10px; background: var(--sunk); }
  .segments input { position: absolute; opacity: 0; }
  .segments span { display: block; padding: 7px var(--s4); border-radius: 7px; cursor: pointer; }
  .segments input:checked + span { background: var(--ink); color: var(--sheet); font-weight: 600; }
  .segments input:focus-visible + span { outline: 3px solid var(--ink); outline-offset: 2px; }
  @media (max-width: 720px) { section { grid-template-columns: 1fr; } }
</style>
