import { useEffect, useState } from "react";
import { api } from "../api";
import type { Sources } from "../types";
import { DataTable } from "./EvidenceItem";
import { formatValue } from "../format";

export function SourcesPanel() {
  const [data, setData] = useState<Sources | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.sources().then(setData).catch((e: Error) => setError(e.message));
  }, []);

  if (error) return <p className="ev-kv">{error}</p>;
  if (!data) return <div className="loading"><div className="skeleton" /><div className="skeleton" style={{ width: "70%" }} /></div>;

  const q = data.calidad_datos;
  return (
    <>
      <article className="ev">
        <div className="ev-head"><span className="ev-title">Base de ventas</span></div>
        <div className="ev-kv">
          {formatValue(q.filas_validas)} registros válidos de {formatValue(q.filas_originales)} ·
          {" "}{data.datos.fecha_min} a {data.datos.fecha_max} · Trimestres: {data.datos.trimestres.join(", ")}
        </div>
        {Object.entries(data.datos.valores).map(([k, vals]) => (
          <div key={k} className="ev-kv"><b>{k}:</b> {vals.join(", ")}</div>
        ))}
      </article>

      <article className="ev">
        <div className="ev-head">
          <span className="ev-title">Calidad de datos</span>
          <span className="badge orange">{formatValue(q.filas_excluidas)} filas excluidas</span>
        </div>
        <DataTable rows={q.problemas.map((p) => ({
          problema: p.problema, filas: p.filas_afectadas, tratamiento: p.tratamiento,
        }))} />
      </article>

      <article className="ev">
        <div className="ev-head"><span className="ev-title">Documentos indexados</span></div>
        <DataTable rows={data.documentos.map((d) => ({ archivo: d.archivo, fragmentos: d.fragmentos }))} />
        {data.errores_documentos.length > 0 && (
          <div className="ev-kv">No se pudieron leer: {data.errores_documentos.join("; ")}</div>
        )}
      </article>
    </>
  );
}
