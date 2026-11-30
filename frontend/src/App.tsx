import { AnimatePresence, motion } from "motion/react";
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";
import { AnswerCard } from "./components/AnswerCard";
import { AskBar } from "./components/AskBar";
import { EvidenceItem } from "./components/EvidenceItem";
import { Sheet } from "./components/Sheet";
import { SourcesPanel } from "./components/SourcesPanel";
import type { Health, Turn } from "./types";

const SUGGESTIONS = [
  { kind: "Cuantitativo", text: "¿Cuál fue la región con mayor caída porcentual en ventas netas de Brío entre T1 y T2 de 2026? Muestra los valores y el cálculo." },
  { kind: "Integrado", text: "¿Qué hallazgos de consumidor y observaciones comerciales podrían ayudar a explicar el deterioro de Brío?" },
  { kind: "Contraste", text: "¿Son consistentes las principales conclusiones del reporte comercial con los datos de ventas?" },
  { kind: "Confiabilidad", text: "¿Podemos afirmar que las promociones de la competencia causaron la caída de ventas? ¿Qué evidencia lo sustenta o limita?" },
];

type SheetState = { kind: "evidence"; turnId: string; focus?: string } | { kind: "sources" } | null;

function LoadingCard() {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const t = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(t);
  }, []);
  return (
    <motion.div className="card loading" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }}
                role="status" aria-live="polite">
      <div className="loading-status">
        <span className="spinner" />
        {seconds < 8 ? "Consultando la base de ventas y los documentos…"
          : seconds < 40 ? "Calculando y contrastando evidencia…"
          : "Verificando cifras. Los modelos gratuitos pueden tardar hasta 2 minutos…"}
        <span style={{ marginLeft: "auto", fontVariantNumeric: "tabular-nums" }}>{seconds} s</span>
      </div>
      <div className="skeleton" />
      <div className="skeleton" style={{ width: "85%" }} />
      <div className="skeleton" style={{ width: "60%" }} />
    </motion.div>
  );
}

export default function App() {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [health, setHealth] = useState<Health | null>(null);
  const [healthError, setHealthError] = useState(false);
  const [sheet, setSheet] = useState<SheetState>(null);
  const [onlyCited, setOnlyCited] = useState(true);
  const endRef = useRef<HTMLDivElement>(null);
  const focusRef = useRef<HTMLElement | null>(null);
  const busy = turns.some((t) => t.estado === "cargando");

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    const check = (attempt = 0) =>
      api.health()
        .then((h) => { setHealth(h); setHealthError(false); })
        .catch(() => {
          setHealthError(true);
          if (attempt < 5) timer = setTimeout(() => check(attempt + 1), 3000); // p. ej. arranque en frío
        });
    check();
    return () => clearTimeout(timer);
  }, []);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns.length]);

  const ask = useCallback(async (pregunta: string, retryId?: string) => {
    const id = retryId ?? crypto.randomUUID();
    setTurns((prev) => retryId
      ? prev.map((t) => (t.id === id ? { id, pregunta, estado: "cargando" } : t))
      : [...prev, { id, pregunta, estado: "cargando" }]);
    try {
      const data = await api.ask(pregunta);
      setTurns((prev) => prev.map((t) => (t.id === id ? { id, pregunta, estado: "listo", data } : t)));
    } catch (e) {
      const error = e instanceof Error ? e.message : "Error inesperado";
      setTurns((prev) => prev.map((t) => (t.id === id ? { id, pregunta, estado: "error", error } : t)));
    }
  }, []);

  const closeSheet = useCallback(() => setSheet(null), []);
  const sheetTurn = sheet?.kind === "evidence" ? turns.find((t) => t.id === sheet.turnId) : undefined;

  useEffect(() => {
    if (sheet?.kind === "evidence" && sheet.focus) {
      const t = setTimeout(() => focusRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 350);
      return () => clearTimeout(t);
    }
  }, [sheet]);

  return (
    <>
      <header className="header material">
        <div className="brand">
          <img className="brand-mark" src="/favicon.svg" alt="" />
          <div style={{ minWidth: 0 }}>
            <div className="brand-title">Analista Brío</div>
            <div className="brand-sub">Ventas + investigación de consumidor + reportes, con evidencia verificable</div>
          </div>
        </div>
        <div className="header-actions">
          <button className="pill pressable" onClick={() => setSheet({ kind: "sources" })}
                  title={health ? `${health.registros_ventas} registros · ${health.fragmentos_documentos} fragmentos` : undefined}>
            <span className={`dot ${healthError || (health && !health.llm_configurado) ? "bad" : health ? "ok" : ""}`} />
            Datos y fuentes
          </button>
        </div>
      </header>

      <main className="main">
        {turns.length === 0 ? (
          <section className="hero">
            <motion.h1 initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}>
              Pregunta por el desempeño de Brío.
            </motion.h1>
            <motion.p initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.05 }}>
              Cada respuesta separa hechos, hipótesis e información insuficiente, y enlaza el cálculo o documento que la respalda.
            </motion.p>
            {health && !health.llm_configurado && (
              <p className="badge red" style={{ marginTop: 16 }}>Falta configurar OPENROUTER_API_KEY en el servidor.</p>
            )}
            <div className="suggestions">
              {SUGGESTIONS.map((s, i) => (
                <motion.button key={s.kind} className="suggestion pressable" onClick={() => ask(s.text)}
                               initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}
                               transition={{ delay: 0.08 + i * 0.04 }}>
                  <span className="suggestion-kind">{s.kind}</span>
                  <span className="suggestion-text">{s.text}</span>
                </motion.button>
              ))}
            </div>
          </section>
        ) : (
          <div className="thread">
            {turns.map((t) => (
              <div key={t.id} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                <motion.div className="question" initial={{ opacity: 0, scale: 0.96 }} animate={{ opacity: 1, scale: 1 }}
                            style={{ transformOrigin: "bottom right" }}>
                  {t.pregunta}
                </motion.div>
                {t.estado === "cargando" && <LoadingCard />}
                {t.estado === "error" && (
                  <motion.div className="card error-card" initial={{ opacity: 0 }} animate={{ opacity: 1 }} role="alert">
                    <p>{t.error}</p>
                    <button className="pill pressable" onClick={() => ask(t.pregunta, t.id)} disabled={busy}>Reintentar</button>
                  </motion.div>
                )}
                {t.estado === "listo" && (
                  <AnswerCard data={t.data} onOpenEvidence={(focus) => {
                    setOnlyCited(!focus || t.data.evidencia.find((e) => e.id === focus)?.citada !== false);
                    setSheet({ kind: "evidence", turnId: t.id, focus });
                  }} />
                )}
              </div>
            ))}
          </div>
        )}
        <div ref={endRef} />
      </main>

      <AskBar disabled={busy} onAsk={(q) => ask(q)} />

      <AnimatePresence>
        {sheet?.kind === "sources" && (
          <Sheet key="sources" title="Datos y fuentes" onClose={closeSheet}>
            <SourcesPanel />
          </Sheet>
        )}
        {sheet?.kind === "evidence" && sheetTurn?.estado === "listo" && (
          <Sheet key="evidence" title="Evidencia" onClose={closeSheet} toolbar={
            <div className="segmented" role="tablist">
              {[true, false].map((v) => (
                <button key={String(v)} role="tab" aria-selected={onlyCited === v} onClick={() => setOnlyCited(v)}>
                  {onlyCited === v && <motion.span layoutId="seg" className="seg-bg" />}
                  <span>{v ? "Citada" : "Toda la consultada"}</span>
                </button>
              ))}
            </div>
          }>
            {sheetTurn.data.evidencia.filter((e) => !onlyCited || e.citada).map((ev) => (
              <EvidenceItem key={ev.id} ev={ev} focused={ev.id === sheet.focus}
                            ref={ev.id === sheet.focus ? (el) => { focusRef.current = el; } : undefined} />
            ))}
          </Sheet>
        )}
      </AnimatePresence>
    </>
  );
}
