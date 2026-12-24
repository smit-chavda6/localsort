import release from "./release.json";

/** The address of a file of this release. It names the version, so it keeps working when a newer one comes out. */
export const get = (file: string) => `${release.repo}/releases/download/v${release.version}/${file}`;
