"""Generación de HTML para la interfaz. TODO texto dinámico pasa por `esc` (evita inyección de HTML)."""

from __future__ import annotations

import html
import re
from pathlib import Path

import pandas as pd

CSS_PATH = Path(__file__).with_name("styles.css")
CONFIDENCE = {"alto": ("green", "Confianza alta"), "medio": ("orange", "Confianza media"),
              "bajo": ("red", "Confianza baja")}


def esc(text: object) -> str:
    return html.escape(str(text), quote=True)


def css() -> str:
    return f"<style>{CSS_PATH.read_text(encoding='utf-8')}</style>"


def anchor(turn_id: str, evidence_id: str) -> str:
    return f"ev-{re.sub(r'[^a-zA-Z0-9_-]', '', turn_id)}-{re.sub(r'[^A-Z0-9]', '', evidence_id)}"


def header(model: str, rows: int, docs: int, ok: bool) -> str:
    status = f"{esc(model.split('/')[-1])} · {rows:,} registros · {docs} fragmentos".replace(",", ".")
    return (
        '<div class="ab-header"><div class="ab-brand"><div class="ab-mark">B</div><div>'
        '<div class="ab-title">Analista Brío</div>'
        '<div class="ab-sub">Ventas + investigación de consumidor + reportes, con evidencia verificable</div>'
        f'</div></div><span class="ab-status"><span class="ab-dot{"" if ok else " bad"}"></span>'
        f'{status if ok else "Falta OPENROUTER_API_KEY"}</span></div>'
    )


def hero() -> str:
    return (
        '<div class="ab-hero"><h1>Pregunta por el desempeño de Brío.</h1>'
        "<p>Cada respuesta separa hechos, hipótesis e información insuficiente, y enlaza el cálculo "
        "o documento que la respalda.</p></div>"
    )


def question(text: str) -> str:
    return f'<div class="ab-question"><span>{esc(text)}</span></div>'


def _preview(ev: dict | None) -> str:
    """Contenido del popover de un chip: la cita o el cálculo, anclado a la fuente."""
    if not ev:
        return ""
    c = ev["contenido"]
    if ev["tipo"] == "documento":
        text = str(c.get("texto", ""))
        body = esc(text[:420] + ("…" if len(text) > 420 else ""))
    else:
        body = esc(c.get("formula", "")) + (f"<br><b>Total:</b> {esc(_fmt(c['total']))}" if c.get("total") is not None else "")
    return f'<span class="ab-pop" role="tooltip"><b>{esc(ev["titulo"])}</b><br>{body}</span>'


def _chips(turn_id: str, ids: list[str], evidence: dict[str, dict]) -> str:
    return "".join(
        f'<a class="ab-chip{" doc" if i.startswith("D") else ""}" href="#{anchor(turn_id, i)}" tabindex="0" '
        f'aria-label="Fuente {esc(i)}">{esc(i)}{_preview(evidence.get(i))}</a>'
        for i in ids
    )


def _section(icon: str, tone: str, title: str, items: list[str]) -> str:
    if not items:
        return ""
    lis = "".join(f'<li class="ab-item">{it}</li>' for it in items)
    return (f'<div class="ab-section"><div class="ab-section-head"><span class="ab-icon ab-badge {tone}">{icon}</span>'
            f'<span class="ab-section-title">{esc(title)}</span></div><ul class="ab-items">{lis}</ul></div>')


def answer_card(turn_id: str, data: dict) -> str:
    r = data["respuesta"]
    v = data["verificacion"]
    tone, label = CONFIDENCE.get(r.get("nivel_confianza", "medio"), CONFIDENCE["medio"])
    if v["aprobada"]:
        check = f'<span class="ab-badge green">✓ {v["numeros_revisados"]} cifras verificadas</span>'
    else:
        missing = ", ".join(v["numeros_no_verificados"] or v["fuentes_invalidas"])
        check = f'<span class="ab-badge orange">⚠ Sin verificar: {esc(missing)}</span>'

    evm = {e["id"]: e for e in data["evidencia"]}
    hechos = [f"{esc(h['texto'])}{_chips(turn_id, h['fuentes'], evm)}" for h in r["hechos"]]
    contradicciones = [f"{esc(c['descripcion'])}{_chips(turn_id, c['fuentes'], evm)}" for c in r["contradicciones"]]
    hipotesis = []
    for h in r["hipotesis"]:
        sub = ""
        if h["evidencia_a_favor"]:
            sub += f"<div><b>A favor:</b> {esc(' · '.join(h['evidencia_a_favor']))}</div>"
        if h["evidencia_en_contra"]:
            sub += f"<div><b>En contra:</b> {esc(' · '.join(h['evidencia_en_contra']))}</div>"
        hipotesis.append(f"{esc(h['texto'])}{_chips(turn_id, h['fuentes'], evm)}"
                         + (f'<div class="ab-sub2">{sub}</div>' if sub else ""))
    insuficiente = [esc(t) for t in r["informacion_insuficiente"]]

    tools = sum(1 for t in data["traza"] if t.get("ok"))
    seconds = data["duracion_ms"] / 1000
    return (
        f'<div class="ab-card"><p class="ab-summary">{esc(r["resumen"])}</p>'
        f'<div class="ab-meta"><span class="ab-badge {tone}">{label}</span>{check}</div>'
        + _section("✓", "green", "Hechos comprobados", hechos)
        + _section("≠", "red", "Contradicciones", contradicciones)
        + _section("?", "orange", "Hipótesis (no demostradas)", hipotesis)
        + _section("…", "gray", "Información insuficiente", insuficiente)
        + f'<div class="ab-foot"><span>{tools} consultas a datos y documentos</span><span>{seconds:.1f} s</span>'
          f'<span>{esc(data.get("modelo") or "")}</span></div></div>'
    )


def error_card(message: str) -> str:
    return f'<div class="ab-card ab-error"><p class="ab-summary">{esc(message)}</p></div>'


# ------------------------------------------------------------------------------- evidencia

def evidence_header(turn_id: str, ev: dict) -> str:
    chip = f'<span class="ab-chip{" doc" if ev["tipo"] == "documento" else ""}">{esc(ev["id"])}</span>'
    extra = "" if ev["citada"] else '<span class="ab-badge gray">consultada, no citada</span>'
    return (f'<div class="ab-ev" id="{anchor(turn_id, ev["id"])}"><div class="ab-ev-head">{chip}'
            f'<span>{esc(ev["titulo"])}</span>{extra}</div>{_evidence_body(ev)}</div>')


def _fmt(v: object) -> str:
    if isinstance(v, float):
        return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    if isinstance(v, int) and not isinstance(v, bool):
        return f"{v:,}".replace(",", ".")
    if isinstance(v, dict):
        return " · ".join(f"{k}: {_fmt(x)}" for k, x in v.items())
    if isinstance(v, list):
        return ", ".join(map(str, v))
    return str(v)


def _evidence_body(ev: dict) -> str:
    c = ev["contenido"]
    if ev["tipo"] == "documento":
        return f'<blockquote class="ab-quote">{esc(c.get("texto", ""))}</blockquote>'
    parts = []
    if c.get("formula"):
        parts.append(f'<div class="ab-formula">{esc(c["formula"])}</div>')
    if c.get("filtros"):
        parts.append(f'<div class="ab-kv">Filtros: {esc(_fmt(c["filtros"]))}</div>')
    if c.get("total") is not None:
        unit = f" {c['unidad']}" if c.get("unidad") and not isinstance(c["total"], dict) else ""
        parts.append(f'<div class="ab-kv">Total: {esc(_fmt(c["total"]))}{esc(unit)}</div>')
    if c.get("registros_usados") is not None:
        parts.append(f'<div class="ab-kv">Registros usados: {esc(_fmt(c["registros_usados"]))}</div>')
    if c.get("correlacion_pearson_regiones") is not None:
        parts.append(f'<div class="ab-kv">Correlación de Pearson entre regiones: '
                     f'{esc(_fmt(c["correlacion_pearson_regiones"]))}</div>')
    if c.get("limitaciones"):
        parts.append('<div class="ab-kv">Limitaciones: ' + esc(" · ".join(c["limitaciones"])) + "</div>")
    return "".join(parts)


def evidence_table(ev: dict) -> pd.DataFrame | None:
    """Filas tabulares de un cálculo (para st.dataframe), si las tiene."""
    c = ev["contenido"]
    for key in ("filas_ordenadas_de_mayor_caida_a_mayor_alza", "filas", "por_region", "problemas"):
        rows = c.get(key)
        if isinstance(rows, list) and rows:
            df = pd.DataFrame(rows)
            df.columns = [str(col).replace("_", " ") for col in df.columns]
            return df
    return None
