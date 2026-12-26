"""Regras de negócio sem interface: classificação, totais e formatação."""
from __future__ import annotations

import datetime as dt
import re
from typing import Any

# loja -> (final do código da maquininha, nome curto)
LOJAS_INFO = {
    "Loja Sapiranga": ("9315", "Sapiranga"),
    "Loja Palmeiras": ("9310", "Palmeiras"),
    "Mix Cosméticos": ("9277", "Mix Cosméticos"),
    "Loja Sítio São João": ("9304", "Sítio São João"),
    "Loja Pedras": ("7394", "Pedras"),
    "Fonte da Economia": ("7703", "Fonte da Economia"),
}
FINAIS = {loja: final for loja, (final, _) in LOJAS_INFO.items()}
CURTO = {loja: curto for loja, (_, curto) in LOJAS_INFO.items()}
USUARIOS = {
    "marcos": ("Marcos", ("Loja Sapiranga", "Loja Palmeiras")),
    "eliane": ("Eliane", ("Mix Cosméticos", "Loja Sítio São João")),
    "fernanda_vitoria": ("Fernanda e Vitória", ("Loja Pedras", "Fonte da Economia")),
}
TIPOS = (("deb", "Débito"), ("1x", "Crédito à vista"), ("parc", "Crédito parcelado"), ("pix", "Pix"))
USUARIOS_COM_PIX = ("eliane", "fernanda_vitoria")  # quem também lança nota de Pix


def tipos_exibidos(com_pix: bool) -> tuple:
    return TIPOS if com_pix else tuple(t for t in TIPOS if t[0] != "pix")


def saudacao(hora: int) -> str:
    """Bom dia das 5h às 11h59, boa tarde até 17h59 e boa noite no restante."""
    if 5 <= hora < 12:
        return "Bom dia"
    if 12 <= hora < 18:
        return "Boa tarde"
    return "Boa noite"


def fmt_brl(value: float) -> str:
    s = f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def ler_valor(texto: str) -> float | None:
    """Aceita 35, 35,5, 35,50, 35.50, 1.234,56 e "R$ 35". Devolve None se não entender."""
    s = texto.strip().replace("R$", "").replace("r$", "").replace(" ", "")
    if "," in s:
        if not re.fullmatch(r"(\d{1,3}(\.\d{3})+|\d+),\d{1,2}", s):
            return None
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
        s = s.replace(".", "")
    elif not re.fullmatch(r"\d+(\.\d{1,2})?", s):
        return None
    valor = float(s)
    return valor if valor > 0 else None


def ler_hora(texto: str) -> str | None:
    """Aceita 14:30, 14h30, 1430 e 905. Devolve HH:MM ou None."""
    m = re.fullmatch(r"(\d{1,2})(?:[:hH.]?)(\d{2})", texto.strip())
    if not m:
        return None
    hora, minuto = int(m.group(1)), int(m.group(2))
    return f"{hora:02d}:{minuto:02d}" if hora < 24 and minuto < 60 else None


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
    if modalidade == "pix":
        return "pix"
    if funcao.startswith("deb") or "deb" in modalidade:
        return "deb"
    return "1x" if funcao == "1x" else "parc"


def nome_bandeira(rec: dict[str, Any]) -> str:
    return str(rec.get("bandeira") or "").strip() or "Sem bandeira"


def bandeiras(rows: list[dict[str, Any]]) -> list[str]:
    """Bandeiras presentes nas vendas de cartão, da que mais vendeu para a que menos vendeu."""
    totais: dict[str, float] = {}
    for r in rows:
        if tipo_de(r) != "pix":
            totais[nome_bandeira(r)] = totais.get(nome_bandeira(r), 0.0) + float(r["valor"])
    return sorted(totais, key=lambda b: (-totais[b], b))


def soma_cartoes(rows: list[dict[str, Any]], bandeira: str | None = None) -> tuple[int, float]:
    """Quantidade e valor das notas de cartão (Pix fica de fora)."""
    itens = [r for r in rows
             if tipo_de(r) != "pix" and (bandeira is None or nome_bandeira(r) == bandeira)]
    return len(itens), round(sum(float(r["valor"]) for r in itens), 2)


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
