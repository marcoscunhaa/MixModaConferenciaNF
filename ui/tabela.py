"""Tabela de notas de uma loja: modelo, desenho das células e interação."""
from __future__ import annotations

from typing import Any

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QKeySequence, QPainter, QPen
from PySide6.QtWidgets import QApplication, QHeaderView, QStyle, QStyledItemDelegate, QTableView

from core import fmt_brl, fmt_data, tipo_de
from parser import _normalize_autorizador
from ui import theme

COL_OK, COL_VALOR, COL_FUNCAO, COL_BANDEIRA, COL_AUT, COL_QUANDO, COL_APAGAR = range(7)
TITULOS = ["Ok", "Valor", "Função", "Bandeira", "Autoriz.", "Hora", ""]
COPIAVEIS = {COL_VALOR: "Valor", COL_AUT: "Autorizador"}


def _copiavel(rec: dict, col: int) -> bool:
    return not (col == COL_AUT and tipo_de(rec) == "pix")  # Pix não tem autorizador


class NotasModel(QAbstractTableModel):
    def __init__(self) -> None:
        super().__init__()
        self.linhas: list[dict[str, Any]] = []
        self.com_data = False
        self.com_pix = False

    def definir(self, linhas: list[dict[str, Any]], com_data: bool) -> None:
        self.beginResetModel()
        self.linhas, self.com_data = linhas, com_data
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()) -> int:
        return len(self.linhas)

    def columnCount(self, parent=QModelIndex()) -> int:
        return len(TITULOS)

    def headerData(self, secao, orientacao, papel=Qt.DisplayRole):
        if orientacao == Qt.Horizontal and papel == Qt.DisplayRole:
            return "Data e hora" if secao == COL_QUANDO and self.com_data else TITULOS[secao]
        if papel == Qt.TextAlignmentRole:
            return int((Qt.AlignRight if secao == COL_VALOR else Qt.AlignHCenter) | Qt.AlignVCenter)
        return None

    def data(self, index, papel=Qt.DisplayRole):
        rec, col = self.linhas[index.row()], index.column()
        if papel == Qt.UserRole:
            return rec
        if papel == Qt.ToolTipRole:
            if rec.get("situacao") and col in (COL_FUNCAO, COL_BANDEIRA, COL_QUANDO):
                return f"Pendente na Rede ({rec['situacao']}). Ainda pode ser recusada."
            if col == COL_APAGAR:
                return "Apagar este Pix" if rec["tipo_venda"] == "manual" else None
            if col in COPIAVEIS and _copiavel(rec, col):
                return f"Clique para copiar o {COPIAVEIS[col].lower()}"
            if col == COL_OK:
                return "Desmarcar" if rec["checked"] else "Marcar nota como lançada"
            return None
        if papel != Qt.DisplayRole:
            return None
        if col == COL_VALOR:
            return fmt_brl(float(rec["valor"]))
        if col == COL_FUNCAO:
            return {"deb": "Deb", "pix": "Pix"}.get(tipo_de(rec), str(rec["funcao"]))
        if col == COL_BANDEIRA:
            return "—" if tipo_de(rec) == "pix" else str(rec["bandeira"])
        if col == COL_AUT:
            if tipo_de(rec) == "pix":
                return "—"
            return _normalize_autorizador(rec["autorizador"])
        if col == COL_QUANDO:
            hora = str(rec["hora_venda"])[:5]
            return f"{fmt_data(rec['data_venda'])[:5]}  {hora}" if self.com_data else hora
        return ""


class NotaDelegate(QStyledItemDelegate):
    def __init__(self, tabela: "TabelaNotas") -> None:
        super().__init__(tabela)
        self.tabela = tabela

    def paint(self, p: QPainter, option, index) -> None:
        rec, col = index.data(Qt.UserRole), index.column()
        r = QRectF(option.rect)
        ok = bool(rec["checked"])
        p.save()
        p.setRenderHint(QPainter.Antialiasing)

        pendente = bool(rec.get("situacao"))
        fundo = "#E0F7EE" if ok else ("#FFF1D6" if pendente else "#FFFFFF")
        if option.state & QStyle.State_MouseOver and not ok:
            fundo = "#F6F4FD"
        p.fillRect(r, QColor(fundo))
        p.setPen(QColor("#EDEAF7"))
        p.drawLine(r.bottomLeft(), r.bottomRight())

        fonte = QFont(option.font)
        copiado = self.tabela.copiado == (rec["tx_hash"], col)

        if col == COL_APAGAR:
            if rec["tipo_venda"] == "manual":
                c = r.center()
                p.setPen(QPen(QColor("#B3261E"), 2, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(c + QPointF(-5, -5), c + QPointF(5, 5))
                p.drawLine(c + QPointF(-5, 5), c + QPointF(5, -5))
        elif col == COL_OK:
            c = QRectF(r.center().x() - 12, r.center().y() - 12, 24, 24)
            p.setPen(QPen(QColor(theme.VERDE if ok else "#ABA3CE"), 2))
            p.setBrush(QColor(theme.VERDE if ok else "#FFFFFF"))
            p.drawEllipse(c)
            if ok:
                p.setPen(QPen(QColor("#FFFFFF"), 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawPolyline([c.topLeft() + d for d in _TICK])
        elif col == COL_FUNCAO:
            frente, tras = theme.COR_TIPO[tipo_de(rec)]
            pill = QRectF(r.center().x() - 24, r.center().y() - (18 if pendente else 12), 48, 24)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(tras))
            p.drawRoundedRect(pill, 12, 12)
            fonte.setBold(True)
            p.setFont(fonte)
            p.setPen(QColor(frente))
            p.drawText(pill, Qt.AlignCenter, index.data())
            if pendente:
                fonte.setPixelSize(10)
                p.setFont(fonte)
                p.setPen(QColor("#8A5200"))
                p.drawText(QRectF(r.left(), pill.bottom(), r.width(), 14), Qt.AlignCenter, "pendente")
        else:
            alinhamento = Qt.AlignCenter
            cor = theme.SUAVE if col == COL_QUANDO else theme.TINTA
            conteudo = index.data()
            if col in COPIAVEIS and _copiavel(rec, col):
                fonte.setBold(True)
                fonte.setPixelSize(14)
                chip = r.adjusted(4, 7, -4, -7)
                p.setPen(QPen(QColor(theme.VIOLETA if copiado else "#D6D0EF"), 1))
                p.setBrush(QColor(theme.VIOLETA if copiado else ("#FFFFFF" if ok else "#FAF9FE")))
                p.drawRoundedRect(chip, 8, 8)
                if copiado:
                    cor, conteudo = "#FFFFFF", "Copiado"
            if col == COL_VALOR:
                alinhamento = Qt.AlignRight | Qt.AlignVCenter
            p.setFont(fonte)
            p.setPen(QColor(cor))
            area = r.adjusted(8, 0, -8, 0) if col in COPIAVEIS else r.adjusted(2, 0, -2, 0)
            if col == COL_BANDEIRA and p.fontMetrics().horizontalAdvance(conteudo) > area.width():
                conteudo = conteudo.replace("Mastercard", "Master")
            p.drawText(area, alinhamento, conteudo)

        if option.state & QStyle.State_HasFocus:
            p.setPen(QPen(QColor(theme.VIOLETA), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r.adjusted(2, 3, -2, -3), 8, 8)
        p.restore()


_TICK = [QPointF(6.5, 12.5), QPointF(10.5, 16.5), QPointF(17.5, 8.5)]


class TabelaNotas(QTableView):
    alternar = Signal(str, int)   # tx_hash, novo estado
    copiou = Signal(str)
    apagar = Signal(str)          # tx_hash de um Pix digitado

    def __init__(self) -> None:
        super().__init__()
        self.copiado: tuple[str, int] | None = None
        self.modelo = NotasModel()
        self.setModel(self.modelo)
        self.setItemDelegate(NotaDelegate(self))
        self.setMouseTracking(True)
        self.setShowGrid(False)
        self.setEditTriggers(QTableView.NoEditTriggers)
        self.setSelectionMode(QTableView.SingleSelection)
        self.setVerticalScrollMode(QTableView.ScrollPerPixel)
        self.verticalHeader().setVisible(False)
        self.verticalHeader().setDefaultSectionSize(46)
        cab = self.horizontalHeader()
        cab.setHighlightSections(False)
        cab.setMinimumSectionSize(44)
        for col, largura in ((COL_OK, 52), (COL_FUNCAO, 70), (COL_QUANDO, 100)):
            cab.setSectionResizeMode(col, QHeaderView.Fixed)
            self.setColumnWidth(col, largura)
        for col in (COL_VALOR, COL_BANDEIRA, COL_AUT):
            cab.setSectionResizeMode(col, QHeaderView.Stretch)
        self.clicked.connect(self._clicou)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._limpar_copiado)

    def ajustar_colunas(self) -> None:
        """Tela estreita: quem tem Pix mantém a hora (para bater em ordem) e esconde a bandeira."""
        com_data, com_pix = self.modelo.com_data, self.modelo.com_pix
        estreita = self.width() < (540 if com_data else 470)
        self.setColumnWidth(COL_OK, 44)
        self.setColumnWidth(COL_FUNCAO, 56)
        self.setColumnWidth(COL_QUANDO, 92 if com_data else 52)
        self.horizontalHeader().setSectionResizeMode(COL_APAGAR, QHeaderView.Fixed)
        self.setColumnWidth(COL_APAGAR, 34)
        self.setColumnHidden(COL_APAGAR, not com_pix)
        self.setColumnHidden(COL_BANDEIRA, com_pix and estreita)
        self.setColumnHidden(COL_QUANDO, not com_pix and self.width() < (540 if com_data else 450))

    def mostrar_nota(self, tx_hash: str) -> None:
        """Rola até a nota e a deixa selecionada."""
        for linha, rec in enumerate(self.modelo.linhas):
            if rec["tx_hash"] == tx_hash:
                index = self.modelo.index(linha, COL_VALOR)
                self.setCurrentIndex(index)
                self.scrollTo(index, QTableView.PositionAtCenter)
                self.setFocus()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.ajustar_colunas()

    def _limpar_copiado(self) -> None:
        self.copiado = None
        self.viewport().update()

    def _copiar(self, index) -> None:
        texto = index.data()
        QApplication.clipboard().setText(texto)
        self.copiado = (index.data(Qt.UserRole)["tx_hash"], index.column())
        self._timer.start(900)
        self.viewport().update()
        self.copiou.emit(f"{COPIAVEIS[index.column()]} copiado: {texto}")

    def _marcar(self, index) -> None:
        rec = index.data(Qt.UserRole)
        self.alternar.emit(rec["tx_hash"], 0 if rec["checked"] else 1)

    def _clicou(self, index) -> None:
        if index.column() == COL_OK:
            self._marcar(index)
        elif index.column() in COPIAVEIS and _copiavel(index.data(Qt.UserRole), index.column()):
            self._copiar(index)
        elif index.column() == COL_APAGAR:
            self._pedir_exclusao(index)

    def _pedir_exclusao(self, index) -> None:
        rec = index.data(Qt.UserRole)
        if rec["tipo_venda"] == "manual":
            self.apagar.emit(rec["tx_hash"])

    def keyPressEvent(self, event) -> None:
        index = self.currentIndex()
        if index.isValid():
            if event.key() == Qt.Key_Delete:
                self._pedir_exclusao(index)
                return
            if event.key() == Qt.Key_Space:
                self._marcar(index)
                return
            enter = event.key() in (Qt.Key_Return, Qt.Key_Enter)
            if ((enter or event.matches(QKeySequence.Copy)) and index.column() in COPIAVEIS
                    and _copiavel(index.data(Qt.UserRole), index.column())):
                self._copiar(index)
                return
        super().keyPressEvent(event)
