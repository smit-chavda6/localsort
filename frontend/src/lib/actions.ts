import { api, plural } from "./api";
import { folderLabel } from "./folders";
import { app } from "./state.svelte";
import type { Photo, Summary } from "./types";

type Result = { image: Photo; summary: Summary };

/** Folder name for reading: "Travel › Beaches", or "Unsure" for the holding folder. */
export function label(category: string): string {
  return category === app.summary?.review_folder ? "Unsure" : folderLabel(category);
}

/** Keep a photo where it is (category null) or move it to another folder. */
export async function file(photo: Photo, category: string | null): Promise<Photo> {
  const before = { category: photo.category, reviewed: photo.reviewed, corrected_from: photo.corrected_from };
  const res = await api<Result>(`api/images/${photo.id}`, category ? { category } : {});
  app.summary = res.summary;
  const moved = category !== null && category !== photo.category;
  if (moved) app.remember(category);
  const said = moved ? `Moved to ${label(category)}` : `Kept in ${label(photo.category)}`;
  app.notify(said, {
    undo: { label: said.charAt(0).toLowerCase() + said.slice(1),
            run: async () => (await api<Result>(`api/images/${photo.id}/undo`, before)).image },
  });
  return res.image;
}

/** List a photo in one more folder, or take it out again. The file stays where it is. */
export async function also(photo: Photo, category: string, on: boolean): Promise<Photo> {
  const res = await api<Result>(`api/images/${photo.id}/also`, { category, on });
  app.summary = res.summary;
  app.notify(on ? `Also shown in ${label(category)}` : `No longer shown in ${label(category)}`, {
    undo: { label: on ? `also shown in ${label(category)}` : `taken out of ${label(category)}`,
            run: async () => (await api<Result>(`api/images/${photo.id}/also`, { category, on: !on, undo: true })).image },
  });
  return res.image;
}

export async function trash(photo: Photo): Promise<Photo> {
  const res = await api<Result>(`api/images/${photo.id}/trash`, {});
  app.summary = res.summary;
  app.notify("Moved to trash", {
    undo: { label: "moved to trash", run: async () => (await api<Result>(`api/images/${photo.id}/restore`, {})).image },
  });
  return res.image;
}

export async function restore(photo: Photo): Promise<Photo> {
  const res = await api<Result>(`api/images/${photo.id}/restore`, {});
  app.summary = res.summary;
  app.notify(`Restored to ${label(res.image.category)}`, {
    undo: { label: "restored", run: async () => (await api<Result>(`api/images/${photo.id}/trash`, {})).image },
  });
  return res.image;
}

export async function keepSharp(photo: Photo): Promise<Photo> {
  const res = await api<Result>(`api/images/${photo.id}/sharp`, {});
  app.summary = res.summary;
  app.notify("Kept. It won't be listed as blurry again");
  return res.image;
}

export async function lock(photo: Photo): Promise<void> {
  const res = await api<{ still_unlocked: string[]; summary: Summary }>(`api/images/${photo.id}/lock`, {});
  app.summary = res.summary;
  if (res.still_unlocked.length) {
    app.notify(`Locked. An unlocked copy still exists: ${res.still_unlocked.join(", ")}`, { error: true });
  } else {
    app.notify("Locked and encrypted");
  }
}

export async function moveOutOfLocked(photo: Photo): Promise<void> {
  const res = await api<Result>(`api/images/${photo.id}/unlock-file`, {});
  app.summary = res.summary;
  app.notify(`Moved ${photo.name} out of the locked folder`);
}

export async function notThisPerson(photo: Photo): Promise<void> {
  if (photo.face_id === undefined) return;
  await api(`api/faces/${photo.face_id}/not-this-person`, {});
  app.notify("Removed from this person. It won't be added back");
}

// ---- many photos at once
interface BatchResult {
  done: number[]; failed: { id: number; error: string }[];
  before: { id: number; category: string; reviewed: boolean; corrected_from: string | null }[];
  summary: Summary;
}
export type BatchAction = "file" | "trash" | "restore" | "sharp" | "lock";

export async function batch(action: BatchAction, ids: number[], category: string | null = null,
                            onundo?: () => void): Promise<boolean> {
  if (!ids.length) return false;
  try {
    const r = await api<BatchResult>("api/batch", { action, ids, ...(category ? { category } : {}) });
    const n = plural(r.done.length, "photo");
    const said = {
      file: category ? `Moved ${n} to ${label(category)}` : `Confirmed ${n}`,
      trash: `Moved ${n} to trash`, restore: `Restored ${n}`, sharp: `Kept ${n}`, lock: `Locked and encrypted ${n}`,
    }[action];
    if (category) app.remember(category);
    const back = { file: { action: "undo", items: r.before }, trash: { action: "restore", ids: r.done },
                   restore: { action: "trash", ids: r.done }, sharp: null, lock: null }[action];
    if (r.failed.length) {
      app.notify(`${said}. ${plural(r.failed.length, "photo")} couldn't be changed: ${r.failed[0].error}`, { error: true });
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
