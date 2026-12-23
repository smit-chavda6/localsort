export interface Score { category: string; score: number }

/** A photo as the LocalSort server describes it. */
export interface Photo {
  id: number;
  name: string;
  folder: string;
  category: string;
  confidence: number;
  top: Score[];
  scores?: Score[];
  taken: string | null;
  reviewed: boolean;
  corrected_from: string | null;
  learned: boolean;
  sensitive: boolean;
  missing: boolean;
  width?: number | null;
  height?: number | null;
  size?: number | null;
  sharpness?: number | null;
  blurry?: boolean;
  trashed?: boolean;
  has_text?: boolean;
  filed_by_text?: boolean;
  no_text?: boolean;
  /** Filed with the photos taken around the same time. */
  together?: boolean;
  /** Other folders it's listed in. The file is only in `category`. */
  also?: string[];
  locked?: boolean;
  snippet?: { before: string; match: string; after: string } | null;
  why?: "text" | "looks" | "maybe";
  face_id?: number;
  /** Null: not checked. */
  ai?: AiAnswer | null;
}

/** Was it made with AI? "made" and "edited": the file itself says so. The rest are guesses. */
export interface AiAnswer { verdict: "made" | "edited" | "likely" | "maybe" | "unlikely" | "small"; score: number | null; by: string }

export interface Person { id: number; name: string | null; photos: number; cover_face: number }

export interface Summary {
  dest: string;
  counts: Record<string, { total: number; unreviewed: number }>;
  /** Photos in each main folder, each counted once. */
  mains: Record<string, number>;
  categories: string[];
  /** Folders LocalSort created for photos that fit none of the others. */
  new_folders: string[];
  review_folder: string;
  total: number;
  unreviewed: number;
  duplicates: { groups: number; extras: number; reclaimable: number };
  blurry: number;
  trash: { count: number; bytes: number };
  locked: { set_up: boolean; open: boolean; count: number; auto_lock_minutes: number };
  people: number;
}

/** A main folder on the home screen. `covers` is empty for private folders. */
export interface LibraryFolder {
  name: string;
  total: number;
  unreviewed: number;
  covers: number[];
  subs: { name: string; total: number }[];
}

export interface DuplicateGroup { kind: "exact" | "similar"; keep: number; images: Photo[] }

/** Look-alikes waiting to be checked together. `choices` fit the group best, best first. */
export interface QuickGroup { category: string; choices: Score[]; doubtful: number[]; images: Photo[] }
export interface QuickGroups { total: number; photos: number; groups: QuickGroup[] }

export interface SearchResults {
  query: string;
  text: Photo[];
  pictures: Photo[];
  maybe: Photo[];
  people: Person[];
  picture_search: boolean;
}

export type View =
  | { kind: "home" }
  | { kind: "todo" }
  | { kind: "quick" }
  | { kind: "all" }
  | { kind: "map" }
  | { kind: "timeline" }
  /** Photos chosen on the map or the timeline. */
  | { kind: "some"; title: string; lede: string; ids: number[]; from: "map" | "timeline"; month?: string }
  | { kind: "folder"; name: string }
  | { kind: "search"; query: string }
  | { kind: "duplicates" }
  | { kind: "blurry" }
  | { kind: "ai" }
  | { kind: "trash" }
  | { kind: "people" }
  | { kind: "person"; id: number }
  | { kind: "locked" }
  | { kind: "settings" };
