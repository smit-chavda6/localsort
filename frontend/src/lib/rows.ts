/** The tallest row height at which photos of these shapes all fit, wrapped, in a width × height space. */
export function rowHeight(shapes: number[], width: number, height: number, gap: number, tallest = 420): number {
  const fits = (h: number) => {
    let rows = 1;
    let x = 0;
    for (const r of shapes) {
      const w = r * h;
      if (w > width) return false;
      if (x && x + gap + w > width) { rows++; x = w; } else x += (x ? gap : 0) + w;
    }
    return rows * h + (rows - 1) * gap <= height;
  };
  let low = 90; // smaller than this can't be judged: let the page scroll instead
  let high = Math.max(low, Math.min(tallest, height));
  if (fits(high)) return Math.floor(high);
  while (high - low > 1) {
    const mid = (low + high) / 2;
    if (fits(mid)) low = mid; else high = mid;
  }
  return Math.floor(low);
}
