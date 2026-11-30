"""Mapeo del esquema de la base de ventas (02_Ventas_2026.csv).

Si la base cambia de nombres de columna o de valores, se ajusta SOLO este archivo.
"""

from __future__ import annotations

# nombre canónico -> nombres aceptados en el archivo (comparación sin tildes ni mayúsculas)
COLUMN_ALIASES: dict[str, list[str]] = {
    "registro_id": ["registro_id", "id", "id_registro"],
    "mes": ["mes", "periodo", "month"],
    "marca": ["marca", "brand"],
    "region": ["region", "región", "zona"],
    "canal": ["canal", "channel"],
    "punto_venta": ["punto_venta_id", "punto_venta", "pdv"],
    "presentacion": ["presentacion", "presentación", "formato"],
    "unidades": ["unidades", "units", "cantidad"],
    "ventas_netas": ["venta_neta_cop", "ventas_netas", "net_sales"],
}

REQUIRED = ["registro_id", "mes", "marca", "region", "canal", "ventas_netas"]

# valor normalizado (minúsculas, sin tildes, sin espacios extremos) -> valor canónico
CANONICAL_VALUES: dict[str, dict[str, str]] = {
    # El diccionario de datos indica que "Brio" en los archivos de datos representa a Brío.
    "marca": {"brio": "Brío", "senda": "Senda", "luma": "Luma", "nativa": "Nativa", "rizo": "Rizo"},
    "region": {"norte": "Norte", "centro": "Centro", "sur": "Sur", "oriente": "Oriente", "occidente": "Occidente"},
    "canal": {"tradicional": "Tradicional", "moderno": "Moderno"},
    "presentacion": {"individual": "Individual", "familiar": "Familiar"},
}

# El identificador del punto de venta codifica región y canal: NO-T-001 = Norte, Tradicional, n.º 1.
PV_CODE_REGION = {"NO": "Norte", "CE": "Centro", "SU": "Sur", "OR": "Oriente", "OC": "Occidente"}
PV_CODE_CHANNEL = {"T": "Tradicional", "M": "Moderno"}

TARGET_BRAND = "Brío"
