const nf = new Intl.NumberFormat("es-CO", { maximumFractionDigits: 2 });

export function formatValue(value: unknown): string {
  if (typeof value === "number") return nf.format(value);
  if (value === null || value === undefined) return "—";
  if (Array.isArray(value)) return value.join(", ");
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

export function humanize(key: string): string {
  return key
    .replace(/_pct$/, " (%)")
    .replace(/_pp$/, " (pp)")
    .replace(/_/g, " ")
    .replace(/^./, (c) => c.toUpperCase());
}

export function formatDuration(ms: number): string {
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;
}
