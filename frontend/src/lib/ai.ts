import { api, ApiError } from "./api";
import type { AiAnswer, Photo } from "./types";

/** What to say about a checked picture. Careful words: the detector guesses. */
export function aiSays(a: AiAnswer): { title: string; more: string } {
  switch (a.verdict) {
    case "made": return { title: "Made with AI", more: `The file says so itself${a.by ? ` (${a.by})` : ""}.` };
    case "edited": return { title: "Edited with AI", more: "The file says so itself. Part of it may be a real photo." };
    case "likely": return { title: "Likely made with AI", more: "It looks like AI pictures do. That's a guess, not proof." };
    case "maybe": return { title: "Can't tell", more: "It has some signs of AI, but not enough to say." };
    case "small": return { title: "Too small to tell", more: "The picture has too few pixels to judge." };
    default: return { title: "No signs of AI", more: "That's no proof it's real: some AI pictures aren't recognised." };
  }
}

export const checkPhoto = async (p: Photo) => (await api<{ image: Photo }>(`api/images/${p.id}/ai`, {})).image;

/** Check a picture that isn't in the library. It goes only to LocalSort on this computer, which doesn't keep it. */
export async function checkFile(file: File): Promise<AiAnswer> {
  const res = await fetch("api/ai/check", {
    method: "POST", cache: "no-store", credentials: "same-origin",
    headers: { "Content-Type": "application/octet-stream", "X-LocalSort": "1" }, body: file,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError((data as { error?: string }).error || `Request failed (${res.status})`, res.status);
  return data as AiAnswer;
}
