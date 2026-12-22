// Talks only to the LocalSort process on this computer (same origin, enforced by
// the page's Content-Security-Policy). Changes carry a header that other
// websites' scripts can't send.
export class ApiError extends Error {
  constructor(message: string, readonly status: number) { super(message); }
}

export async function api<T>(path: string, body?: unknown): Promise<T> {
  const init: RequestInit = body === undefined
    ? { cache: "no-store", credentials: "same-origin" }
    : {
        method: "POST", cache: "no-store", credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-LocalSort": "1" },
        body: JSON.stringify(body),
      };
  const res = await fetch(path, init);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError((data as { error?: string }).error || `Request failed (${res.status})`, res.status);
  return data as T;
}

export function bytes(n: number | null | undefined): string {
  if (!n) return "0 MB";
  const units = ["B", "KB", "MB", "GB"];
  let i = 0;
  let v = n;
  while (v >= 1024 && i < units.length - 1) { v /= 1024; i++; }
  return `${v < 10 && i ? v.toFixed(1) : Math.round(v)} ${units[i]}`;
}

export function pct(x: number): string {
  return `${Math.round(x * 100)}%`;
}

export function plural(n: number, one: string, many = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`;
}

/** Thumbnail address, big enough for `side` CSS pixels on this screen. */
export function thumb(id: number, side: number): string {
  return `thumb/${id}?s=${Math.ceil(side * Math.min(3, window.devicePixelRatio || 1))}`;
}

export function takenDate(iso: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "" :
    d.toLocaleDateString(undefined, { year: "numeric", month: "long", day: "numeric" });
}
