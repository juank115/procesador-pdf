"""Genera los insumos MOCKUP (sintéticos) del proyecto en data/.

Reproducible (semilla fija). Produce 5 archivos:
  - ventas_brio.csv               ~4.000 registros semanales con inconsistencias plantadas
  - investigacion_consumidor.pdf  estudio de consumidor (PDF)
  - resumen_mercado.pdf           contexto de mercado y competencia (PDF)
  - observaciones_pdv.docx        visitas a puntos de venta (Word)
  - reporte_comercial.md          reporte comercial con afirmaciones a contrastar (Markdown)

Uso:  python scripts/generate_sample_data.py [--out data]
Requiere: reportlab y python-docx (requirements-dev.txt).
"""

from __future__ import annotations

import argparse
import csv
import random
from datetime import date, timedelta
from pathlib import Path

SEED = 20260630

REGIONES = ["Norte", "Centro", "Sur", "Oriente", "Occidente"]
# Ciudad sede de cada región: inspirada en los distritos de distribución públicos de Quala
# (Barranquilla, Bogotá, Cali, Bucaramanga, Medellín). Las ventas siguen siendo sintéticas.
CIUDAD_REGION = {"Norte": "Barranquilla", "Centro": "Bogotá", "Sur": "Cali", "Oriente": "Bucaramanga",
                 "Occidente": "Medellín"}
CANALES = ["Tradicional", "Moderno", "Mayorista", "E-commerce"]
MARCAS_SKU = {
    "Brío": ["Brío Original 500g", "Brío Light 400g"],
    "Vela": ["Vela Clásica 250g", "Vela Familiar 1kg"],
    "Nativa": ["Nativa Natural 350g"],
}
BASE_UNIDADES = {  # unidades semanales base por SKU, región y canal
    "Brío Original 500g": 420, "Brío Light 400g": 260,
    "Vela Clásica 250g": 380, "Vela Familiar 1kg": 150, "Nativa Natural 350g": 300,
}
PRECIO_LISTA = {
    "Brío Original 500g": 7800, "Brío Light 400g": 8400,
    "Vela Clásica 250g": 4200, "Vela Familiar 1kg": 13900, "Nativa Natural 350g": 6100,
}
PESO_REGION = {"Norte": 1.15, "Centro": 1.35, "Sur": 0.95, "Oriente": 0.80, "Occidente": 0.90}
PESO_CANAL = {"Tradicional": 1.30, "Moderno": 1.10, "Mayorista": 0.70, "E-commerce": 0.25}

# Variación de Brío en T2-2026 vs T1-2026 por región y canal (multiplicadores de unidades).
CAIDA_BRIO_REGION = {"Norte": 0.76, "Centro": 0.89, "Sur": 0.86, "Oriente": 0.94, "Occidente": 0.84}
CAIDA_BRIO_CANAL = {"Tradicional": 0.88, "Moderno": 0.97, "Mayorista": 0.96, "E-commerce": 1.04}
# Probabilidad semanal de promo de la competencia (T2 más alta en Centro/Sur, no en Norte).
PROMO_PROB = {
    "T1": {"Norte": 0.10, "Centro": 0.15, "Sur": 0.12, "Oriente": 0.08, "Occidente": 0.10},
    "T2": {"Norte": 0.12, "Centro": 0.45, "Sur": 0.40, "Oriente": 0.10, "Occidente": 0.15},
}

COLUMNAS = [
    "fecha", "marca", "sku", "region", "ciudad", "canal", "unidades", "precio_lista",
    "descuento_pct", "ventas_brutas", "ventas_netas", "distribucion_numerica", "promo_competencia",
]


def _trimestre(d: date) -> str:
    if d.year == 2026:
        return "T1" if d.month <= 3 else "T2"
    return "T4"


def generar_ventas(rng: random.Random, inicio: date = date(2025, 10, 6), n_semanas: int = 39) -> list[dict]:
    """Por defecto: oct-2025 a jun-2026 (el caso original). Con otros parámetros genera historia previa."""
    filas: list[dict] = []
    semanas = [inicio + timedelta(weeks=i) for i in range(n_semanas)]
    for semana in semanas:
        trim = _trimestre(semana)
        for region in REGIONES:
            promo_p = PROMO_PROB.get(trim, PROMO_PROB["T1"])[region]
            promo_semana = rng.random() < promo_p
            for canal in CANALES:
                for marca, skus in MARCAS_SKU.items():
                    for sku in skus:
                        base = BASE_UNIDADES[sku] * PESO_REGION[region] * PESO_CANAL[canal]
                        mult = rng.uniform(0.92, 1.08)
                        precio = PRECIO_LISTA[sku]
                        dist = rng.uniform(78, 92)
                        desc = rng.choice([0, 0, 0, 5, 5, 10])
                        if marca == "Brío" and trim == "T2":
                            mult *= CAIDA_BRIO_REGION[region] * CAIDA_BRIO_CANAL[canal]
                            precio = round(precio * 1.08)  # alza de precio en abril
                            if region == "Norte" and canal == "Tradicional":
                                dist = rng.uniform(55, 68)  # quiebres de stock
                            if promo_semana:
                                mult *= 0.97  # efecto pequeño de la promo competidora
                        elif marca != "Brío" and trim == "T2":
                            mult *= rng.uniform(0.99, 1.03)
                        unidades = max(1, round(base * mult))
                        brutas = unidades * precio
                        netas = round(brutas * (1 - desc / 100))
                        filas.append({
                            "fecha": semana.isoformat(), "marca": marca, "sku": sku,
                            "region": region, "ciudad": CIUDAD_REGION[region], "canal": canal,
                            "unidades": unidades,
                            "precio_lista": precio, "descuento_pct": desc,
                            "ventas_brutas": brutas, "ventas_netas": netas,
                            "distribucion_numerica": round(dist, 1),
                            "promo_competencia": int(promo_semana),
                        })
    return filas


def plantar_inconsistencias(filas: list[dict], rng: random.Random) -> list[dict]:
    """Inyecta problemas típicos de una base real (documentados en el README)."""
    n = len(filas)
    idx = rng.sample(range(n), 400)
    variantes_region = {"Norte": ["norte", "NORTE ", " Norte"], "Centro": ["centro", "CENTRO"],
                        "Sur": ["sur ", "SUR"], "Oriente": ["oriente"], "Occidente": ["Occidente ", "occidente"]}
    for i in idx[:120]:  # regiones mal escritas
        filas[i]["region"] = rng.choice(variantes_region[filas[i]["region"]])
    for i in idx[120:160]:  # marca sin tilde / mayúsculas
        if filas[i]["marca"] == "Brío":
            filas[i]["marca"] = rng.choice(["Brio", "BRIO", "brío"])
    for i in idx[160:220]:  # fecha en formato dd/mm/aaaa
        y, m, d = filas[i]["fecha"].split("-")
        filas[i]["fecha"] = f"{d}/{m}/{y}"
    for i in idx[220:245]:  # ventas_netas vacías (se pueden recalcular)
        filas[i]["ventas_netas"] = ""
    for i in idx[245:253]:  # ventas_netas negativas (error de captura)
        filas[i]["ventas_netas"] = -abs(int(filas[i]["ventas_netas"] or 1000))
    for i in idx[253:256]:  # unidades con ceros de más (error de digitación)
        filas[i]["unidades"] = int(filas[i]["unidades"]) * 100
        filas[i]["ventas_brutas"] = int(filas[i]["ventas_brutas"]) * 100
        if filas[i]["ventas_netas"] not in ("", None):
            filas[i]["ventas_netas"] = int(filas[i]["ventas_netas"]) * 100
    duplicados = [dict(filas[i]) for i in rng.sample(range(n), 60)]  # duplicados exactos
    filas = filas + duplicados
    rng.shuffle(filas)
    return filas


def escribir_csv(filas: list[dict], path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNAS)
        w.writeheader()
        w.writerows(filas)


# ----------------------------------------------------------------------------- documentos

INVESTIGACION = [
    ("Investigación de consumidor — Marca Brío", None),
    ("Estudio cuantitativo y cualitativo, mayo de 2026. Preparado para Almena Foods. "
     "Datos sintéticos generados para evaluación.", "meta"),
    ("1. Metodología", "h"),
    ("Encuesta en línea y en hogar a 600 compradores de la categoría (18-60 años), realizada entre el "
     "4 y el 22 de mayo de 2026, más 6 grupos focales. Distribución de la muestra: Centro 210, Sur 120, "
     "Occidente 110, Oriente 100 y Norte 60. Margen de error total ±4,0 pp; por región supera ±10 pp en "
     "Norte, por lo que los resultados regionales de Norte deben leerse como indicativos.", None),
    ("2. Hallazgos principales", "h"),
    ("Percepción de precio: el 41% de los compradores de Brío considera que la marca está 'más cara que "
     "hace tres meses', frente al 18% en la ola de enero. El alza de precio de abril es la razón más "
     "mencionada por quienes redujeron su compra.", None),
    ("Motivos de abandono (compradores que dejaron de comprar Brío, n=142): precio más alto 34%; no lo "
     "encontró en su tienda habitual 22%; prefirió una marca en promoción 15%; cambio de gusto/sabor 9%; "
     "otros 20%.", None),
    ("Disponibilidad: el 27% de los compradores del canal tradicional reportó no encontrar Brío al menos "
     "una vez en el último mes. En grupos focales del Norte se mencionaron repetidamente 'tiendas sin "
     "Brío' durante mayo.", None),
    ("Competencia: la marca competidora Kriko es reconocida por 'promociones agresivas' (2x1 y "
     "descuentos) por el 38% de los encuestados en Centro y Sur. Sin embargo, solo el 15% de los "
     "abandonadores declara haberse cambiado por una promoción.", None),
    ("Imagen de marca: Brío mantiene el atributo de 'calidad' (puntaje 4,1/5, sin cambio significativo "
     "frente a enero). La satisfacción con el producto no explica la caída.", None),
    ("3. Limitaciones", "h"),
    ("El estudio mide percepciones y motivos declarados, no comportamiento de compra real. No permite "
     "establecer causalidad entre las promociones de la competencia y la caída de ventas. La muestra de "
     "Norte (n=60) es insuficiente para conclusiones robustas a nivel regional.", None),
]

MERCADO = [
    ("Resumen de mercado — Categoría snacks saludables, S1-2026", None),
    ("Documento de contexto elaborado por inteligencia de mercado. Datos sintéticos.", "meta"),
    ("Tamaño de la categoría", "h"),
    ("La categoría creció 2,1% en valor entre T1 y T2 de 2026, impulsada principalmente por el canal "
     "e-commerce (+9%) y el canal moderno (+3%). El canal tradicional se mantuvo estable (-0,4%).", None),
    ("Actividad competitiva", "h"),
    ("Kriko lanzó en abril de 2026 una campaña de 2x1 en Centro y Sur, con presencia principalmente en "
     "cadenas del canal moderno. No se registró actividad promocional relevante de Kriko en Norte ni en "
     "Oriente durante el trimestre.", None),
    ("Precios", "h"),
    ("El precio promedio de la categoría subió 3% en el semestre. Brío aplicó un alza de lista de "
     "aproximadamente 8% a partir de abril, por encima del promedio de la categoría.", None),
    ("Logística", "h"),
    ("Durante abril y mayo se reportaron retrasos de distribución en la zona Norte por cambio de operador "
     "logístico de Almena Foods, afectando principalmente a tiendas de barrio.", None),
]

OBSERVACIONES_PDV = [
    ("Observaciones de puntos de venta — Brío, T2-2026", "title"),
    ("Registro de visitas del equipo de campo (abril a junio de 2026). Datos sintéticos.", None),
    ("Norte", "h"),
    ("Visita 12/04: 9 de 15 tiendas de barrio visitadas sin inventario de Brío Original; tenderos "
     "indican que el distribuidor no ha pasado en dos semanas.", None),
    ("Visita 03/05: persisten quiebres de stock en tradicional. En cadenas (moderno) la exhibición es "
     "normal. No se observaron promociones de Kriko.", None),
    ("Centro", "h"),
    ("Visita 18/04: Kriko con exhibición adicional y 2x1 en 6 de 8 supermercados. Brío con precio "
     "nuevo visible; algunos compradores comparan precios en góndola.", None),
    ("Visita 20/05: Brío con buena disponibilidad. El personal de tienda percibe menor rotación de "
     "Brío Light.", None),
    ("Sur", "h"),
    ("Visita 25/04: promoción de Kriko presente en cadenas. Disponibilidad de Brío correcta.", None),
    ("Occidente y Oriente", "h"),
    ("Visitas de mayo: sin novedades relevantes de inventario. En Occidente, algunos tenderos "
     "mencionan quejas por el nuevo precio.", None),
    ("Nota del equipo", "h"),
    ("Las observaciones son cualitativas y corresponden a una muestra no aleatoria de puntos de "
     "venta; no deben extrapolarse a toda la región.", None),
]

REPORTE_COMERCIAL = """# Reporte comercial Brío — Cierre T2-2026

*Elaborado por el área comercial, julio de 2026. Datos sintéticos generados para evaluación.*

## Resumen ejecutivo

- Las ventas netas de Brío cayeron **12%** entre T1 y T2 de 2026.
- La mayor caída se presentó en la región **Centro**, donde las ventas netas bajaron cerca de **15%**.
- El canal **moderno** fue el más afectado por la caída.
- **Las promociones de la competencia (Kriko) causaron la caída de ventas de Brío.**

## Análisis por región

La región Centro concentra la pérdida debido a la agresiva actividad promocional de Kriko. Norte
mostró un desempeño "estable dentro de lo esperado". Sur y Occidente presentan caídas moderadas.

## Precio

El ajuste de precio de abril (+8%) fue bien recibido por el mercado y no tuvo impacto relevante en
la demanda.

## Recomendaciones

1. Igualar las promociones de Kriko en Centro con un 2x1 durante T3.
2. Mantener la estrategia de precio actual.
3. Reforzar exhibición en canal moderno.
"""


ENCUESTA_TENDEROS = [
    ("Encuesta a tenderos — Desempeño de Brío en el canal tradicional", None),
    ("Encuesta telefónica a 320 tenderos clientes de Almena Foods, realizada del 2 al 13 de junio de 2026. "
     "Datos sintéticos generados para evaluación.", "meta"),
    ("Muestra", "h"),
    ("Barranquilla (Norte) 80, Bogotá (Centro) 80, Cali (Sur) 60, Medellín (Occidente) 60 y "
     "Bucaramanga (Oriente) 40 tenderos. Margen de error total ±5,5 pp.", None),
    ("Abastecimiento", "h"),
    ("El 64% de los tenderos de Barranquilla reportó que el pedido de Brío llegó tarde o incompleto al "
     "menos dos veces entre abril y mayo, frente a un 18% en promedio en las demás ciudades. Varios "
     "tenderos de Barranquilla afirmaron haber reemplazado Brío por otras marcas disponibles en la "
     "visita del distribuidor.", None),
    ("Precio", "h"),
    ("El 52% de los tenderos afirma que sus clientes se quejan del nuevo precio de Brío Original. El "
     "margen del tendero no cambió con el alza, lo que reduce el incentivo para recomendar el producto.", None),
    ("Competencia", "h"),
    ("Solo el 11% de los tenderos menciona promociones de Kriko en su tienda; la actividad de Kriko se "
     "concentra en supermercados de cadena, no en tiendas de barrio.", None),
    ("Limitaciones", "h"),
    ("Respuestas declaradas por los tenderos; no se validaron con registros de entregas. La muestra de "
     "Bucaramanga (40) es pequeña.", None),
]

ACTA_COMITE = [
    ("Acta — Comité comercial Almena Foods, 28 de mayo de 2026", "title"),
    ("Documento interno sintético generado para evaluación.", None),
    ("Asistentes", "h"),
    ("Gerencia comercial, mercadeo de Brío, logística, finanzas y dos jefes regionales (Norte y Centro).", None),
    ("Diagnóstico presentado por mercadeo", "h"),
    ("Mercadeo atribuye la caída de Brío principalmente a la campaña 2x1 de Kriko y propone igualarla en "
     "Centro. Señala que el alza de precio de abril estaba alineada con la inflación de costos.", None),
    ("Posición de logística", "h"),
    ("Logística informa que el cambio de operador en la zona Norte generó una tasa de pedidos incompletos "
     "del 23% en abril y del 17% en mayo (histórico: 4%). Se espera normalizar en julio.", None),
    ("Posición de finanzas", "h"),
    ("Finanzas advierte que un 2x1 nacional costaría cerca de 1,4 veces el margen bruto mensual de Brío y "
     "pide evidencia de que la promoción de Kriko explica la caída antes de aprobarlo.", None),
    ("Decisiones", "h"),
    ("1. Analizar la caída por región y canal antes de definir la respuesta promocional. "
     "2. Priorizar la normalización del abastecimiento en Norte. "
     "3. Evaluar una promoción táctica solo en las cadenas de Centro y Sur.", None),
    ("Pendientes", "h"),
    ("No hay acuerdo sobre la causa principal de la caída; queda pendiente el análisis con datos.", None),
]


def escribir_pdf(bloques: list[tuple[str, str | None]], path: Path) -> None:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

    styles = getSampleStyleSheet()
    story = []
    for i, (texto, tipo) in enumerate(bloques):
        if i == 0:
            story.append(Paragraph(texto, styles["Title"]))
        elif tipo == "h":
            if texto.startswith("3.") or texto in ("Precios", "Competencia"):
                story.append(PageBreak())  # fuerza varias páginas para citar por página
            story.append(Paragraph(texto, styles["Heading2"]))
        elif tipo == "meta":
            story.append(Paragraph(f"<i>{texto}</i>", styles["Normal"]))
        else:
            story.append(Paragraph(texto, styles["BodyText"]))
        story.append(Spacer(1, 6))
    SimpleDocTemplate(str(path), pagesize=A4, title=bloques[0][0]).build(story)


def escribir_docx(bloques: list[tuple[str, str | None]], path: Path) -> None:
    from docx import Document

    doc = Document()
    for texto, tipo in bloques:
        if tipo == "title":
            doc.add_heading(texto, level=0)
        elif tipo == "h":
            doc.add_heading(texto, level=1)
        else:
            doc.add_paragraph(texto)
    doc.save(str(path))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(Path(__file__).resolve().parents[1] / "data"))
    out = Path(parser.parse_args().out)
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)

    filas = plantar_inconsistencias(generar_ventas(rng), rng)
    # Historia adicional (ene-sep 2025) con otra semilla: no altera las filas ni cifras del caso original.
    historia = generar_ventas(random.Random(SEED + 1), inicio=date(2025, 1, 6), n_semanas=39)
    filas = historia + filas
    escribir_csv(filas, out / "ventas_brio.csv")
    escribir_pdf(INVESTIGACION, out / "investigacion_consumidor.pdf")
    escribir_pdf(MERCADO, out / "resumen_mercado.pdf")
    escribir_docx(OBSERVACIONES_PDV, out / "observaciones_pdv.docx")
    (out / "reporte_comercial.md").write_text(REPORTE_COMERCIAL, encoding="utf-8")
    escribir_pdf(ENCUESTA_TENDEROS, out / "encuesta_tenderos.pdf")
    escribir_docx(ACTA_COMITE, out / "acta_comite_comercial.docx")
    print(f"{len(filas)} filas de ventas y 6 documentos escritos en {out}")


if __name__ == "__main__":
    main()
