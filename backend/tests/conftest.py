from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from backend.app.ingestion.csv_loader import load_sales
from backend.app.llm.client import AssistantMessage, ToolCall

HEADER = ["fecha", "marca", "sku", "region", "canal", "unidades", "precio_lista", "descuento_pct",
          "ventas_brutas", "ventas_netas", "distribucion_numerica", "promo_competencia"]

# Valores calculables a mano. Brío: Norte T1=1000, T2=800 (-20%); Sur T1=500, T2=450 (-10%).
ROWS = [
    ["2026-02-02", "Brío", "A", "Norte", "Tradicional", 10, 100, 0, 1000, 1000, 80, 0],
    ["2026-02-02", "Brío", "A", "Sur", "Tradicional", 5, 100, 0, 500, 500, 80, 0],
    ["04/05/2026", "BRIO", "A", "norte ", "Tradicional", 8, 100, 0, 800, 800, 70, 0],  # fecha dd/mm, texto sucio
    ["2026-05-04", "Brío", "A", "Sur", "Tradicional", 5, 100, 10, 500, "", 80, 1],  # neta vacía -> 450
    ["2026-02-02", "Brío", "A", "Norte", "Tradicional", 10, 100, 0, 1000, 1000, 80, 0],  # duplicado
    ["2026-05-04", "Brío", "A", "Sur", "Moderno", 5, 100, 0, 500, -500, 80, 1],  # neta negativa
    ["2026-02-09", "Brío", "A", "Norte", "Tradicional", 5000, 100, 0, 500000, 500000, 80, 0],  # outlier
    ["2026-02-02", "Vela", "B", "Norte", "Tradicional", 10, 50, 0, 500, 500, 90, 0],
]


@pytest.fixture
def small_csv(tmp_path: Path) -> Path:
    path = tmp_path / "ventas.csv"
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(HEADER)
        writer.writerows(ROWS)
    return path


@pytest.fixture
def small_dataset(small_csv: Path):
    return load_sales(small_csv)


class FakeLLM:
    """Doble del cliente LLM: devuelve respuestas guionadas y registra los mensajes recibidos."""

    def __init__(self, replies: list[AssistantMessage]):
        self.replies = list(replies)
        self.calls: list[list[dict]] = []

    def complete(self, messages: list[dict], tools: list[dict] | None) -> AssistantMessage:
        self.calls.append(list(messages))
        if not self.replies:
            raise AssertionError("FakeLLM sin más respuestas guionadas")
        return self.replies.pop(0)


def tool_reply(name: str, args: dict, call_id: str = "call_1") -> AssistantMessage:
    return AssistantMessage(content=None, tool_calls=[ToolCall(call_id, name, json.dumps(args))], model="fake")


def final_reply(payload: dict) -> AssistantMessage:
    return AssistantMessage(content=json.dumps(payload, ensure_ascii=False), model="fake")
