from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

import openpyxl

from core import FINAIS

LOJA_POR_MAQUINA = {final: loja for loja, final in FINAIS.items()}

import unicodedata

def _norm(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", (text or "").strip().lower())
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))

def _format_funcao(modalidade: str, tipo: str, parcelas: int) -> str:
    mod = _norm(modalidade)
    tp = _norm(tipo)
    if "deb" in mod:
        return "deb"
    if parcelas >= 2 or "parc" in tp:
        return f"{max(parcelas, 2)}x"
    return "1x"

def _normalize_autorizador(value: Any) -> str:
    text = str(value or "").strip()
    if text.endswith(".0") and text[:-2].isdigit():
        text = text[:-2]
    if len(text) == 7 and text.startswith("0"):
        text = text[1:]
    return text

def _parse_date(value: Any) -> dt.date | None:
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if value is None:
        return None
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return dt.datetime.strptime(text[:10], fmt).date()
        except ValueError:
            continue
    return None


def _parse_time(value: Any) -> str:
    if isinstance(value, dt.datetime):
        return value.strftime("%H:%M:%S")
    if isinstance(value, dt.time):
        return value.strftime("%H:%M:%S")
    return str(value or "").strip()


def _format_funcao(modalidade: str, tipo: str, parcelas: int) -> str:
    mod = (modalidade or "").strip().lower()
    tp = (tipo or "").strip().lower()
    if "deb" in mod:
        return "deb"
    if parcelas >= 2 or "parc" in tp:
        return f"{max(parcelas, 2)}x"
    return "1x"


def parse_rede_excel(
    filepath: str | Path,
    data_inicio: dt.date,
    data_fim: dt.date,
) -> list[dict[str, Any]]:
    wb = openpyxl.load_workbook(filepath, data_only=True)
    ws = wb.active

    headers = [str(ws.cell(2, c).value or "").strip() for c in range(1, ws.max_column + 1)]
    col_idx = {name: i for i, name in enumerate(headers)}

    def get(row: tuple[Any, ...], name: str, default: Any = "") -> Any:
        idx = col_idx.get(name)
        if idx is None or idx >= len(row):
            return default
        return row[idx]

    records: list[dict[str, Any]] = []
    for row in ws.iter_rows(min_row=3, values_only=True):
        if not any(v is not None for v in row):
            continue

        status = str(get(row, "status da venda", "")).strip().lower()
        cancelada = str(get(row, "cancelada pelo estabelecimento", "não")).strip().lower()
        if status and status != "aprovada":
            continue
        if cancelada in ("sim", "yes", "true", "1"):
            continue

        venda_dt = _parse_date(get(row, "data da venda"))
        if venda_dt is None or not (data_inicio <= venda_dt <= data_fim):
            continue

        maq_raw = str(get(row, "código da maquininha", "")).strip()
        maq_final = maq_raw[-4:] if len(maq_raw) >= 4 else maq_raw
        loja = LOJA_POR_MAQUINA.get(maq_final)
        if not loja:
            continue

        valor_raw = get(row, "valor da venda atualizado")
        if valor_raw in (None, ""):
            valor_raw = get(row, "valor da venda original", 0.0)
        valor = float(valor_raw or 0.0)

        modalidade = str(get(row, "modalidade", "")).strip().lower()
        tipo_venda = str(get(row, "tipo", "")).strip().lower()
        parcelas_raw = get(row, "número de parcelas", 1)
        try:
            parcelas = int(float(parcelas_raw)) if parcelas_raw not in (None, "", "-") else 1
        except (ValueError, TypeError):
            parcelas = 1

        funcao = _format_funcao(modalidade, tipo_venda, parcelas)
        bandeira = str(get(row, "bandeira", "")).strip()
        autorizador = _normalize_autorizador(get(row, "número da autorização (Auto)", ""))
        nsu = str(get(row, "NSU/CV", "")).strip()
        hora_str = _parse_time(get(row, "hora da venda"))

        rec = {
            "loja": loja,
            "maquina_final": maq_final,
            "data_venda": venda_dt.strftime("%Y-%m-%d"),
            "hora_venda": hora_str,
            "valor": valor,
            "modalidade": modalidade,
            "tipo_venda": tipo_venda,
            "parcelas": parcelas,
            "funcao": funcao,
            "bandeira": bandeira,
            "autorizador": autorizador,
            "nsu": nsu,
        }
        from database import make_tx_hash
        rec["tx_hash"] = make_tx_hash(rec)
        records.append(rec)

    wb.close()
    return records
