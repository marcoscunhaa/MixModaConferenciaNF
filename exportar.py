"""Gera a planilha executiva da conferência (.xlsx)."""
from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.chart.series import SeriesLabel
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

from core import (
    CURTO, FINAIS, USUARIOS, bandeiras, fmt_periodo, nome_bandeira, tipo_de, tipos_exibidos,
)
from parser import _normalize_autorizador

TINTA, SUAVE, LINHA, FAIXA = "1D1240", "6B6490", "E4E0F2", "F4F2FB"
VERDE, VERDE_CLARO, AMBAR, AMBAR_CLARO = "00875F", "E0F7EE", "8A5200", "FFF1D6"
COR_LOJA = {"Loja Sapiranga": "2456F5", "Loja Palmeiras": "D91A7F",
            "Mix Cosméticos": "8E24AA", "Loja Sítio São João": "00708F",
            "Loja Pedras": "B0430A", "Fonte da Economia": "3346B8"}

MOEDA = 'R$ #,##0.00;-R$ #,##0.00;R$ 0,00'
LANCADA, PENDENTE = "Lançada", "Falta lançar"
PRIMEIRA = 5  # primeira linha de notas nas abas das lojas

def nome_sugerido(meta: dict[str, str], nome: str = "MixModa") -> str:
    ini, fim = (meta.get(k, "") for k in ("periodo_inicio", "periodo_fim"))
    br = lambda iso: "-".join(reversed(iso.split("-")))
    partes = [br(ini)] if ini == fim else [br(ini), "a", br(fim)]
    return "_".join([f"Conferencia_{nome.replace(' ', '_')}", *[p for p in partes if p]]) + ".xlsx"


def _cel(ws, ref: str, valor: Any, *, tam=11, cor=TINTA, negrito=False, fundo=None,
         alinhar="left", formato=None, borda=False):
    c = ws[ref]
    c.value = valor
    c.font = Font(name="Calibri", size=tam, bold=negrito, color=cor)
    c.alignment = Alignment(horizontal=alinhar, vertical="center", indent=1)
    if fundo:
        c.fill = PatternFill("solid", fgColor=fundo)
    if formato:
        c.number_format = formato
    if borda:
        c.border = Border(bottom=Side(style="thin", color=LINHA))
    return c


def _faixa(ws, linha: int, ultima: str, texto: str, fundo: str, *, tam: int, altura: float, negrito=True):
    for letra in "ABCDEFGH"[: "ABCDEFGH".index(ultima) + 1]:
        ws[f"{letra}{linha}"].fill = PatternFill("solid", fgColor=fundo)
    ws.merge_cells(f"A{linha}:{ultima}{linha}")
    _cel(ws, f"A{linha}", texto, tam=tam, cor="FFFFFF", negrito=negrito, fundo=fundo)
    ws.row_dimensions[linha].height = altura


def _pagina(ws, paisagem: bool) -> None:
    ws.sheet_view.showGridLines = False
    ws.page_setup.orientation = "landscape" if paisagem else "portrait"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_margins.left = ws.page_margins.right = 0.4
    ws.oddFooter.center.text = "Página &P de &N"


def _aba_loja(wb: Workbook, loja: str, notas: list[dict], periodo: str) -> int:
    """Cria a aba da loja e devolve a última linha de notas."""
    ws = wb.create_sheet(CURTO[loja])
    cor = COR_LOJA[loja]
    ws.sheet_properties.tabColor = cor
    _pagina(ws, paisagem=False)
    letras = "ABCDEFGH"
    fim = letras[-1]
    for letra, largura in zip(letras, (18, 13, 9, 17, 11, 15, 17, 14)):
        ws.column_dimensions[letra].width = largura

    ultima = PRIMEIRA + max(len(notas), 1) - 1
    _faixa(ws, 1, fim, loja, cor, tam=18, altura=32)
    _faixa(ws, 2, fim, f"Máquina final {FINAIS[loja]}   |   {periodo}", cor, tam=10, altura=18, negrito=False)
    ws.row_dimensions[3].height = 8
    titulos = ("Situação", "Data", "Hora", "Valor", "Função", "Bandeira", "Autorizador", "Na Rede")
    for letra, titulo in zip(letras, titulos):
        _cel(ws, f"{letra}4", titulo, cor="FFFFFF", negrito=True, fundo=TINTA,
             alinhar="right" if titulo == "Valor" else "center")
    ws.row_dimensions[4].height = 22

    for i, r in enumerate(notas):
        n = PRIMEIRA + i
        fundo = FAIXA if i % 2 else "FFFFFF"
        valores = (
            (LANCADA if r["checked"] else PENDENTE, None, "center"),
            (dt.date.fromisoformat(r["data_venda"]), "dd/mm/yyyy", "center"),
            (str(r["hora_venda"])[:5], None, "center"),
            (float(r["valor"]), MOEDA, "right"),
            ({"deb": "Deb", "pix": "Pix"}.get(tipo_de(r), str(r["funcao"])), None, "center"),
            (nome_bandeira(r), None, "center"),
            (_normalize_autorizador(r["autorizador"]), "@", "center"),
            ("Digitado" if r["tipo_venda"] == "manual" else "Pendente" if r.get("situacao") else "Aprovada",
             None, "center"),
        )
        for letra, (valor, formato, alinhar) in zip(letras, valores):
            c = _cel(ws, f"{letra}{n}", valor, fundo=fundo, formato=formato, alinhar=alinhar, borda=True)
            if isinstance(valor, str):
                c.data_type = "s"  # texto do relatório nunca vira fórmula
        if r.get("situacao"):
            ws[f"H{n}"].font = Font(name="Calibri", size=11, bold=True, color=AMBAR)
        ws.row_dimensions[n].height = 18

    total = ultima + 1
    for letra in letras:
        _cel(ws, f"{letra}{total}", None, fundo=LINHA)
    _cel(ws, f"A{total}", "Total visível", negrito=True, fundo=LINHA)
    # SUBTOTAL acompanha o filtro aplicado na planilha.
    _cel(ws, f"D{total}", f"=SUBTOTAL(109,D{PRIMEIRA}:D{ultima})", negrito=True, fundo=LINHA,
         formato=MOEDA, alinhar="right")

    area = f"A{PRIMEIRA}:A{ultima}"
    escolha = DataValidation(type="list", formula1=f'"{LANCADA},{PENDENTE}"', allow_blank=True)
    ws.add_data_validation(escolha)
    escolha.add(area)
    for texto, letra_cor, fundo in ((LANCADA, VERDE, VERDE_CLARO), (PENDENTE, AMBAR, AMBAR_CLARO)):
        ws.conditional_formatting.add(area, FormulaRule(
            formula=[f'$A{PRIMEIRA}="{texto}"'],
            font=Font(color=letra_cor, bold=True), fill=PatternFill("solid", bgColor=fundo)))

    ws.freeze_panes = f"A{PRIMEIRA}"
    ws.auto_filter.ref = f"A4:{fim}{ultima}"
    ws.print_title_rows = "4:4"
    return ultima


def _aba_resumo(ws, lojas: tuple[str, str], ultimas: dict, periodo: str, arquivo: str, gerado: dt.datetime,
                com_pix: bool, marcas: list[str]) -> None:
    ws.title = "Resumo"
    ws.sheet_properties.tabColor = TINTA
    _pagina(ws, paisagem=True)
    ws.page_setup.fitToHeight = 1  # o resumo cabe inteiro em uma folha
    for letra, largura in zip("ABCDEFG", (26, 13, 18, 13, 18, 13, 18)):
        ws.column_dimensions[letra].width = largura

    tipos = tipos_exibidos(com_pix)

    def col(loja: str, letra: str) -> str:
        return f"'{CURTO[loja]}'!${letra}${PRIMEIRA}:${letra}${ultimas[loja]}"

    def nas_duas(modelo) -> str:
        return "=" + "+".join(modelo(lambda letra, l=l: col(l, letra)) for l in lojas)

    _faixa(ws, 1, "G", "Mix Moda | Conferência de notas", TINTA, tam=20, altura=38)
    _faixa(ws, 2, "G", f"{periodo}   |   Arquivo: {arquivo or '-'}   |   Gerado em {gerado:%d/%m/%Y %H:%M}",
           TINTA, tam=10, altura=20, negrito=False)

    # Indicadores: rótulo na linha 4, número na linha 5.
    ws.row_dimensions[4].height, ws.row_dimensions[5].height = 20, 34
    indicadores = (
        ("A", "Total vendido", nas_duas(lambda c: f"SUM({c('D')})"), MOEDA, TINTA),
        ("B", "Notas", nas_duas(lambda c: f"COUNT({c('D')})"), "0", TINTA),
        ("C", "Valor lançado", nas_duas(lambda c: f'SUMIF({c("A")},"{LANCADA}",{c("D")})'), MOEDA, VERDE),
        ("D", "Lançadas", nas_duas(lambda c: f'COUNTIF({c("A")},"{LANCADA}")'), "0", VERDE),
        ("E", "Valor que falta", nas_duas(lambda c: f'SUMIF({c("A")},"{PENDENTE}",{c("D")})'), MOEDA, AMBAR),
        ("F", "Faltam", nas_duas(lambda c: f'COUNTIF({c("A")},"{PENDENTE}")'), "0", AMBAR),
        ("G", "Conferido", "=IF(B5=0,0,ROUNDDOWN(D5/B5,2))", "0%", TINTA),
    )
    for letra, rotulo, formula, formato, cor in indicadores:
        _cel(ws, f"{letra}4", rotulo, tam=10, cor=SUAVE, fundo=FAIXA, alinhar="center")
        c = _cel(ws, f"{letra}5", formula, tam=16, cor=cor, negrito=True, fundo=FAIXA,
                 formato=formato, alinhar="center")
        c.border = Border(bottom=Side(style="thick", color=cor))

    # Quadro por forma de pagamento.
    _cel(ws, "A7", "Por forma de pagamento", tam=14, negrito=True)
    ws.row_dimensions[7].height = 24
    grupos = (("B", "C", lojas[0]), ("D", "E", lojas[1]), ("F", "G", "Duas lojas"))
    for ini, fim, nome in grupos:
        cor = COR_LOJA.get(nome, TINTA)
        ws[f"{fim}8"].fill = PatternFill("solid", fgColor=cor)
        ws.merge_cells(f"{ini}8:{fim}8")
        _cel(ws, f"{ini}8", nome, cor="FFFFFF", negrito=True, fundo=cor, alinhar="center")
        _cel(ws, f"{ini}9", "Notas", tam=10, cor=SUAVE, alinhar="center", borda=True)
        _cel(ws, f"{fim}9", "Valor", tam=10, cor=SUAVE, alinhar="right", borda=True)
    _cel(ws, "A8", "Forma de pagamento", negrito=True, borda=True)
    _cel(ws, "A9", None, borda=True)

    linha_total = 10 + len(tipos)
    for i, (chave, nome) in enumerate(tipos):
        n = 10 + i
        _cel(ws, f"A{n}", nome, borda=True)
        for ini, fim, loja in grupos[:2]:
            funcao, valor = col(loja, "E"), col(loja, "D")
            if chave == "parc":  # tudo que não é débito, 1x nem Pix
                qtd = f'=COUNT({valor})-COUNTIF({funcao},"Deb")-COUNTIF({funcao},"1x")-COUNTIF({funcao},"Pix")'
                soma = (f'=SUM({valor})-SUMIF({funcao},"Deb",{valor})-SUMIF({funcao},"1x",{valor})'
                        f'-SUMIF({funcao},"Pix",{valor})')
            else:
                rotulo = {"deb": "Deb", "1x": "1x", "pix": "Pix"}[chave]
                qtd = f'=COUNTIF({funcao},"{rotulo}")'
                soma = f'=SUMIF({funcao},"{rotulo}",{valor})'
            _cel(ws, f"{ini}{n}", qtd, alinhar="center", borda=True)
            _cel(ws, f"{fim}{n}", soma, formato=MOEDA, alinhar="right", borda=True)
        _cel(ws, f"F{n}", f"=B{n}+D{n}", alinhar="center", borda=True, negrito=True)
        _cel(ws, f"G{n}", f"=C{n}+E{n}", formato=MOEDA, alinhar="right", borda=True, negrito=True)

    _cel(ws, f"A{linha_total}", "Total", negrito=True, fundo=LINHA)
    for letra in "BCDEFG":
        _cel(ws, f"{letra}{linha_total}", f"=SUM({letra}10:{letra}{linha_total - 1})", negrito=True,
             fundo=LINHA, formato=MOEDA if letra in "CEG" else "0",
             alinhar="right" if letra in "CEG" else "center")
    for n in range(8, linha_total + 1):
        ws.row_dimensions[n].height = 22

    # Quadro dos cartões por bandeira, com a soma de todos (sem Pix).
    titulo = linha_total + 2
    _cel(ws, f"A{titulo}", "Cartões por bandeira", tam=14, negrito=True)
    ws.row_dimensions[titulo].height = 24
    cab = titulo + 1
    _cel(ws, f"A{cab}", "Bandeira", negrito=True, borda=True)
    _cel(ws, f"A{cab + 1}", None, borda=True)
    for ini, fim, nome in grupos:
        cor = COR_LOJA.get(nome, TINTA)
        ws[f"{fim}{cab}"].fill = PatternFill("solid", fgColor=cor)
        ws.merge_cells(f"{ini}{cab}:{fim}{cab}")
        _cel(ws, f"{ini}{cab}", nome, cor="FFFFFF", negrito=True, fundo=cor, alinhar="center")
        _cel(ws, f"{ini}{cab + 1}", "Notas", tam=10, cor=SUAVE, alinhar="center", borda=True)
        _cel(ws, f"{fim}{cab + 1}", "Valor", tam=10, cor=SUAVE, alinhar="right", borda=True)

    primeira = cab + 2
    for i, marca in enumerate(marcas):
        n = primeira + i
        _cel(ws, f"A{n}", marca, borda=True).data_type = "s"
        for ini, fim, loja in grupos[:2]:
            coluna, valor = col(loja, "F"), col(loja, "D")
            _cel(ws, f"{ini}{n}", f"=COUNTIF({coluna},$A{n})", alinhar="center", borda=True)
            _cel(ws, f"{fim}{n}", f"=SUMIF({coluna},$A{n},{valor})", formato=MOEDA, alinhar="right", borda=True)
        _cel(ws, f"F{n}", f"=B{n}+D{n}", alinhar="center", borda=True, negrito=True)
        _cel(ws, f"G{n}", f"=C{n}+E{n}", formato=MOEDA, alinhar="right", borda=True, negrito=True)

    total_cartoes = primeira + len(marcas)
    _cel(ws, f"A{total_cartoes}", "Total em cartões", negrito=True, fundo=LINHA)
    for letra in "BCDEFG":
        soma = f"=SUM({letra}{primeira}:{letra}{total_cartoes - 1})" if marcas else 0
        _cel(ws, f"{letra}{total_cartoes}", soma, negrito=True, fundo=LINHA,
             formato=MOEDA if letra in "CEG" else "0", alinhar="right" if letra in "CEG" else "center")
    for n in range(cab, total_cartoes + 1):
        ws.row_dimensions[n].height = 22

    # Gráfico: valor por forma de pagamento em cada loja.
    grafico = BarChart()
    grafico.title = "Valor por forma de pagamento"
    grafico.height, grafico.width = 7, 22.5
    for coluna, loja in (("C", lojas[0]), ("E", lojas[1])):
        dados = Reference(ws, range_string=f"Resumo!{coluna}10:{coluna}{linha_total - 1}")
        grafico.add_data(dados, from_rows=False, titles_from_data=False)
        serie = grafico.series[-1]
        serie.graphicalProperties.solidFill = COR_LOJA[loja]
        serie.tx = SeriesLabel(v=loja)
    grafico.set_categories(Reference(ws, min_col=1, min_row=10, max_row=linha_total - 1))
    grafico.dataLabels = DataLabelList(showVal=True)
    grafico.dataLabels.showSerName = grafico.dataLabels.showCatName = grafico.dataLabels.showLegendKey = False
    grafico.dataLabels.numFmt = 'R$ #,##0'
    grafico.y_axis.delete = True
    grafico.y_axis.majorGridlines = None
    grafico.x_axis.delete = False
    grafico.legend.position = "b"
    ws.add_chart(grafico, f"A{total_cartoes + 2}")


def exportar_conferencia(destino: str | Path, notas: list[dict], meta: dict[str, str],
                         gerado: dt.datetime | None = None,
                         lojas: tuple[str, str] = USUARIOS["marcos"][1], com_pix: bool = False) -> None:
    periodo = fmt_periodo(meta.get("periodo_inicio", ""), meta.get("periodo_fim", ""))
    wb = Workbook()
    resumo = wb.active
    ultimas = {}
    for loja in lojas:
        da_loja = sorted((r for r in notas if r["loja"] == loja),
                         key=lambda r: (r["data_venda"], r["hora_venda"]))
        ultimas[loja] = _aba_loja(wb, loja, da_loja, periodo)
    _aba_resumo(resumo, lojas, ultimas, periodo, meta.get("origem_arquivo", ""),
                gerado or dt.datetime.now(), com_pix, bandeiras(notas))
    wb.save(destino)
