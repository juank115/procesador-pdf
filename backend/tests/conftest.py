from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from backend.app.ingestion.csv_loader import load_sales
from backend.app.llm.client import AssistantMessage, ToolCall

HEADER = ["registro_id", "mes", "marca", "region", "canal", "punto_venta_id", "presentacion", "unidades",
          "venta_neta_cop"]

# Valores calculables a mano. Brío T1 -> T2: Norte 1000 -> 800 (-20%), Sur 500 -> 450 (-10%); total 1500 -> 1250.
ROWS = [
    ["V1", "2026-01", "Brio", "Norte", "Tradicional", "NO-T-001", "Individual", "10", "1000"],
    ["V2", "2026-02", "Brio", "Sur", "Tradicional", "SU-T-001", "Individual", "5", "500"],
    ["V3", "2026-04", "BRIO", "Norte ", "Tradicional", "NO-T-001", "Individual", "8", "800"],  # texto sucio
    ["V4", "2026-05", "Brio", "Sur", "Moderno ", "SU-M-001", "Familiar", "5", "450"],  # espacio en canal
    ["V1", "2026-01", "Brio", "Norte", "Tradicional", "NO-T-001", "Individual", "10", "1000"],  # duplicado
    ["V6", "2026-13", "Brio", "Sur", "Tradicional", "SU-T-001", "Individual", "5", "500"],  # mes inválido
    ["V7", "2026-05", "Brio", "Sur", "Tradicional", "SU-T-002", "Individual", "-5", "-500"],  # negativo
    ["V8", "2026-05", "Brio", "Sur", "Tradicional", "SU-T-003", "Individual", "5", "N/D"],  # venta no numérica
    ["V9", "2026-02", "Luma", "Norte", "Tradicional", "NO-T-001", "Individual", "", "500"],  # unidades vacías
    ["V10", "2026-03", "Luma", "Norte", "Moderno", "NO-T-002", "Individual", "10", "500"],  # canal vs PV
]


@pytest.fixture
def small_csv(tmp_path: Path) -> Path:
    path = tmp_path / "ventas.csv"
    with path.open("w", newline="", encoding="utf-8-sig") as f:  # con BOM, como el archivo real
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
