"use strict";
// LocalSort review screen. Talks only to the LocalSort process on this computer
// (same origin, enforced by the page's Content-Security-Policy).

const REVIEW_VIEWS = ["todo", "all", "category"];
const TILE_VIEWS = ["blurry", "trash", "search"];
const state = {
  view: "todo", // todo | all | category | duplicates | blurry | trash | search | locked
  category: null,
  summary: null,
  images: [],
  groups: [],
  results: null, // search: {text, pictures, maybe, picture_search}
  locked: null, // {set_up, open, count, images, auto_lock_minutes}
  people: null, // people view: {enabled, people}; person view: {id, name, images, others}
  personId: null,
  query: "",
  active: 0,
};
const UNSURE_LABEL = "Unsure";
const $ = (id) => document.getElementById(id);

// Build DOM safely: text always goes through textContent, never innerHTML.
function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") node.className = v;
    else if (k === "text") node.textContent = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) if (c != null) node.append(c);
  return node;
}

const label = (cat) => (cat === state.summary?.review_folder ? UNSURE_LABEL : cat);
const pct = (x) => `${Math.round(x * 100)}%`;
function bytes(n) {
  if (!n) return "0 MB";
  const units = ["B", "KB", "MB", "GB"];
  let i = 0;
  while (n >= 1024 && i < units.length - 1) { n /= 1024; i++; }
  return `${n < 10 && i ? n.toFixed(1) : Math.round(n)} ${units[i]}`;
}

async function api(path, body) {
  const opts = body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-LocalSort": "1" },
    body: JSON.stringify(body),
  };
  const res = await fetch(path, { ...opts, cache: "no-store", credentials: "same-origin" });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
  return data;
}

let toastTimer;
function toast(msg, isError = false) {
  const t = $("toast");
  t.textContent = msg;
  t.className = isError ? "toast error" : "toast";
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (t.hidden = true), isError ? 5000 : 2200);
}

// ---------------------------------------------------------------- sidebar
function renderSummary() {
  const s = state.summary;
  $("count-todo").textContent = s.unreviewed;
  $("count-all").textContent = s.total;
  const done = s.total - s.unreviewed;
  $("progress").textContent = s.total ? `${done} of ${s.total} reviewed` : "";

  const names = [...Object.keys(s.counts)].sort((a, b) =>
    a === s.review_folder ? -1 : b === s.review_folder ? 1 : a.localeCompare(b));
  $("nav-cats").replaceChildren(...names.map((cat) => {
    const c = s.counts[cat];
    return el("button", {
      class: "nav", "data-view": "category", "data-category": cat,
      "aria-current": String(state.view === "category" && state.category === cat),
      onclick: () => setView("category", cat),
    },
    el("span", {}, label(cat)),
    el("span", { class: "count", text: c.unreviewed ? `${c.unreviewed} / ${c.total}` : String(c.total) }));
  }));
  $("count-duplicates").textContent = s.duplicates.groups || "";
  $("count-blurry").textContent = s.blurry || "";
  $("count-trash").textContent = s.trash.count || "";
  $("count-locked").textContent = s.locked.count || "";
  $("count-people").textContent = s.people || "";
  for (const v of ["todo", "all", "duplicates", "blurry", "trash", "locked", "people"]) {
    $(`nav-${v}`).setAttribute("aria-current", String(state.view === v));
  }
  if (state.view === "person") $("nav-people").setAttribute("aria-current", "true");
}

function viewText() {
  if (state.view === "todo") {
    return ["Needs review",
      "Least certain first. Confirm what's right, move what's wrong. LocalSort learns from both."];
  }
  if (state.view === "all") return ["All photos", "Everything LocalSort has sorted into this folder."];
  if (state.view === "duplicates") {
    const d = state.summary.duplicates;
    return ["Duplicates", d.groups
      ? `${d.groups} group${d.groups > 1 ? "s" : ""} of copies and near-identical shots. `
        + `Removing the extras frees ${bytes(d.reclaimable)}. Removed photos go to the Trash, where you can restore them.`
      : "Copies and near-identical shots will show up here."];
  }
  if (state.view === "people") {
    const p = state.people;
    return ["People", p.enabled
      ? "Photos grouped by face, on this computer. Click someone to name them. "
        + "To delete all face data: localsort faces --forget"
      : "Group your photos by person. It's off until you turn it on, and face data never leaves this computer."];
  }
  if (state.view === "person") {
    const p = state.people;
    return [p.name || "Unnamed person", `${p.images.length} photo${p.images.length === 1 ? "" : "s"}. `
      + "Remove photos that aren't this person, give them a name, or join them with another group."];
  }
  if (state.view === "locked") {
    const l = state.locked;
    if (!l.set_up) return ["Locked folder", "Encrypt IDs, passports and other private photos with a passphrase."];
    if (!l.open) {
      return ["Locked folder", `${l.count} encrypted photo${l.count === 1 ? "" : "s"}. `
        + "Names, dates and text are encrypted too."];
    }
    return ["Locked folder", `Open. It locks again after ${l.auto_lock_minutes} minutes without activity, `
      + "or when you click Lock now. Nothing decrypted is saved to disk."];
  }
  if (state.view === "search") {
    const r = state.results;
    const n = r ? r.text.length + r.pictures.length + r.maybe.length : 0;
    if (r && r.people && r.people.length && n) {
      return [`Search: ${state.query}`, `${n} photo${n > 1 ? "s" : ""} found, including everyone you named `
        + `\u201c${r.people.map((p) => p.name).join("\u201d, \u201c")}\u201d.`];
    }
    if (n) return [`Search: ${state.query}`, `${n} photo${n > 1 ? "s" : ""} found.`];
    return [`Search: ${state.query}`, (r && !r.picture_search
      ? "Nothing found in the text of your photos. Searching by what photos show needs the AI model: run localsort setup."
      : "Nothing found. Try fewer or different words. "
        + "Only documents, screenshots and unsure photos are read for text; localsort ocr --all reads every photo.")];
  }
  if (state.view === "blurry") {
    return ["Blurry", "Photos that look out of focus or shaky, blurriest first. Keep the ones you like."];
  }
  if (state.view === "trash") {
    const t = state.summary.trash;
    return ["Trash", t.count
      ? `${t.count} photo${t.count > 1 ? "s" : ""} (${bytes(t.bytes)}) waiting here. Nothing is deleted until you run `
        + "localsort empty-trash."
      : "Removed photos wait here so you can change your mind."];
  }
  if (state.category === state.summary.review_folder) {
    return [UNSURE_LABEL, "LocalSort wasn't confident about these. Pick a folder for each."];
  }
  return [state.category, `Photos in the ${state.category} folder.`];
}

// ---------------------------------------------------------------- cards
function barFill(x) {
  const i = el("i");
  i.style.width = `${Math.round(x * 100)}%`; // CSSOM is allowed by the CSP; style="" is not
  return i;
}

function card(img, i) {
  const s = state.summary;
  const low = img.confidence < 0.5;
  const badges = [];
  if (img.reviewed && img.corrected_from) {
    badges.push(el("span", { class: "badge ok", text: `Moved from ${label(img.corrected_from)}` }));
  } else if (img.reviewed) badges.push(el("span", { class: "badge ok", text: "Reviewed" }));
  if (img.learned) badges.push(el("span", { class: "badge ok", text: "Learned from you" }));
  if (img.no_text && !img.reviewed) {
    badges.push(el("span", { class: "badge ok", text: "No text, so not a document",
      title: "The picture looked like a document or screenshot, but there's no text in it." }));
  }
  if (img.filed_by_text && !img.reviewed) {
    badges.push(el("span", { class: "badge ok", text: "Filed by its text",
      title: "Mostly text (like a receipt or letter), so it was filed here even though the picture looked like something else." }));
  }
  if (img.sensitive) badges.push(el("span", { class: "badge warn", text: "Sensitive" }));
  if (img.missing) badges.push(el("span", { class: "badge warn", text: "File missing" }));

  const chips = img.top.map((t, k) => el("button", {
    class: "chip" + (t.category === img.category ? " current" : ""),
    title: `Move to ${t.category} (key ${k + 1})`,
    onclick: () => decide(img, t.category),
  }, el("span", { class: "k", text: String(k + 1) }), t.category, el("small", { text: pct(t.score) })));

  const options = s.categories.filter((c) => c !== s.review_folder);
  const select = el("select", { "aria-label": `Move ${img.name} to folder`, disabled: img.missing },
    el("option", { value: "", text: "Move to…" }),
    options.map((c) => el("option", { value: c, text: c, disabled: c === img.category })),
    el("option", { value: "__new__", text: "+ New folder…" }),
    s.locked.set_up ? el("option", { value: "__lock__", text: "Locked folder (encrypted)" }) : null);
  select.addEventListener("change", async () => {
    const v = select.value;
    select.value = "";
    if (v === "__new__") {
      const name = await askNewFolder();
      if (name) decide(img, name);
    } else if (v === "__lock__") lockPhoto(img);
    else if (v) decide(img, v);
  });

  const isUnsure = img.category === s.review_folder;
  const confirmBtn = el("button", {
    class: "btn primary",
    disabled: isUnsure || img.missing,
    title: isUnsure ? "Pick a folder for this one" : "Keep it where it is (Enter)",
    onclick: () => decide(img, null),
  }, img.reviewed ? "Confirmed" : "Confirm");

  const thumb = el("button", { class: "thumb", "aria-label": `Enlarge ${img.name}`, onclick: () => enlarge(img) },
    img.missing ? el("span", { class: "missing", text: "File missing" })
      : el("img", { src: `thumb/${img.id}`, alt: "", loading: "lazy", decoding: "async" }));

  const taken = img.taken ? new Date(img.taken).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" }) : "";
  return el("article", {
    class: "card" + (i === state.active ? " active" : ""), role: "listitem", "data-id": img.id, tabindex: "-1",
    onclick: () => setActive(i, false),
  },
  thumb,
  el("div", { class: "body" },
    el("div", { class: "name", title: img.name, text: img.name }),
    el("div", { class: "meta", title: img.folder, text: [taken, img.folder].filter(Boolean).join(" · ") }),
    el("div", { class: "guess" },
      el("span", {}, isUnsure ? "Unsure" : label(img.category)),
      el("span", { class: "bar" + (low ? " low" : ""), role: "img", "aria-label": `${pct(img.confidence)} sure` },
        barFill(img.confidence)),
      el("span", { class: "pct", text: pct(img.confidence) })),
    badges.length ? el("div", { class: "badges" }, badges) : null,
    el("div", { class: "chips" }, chips),
    el("div", { class: "actions" }, select, textButton(img), confirmBtn)));
}

function renderGrid() {
  const [title, hint] = viewText();
  $("view-title").textContent = title;
  $("view-hint").textContent = hint;
  $("keys").hidden = !REVIEW_VIEWS.includes(state.view);
  $("groups").replaceChildren();
  if (state.view === "duplicates") {
    $("grid").replaceChildren();
    $("groups").replaceChildren(...state.groups.map(groupPanel));
    $("empty").hidden = state.groups.length > 0;
    return;
  }
  if (state.view === "people" || state.view === "person") {
    $("grid").replaceChildren();
    $("groups").replaceChildren(state.view === "people" ? peoplePanel() : personPanel());
    $("empty").hidden = true;
    return;
  }
  if (state.view === "locked") {
    $("grid").replaceChildren();
    $("groups").replaceChildren(lockedPanel());
    $("empty").hidden = true;
    return;
  }
  if (state.view === "search") {
    $("grid").replaceChildren();
    const r = state.results;
    const sections = [
      ["Text or file name", r.text],
      [`Looks like \u201c${state.query}\u201d`, r.pictures],
      ["Might also match", r.maybe],
    ].filter(([, list]) => list.length);
    const peopleRow = r.people && r.people.length
      ? el("section", { class: "results", "aria-label": "People" },
        el("h2", { text: "People" }),
        el("div", { class: "people-grid" }, r.people.map((person) =>
          el("button", { class: "person", onclick: () => openPerson(person.id) },
            el("img", { src: `face/${person.cover_face}`, alt: "", loading: "lazy" }),
            el("span", { class: "person-name", text: person.name }),
            el("span", { class: "muted", text: `${person.photos} photo${person.photos === 1 ? "" : "s"}` })))))
      : null;
    $("groups").replaceChildren(...[peopleRow].filter(Boolean), ...sections.map(([title, list]) =>
      el("section", { class: "results", "aria-label": title },
        el("h2", { text: title }),
        el("div", { class: "grid" }, list.map(cleanupTile)))));
    $("empty").hidden = sections.length > 0 || Boolean(peopleRow);
    return;
  }
  if (TILE_VIEWS.includes(state.view)) {
    $("grid").replaceChildren(...state.images.map(cleanupTile));
    $("empty").hidden = state.images.length > 0;
    return;
  }
  state.active = Math.min(state.active, Math.max(0, state.images.length - 1));
  $("grid").replaceChildren(...state.images.map(card));
  $("empty").hidden = state.images.length > 0;
}

function setActive(i, scroll = true) {
  if (!state.images.length) return;
  state.active = Math.max(0, Math.min(i, state.images.length - 1));
  document.querySelectorAll(".card").forEach((c, k) => c.classList.toggle("active", k === state.active));
  const node = document.querySelectorAll(".card")[state.active];
  if (scroll && node) node.scrollIntoView({ block: "nearest", behavior: "smooth" });
}

// ---------------------------------------------------------------- clean up
function photoFacts(img) {
  const facts = [];
  if (img.width) facts.push(`${img.width}×${img.height}`);
  if (img.size) facts.push(bytes(img.size));
  if (img.sharpness != null) facts.push(img.blurry ? "blurry" : "sharp");
  return facts.join(" · ");
}

function snippetNode(snip) {
  if (!snip) return null;
  // Plain text pieces; the match is wrapped in <mark>. No HTML from the photo is ever parsed.
  return el("p", { class: "snippet" }, snip.before, el("mark", { text: snip.match }), snip.after);
}

function textButton(img) {
  if (!img.has_text) return null;
  return el("button", { class: "btn ghost", title: "Show the text read from this photo",
    onclick: (e) => { e.stopPropagation(); showText(img); } }, "Text");
}

async function showText(img) {
  try {
    const { text } = await api(`api/images/${img.id}/text`);
    $("textbox-name").textContent = img.name;
    $("textbox-text").textContent = text || "(no text found)";
    $("textbox").showModal();
  } catch (e) { toast(e.message, true); }
}

$("textbox-copy").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText($("textbox-text").textContent);
    toast("Copied");
  } catch { toast("Couldn't copy. Select the text and copy it instead.", true); }
});

function tile(img, { badges = [], actions = [], className = "" } = {}) {
  return el("article", { class: `tile ${className}`, "data-id": img.id },
    el("button", { class: "thumb", "aria-label": `Enlarge ${img.name}`, onclick: () => enlarge(img) },
      img.missing ? el("span", { class: "missing", text: "File missing" })
        : el("img", { src: `thumb/${img.id}`, alt: "", loading: "lazy", decoding: "async" })),
    el("div", { class: "body" },
      el("div", { class: "name", title: img.name, text: img.name }),
      el("div", { class: "meta", title: img.folder, text: img.folder }),
      el("div", { class: "meta", text: photoFacts(img) }),
      badges.length ? el("div", { class: "badges" }, badges) : null,
      snippetNode(img.snippet),
      actions.length ? el("div", { class: "actions" }, actions) : null));
}

function groupPanel(group) {
  // Which photos to keep: starts with LocalSort's suggestion, you can change it.
  const keep = new Set([group.keep]);
  const n = group.images.length;
  const kindLabel = group.kind === "exact" ? "Exact copies" : "Similar shots";
  const panel = el("section", { class: "group", "aria-label": `${kindLabel}, ${n} photos` });
  const tiles = el("div", { class: "tiles" });
  const apply = el("button", { class: "btn primary" });
  const freed = el("span", { class: "muted" });

  function refresh() {
    tiles.replaceChildren(...group.images.map((img) => {
      const kept = keep.has(img.id);
      const toggle = el("button", {
        class: "btn toggle", "aria-pressed": String(kept),
        title: kept ? "Click to remove this one" : "Click to keep this one",
        onclick: () => { kept ? keep.delete(img.id) : keep.add(img.id); refresh(); },
      }, kept ? "Keep" : "Remove");
      const badges = img.id === group.keep ? [el("span", { class: "badge ok", text: "Best" })] : [];
      if (img.blurry) badges.push(el("span", { class: "badge warn", text: "Blurry" }));
      return tile(img, { badges, actions: [toggle], className: kept ? "kept" : "removing" });
    }));
    const removing = group.images.filter((i) => !keep.has(i.id));
    const size = removing.reduce((t, i) => t + (i.size || 0), 0);
    apply.disabled = keep.size === 0;
    apply.textContent = keep.size === 0 ? "Keep at least one"
      : removing.length ? `Move ${removing.length} to Trash` : "Keep all";
    freed.textContent = removing.length ? `Frees ${bytes(size)}` : "";
  }

  apply.addEventListener("click", async () => {
    const remove = group.images.filter((i) => !keep.has(i.id)).map((i) => i.id);
    try {
      await api("api/duplicates/resolve", { keep: [...keep], remove });
      toast(remove.length ? `Moved ${remove.length} photo${remove.length > 1 ? "s" : ""} to Trash` : "Kept all");
      await load();
    } catch (e) { toast(e.message, true); }
  });
  const notDup = el("button", {
    class: "btn ghost",
    onclick: async () => {
      try {
        await api("api/duplicates/dismiss", { ids: group.images.map((i) => i.id) });
        toast("Got it, these won't be flagged again");
        await load();
      } catch (e) { toast(e.message, true); }
    },
  }, "Not duplicates");

  refresh();
  panel.append(
    el("header", { class: "group-head" },
      el("strong", { text: kindLabel }), el("span", { class: "muted", text: ` · ${n} photos` })),
    tiles,
    el("footer", { class: "group-foot" }, freed, notDup, apply));
  return panel;
}

async function act(img, action, message) {
  try {
    await api(`api/images/${img.id}/${action}`, {});
    toast(message);
    await load();
  } catch (e) { toast(e.message, true); }
}

function cleanupTile(img) {
  if (state.view === "search") {
    const badges = [el("span", { class: "badge", text: label(img.category) })];
    if (img.why === "maybe") badges.push(el("span", { class: "badge", text: "Weak match" }));
    if (img.sensitive) badges.push(el("span", { class: "badge warn", text: "Sensitive" }));
    return tile(img, { badges, actions: [textButton(img)].filter(Boolean) });
  }
  if (state.view === "trash") {
    return tile(img, {
      actions: [el("button", { class: "btn primary", onclick: () => act(img, "restore", "Restored") }, "Restore")],
    });
  }
  return tile(img, {
    badges: [el("span", { class: "badge warn", text: `Sharpness ${Math.round(img.sharpness)}` })],
    actions: [
      el("button", { class: "btn", onclick: () => act(img, "sharp", "Kept. It won't be flagged again") }, "Keep"),
      el("button", { class: "btn danger", onclick: () => act(img, "trash", "Moved to Trash") }, "Move to Trash"),
    ],
  });
}

// ---------------------------------------------------------------- people
function openPerson(id) {
  state.personId = id;
  setView("person");
}

function peoplePanel() {
  const p = state.people;
  if (!p.enabled) {
    return el("section", { class: "group locked-panel" },
      el("p", { text: "Run this once in a terminal to find faces in your photos and group them. "
        + "Afterwards, new photos are added when you sort or watch with --faces." }),
      el("pre", { class: "cmd", text: `localsort faces "${state.summary.dest}"` }),
      el("p", { class: "muted", text: "Faces are compared only on this computer. You can delete "
        + "all face data at any time with: localsort faces --forget" }));
  }
  if (!p.people.length) {
    return el("p", { class: "muted", text: "No one appears in more than one photo yet." });
  }
  return el("div", { class: "people-grid", role: "list" }, p.people.map((person) =>
    el("button", { class: "person", role: "listitem", onclick: () => openPerson(person.id),
      "aria-label": `${person.name || "Unnamed person"}, ${person.photos} photos` },
      el("img", { src: `face/${person.cover_face}`, alt: "", loading: "lazy" }),
      el("span", { class: person.name ? "person-name" : "person-name unnamed",
        text: person.name || "Add a name" }),
      el("span", { class: "muted", text: `${person.photos} photo${person.photos === 1 ? "" : "s"}` }))));
}

function personPanel() {
  const p = state.people;
  const input = el("input", { id: "person-name", value: p.name || "", maxlength: "80",
    placeholder: "Who is this?", autocomplete: "off", "aria-label": "Name" });
  const save = el("button", { class: "btn primary", type: "submit" }, "Save name");
  const form = el("form", { class: "unlock-form name-form" }, input, save);
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api(`api/people/${p.id}/name`, { name: input.value });
      toast(input.value.trim() ? `Named ${input.value.trim()}` : "Name removed");
      await load();
    } catch (ex) { toast(ex.message, true); }
  });
  const merge = el("select", { "aria-label": "Same person as another group" },
    el("option", { value: "", text: "Same person as…" }),
    p.others.map((o) => el("option", { value: String(o.id), text: o.name || `Unnamed person ${o.id}` })));
  merge.addEventListener("change", async () => {
    const into = Number(merge.value);
    if (!into) return;
    try {
      await api(`api/people/${p.id}/merge`, { into });
      toast("Joined the two groups");
      openPerson(into);
    } catch (ex) { toast(ex.message, true); }
  });
  const back = el("button", { class: "btn ghost", onclick: () => setView("people") }, "← All people");
  const tiles = p.images.map((img) => tile(img, {
    actions: [el("button", { class: "btn", title: "Take this photo out of this person's group",
      onclick: async () => {
        try {
          await api(`api/faces/${img.face_id}/not-this-person`, {});
          toast("Removed. It won't be added back to this person.");
          if (p.images.length <= 2) setView("people"); else await load();
        } catch (ex) { toast(ex.message, true); }
      } }, "Not this person")],
  }));
  return el("div", {},
    el("div", { class: "person-bar" }, back, form, merge),
    el("div", { class: "grid" }, tiles));
}

// ---------------------------------------------------------------- locked folder
async function lockPhoto(img) {
  try {
    const res = await api(`api/images/${img.id}/lock`, {});
    const still = res.still_unlocked || [];
    if (still.length) {
      toast(`Locked. An unlocked copy still exists: ${still.join(", ")}`, true);
    } else {
      toast("Locked and encrypted");
    }
    await load();
  } catch (e) { toast(e.message, true); }
}

function lockedPanel() {
  const l = state.locked;
  if (!l.set_up) {
    return el("section", { class: "group locked-panel" },
      el("p", { text: "To set up the locked folder, run this once in a terminal. You'll choose a "
        + "passphrase and get a recovery key to keep somewhere safe:" }),
      el("pre", { class: "cmd", text: `localsort lock-setup "${state.summary.dest}"` }),
      el("p", { class: "muted", text: "Then lock photos from here (Move to… → Locked folder), or "
        + "lock everything in Documents with: localsort lock --sensitive" }));
  }
  if (!l.open) {
    const input = el("input", { type: "password", id: "vault-pass", autocomplete: "current-password",
      "aria-label": "Passphrase", placeholder: "Passphrase" });
    const err = el("p", { class: "error", role: "alert" });
    const button = el("button", { class: "btn primary", type: "submit" }, "Unlock");
    const form = el("form", { class: "unlock-form" }, input, button);
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!input.value) return;
      button.disabled = true;
      button.textContent = "Unlocking…";
      try {
        await api("api/vault/unlock", { passphrase: input.value });
        input.value = "";
        await load();
      } catch (ex) {
        err.textContent = ex.message;
        input.select();
      } finally {
        button.disabled = false;
        button.textContent = "Unlock";
      }
    });
    setTimeout(() => input.focus(), 0);
    return el("section", { class: "group locked-panel" },
      el("p", { text: "Enter your passphrase to see the locked photos. Forgot it? Use your "
        + "recovery key in the terminal: localsort lock-passphrase --recovery" }),
      form, err);
  }
  const lockNow = el("button", { class: "btn", onclick: async () => {
    await api("api/vault/lock", {});
    toast("Locked");
    await load();
  } }, "Lock now");
  const tiles = l.images.map((img) => tile(img, {
    badges: img.category ? [el("span", { class: "badge", text: img.category })] : [],
    actions: [
      textButton(img),
      el("button", { class: "btn", title: "Decrypt and put it back in its folder",
        onclick: async () => {
          try {
            await api(`api/images/${img.id}/unlock-file`, {});
            toast(`Moved ${img.name} out of the locked folder`);
            await load();
          } catch (e) { toast(e.message, true); }
        } }, "Move out"),
    ].filter(Boolean),
  }));
  return el("div", {},
    el("div", { class: "locked-bar" }, lockNow),
    l.images.length ? el("div", { class: "grid" }, tiles)
      : el("p", { class: "muted", text: "No photos are locked yet." }));
}

// ---------------------------------------------------------------- actions
async function load() {
  if (!REVIEW_VIEWS.includes(state.view)) {
    const path = state.view === "search" ? `api/search?q=${encodeURIComponent(state.query)}`
      : state.view === "person" ? `api/people/${state.personId}` : `api/${state.view}`;
    // (api/locked answers with the folder's state and, when open, its photos.)
    const [summary, data] = await Promise.all([api("api/summary"), api(path)]);
    state.summary = summary;
    state.groups = data.groups || [];
    state.images = data.images || [];
    state.results = state.view === "search" ? data : null;
    state.locked = state.view === "locked" ? data : null;
    state.people = state.view === "people" || state.view === "person" ? data : null;
    rememberTotal(summary);
    renderSummary();
    renderGrid();
    return;
  }
  const q = state.view === "category"
    ? `view=category&category=${encodeURIComponent(state.category)}` : `view=${state.view}`;
  const [summary, list] = await Promise.all([api("api/summary"), api(`api/images?${q}`)]);
  state.summary = summary;
  state.images = list.images;
  rememberTotal(summary);
  renderSummary();
  renderGrid();
}

// ---------------------------------------------------------------- export
function exportQuery() {
  const q = new URLSearchParams();
  if (state.view === "category") q.set("folder", state.category);
  else if (state.view === "person") q.set("person", String(state.personId));
  else if (state.view === "search") q.set("q", state.query);
  else if (state.view !== "all") return null;
  return q;
}

function updateExportButton() {
  const q = exportQuery();
  const empty = state.view === "category" && state.category === state.summary?.review_folder;
  $("export-btn").hidden = !q || empty;
}

async function openExport(keep = $("export-keep").checked) {
  const q = exportQuery();
  if (!q) return;
  if (keep) q.set("keep_location", "1");
  try {
    const info = await api(`api/export-preview?${q}`);
    $("export-title").textContent = `Export \u201c${info.label}\u201d as ZIP`;
    $("export-summary").textContent = info.files
      ? `${info.files} photo${info.files === 1 ? "" : "s"}, about ${bytes(info.bytes)}. `
        + "The ZIP is saved to your Downloads folder, on this computer."
      : "No photos to export here.";
    const notes = [];
    if (!keep && info.with_location) {
      notes.push(info.with_location === 1
        ? "1 photo records where it was taken. That will be removed (the picture itself doesn't change)."
        : `${info.with_location} photos record where they were taken. That will be removed `
          + "(the pictures themselves don't change).");
    }
    if (info.left_out_names.length) {
      notes.push(`Left out because their location can't be removed without re-saving them: `
        + `${info.left_out_names.join(", ")}. Tick the box above to include them as they are.`);
    }
    if (keep && info.with_location) {
      notes.push("Locations will be kept. Anyone you share this ZIP with can see where the photos were taken.");
    }
    notes.push("Locked photos are never exported.");
    $("export-note").textContent = notes.join(" ");
    $("export-go").disabled = !info.files;
    $("export-go").dataset.href = `export.zip?${q}`;
    if (!$("exportbox").open) $("exportbox").showModal();
  } catch (e) { toast(e.message, true); }
}

$("export-btn").addEventListener("click", () => { $("export-keep").checked = false; openExport(false); });
$("export-keep").addEventListener("change", () => openExport());
$("export-go").addEventListener("click", () => {
  const a = el("a", { href: $("export-go").dataset.href, download: "" });
  document.body.append(a);
  a.click();
  a.remove();
  $("exportbox").close();
  toast("Preparing your ZIP… it will appear in Downloads");
});

function rememberTotal(s) {
  knownTotal = s.total + s.trash.count;
  $("new-photos").hidden = true;
  updateExportButton();
}

function setView(view, category = null) {
  state.view = view;
  state.category = category;
  state.active = 0;
  load().catch((e) => toast(e.message, true));
  window.scrollTo({ top: 0 });
}

let busy = false;
async function decide(img, category) {
  if (busy || img.missing) return;
  if (category === null && img.category === state.summary.review_folder) {
    toast("Pick a folder for this one first.");
    return;
  }
  busy = true;
  try {
    const res = await api(`api/images/${img.id}`, category ? { category } : {});
    state.summary = res.summary;
    const i = state.images.findIndex((x) => x.id === img.id);
    const node = document.querySelector(`.card[data-id="${img.id}"]`);
    const leaves = state.view === "todo"
      || (state.view === "category" && res.image.category !== state.category);
    if (leaves && node) {
      node.classList.add("leaving");
      await new Promise((r) => setTimeout(r, 180));
      state.images.splice(i, 1);
      state.active = Math.min(i, state.images.length - 1);
    } else if (i >= 0) {
      state.images[i] = res.image;
      state.active = Math.min(i + 1, state.images.length - 1);
    }
    renderSummary();
    renderGrid();
    setActive(state.active);
    toast(category && category !== img.category ? `Moved to ${category}` : `Confirmed as ${img.category}`);
  } catch (e) {
    toast(e.message, true);
  } finally {
    busy = false;
  }
}

function enlarge(img) {
  if (img.missing) return;
  const box = $("lightbox");
  const pic = $("lightbox-img");
  pic.src = `image/${img.id}`;
  pic.alt = img.name;
  box.showModal();
}

function askNewFolder() {
  return new Promise((resolve) => {
    const dlg = $("newcat");
    const input = $("newcat-name");
    input.value = "";
    dlg.addEventListener("close", () => {
      const name = input.value.trim();
      resolve(dlg.returnValue === "ok" && name ? name : null);
    }, { once: true });
    dlg.showModal();
    input.focus();
  });
}

// ---------------------------------------------------------------- keyboard
document.addEventListener("keydown", (e) => {
  if (document.querySelector("dialog[open]") || !REVIEW_VIEWS.includes(state.view)) return;
  const tag = (e.target.tagName || "").toLowerCase();
  if (tag === "select" || tag === "input" || e.metaKey || e.ctrlKey || e.altKey) return;
  const img = state.images[state.active];
  const cols = Math.max(1, getComputedStyle($("grid")).gridTemplateColumns.split(" ").length);
  switch (e.key) {
    case "ArrowRight": setActive(state.active + 1); break;
    case "ArrowLeft": setActive(state.active - 1); break;
    case "ArrowDown": setActive(state.active + cols); break;
    case "ArrowUp": setActive(state.active - cols); break;
    case "Enter": if (img && tag !== "button") decide(img, null); else return; break;
    case " ": if (img && tag !== "button") enlarge(img); else return; break;
    case "1": case "2": case "3": {
      const t = img?.top[Number(e.key) - 1];
      if (t) decide(img, t.category);
      break;
    }
    default: return;
  }
  e.preventDefault();
});

for (const v of ["todo", "all", "duplicates", "blurry", "trash", "locked", "people"]) {
  $(`nav-${v}`).addEventListener("click", () => { $("search-input").value = ""; setView(v); });
}

// Photos added by `localsort watch` while this page is open: offer to show them,
// rather than reshuffling the page under your cursor.
let knownTotal = null;
async function checkForNew() {
  if (document.hidden || busy) return;
  try {
    const s = await api("api/summary");
    const total = s.total + s.trash.count;
    if (knownTotal !== null && total > knownTotal) {
      const n = total - knownTotal;
      $("new-photos").textContent = `${n} new photo${n > 1 ? "s" : ""} sorted · Show`;
      $("new-photos").hidden = false;
    }
  } catch { /* the LocalSort window was closed; nothing to do */ }
}
setInterval(checkForNew, 15000);
$("new-photos").addEventListener("click", () => {
  $("new-photos").hidden = true;
  load().catch((e) => toast(e.message, true));
});
$("search-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const q = $("search-input").value.trim();
  if (!q) return;
  state.query = q;
  setView("search");
});
document.addEventListener("keydown", (e) => {
  const tag = (e.target.tagName || "").toLowerCase();
  if (e.key === "/" && tag !== "input" && !document.querySelector("dialog[open]")) {
    e.preventDefault();
    $("search-input").focus();
  }
});
load().catch((e) => toast(e.message, true));
