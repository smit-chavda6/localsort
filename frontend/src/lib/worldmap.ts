import { api } from "./api";

// The map: drawn here from shapes that are part of LocalSort. No map service is
// asked for anything, so nobody learns which places you look at.
type Rings = number[][];
interface Layer<T> { unit: number; land: T; lakes: T; borders: T }
interface World {
  low: Layer<Rings>;
  high: Layer<Record<string, Rings>> & { tile: number };
  countries: [string, number, number, number][];
  cities: [string, number, number, number][];
}
interface Label { name: string; x: number; y: number; rank: number }
/** left, top, right, bottom */
export type Box = [number, number, number, number];
interface Drawn { land: Path2D; lakes: Path2D; borders: Path2D }

/** Where the window looks: x, y from 0 to 1 across the world, z doubles the scale per step. */
export interface Camera { x: number; y: number; z: number }
export const MIN_Z = 1;
export const MAX_Z = 15;
export const worldPx = (z: number) => 256 * 2 ** z;

const LIMIT = 85.0511;
export const toX = (lon: number) => (lon + 180) / 360;
export function toY(lat: number): number {
  const r = (Math.max(-LIMIT, Math.min(LIMIT, lat)) * Math.PI) / 180;
  return (1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2;
}
export const toLat = (y: number) => (Math.atan(Math.sinh(Math.PI * (1 - 2 * y))) * 180) / Math.PI;

const SIZE = 4096; // paths are kept in these units, measured from their tile's corner

function trace(rings: Rings | undefined, unit: number, x0: number, y0: number, close: boolean): Path2D {
  const p = new Path2D();
  for (const r of rings ?? []) {
    let lon = 0;
    let lat = 0;
    for (let i = 0; i < r.length; i += 2) {
      lon += r[i];
      lat += r[i + 1];
      const x = (toX(lon / unit) - x0) * SIZE;
      const y = (toY(lat / unit) - y0) * SIZE;
      if (i) p.lineTo(x, y); else p.moveTo(x, y);
    }
    if (close) p.closePath();
  }
  return p;
}

export class WorldMap {
  private low: Drawn;
  private tiles = new Map<string, { drawn: Drawn; x: number; y: number }>();
  private countries: Label[];
  private cities: Label[];

  private constructor(private data: World) {
    const { unit, land, lakes, borders } = data.low;
    this.low = { land: trace(land, unit, 0, 0, true), lakes: trace(lakes, unit, 0, 0, true), borders: trace(borders, unit, 0, 0, false) };
    const label = ([name, lon, lat, rank]: [string, number, number, number]) => ({ name, x: toX(lon), y: toY(lat), rank });
    this.countries = data.countries.map(label);
    this.cities = data.cities.map(label);
  }

  private static loading: Promise<WorldMap> | null = null;
  static load(): Promise<WorldMap> {
    this.loading ??= api<World>("api/world").then((w) => new WorldMap(w)).catch((e) => { this.loading = null; throw e; });
    return this.loading;
  }

  private tile(lon: number, lat: number) {
    const key = `${lon},${lat}`;
    let t = this.tiles.get(key);
    if (!t) {
      const h = this.data.high;
      const x = toX(lon);
      const y = toY(lat + h.tile);
      const has = h.land[key] || h.lakes[key] || h.borders[key];
      if (!has) return null;
      t = { x, y, drawn: { land: trace(h.land[key], h.unit, x, y, true), lakes: trace(h.lakes[key], h.unit, x, y, true),
                           borders: trace(h.borders[key], h.unit, x, y, false) } };
      this.tiles.set(key, t);
    }
    return t;
  }

  /** Draw what the camera sees. `covered`: boxes under photo markers, where a name would be cut off. */
  draw(ctx: CanvasRenderingContext2D, w: number, h: number, dpr: number, cam: Camera, css: CSSStyleDeclaration, covered: Box[]) {
    const color = (n: string) => css.getPropertyValue(n).trim();
    const [sea, land, border, ink, halo] = ["--sea", "--land", "--border", "--map-ink", "--land"].map(color);
    const px = worldPx(cam.z);
    const left = cam.x - w / 2 / px;
    const top = cam.y - h / 2 / px;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.fillStyle = sea;
    ctx.fillRect(0, 0, w, h);
    const k = px / SIZE;
    const paint = (d: Drawn, x: number, y: number) => {
      ctx.setTransform(dpr * k, 0, 0, dpr * k, dpr * (x - left) * px, dpr * (y - top) * px);
      ctx.fillStyle = land;
      ctx.fill(d.land, "evenodd");
      ctx.fillStyle = sea;
      ctx.fill(d.lakes, "evenodd");
    };
    const outline = (d: Drawn, x: number, y: number) => {
      ctx.setTransform(dpr * k, 0, 0, dpr * k, dpr * (x - left) * px, dpr * (y - top) * px);
      ctx.strokeStyle = border;
      ctx.lineWidth = Math.min(1.6, 0.7 + cam.z * 0.09) / k;
      ctx.stroke(d.borders);
    };
    // The world repeats sideways, so there's no edge in the Pacific.
    const first = Math.floor(left);
    const last = Math.floor(left + w / px);
    for (let copy = first; copy <= last; copy++) {
      if (cam.z < 4) { paint(this.low, copy, 0); outline(this.low, copy, 0); continue; }
      const T = this.data.high.tile;
      const see: { t: NonNullable<ReturnType<WorldMap["tile"]>>; x: number }[] = [];
      const lon0 = Math.max(-180, Math.floor(((left - copy) * 360 - 180) / T) * T);
      const lon1 = Math.min(180 - T, (left - copy + w / px) * 360 - 180);
      const lat0 = Math.max(-90, Math.floor(toLat(top + h / px) / T) * T);
      const lat1 = Math.min(90 - T, toLat(top));
      for (let lon = lon0; lon <= lon1; lon += T) for (let lat = lat0; lat <= lat1; lat += T) {
        const t = this.tile(lon, lat);
        if (t) see.push({ t, x: copy + t.x });
      }
      for (const { t, x } of see) paint(t.drawn, x, t.y);
      for (const { t, x } of see) outline(t.drawn, x, t.y);
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    this.labels(ctx, w, h, cam, left, top, px, ink, halo, first, last, covered);
  }

  private labels(ctx: CanvasRenderingContext2D, w: number, h: number, cam: Camera, left: number, top: number,
                 px: number, ink: string, halo: string, first: number, last: number, covered: Box[]) {
    const taken: Box[] = [...covered];
    const font = getComputedStyle(document.body).fontFamily;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.lineJoin = "round";
    const write = (l: Label, size: number, weight: number, dot: boolean) => {
      for (let copy = first; copy <= last; copy++) {
        const x = (l.x + copy - left) * px;
        const y = (l.y - top) * px;
        if (x < -60 || x > w + 60 || y < 8 || y > h - 8) continue;
        ctx.font = `${weight} ${size}px ${font}`;
        const tw = ctx.measureText(l.name).width;
        const ty = dot ? y - size * 0.95 : y;
        const box: Box = [x - tw / 2 - 8, ty - size * 0.8, x + tw / 2 + 8, (dot ? y : ty) + size * 0.8];
        if (box[0] < 0 || box[2] > w) continue;
        if (taken.some((b) => box[0] < b[2] && box[2] > b[0] && box[1] < b[3] && box[3] > b[1])) continue;
        taken.push(box);
        ctx.strokeStyle = halo;
        ctx.lineWidth = 3.5;
        ctx.strokeText(l.name, x, ty);
        ctx.fillStyle = ink;
        ctx.fillText(l.name, x, ty);
        if (dot) { ctx.beginPath(); ctx.arc(x, y, 2.2, 0, 7); ctx.fill(); }
      }
    };
    if (cam.z < 6.5) for (const c of this.countries) if (c.rank <= cam.z + 0.4) write(c, c.rank <= 2 ? 14 : 13, 600, false);
    if (cam.z >= 4) for (const c of this.cities) if (c.rank <= (cam.z - 3) * 1.9) write(c, 13, 400, true);
  }
}

/** A round distance and how many pixels it takes, for the scale bar. */
export function scale(cam: Camera): { px: number; text: string } {
  const metres = (40075016.7 * Math.cos((toLat(cam.y) * Math.PI) / 180)) / worldPx(cam.z);
  const most = metres * 110;
  const p = 10 ** Math.floor(Math.log10(most));
  const m = most >= 5 * p ? 5 * p : most >= 2 * p ? 2 * p : p;
  return { px: m / metres, text: m >= 1000 ? `${m / 1000} km` : `${m} m` };
}
