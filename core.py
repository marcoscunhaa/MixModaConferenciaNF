"""Regras de negócio sem interface: classificação, totais e formatação."""
from __future__ import annotations

import datetime as dt
from typing import Any

LOJAS = ("Loja Sapiranga", "Loja Palmeiras")
FINAIS = {"Loja Sapiranga": "9315", "Loja Palmeiras": "9310"}
TIPOS = (("deb", "Débito"), ("1x", "Crédito à vista"), ("parc", "Crédito parcelado"))


def fmt_brl(value: float) -> str:
    s = f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def fmt_data(iso: str) -> str:
    try:
        return dt.date.fromisoformat(iso).strftime("%d/%m/%Y")
    except ValueError:
        return iso


def fmt_periodo(ini: str, fim: str) -> str:
    if not ini or not fim:
        return "Período não definido"
    if ini == fim:
        return fmt_data(ini)
    return f"{fmt_data(ini)} a {fmt_data(fim)}"


def plural(n: int, um: str, muitos: str) -> str:
    return f"{n} {um if n == 1 else muitos}"


def tipo_de(rec: dict[str, Any]) -> str:
    funcao = str(rec.get("funcao", "")).strip().lower()
    # O parser grava débito como "1x" (o acento de "débito" escapa do teste), então
    # a modalidade é quem decide. Mudar o parser mudaria o tx_hash e perderia checks.
    modalidade = str(rec.get("modalidade", "")).strip().lower().replace("é", "e")
    if funcao.startswith("deb") or "deb" in modalidade:
        return "deb"
    return "1x" if funcao == "1x" else "parc"


def estatisticas(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def soma(itens):
        return round(sum(float(r["valor"]) for r in itens), 2)

    lancadas = [r for r in rows if r["checked"]]
    pendentes = [r for r in rows if not r["checked"]]
    stats: dict[str, Any] = {
        "qtd": len(rows),
        "val": soma(rows),
        "ok": len(lancadas),
        "ok_val": soma(lancadas),
        "falta": len(pendentes),
        "falta_val": soma(pendentes),
        "pct": (len(lancadas) / len(rows) * 100.0) if rows else 0.0,
    }
    for chave, _ in TIPOS:
        itens = [r for r in rows if tipo_de(r) == chave]
        stats[chave] = (len(itens), soma(itens))
    return stats
