import { api } from "./api";
import { app } from "./state.svelte";
import type { Photo, Summary } from "./types";

type Result = { image: Photo; summary: Summary };

/** "Unsure" for LocalSort's holding folder, the folder name otherwise. */
export function folderLabel(category: string): string {
  return category === app.summary?.review_folder ? "Unsure" : category;
}

/** Keep a photo where it is (category null) or move it to another folder. */
export async function file(photo: Photo, category: string | null): Promise<Photo> {
  const before = {
    category: photo.category, reviewed: photo.reviewed, corrected_from: photo.corrected_from,
  };
  const res = await api<Result>(`api/images/${photo.id}`, category ? { category } : {});
  app.summary = res.summary;
  const moved = category !== null && category !== photo.category;
  const label = moved ? `Moved ${photo.name} to ${category}` : `Kept ${photo.name} in ${folderLabel(photo.category)}`;
  app.notify(moved ? `Moved to ${category}` : `Kept in ${folderLabel(photo.category)}`, {
    undo: { label, run: async () => { await api(`api/images/${photo.id}/undo`, before); } },
  });
  return res.image;
}

export async function trash(photo: Photo): Promise<Photo> {
  const res = await api<Result>(`api/images/${photo.id}/trash`, {});
  app.summary = res.summary;
  app.notify("Moved to trash", {
    undo: { label: `trashed ${photo.name}`, run: async () => { await api(`api/images/${photo.id}/restore`, {}); } },
  });
  return res.image;
}

export async function restore(photo: Photo): Promise<Photo> {
  const res = await api<Result>(`api/images/${photo.id}/restore`, {});
  app.summary = res.summary;
  app.notify(`Restored to ${folderLabel(res.image.category)}`, {
    undo: { label: `restored ${photo.name}`, run: async () => { await api(`api/images/${photo.id}/trash`, {}); } },
  });
  return res.image;
}

export async function keepSharp(photo: Photo): Promise<Photo> {
  const res = await api<Result>(`api/images/${photo.id}/sharp`, {});
  app.summary = res.summary;
  app.notify("Kept. It won't be flagged as blurry again");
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
