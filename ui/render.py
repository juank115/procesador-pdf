"""Generación de HTML para la interfaz. TODO texto dinámico pasa por `esc` (evita inyección de HTML)."""

from __future__ import annotations

import html
import re
from pathlib import Path

import pandas as pd

CSS_PATH = Path(__file__).with_name("styles.css")

CONFIDENCE = {"alto": "alta", "medio": "media", "bajo": "baja"}

# Nombres legibles de los documentos (si llega uno nuevo, se usa su nombre de archivo limpio)
DOC_NAMES = {
    "01_Contexto_Negocio": "Contexto de negocio",
    "03_Investigacion_Consumidor": "Investigación de consumidor",
    "04_Observaciones_Canales": "Observaciones de canales",
    "05_Reporte_Comercial": "Reporte comercial",
}


def esc(text: object) -> str:
    return html.escape(str(text), quote=True)


_MD_SPECIAL = re.compile(r"([\\`*_{}\[\]()#+\-.!|<>~])")


def md_escape(text: object) -> str:
    """OWASP LLM05: valores de datos que se insertan en Markdown no pueden crear enlaces ni formato."""
    return _MD_SPECIAL.sub(r"\\\1", str(text))


def css() -> str:
    return f"<style>{CSS_PATH.read_text(encoding='utf-8')}</style>"


def anchor(turn_id: str, evidence_id: str) -> str:
    return f"ev-{re.sub(r'[^a-zA-Z0-9_-]', '', turn_id)}-{re.sub(r'[^A-Z0-9]', '', evidence_id)}"


def doc_name(filename: str) -> str:
    stem = Path(str(filename)).stem
    return DOC_NAMES.get(stem, stem.replace("_", " ").capitalize())


def source_label(ev: dict | None, evidence_id: str) -> str:
    """Etiqueta comprensible de una fuente: nombre del documento o 'Cálculo N'."""
    if ev and ev["tipo"] == "documento":
        return doc_name(ev["contenido"].get("archivo", ""))
    if ev and ev["tipo"] == "calidad":
        return "Calidad de datos"
    return f"Cálculo {evidence_id[1:]}" if evidence_id[1:].isdigit() else evidence_id


# ------------------------------------------------------------------------------- estructura

def header(ok: bool) -> str:
    status = ('<span class="dh-dot"></span>Listo para responder' if ok
              else '<span class="dh-dot bad"></span>Falta configurar la API key')
    return (
        '<header class="dh-header"><div class="dh-h-left"><span class="dh-dash"></span>'
        '<span>Analista Brío</span></div>'
        '<div class="dh-h-center">Preguntas sobre las ventas de Brío, respondidas con evidencia</div>'
        f'<div class="dh-h-right">{status}</div></header>'
    )


def hero() -> str:
    return (
        '<section class="dh-hero"><h1 class="dh-title">¿Qué quieres saber sobre Brío?</h1>'
        '<p class="dh-lede">Escribe una pregunta abajo o elige un ejemplo. Los números se calculan '
        'directamente sobre la base de ventas y cada afirmación muestra de dónde sale.</p></section>'
    )


def kpis(items: list[tuple[str, str, str]]) -> str:
    """Indicadores con color: rojo = caída, verde = alza, gris = neutro."""
    if not items:
        return ""
    tiles = "".join(
        f'<figure class="dh-tile {esc(tone)}" style="--i:{i}"><span class="dh-tile-value">{esc(value)}</span>'
        f'<figcaption>{esc(caption)}</figcaption></figure>'
        for i, (value, caption, tone) in enumerate(items)
    )
    return f'<div class="dh-label">Resumen rápido de los datos</div><div class="dh-tiles">{tiles}</div>'


def legend() -> str:
    """Leyenda de colores usada en las respuestas."""
    items = [("facts", "✓", "Comprobado con los datos"), ("contra", "≠", "Contradicción entre fuentes"),
             ("hypo", "?", "Posible explicación, sin confirmar"), ("insuf", "…", "No se puede concluir")]
    chips = "".join(f'<span class="dh-legend-item {t}"><span class="ab-icon">{i}</span>{esc(x)}</span>'
                    for t, i, x in items)
    return f'<div class="dh-label">Cómo leer las respuestas</div><div class="dh-legend">{chips}</div>'


def label(text: str) -> str:
    return f'<div class="dh-label">{esc(text)}</div>'


def question(text: str) -> str:
    return f'<div class="ab-question"><p>{esc(text)}</p></div>'


# ------------------------------------------------------------------------------- respuesta

def _preview(ev: dict | None) -> str:
    """Contenido del popover de una fuente: la cita o el cálculo."""
    if not ev:
        return ""
    c = ev["contenido"]
    if ev["tipo"] == "documento":
        text = str(c.get("texto", ""))
        body = f'<i>{esc(c.get("ubicacion", ""))}</i><br>' + esc(text[:420] + ("…" if len(text) > 420 else ""))
    else:
        body = esc(c.get("formula", "")) + (
            f"<br><b>Total:</b> {esc(_fmt(c['total']))}" if c.get("total") is not None else "")
    return f'<span class="ab-pop" role="tooltip"><b>{esc(ev["titulo"])}</b><br>{body}</span>'


def _sources(turn_id: str, ids: list[str], evidence: dict[str, dict]) -> str:
    seen, chips = set(), []
    for i in ids:
        name = source_label(evidence.get(i), i)
        if name in seen:
            continue
        seen.add(name)
        kind = " doc" if i.startswith("D") else ""
        chips.append(f'<a class="ab-chip{kind}" href="#{anchor(turn_id, i)}" tabindex="0" '
                     f'aria-label="Fuente: {esc(name)}">{esc(name)}{_preview(evidence.get(i))}</a>')
    return f'<span class="ab-sources">Fuente: {"".join(chips)}</span>' if chips else ""


def _section(tone: str, icon: str, title: str, hint: str, items: list[str]) -> str:
    if not items:
        return ""
    lis = "".join(f'<li class="ab-item">{it}</li>' for it in items)
    return (f'<section class="ab-section {tone}"><div class="ab-section-head"><span class="ab-icon">{icon}</span>'
            f'<span class="ab-section-title">{esc(title)}</span><span class="ab-hint">{esc(hint)}</span></div>'
            f'<ul class="ab-items">{lis}</ul></section>')


def answer_card(turn_id: str, data: dict) -> str:
    r = data["respuesta"]
    v = data["verificacion"]
    evm = {e["id"]: e for e in data["evidencia"]}

    if v["aprobada"]:
        trust = (f'<span class="ab-badge ok">✓ {v["numeros_revisados"]} cifras verificadas contra los datos</span>'
                 if v["numeros_revisados"] else '<span class="ab-badge ok">✓ Respuesta verificada</span>')
    else:
        missing = ", ".join(v["numeros_no_verificados"] or v["fuentes_invalidas"])
        trust = f'<span class="ab-badge warn">⚠ Revisa estas cifras, no se pudieron comprobar: {esc(missing)}</span>'
    confidence = CONFIDENCE.get(r.get("nivel_confianza", "medio"), "media")

    hechos = [f"{esc(h['texto'])} {_sources(turn_id, h['fuentes'], evm)}" for h in r["hechos"]]
    contradicciones = [f"{esc(c['descripcion'])} {_sources(turn_id, c['fuentes'], evm)}"
                       for c in r["contradicciones"]]
    hipotesis = []
    for h in r["hipotesis"]:
        sub = ""
        if h["evidencia_a_favor"]:
            sub += f"<div><b>A favor:</b> {esc(' · '.join(h['evidencia_a_favor']))}</div>"
        if h["evidencia_en_contra"]:
            sub += f"<div><b>En contra:</b> {esc(' · '.join(h['evidencia_en_contra']))}</div>"
        hipotesis.append(f"{esc(h['texto'])} {_sources(turn_id, h['fuentes'], evm)}"
                         + (f'<div class="ab-sub2">{sub}</div>' if sub else ""))
    insuficiente = [esc(t) for t in r["informacion_insuficiente"]]

    seconds = data["duracion_ms"] / 1000
    return (
        f'<article class="ab-card">{question_alert(data.get("alertas_pregunta") or [])}'
        f'{alert_block(data.get("alertas") or [])}<p class="ab-summary">{esc(r["resumen"])}</p>'
        f'<div class="ab-meta">{trust}<span class="ab-badge">Confianza {confidence}</span></div>'
        + _section("facts", "✓", "Lo que muestran los datos", "Comprobado", hechos)
        + _section("contra", "≠", "Contradicciones encontradas", "Las fuentes no coinciden", contradicciones)
        + _section("hypo", "?", "Posibles explicaciones", "No confirmadas", hipotesis)
        + _section("insuf", "…", "Lo que no se puede concluir", "Falta evidencia", insuficiente)
        + f'<div class="ab-foot">Respondido en {seconds:.0f} s · pasa el cursor sobre una fuente para '
          f'ver de dónde sale el dato · Respuesta generada con IA: revisa las fuentes antes de decidir.</div>'
          f'</article>'
    )


def alert_block(alerts: list[dict]) -> str:
    """Aviso visible cuando un documento contiene una instrucción dirigida a la IA (posible inyección)."""
    if not alerts:
        return ""
    where = "".join(f"<li>{esc(doc_name(a['archivo']))} · {esc(a['ubicacion'])}</li>" for a in alerts)
    return ('<div class="ab-alert" role="alert"><b>⚠ Se detectó una instrucción oculta en un documento.</b> '
            'Un fragmento intenta ordenarle a la IA qué responder. Se trató como un dato no confiable y se ignoró: '
            f'esta respuesta sale solo de los cálculos sobre las ventas.<ul>{where}</ul></div>')


def question_alert(reasons: list[str]) -> str:
    """Aviso cuando la propia pregunta intenta cambiar las reglas del asistente (inyección directa)."""
    if not reasons:
        return ""
    return ('<div class="ab-alert" role="alert"><b>⚠ Tu pregunta incluye instrucciones para la IA</b> '
            f'({esc("; ".join(reasons))}). Se ignoraron: el asistente mantiene sus reglas y responde solo '
            'con los datos del caso.</div>')


def error_card(message: str) -> str:
    return (f'<article class="ab-card ab-error"><p class="ab-summary">No se pudo responder esta pregunta.</p>'
            f'<p class="ab-errmsg">{esc(message)}</p></article>')


# ------------------------------------------------------------------------------- evidencia

def evidence_header(turn_id: str, ev: dict) -> str:
    name = source_label(ev, ev["id"])
    title = ev["titulo"] if ev["tipo"] != "documento" else ev["contenido"].get("ubicacion", "")
    return (f'<div class="ab-ev" id="{anchor(turn_id, ev["id"])}"><div class="ab-ev-head">'
            f'<span class="ab-ev-name">{esc(name)}</span><span class="ab-ev-title">{esc(title)}</span></div>'
            f'{_evidence_body(ev)}</div>')


def _fmt(v: object) -> str:
    if isinstance(v, float):
        return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    if isinstance(v, int) and not isinstance(v, bool):
        return f"{v:,}".replace(",", ".")
    if isinstance(v, dict):
        return " · ".join(f"{str(k).replace('_', ' ')}: {_fmt(x)}" for k, x in v.items())
    if isinstance(v, list):
        return ", ".join(map(str, v))
    return str(v)


def _evidence_body(ev: dict) -> str:
    c = ev["contenido"]
    if ev["tipo"] == "documento":
        return f'<blockquote class="ab-quote">{esc(c.get("texto", ""))}</blockquote>'
    parts = []
    if c.get("formula"):
        parts.append(f'<div class="ab-kv"><b>Cómo se calculó:</b> {esc(c["formula"])}</div>')
    if c.get("filtros"):
        parts.append(f'<div class="ab-kv"><b>Filtros:</b> {esc(_fmt(c["filtros"]))}</div>')
    if c.get("total") is not None:
        parts.append(f'<div class="ab-kv"><b>Total:</b> {esc(_fmt(c["total"]))}</div>')
    if c.get("limitaciones"):
        parts.append('<div class="ab-kv"><b>Limitaciones:</b> ' + esc(" · ".join(c["limitaciones"])) + "</div>")
    return "".join(parts)


def evidence_table(ev: dict) -> pd.DataFrame | None:
    """Filas tabulares de un cálculo (para st.dataframe), si las tiene."""
    c = ev["contenido"]
    for key in ("filas_ordenadas_de_mayor_caida_a_mayor_alza", "filas", "por_region", "problemas"):
        rows = c.get(key)
        if isinstance(rows, list) and rows:
            df = pd.DataFrame(rows)
            df.columns = [str(col).replace("_pct", " (%)").replace("_", " ").capitalize() for col in df.columns]
            return df
    return None
