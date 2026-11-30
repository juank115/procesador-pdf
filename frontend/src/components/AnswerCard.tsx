import { motion } from "motion/react";
import type { AskResponse } from "../types";
import { formatDuration } from "../format";

interface Props {
  data: AskResponse;
  onOpenEvidence: (focusId?: string) => void;
}

function Sources({ ids, onOpen }: { ids: string[]; onOpen: (id: string) => void }) {
  if (!ids.length) return null;
  return (
    <span className="chips">
      {ids.map((id) => (
        <button key={id} className={`chip pressable${id.startsWith("D") ? " doc" : ""}`} onClick={() => onOpen(id)}
                aria-label={`Ver fuente ${id}`}>
          {id}
        </button>
      ))}
    </span>
  );
}

function Section({ icon, tone, title, children }: { icon: string; tone: string; title: string; children: React.ReactNode }) {
  return (
    <section className="section">
      <div className="section-head">
        <span className={`section-icon badge ${tone}`} aria-hidden>{icon}</span>
        <span className="section-title">{title}</span>
      </div>
      <ul className="items">{children}</ul>
    </section>
  );
}

const CONFIDENCE = { alto: ["green", "Confianza alta"], medio: ["orange", "Confianza media"], bajo: ["red", "Confianza baja"] } as const;

export function AnswerCard({ data, onOpenEvidence }: Props) {
  const r = data.respuesta;
  const v = data.verificacion;
  const [tone, label] = CONFIDENCE[r.nivel_confianza] ?? CONFIDENCE.medio;
  const open = (id: string) => onOpenEvidence(id);
  const tools = data.traza.filter((t) => t.ok).length;

  return (
    <motion.article className="card" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }}>
      <p className="summary">{r.resumen}</p>

      <div className="meta-row">
        <span className={`badge ${tone}`}>{label}</span>
        {v.aprobada ? (
          <span className="badge green" title="Cada cifra de la respuesta aparece en un cálculo o documento">
            ✓ {v.numeros_revisados} cifras verificadas
          </span>
        ) : (
          <span className="badge orange" title="Cifras que no aparecen en ninguna evidencia">
            ⚠ Cifras sin verificar: {v.numeros_no_verificados.join(", ") || v.fuentes_invalidas.join(", ")}
          </span>
        )}
      </div>

      {r.hechos.length > 0 && (
        <Section icon="✓" tone="green" title="Hechos comprobados">
          {r.hechos.map((h, i) => (
            <li key={i} className="item">{h.texto}<Sources ids={h.fuentes} onOpen={open} /></li>
          ))}
        </Section>
      )}

      {r.contradicciones.length > 0 && (
        <Section icon="≠" tone="red" title="Contradicciones">
          {r.contradicciones.map((c, i) => (
            <li key={i} className="item">{c.descripcion}<Sources ids={c.fuentes} onOpen={open} /></li>
          ))}
        </Section>
      )}

      {r.hipotesis.length > 0 && (
        <Section icon="?" tone="orange" title="Hipótesis (no demostradas)">
          {r.hipotesis.map((h, i) => (
            <li key={i} className="item">
              {h.texto}<Sources ids={h.fuentes} onOpen={open} />
              {(h.evidencia_a_favor.length > 0 || h.evidencia_en_contra.length > 0) && (
                <div className="item-sub">
                  {h.evidencia_a_favor.length > 0 && <div><b>A favor:</b> {h.evidencia_a_favor.join(" · ")}</div>}
                  {h.evidencia_en_contra.length > 0 && <div><b>En contra:</b> {h.evidencia_en_contra.join(" · ")}</div>}
                </div>
              )}
            </li>
          ))}
        </Section>
      )}

      {r.informacion_insuficiente.length > 0 && (
        <Section icon="…" tone="gray" title="Información insuficiente">
          {r.informacion_insuficiente.map((t, i) => <li key={i} className="item">{t}</li>)}
        </Section>
      )}

      <div className="footer-meta">
        <button className="link-btn pressable" onClick={() => onOpenEvidence()}>
          Ver evidencia ({data.evidencia.length})
        </button>
        <span>{tools} consultas a datos y documentos</span>
        <span>{formatDuration(data.duracion_ms)}</span>
        {data.modelo && <span>{data.modelo}</span>}
      </div>
    </motion.article>
  );
}
