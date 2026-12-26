from __future__ import annotations

import datetime as dt

from PySide6.QtCore import QDate
from PySide6.QtWidgets import QDateEdit, QDialog, QHBoxLayout, QVBoxLayout

from core import estatisticas, fmt_brl, fmt_periodo, plural
from ui.widgets import botao, cartao, texto


class DialogoPeriodo(QDialog):
    """Depois de escolher o arquivo: quais dias conferir, com prévia."""

    def __init__(self, registros: list[dict], lojas: tuple[str, str], arquivo: str, pai=None) -> None:
        super().__init__(pai)
        self.setWindowTitle("Escolher dias")
        self.setMinimumWidth(480)
        self.registros = registros
        self.lojas = lojas
        datas = sorted(r["data_venda"] for r in registros)
        primeiro, ultimo = (QDate.fromString(d, "yyyy-MM-dd") for d in (datas[0], datas[-1]))

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 22)
        lay.setSpacing(12)
        lay.addWidget(texto("Que dias você quer conferir?", "titulo", "font-size: 20px;"))
        sub = texto(f"{arquivo}\nVendas de {fmt_periodo(datas[0], datas[-1])}", "suave")
        sub.setWordWrap(True)
        lay.addWidget(sub)

        atalhos = QHBoxLayout()
        atalhos.addWidget(botao("Só o último dia", "", lambda: self._definir(ultimo, ultimo)))
        atalhos.addWidget(botao("Relatório inteiro", "", lambda: self._definir(primeiro, ultimo)))
        atalhos.addStretch()
        lay.addLayout(atalhos)

        linha = QHBoxLayout()
        self.de, self.ate = QDateEdit(), QDateEdit()
        for rotulo, campo in (("De", self.de), ("Até", self.ate)):
            campo.setCalendarPopup(True)
            campo.setDisplayFormat("dd/MM/yyyy")
            campo.setDateRange(primeiro, ultimo)
            linha.addWidget(texto(rotulo))
            linha.addWidget(campo, 1)
        lay.addLayout(linha)

        previa, p = cartao(14, 4)
        self.previa = texto("")
        p.addWidget(self.previa)
        lay.addWidget(previa)

        acoes = QHBoxLayout()
        acoes.addStretch()
        acoes.addWidget(botao("Cancelar", "", self.reject))
        self.ok = botao("Conferir estes dias", "principal", self.accept)
        self.ok.setDefault(True)
        acoes.addWidget(self.ok)
        lay.addLayout(acoes)

        self.de.dateChanged.connect(self._atualizar)
        self.ate.dateChanged.connect(self._atualizar)
        self._definir(ultimo, ultimo)

    def _definir(self, de: QDate, ate: QDate) -> None:
        self.de.setDate(de)
        self.ate.setDate(ate)
        self._atualizar()

    def periodo(self) -> tuple[dt.date, dt.date]:
        return self.de.date().toPython(), self.ate.date().toPython()

    def selecionados(self) -> list[dict]:
        ini, fim = (d.isoformat() for d in self.periodo())
        return [r for r in self.registros if ini <= r["data_venda"] <= fim]

    def _atualizar(self) -> None:
        sel = self.selecionados()
        self.ok.setEnabled(bool(sel))
        if not sel:
            self.previa.setText("Nenhuma venda nesses dias. Ajuste as datas.")
            return
        linhas = []
        for loja in self.lojas:
            s = estatisticas([{**r, "checked": 0} for r in sel if r["loja"] == loja])
            pix = s["pix"][0]
            extra = f" (sendo {pix} Pix)" if pix else ""
            linhas.append(f"{loja}: {plural(s['qtd'], 'nota', 'notas')}{extra}, {fmt_brl(s['val'])}")
        self.previa.setText("\n".join(linhas))
