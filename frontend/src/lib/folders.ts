/** Folder names are "Main" or "Main/Sub". */

export const mainOf = (name: string) => name.split("/")[0];
export const subOf = (name: string) => (name.includes("/") ? name.slice(name.indexOf("/") + 1) : null);

/** "Travel/Beaches" -> "Travel › Beaches", for reading. */
export const folderLabel = (name: string) => name.replace("/", " › ");

export interface FolderGroup<T> {
  main: string;
  /** The main folder itself, when photos sit directly in it. */
  own: T | null;
  subs: { name: string; sub: string; item: T }[];
}

/** Group "Main/Sub" names under their main folder, both sorted A–Z. */
export function groupFolders<T>(entries: [string, T][]): FolderGroup<T>[] {
  const groups = new Map<string, FolderGroup<T>>();
  for (const [name, item] of entries) {
    const main = mainOf(name);
    let g = groups.get(main);
    if (!g) groups.set(main, (g = { main, own: null, subs: [] }));
    const sub = subOf(name);
    if (sub === null) g.own = item;
    else g.subs.push({ name, sub, item });
  }
  const out = [...groups.values()].sort((a, b) => a.main.localeCompare(b.main));
  for (const g of out) g.subs.sort((a, b) => a.sub.localeCompare(b.sub));
  return out;
}
