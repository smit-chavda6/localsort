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
  favourite?: boolean;
  /** How it was turned and cropped. The original is kept. */
  edited?: Edit | null;
}

/** Turned clockwise by `turn` degrees, then cropped to x, y, width, height (fractions). */
export interface Edit { turn: number; crop: [number, number, number, number] | null; hide?: Hidden[] }
/** A covered part: x, y, width, height in fractions of the turned photo, before cropping. */
export type Hidden = [number, number, number, number, "blur" | "solid"]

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
  favourites: number;
  /** Moments with several shots to choose from. */
  best_shots: number;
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

export interface DuplicateGroup {
  kind: "exact" | "similar" | "moment"; keep: number; images: Photo[];
  /** Shots of one moment: what's worth knowing about each. */
  notes?: Record<number, ("eyes" | "soft" | "sharpest")[]>;
}

export interface Place { town: string; region: string; country: string }

/** Photos of a trip, or of a day or two with many photos. */
export interface Trip {
  id: string; name: string; kind: "trip" | "event"; hidden: boolean;
  places: Place[]; subject: string; start: string; end: string; photos: number; covers: number[];
}

/** What a search is narrowed to. Empty parts mean "any". `place` is "town|region|country". */
export interface Filters { people: number[]; place: string; year: number | null; folder: string; favourite: boolean }
export interface FilterOptions {
  people: { id: number; name: string; photos: number; cover_face: number }[];
  places: (Place & { key: string; photos: number })[];
  years: { year: number; photos: number }[];
  favourites: number;
}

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
  /** Filters in use, whether you chose them or they were read from the words. */
  filters: Filters | null;
  /** The words that are left. */
  words: string;
  /** What Hindi or Gujarati words were read as; null if you typed English. */
  english: string | null;
  /** Words LocalSort has no English for. */
  unknown: string[];
}

export type View =
  | { kind: "home" }
  | { kind: "todo" }
  | { kind: "quick" }
  | { kind: "all" }
  | { kind: "map" }
  | { kind: "timeline" }
  /** Photos chosen on the map or the timeline. */
  | { kind: "some"; title: string; lede: string; ids: number[]; from: "map" | "timeline" | "home"; month?: string;
      /** Opened to correct this. */ fix?: "day" | "place" }
  | { kind: "folder"; name: string }
  /** `plain`: names, places and years in the words are just words. */
  | { kind: "search"; query: string; filters?: Filters; plain?: boolean }
  | { kind: "favourites" }
  | { kind: "trips" }
  | { kind: "trip"; id: string }
  | { kind: "best" }
  | { kind: "duplicates" }
  | { kind: "blurry" }
  | { kind: "ai" }
  | { kind: "trash" }
  | { kind: "people" }
  | { kind: "person"; id: number }
  | { kind: "locked" }
  | { kind: "settings" };
