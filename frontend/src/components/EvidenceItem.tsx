import { forwardRef } from "react";
import type { Evidencia } from "../types";
import { formatValue, humanize } from "../format";

type Row = Record<string, unknown>;

function DataTable({ rows }: { rows: Row[] }) {
  if (!rows.length) return null;
  const columns = Array.from(new Set(rows.flatMap((r) => Object.keys(r))));
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>{columns.map((c) => <th key={c}>{humanize(c)}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              {columns.map((c) => {
                const v = r[c];
                const signed = /variacion|diferencia|cambio/.test(c) && typeof v === "number";
                return (
                  <td key={c} className={signed ? (v < 0 ? "neg" : v > 0 ? "pos" : "") : typeof v === "string" ? "txt" : ""}>
                    {formatValue(v)}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function rowsOf(content: Row): Row[] {
  for (const key of ["filas_ordenadas_de_mayor_caida_a_mayor_alza", "filas", "por_region", "problemas"]) {
    const v = content[key];
    if (Array.isArray(v) && v.length) return v as Row[];
  }
  return [];
}

function Calculation({ c }: { c: Row }) {
  const total = c.total;
  const filters = c.filtros as Row | undefined;
  return (
    <>
      {typeof c.formula === "string" && <div className="ev-formula">{c.formula}</div>}
      {filters && Object.keys(filters).length > 0 && (
        <div className="ev-kv">Filtros: {Object.entries(filters).map(([k, v]) => `${k} = ${formatValue(v)}`).join(" · ")}</div>
      )}
      {total !== undefined && total !== null && (
        <div className="ev-kv">
          Total:{" "}
          {typeof total === "object"
            ? Object.entries(total as Row).map(([k, v]) => `${humanize(k)}: ${formatValue(v)}`).join(" · ")
            : `${formatValue(total)}${c.unidad ? ` ${c.unidad}` : ""}`}
        </div>
      )}
      {c.registros_usados !== undefined && (
        <div className="ev-kv">
          Registros usados:{" "}
          {typeof c.registros_usados === "object" && c.registros_usados
            ? Object.entries(c.registros_usados as Row).map(([k, v]) => `${k}: ${formatValue(v)}`).join(" · ")
            : formatValue(c.registros_usados)}
        </div>
      )}
      {c.correlacion_pearson_regiones !== undefined && (
        <div className="ev-kv">Correlación (Pearson) entre regiones: {formatValue(c.correlacion_pearson_regiones)}</div>
      )}
      <DataTable rows={rowsOf(c)} />
      {Array.isArray(c.limitaciones) && (
        <ul className="ev-kv">{(c.limitaciones as string[]).map((l) => <li key={l}>{l}</li>)}</ul>
      )}
    </>
  );
}

export const EvidenceItem = forwardRef<HTMLElement, { ev: Evidencia; focused: boolean }>(
  function EvidenceItem({ ev, focused }, ref) {
    const c = ev.contenido as Row;
    return (
      <article ref={ref} id={`ev-${ev.id}`} className={`ev${focused ? " focus" : ""}`}>
        <div className="ev-head">
          <span className={`chip${ev.tipo === "documento" ? " doc" : ""}`}>{ev.id}</span>
          <span className="ev-title">{ev.titulo}</span>
          {!ev.citada && <span className="badge gray">consultada, no citada</span>}
        </div>
        {ev.tipo === "documento" ? (
          <blockquote className="ev-quote">{String(c.texto ?? "")}</blockquote>
        ) : (
          <Calculation c={c} />
        )}
        <details>
          <summary>Ver datos crudos</summary>
          <pre className="json">{JSON.stringify(c, null, 2)}</pre>
        </details>
      </article>
    );
  },
);

export { DataTable };
