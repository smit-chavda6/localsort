import release from "./release.json";

/** LocalSort in the Microsoft Store. */
export const store = "https://apps.microsoft.com/detail/9P4W172DMLDB";

/** The address of a file of this release. It names the version, so it keeps working when a newer one comes out. */
export const get = (file: string) => `${release.repo}/releases/download/v${release.version}/${file}`;
