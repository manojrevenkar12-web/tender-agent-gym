const sign = (v: number, s: boolean) => (v < 0 ? "−" : s ? "+" : "");
export const num = (v: number | null | undefined, d = 0, s = false) =>
  v == null ? "–" : sign(v, s) + Math.abs(v).toLocaleString("en-GB", { maximumFractionDigits: d, minimumFractionDigits: d });
export const pct = (v: number | null | undefined, d = 0, s = false) =>
  v == null ? "–" : sign(v, s) + (100 * Math.abs(v)).toFixed(d) + "%";
/** Euros in millions, e.g. €24.2m. */
export const eurm = (v: number | null | undefined, s = false) =>
  v == null ? "–" : sign(v, s) + "€" + (Math.abs(v) / 1e6).toFixed(1) + "m";
export const eurk = (v: number | null | undefined, s = false) =>
  v == null ? "–" : sign(v, s) + "€" + Math.round(Math.abs(v) / 1e3).toLocaleString("en-GB") + "k";
