import { api, plural } from "./api";
import { folderLabel } from "./folders";
import { mark, say, t } from "./i18n.svelte";
import { restamp } from "./stamps.svelte";
import { app } from "./state.svelte";
import type { Edit, Photo, Summary } from "./types";

type Result = { image: Photo; summary: Summary };

/** Folder name for reading: "Travel › Beaches", or "Unsure" for the holding folder. */
export function label(category: string): string {
  return category === app.summary?.review_folder ? t("Unsure") : folderLabel(category);
}

/** Keep a photo where it is (category null) or move it to another folder. */
export async function file(photo: Photo, category: string | null): Promise<Photo> {
  const before = { category: photo.category, reviewed: photo.reviewed, corrected_from: photo.corrected_from };
  const res = await api<Result>(`api/images/${photo.id}`, category ? { category } : {});
  app.summary = res.summary;
  const moved = category !== null && category !== photo.category;
  if (moved) app.remember(category);
  const said = moved ? t("Moved to {folder}", { folder: label(category) }) : t("Kept in {folder}", { folder: label(photo.category) });
  app.notify(said, {
    undo: { label: said.charAt(0).toLowerCase() + said.slice(1),
            run: async () => (await api<Result>(`api/images/${photo.id}/undo`, before)).image },
  });
  return res.image;
}

export async function favourite(photo: Photo, on: boolean): Promise<Photo> {
  const res = await api<Result>(`api/images/${photo.id}/favourite`, { on });
  app.summary = res.summary;
  app.notify(on ? t("Added to Favourites") : t("Taken out of Favourites"), {
    undo: { label: on ? t("added to Favourites") : t("taken out of Favourites"),
            run: async () => (await api<Result>(`api/images/${photo.id}/favourite`, { on: !on })).image },
  });
  return res.image;
}

/** Turn or crop a photo; null brings the original back. */
export async function edit(photo: Photo, change: Edit | null): Promise<Photo> {
  type Edited = Result & { before: Edit | null };
  const put = async (e: Edit | null) => {
    const r = await api<Edited>(`api/images/${photo.id}/edit`, { edit: e });
    restamp(photo.id);
    return r;
  };
  const res = await put(change);
  app.summary = res.summary;
  app.notify(change ? t("Saved. The original is kept") : t("The original is back"), {
    undo: { label: t("the last change to the photo"), run: async () => (await put(res.before)).image },
  });
  return res.image;
}

/** List a photo in one more folder, or take it out again. The file stays where it is. */
export async function also(photo: Photo, category: string, on: boolean): Promise<Photo> {
  const res = await api<Result>(`api/images/${photo.id}/also`, { category, on });
  app.summary = res.summary;
  app.notify(t(on ? mark("Also shown in {folder}") : mark("No longer shown in {folder}"), { folder: label(category) }), {
    undo: { label: t(on ? mark("also shown in {folder}") : mark("taken out of {folder}"), { folder: label(category) }),
            run: async () => (await api<Result>(`api/images/${photo.id}/also`, { category, on: !on, undo: true })).image },
  });
  return res.image;
}

export async function trash(photo: Photo): Promise<Photo> {
  const res = await api<Result>(`api/images/${photo.id}/trash`, {});
  app.summary = res.summary;
  app.notify(t("Moved to trash"), {
    undo: { label: t("moved to trash"), run: async () => (await api<Result>(`api/images/${photo.id}/restore`, {})).image },
  });
  return res.image;
}

export async function restore(photo: Photo): Promise<Photo> {
  const res = await api<Result>(`api/images/${photo.id}/restore`, {});
  app.summary = res.summary;
  app.notify(t("Restored to {folder}", { folder: label(res.image.category) }), {
    undo: { label: t("restored"), run: async () => (await api<Result>(`api/images/${photo.id}/trash`, {})).image },
  });
  return res.image;
}

export async function keepSharp(photo: Photo): Promise<Photo> {
  const res = await api<Result>(`api/images/${photo.id}/sharp`, {});
  app.summary = res.summary;
  app.notify(t("Kept. It won't be listed as blurry again"));
  return res.image;
}

export async function lock(photo: Photo): Promise<void> {
  const res = await api<{ still_unlocked: string[]; summary: Summary }>(`api/images/${photo.id}/lock`, {});
  app.summary = res.summary;
  if (res.still_unlocked.length) {
    app.notify(t("Locked. An unlocked copy still exists: {files}", { files: res.still_unlocked.join(", ") }), { error: true });
  } else {
    app.notify(t("Locked and encrypted"));
  }
}

export async function moveOutOfLocked(photo: Photo): Promise<void> {
  const res = await api<Result>(`api/images/${photo.id}/unlock-file`, {});
  app.summary = res.summary;
  app.notify(t("Moved {name} out of the locked folder", { name: photo.name }));
}

export async function notThisPerson(photo: Photo): Promise<void> {
  if (photo.face_id === undefined) return;
  await api(`api/faces/${photo.face_id}/not-this-person`, {});
  app.notify(t("Removed from this person. It won't be added back"));
}

// ---- many photos at once
interface BatchResult {
  done: number[]; failed: { id: number; error: string }[];
  before: { id: number; category: string; reviewed: boolean; corrected_from: string | null }[];
  summary: Summary;
}
export type BatchAction = "file" | "trash" | "restore" | "sharp" | "lock" | "favourite" | "unfavourite";

export async function batch(action: BatchAction, ids: number[], category: string | null = null,
                            onundo?: () => void): Promise<boolean> {
  if (!ids.length) return false;
  try {
    const r = await api<BatchResult>("api/batch", { action, ids, ...(category ? { category } : {}) });
    const n = plural(r.done.length, "photo");
    const said = {
      file: category ? t("Moved {photos} to {folder}", { photos: n, folder: label(category) }) : t("Confirmed {photos}", { photos: n }),
      trash: t("Moved {photos} to trash", { photos: n }), restore: t("Restored {photos}", { photos: n }), sharp: t("Kept {photos}", { photos: n }), lock: t("Locked and encrypted {photos}", { photos: n }),
      favourite: t("Added {photos} to Favourites", { photos: n }), unfavourite: t("Took {photos} out of Favourites", { photos: n }),
    }[action];
    if (category) app.remember(category);
    const back = { file: { action: "undo", items: r.before }, trash: { action: "restore", ids: r.done },
                   restore: { action: "trash", ids: r.done }, sharp: null, lock: null,
                   favourite: { action: "unfavourite", ids: r.done }, unfavourite: { action: "favourite", ids: r.done } }[action];
    if (r.failed.length) {
      app.notify(t("{done}. {photos} couldn't be changed: {why}", { done: said, photos: plural(r.failed.length, "photo"), why: say(r.failed[0].error) }), { error: true });
    } else {
      app.notify(said, {
        undo: back ? { label: said.charAt(0).toLowerCase() + said.slice(1), run: async () => { await api("api/batch", back); onundo?.(); } } : undefined,
      });
    }
    await app.changed(r.summary);
    return true;
  } catch (e) {
    app.fail(e);
    return false;
  }
}
