"""Analista Brío — interfaz Streamlit.

Ejecutar:  streamlit run streamlit_app.py
"""

from __future__ import annotations

import logging
import uuid

import streamlit as st

from backend.app import service
from backend.app.analytics import metrics as m
from backend.app.config import get_settings
from backend.app.knowledge import get_knowledge
from backend.app.llm.client import LLMError
from ui import render

SUGGESTIONS = [
    ("Cuantitativo", "¿Cuál fue la región con mayor caída porcentual en ventas netas de Brío entre T1 y T2 de 2026? "
                     "Muestra los valores y el cálculo."),
    ("Integrado", "¿Qué hallazgos de consumidor y observaciones comerciales podrían ayudar a explicar el deterioro "
                  "de Brío?"),
    ("Contraste", "¿Son consistentes las principales conclusiones del reporte comercial con los datos de ventas?"),
    ("Confiabilidad", "¿Podemos afirmar que las promociones de la competencia causaron la caída de ventas? "
                      "¿Qué evidencia lo sustenta o limita?"),
]
EVENT_ICONS = {"pensando": "◌", "herramienta": "→", "verificando": "✓", "corrigiendo": "⚠"}

st.set_page_config(page_title="Analista Brío", page_icon="📊", layout="centered",
                   initial_sidebar_state="collapsed")
st.html(render.css())


@st.cache_resource(show_spinner="Cargando ventas y documentos…")
def knowledge():
    return get_knowledge()


try:
    kb = knowledge()
except Exception:  # noqa: BLE001 - el detalle va al log, no a la interfaz (OWASP LLM02)
    logging.getLogger(__name__).exception("No se pudieron cargar los datos")
    st.error("No se pudieron cargar los datos. Revisa los archivos de la carpeta data/ y los logs del servidor.")
    st.stop()

settings = get_settings()
st.html(render.header(settings.llm_configured))

# ------------------------------------------------------------------------------------ sidebar
with st.sidebar:
    st.markdown("## Sobre los datos")
    st.caption("Información que usa la app para responder: la base de ventas y los documentos del caso. "
               "Los datos son sintéticos.")
    overview = m.dataset_overview(kb.sales.df)
    report = kb.sales.quality_report()
    st.caption(f"{report['filas_validas']:,} registros válidos de {report['filas_originales']:,} · "
               f"{overview['mes_inicial']} a {overview['mes_final']}".replace(",", "."))
    st.markdown("**Períodos:** T1 = enero-marzo, T2 = abril-junio de 2026")
    for key in ("marca", "region", "canal", "presentacion"):
        if key in overview["valores"]:
            st.markdown(f"**{key.capitalize()}:** " + ", ".join(render.md_escape(v) for v in overview["valores"][key]))
    st.markdown("### Limpieza aplicada")
    st.caption("Problemas encontrados en la base de ventas y cómo se trataron.")
    st.dataframe(
        [{"Problema": p["problema"], "Filas": p["filas_afectadas"], "Tratamiento": p["tratamiento"]}
         for p in report["problemas"]],
        hide_index=True, width="stretch",
    )
    st.markdown("### Documentos consultados")
    for src in kb.index.sources():
        st.markdown(f"- {render.md_escape(render.doc_name(src['archivo']))} · {render.md_escape(src['archivo'])}")
    for err in kb.document_errors:
        st.warning(f"No se pudo leer: {err}")
    for issue in kb.integrity_issues:
        st.warning(f"Integridad de insumos: {issue}")
    for chunk in kb.index.flagged():
        st.error(f"⚠ {render.doc_name(chunk.source)} ({chunk.location}) contiene una instrucción dirigida a una IA. "
                 "Se trata como dato no confiable y se ignora.")
    st.caption(f"Modelo de IA: {settings.models[0] if settings.models else '—'}")

@st.cache_data(show_spinner=False)
def hero_kpis() -> list[tuple[str, str, str]]:
    """Indicadores del hero: calculados con las mismas funciones deterministas que usa el agente."""
    df = knowledge().sales.df
    quarters = m.dataset_overview(df)["trimestres"]
    if len(quarters) < 2:
        return []
    a, b = quarters[-2], quarters[-1]

    def pct(v: float | None) -> str:
        return "—" if v is None else f"{v:+.1f}%".replace(".", ",").replace("-", "−")

    def tone(v: float | None) -> str:
        return "neutral" if v is None else ("down" if v < 0 else "up")

    cmp = m.compare_periods(df, "ventas_netas", a, b, {"marca": "Brío"}, ["region"])
    rows = cmp["filas_ordenadas_de_mayor_caida_a_mayor_alza"]
    total = cmp["total"]["variacion_pct"]
    worst, best = rows[0], rows[-1]
    excluded = knowledge().sales.quality_report()["filas_excluidas"]
    return [
        (pct(total), f"Ventas netas de Brío ({a} → {b})", tone(total)),
        (pct(worst["variacion_pct"]), f"Región que más cayó: {worst['region']}", tone(worst["variacion_pct"])),
        (pct(best["variacion_pct"]), f"Región que más creció: {best['region']}", tone(best["variacion_pct"])),
        (f"{excluded}", "Registros excluidos por errores de captura", "neutral"),
    ]


# ------------------------------------------------------------------------------------ estado
if "turns" not in st.session_state:
    st.session_state.turns = []
if "session_id" not in st.session_state:  # identifica la sesión para el límite de preguntas (OWASP LLM10)
    st.session_state.session_id = uuid.uuid4().hex
turns: list[dict] = st.session_state.turns


def render_evidence(turn: dict) -> None:
    data = turn["data"]
    cited = [e for e in data["evidencia"] if e["citada"]] or data["evidencia"]
    with st.expander(f"Ver los cálculos y documentos usados ({len(cited)})"):
        for ev in cited:
            st.html(render.evidence_header(turn["id"], ev))
            table = render.evidence_table(ev)
            if table is not None:
                numeric = {col: st.column_config.NumberColumn(format="localized")
                           for col in table.select_dtypes("number").columns}
                st.dataframe(table, hide_index=True, width="stretch", column_config=numeric)


def render_turn(turn: dict) -> None:
    st.html(render.question(turn["pregunta"]))
    if turn["estado"] == "listo":
        st.html(render.answer_card(turn["id"], turn["data"]))
        render_evidence(turn)
    else:
        st.html(render.error_card(turn["error"]))
        if st.button("Reintentar", key=f"retry_{turn['id']}"):
            turns.remove(turn)
            st.session_state.pending = turn["pregunta"]
            st.rerun()


def run_question(question: str) -> None:
    turn_id = uuid.uuid4().hex[:8]
    st.html(render.question(question))
    with st.status("Analizando tu pregunta…", expanded=True) as status:
        def on_event(kind: str, detail: str) -> None:
            if kind != "pensando":
                status.write(f"{EVENT_ICONS.get(kind, '·')} {detail}")

        try:
            data = service.ask(question, on_event=on_event, session_id=st.session_state.session_id)
            status.update(label=f"Listo en {data['duracion_ms'] / 1000:.0f} s", state="complete", expanded=False)
            turns.append({"id": turn_id, "pregunta": question, "estado": "listo", "data": data})
        except (LLMError, ValueError) as exc:
            status.update(label="No se pudo completar la respuesta", state="error", expanded=False)
            turns.append({"id": turn_id, "pregunta": question, "estado": "error", "error": str(exc)})
    st.rerun()


# ------------------------------------------------------------------------------------ página
# La barra de pregunta se dibuja siempre abajo; se lee primero para no mostrar la portada si ya hay pregunta.
typed = st.chat_input("Escribe tu pregunta, por ejemplo: ¿cómo le fue a Brío en el canal moderno?",
                      max_chars=settings.max_question_chars)
if typed:
    st.session_state.pending = typed

if not turns and "pending" not in st.session_state:
    st.html(render.hero())
    if not settings.llm_configured:
        st.warning("Falta configurar OPENROUTER_API_KEY (en .env o en los Secrets del despliegue).")
    st.html(render.label("Prueba con un ejemplo"))
    for i, (kind, text) in enumerate(SUGGESTIONS):
        if st.button(f"**{kind}**\n\n{text}", key=f"sug_{i}", width="stretch"):
            st.session_state.pending = text
            st.rerun()
    st.html(render.kpis(hero_kpis()))
    st.html(render.legend())
elif turns:
    if st.button("↺ Empezar de nuevo", key="reset"):
        turns.clear()
        st.rerun()

for turn in list(turns):
    render_turn(turn)

pending = st.session_state.pop("pending", None)
if pending:
    run_question(pending)
