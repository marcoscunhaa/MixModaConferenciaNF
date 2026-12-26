"""Janela para anotar um Pix: loja, valor e horário."""
from __future__ import annotations

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QButtonGroup, QDateEdit, QDialog, QFrame, QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout,
)

from core import fmt_brl, ler_hora, ler_valor
from ui import theme
from ui.widgets import botao, texto


class DialogoPix(QDialog):
    def __init__(self, lojas: tuple[str, str], periodo: tuple[str, str], salvar,
                 loja_inicial: str | None = None, pai=None) -> None:
        """salvar(loja, data, hora, valor) devolve True quando o Pix foi gravado."""
        super().__init__(pai)
        self.salvar = salvar
        self.setWindowTitle("Adicionar Pix")
        self.setFixedWidth(500)

        fora = QVBoxLayout(self)
        fora.setContentsMargins(0, 0, 0, 0)
        fora.setSpacing(0)

        topo = QFrame()
        topo.setObjectName("topoPix")
        topo.setStyleSheet(
            "QFrame#topoPix { background: qlineargradient(x1:0, y1:0, x2:1, y2:1,"
            f" stop:0 {theme.TINTA}, stop:0.6 #4A22B8, stop:1 #B0188C); }}"
            "QFrame#topoPix QLabel { color: white; }"
        )
        t = QVBoxLayout(topo)
        t.setContentsMargins(28, 20, 28, 20)
        t.addWidget(texto("Adicionar Pix", "", "font-size: 24px; font-weight: 700;"))
        t.addWidget(texto("Anote a loja, o valor e o horário.", "", "font-size: 14px;"))
        fora.addWidget(topo)

        lay = QVBoxLayout()
        lay.setContentsMargins(28, 20, 28, 22)
        lay.setSpacing(8)
        fora.addLayout(lay)
        rotulo = "font-size: 15px; font-weight: 700;"

        lay.addWidget(texto("Em qual loja?", "", rotulo))
        linha = QHBoxLayout()
        linha.setSpacing(12)
        self.grupo = QButtonGroup(self)
        self.opcoes: dict[str, QPushButton] = {}
        for loja in lojas:
            cor = theme.COR_LOJA[loja]
            b = QPushButton(loja)
            b.setCheckable(True)
            b.setAutoDefault(False)
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(
                f"QPushButton {{ color: {cor}; font-size: 15px; font-weight: 700; min-height: 40px;"
                f" border: 2px solid {theme.LINHA}; border-radius: 12px; }}"
                f"QPushButton:hover, QPushButton:focus {{ border-color: {cor}; }}"
                f"QPushButton:checked {{ background: {cor}; border-color: {cor}; color: white; }}"
            )
            self.grupo.addButton(b)
            self.opcoes[loja] = b
            linha.addWidget(b)
        if loja_inicial in self.opcoes:
            self.opcoes[loja_inicial].setChecked(True)
        lay.addLayout(linha)
        lay.addSpacing(8)

        lay.addWidget(texto("Valor do Pix", "", rotulo))
        self.valor = QLineEdit()
        self.valor.setPlaceholderText("R$ 0,00")
        self.valor.setStyleSheet("font-size: 30px; font-weight: 700; min-height: 44px;")
        lay.addWidget(self.valor)
        lay.addSpacing(8)

        campos = QHBoxLayout()
        campos.setSpacing(12)
        col_hora, col_dia = QVBoxLayout(), QVBoxLayout()
        col_hora.addWidget(texto("Horário", "", rotulo))
        self.hora = QLineEdit()
        self.hora.setPlaceholderText("14:30")
        self.hora.setMaxLength(5)
        self.hora.setStyleSheet("font-size: 20px; min-height: 30px;")
        col_hora.addWidget(self.hora)
        col_dia.addWidget(texto("Dia", "", rotulo))
        self.dia = QDateEdit()
        self.dia.setCalendarPopup(True)
        self.dia.setDisplayFormat("dd/MM/yyyy")
        self.dia.setStyleSheet("font-size: 17px; min-height: 30px;")
        hoje = QDate.currentDate()
        de, ate = (QDate.fromString(d, "yyyy-MM-dd") for d in periodo)
        if de.isValid() and ate.isValid():
            self.dia.setDateRange(de, ate)
            self.dia.setDate(ate)
            self.dia.setToolTip("Para anotar Pix de outro dia, carregue o relatório desse dia.")
        else:
            self.dia.setDateRange(QDate(2020, 1, 1), hoje)
            self.dia.setDate(hoje)
        col_dia.addWidget(self.dia)
        campos.addLayout(col_hora, 1)
        campos.addLayout(col_dia, 1)
        lay.addLayout(campos)

        self.mensagem = texto("", "", "font-weight: 700;")
        self.mensagem.setWordWrap(True)
        self.mensagem.setMinimumHeight(36)
        lay.addWidget(self.mensagem)

        acoes = QHBoxLayout()
        cancelar = botao("Fechar", "", self.reject)
        outro = botao("Salvar e anotar outro", "", self.salvar_e_continuar)
        self.ok = botao("Salvar Pix", "principal", self.salvar_e_fechar)
        for b in (cancelar, outro, self.ok):
            b.setAutoDefault(False)
            b.setStyleSheet("font-size: 14px; min-height: 24px;")
        acoes.addWidget(cancelar)
        acoes.addStretch()
        acoes.addWidget(outro)
        acoes.addWidget(self.ok)
        lay.addLayout(acoes)

        self.valor.returnPressed.connect(self.hora.setFocus)
        self.hora.returnPressed.connect(self.salvar_e_fechar)
        for campo in (self.valor, self.hora):
            campo.textEdited.connect(lambda _: self.mensagem.clear())
        self.valor.setFocus()

    def _erro(self, mensagem: str, campo=None) -> None:
        self.mensagem.setStyleSheet("font-weight: 700; color: #B3261E;")
        self.mensagem.setText(mensagem)
        if campo is not None:
            campo.setFocus()
            campo.selectAll()

    def _gravar(self) -> str | None:
        escolhida = self.grupo.checkedButton()
        if escolhida is None:
            self._erro("Escolha a loja do Pix.")
            return None
        valor = ler_valor(self.valor.text())
        if valor is None:
            self._erro("Digite o valor do Pix, por exemplo 35,50.", self.valor)
            return None
        hora = ler_hora(self.hora.text())
        if hora is None:
            self._erro("Digite a hora e os minutos, por exemplo 14:30.", self.hora)
            return None
        loja = next(nome for nome, b in self.opcoes.items() if b is escolhida)
        if not self.salvar(loja, self.dia.date().toString("yyyy-MM-dd"), hora, valor):
            return None
        return f"Pix de {fmt_brl(valor)} às {hora} salvo em {loja}."

    def salvar_e_fechar(self) -> None:
        if self._gravar():
            self.accept()

    def salvar_e_continuar(self) -> None:
        feito = self._gravar()
        if feito:
            self.valor.clear()
            self.hora.clear()
            self.valor.setFocus()
            self.mensagem.setStyleSheet(f"font-weight: 700; color: {theme.VERDE};")
            self.mensagem.setText(feito)
