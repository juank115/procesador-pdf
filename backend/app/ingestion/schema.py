"""Mapeo del esquema de la base de ventas.

Si la base real usa otros nombres de columna o valores, se ajusta SOLO este archivo.
"""

from __future__ import annotations

# nombre canónico -> nombres aceptados en el archivo (comparación sin tildes ni mayúsculas)
COLUMN_ALIASES: dict[str, list[str]] = {
    "fecha": ["fecha", "date", "semana", "periodo_fecha"],
    "marca": ["marca", "brand"],
    "sku": ["sku", "producto", "referencia"],
    "region": ["region", "región", "zona"],
    "ciudad": ["ciudad", "city", "distrito"],
    "canal": ["canal", "channel"],
    "unidades": ["unidades", "units", "cantidad"],
    "precio_lista": ["precio_lista", "precio", "price"],
    "descuento_pct": ["descuento_pct", "descuento", "discount_pct"],
    "ventas_brutas": ["ventas_brutas", "gross_sales"],
    "ventas_netas": ["ventas_netas", "net_sales", "ventas"],
    "distribucion_numerica": ["distribucion_numerica", "distribucion", "dn"],
    "promo_competencia": ["promo_competencia", "competitor_promo"],
}

REQUIRED = ["fecha", "marca", "region", "canal", "ventas_netas"]

# valor normalizado (minúsculas, sin tildes, sin espacios extremos) -> valor canónico
CANONICAL_VALUES: dict[str, dict[str, str]] = {
    "region": {"norte": "Norte", "centro": "Centro", "sur": "Sur", "oriente": "Oriente", "occidente": "Occidente"},
    "marca": {"brio": "Brío", "vela": "Vela", "nativa": "Nativa"},
    "canal": {"tradicional": "Tradicional", "moderno": "Moderno", "mayorista": "Mayorista",
              "e-commerce": "E-commerce", "ecommerce": "E-commerce"},
}

TARGET_BRAND = "Brío"
