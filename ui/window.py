from __future__ import annotations

import datetime as dt
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup, QDialog, QFileDialog, QHBoxLayout, QMainWindow, QMessageBox,
    QStackedWidget, QVBoxLayout, QWidget,
)

from core import fmt_periodo, plural
from database import (
    ensure_sql_exists, get_checked_map, load_from_sql,
    replace_notas_preserving_checks, set_checked,
)
from exportar import exportar_conferencia, nome_sugerido
from parser import parse_rede_excel
from ui.conferencia import PaginaConferencia
from ui.dialogo_periodo import DialogoPeriodo
from ui.inicio import PaginaInicio
from ui.resumo import PaginaResumo
from ui.widgets import Aviso, botao, logo, texto


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Mix Moda | Conferência de notas")
        self.setMinimumSize(1180, 680)
        self.resize(1440, 900)

        ensure_sql_exists()
        self.conn, self.meta = load_from_sql()

        raiz = QWidget()
        self.setCentralWidget(raiz)
        lay = QHBoxLayout(raiz)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self._menu())

        self.paginas = QStackedWidget()
        self.inicio = PaginaInicio(self.carregar, self.abrir_ultima)
        self.resumo = PaginaResumo(self.conferir_loja, self.baixar_planilha)
        self.conferencia = PaginaConferencia()
        for p in (self.inicio, self.resumo, self.conferencia):
            self.paginas.addWidget(p)
        lay.addWidget(self.paginas, 1)

        self.aviso = Aviso(raiz)
        for painel in self.conferencia.paineis:
            painel.tabela.alternar.connect(self.marcar)
            painel.tabela.copiou.connect(self.aviso.mostrar)

        QShortcut(QKeySequence.Open, self, activated=self.carregar)
        QShortcut(QKeySequence.Save, self, activated=self.baixar_planilha)
        QShortcut(QKeySequence.Find, self, activated=self._focar_busca)

        self._atualizar()
        self.ir(self.inicio)

    def _menu(self) -> QWidget:
        menu = QWidget()
        menu.setObjectName("menu")
        menu.setAttribute(Qt.WA_StyledBackground)
        menu.setFixedWidth(208)
        lay = QVBoxLayout(menu)
        lay.setContentsMargins(14, 22, 14, 18)
        lay.setSpacing(6)
        lay.addWidget(logo(56))
        lay.addSpacing(6)
        lay.addWidget(texto("Mix Moda", "", "font-size: 22px; font-weight: 700;"))
        lay.addWidget(texto("Conferência de notas", "menuSuave"))
        lay.addSpacing(22)

        self.grupo_nav = QButtonGroup(self)
        self.navs = []
        for i, rotulo in enumerate(("Início", "Resumo", "Conferir notas")):
            b = botao(rotulo, "nav", lambda i=i: self.ir(self.paginas.widget(i)))
            b.setCheckable(True)
            self.grupo_nav.addButton(b)
            self.navs.append(b)
            lay.addWidget(b)
        lay.addStretch()
        self.btn_baixar = botao("Baixar planilha", "", self.baixar_planilha)
        self.btn_baixar.setToolTip("Salvar a conferência em Excel (Ctrl+S)")
        lay.addWidget(self.btn_baixar)
        lay.addWidget(botao("Carregar relatório", "principal", self.carregar))
        salvo = texto("Salvo automaticamente no .sql", "menuSuave")
        salvo.setWordWrap(True)
        lay.addSpacing(8)
        lay.addWidget(salvo)
        return menu

    # ---------- navegação ----------
    def ir(self, pagina: QWidget) -> None:
        self.paginas.setCurrentWidget(pagina)
        self.navs[self.paginas.indexOf(pagina)].setChecked(True)

    def conferir_loja(self, loja: str) -> None:
        self.conferencia.lojas.escolher(loja)
        self.ir(self.conferencia)

    def abrir_ultima(self) -> None:
        self.conn, self.meta = load_from_sql()
        self._atualizar()
        self.ir(self.conferencia)

    def _focar_busca(self) -> None:
        if self._linhas():
            self.ir(self.conferencia)
            self.conferencia.busca.setFocus()
            self.conferencia.busca.selectAll()

    # ---------- dados ----------
    def _linhas(self) -> list[dict]:
        cur = self.conn.execute(
            "SELECT * FROM notas ORDER BY checked ASC, data_venda DESC, hora_venda DESC"
        )
        return [dict(r) for r in cur.fetchall()]

    def _atualizar(self) -> None:
        linhas = self._linhas()
        ini, fim = self.meta.get("periodo_inicio", ""), self.meta.get("periodo_fim", "")
        periodo = fmt_periodo(ini, fim)
        self.inicio.atualizar(linhas, self.meta)
        self.resumo.atualizar(linhas, periodo, self.meta.get("origem_arquivo", ""))
        self.conferencia.atualizar(linhas, periodo, ini != fim)
        for nav in self.navs[1:]:
            nav.setEnabled(bool(linhas))
        self.btn_baixar.setEnabled(bool(linhas))

    def marcar(self, tx_hash: str, checked: int) -> None:
        try:
            set_checked(self.conn, tx_hash, checked, self.meta)
        except OSError as erro:
            QMessageBox.critical(self, "Não foi possível salvar",
                                 f"O arquivo .sql não pôde ser gravado.\nFeche programas que o estejam usando.\n\n{erro}")
        self._atualizar()
        self.aviso.mostrar("Nota marcada como lançada" if checked else "Marcação removida")

    def carregar(self) -> None:
        caminho, _ = QFileDialog.getOpenFileName(self, "Relatório da Rede", "", "Planilhas Excel (*.xlsx)")
        if not caminho:
            return
        try:
            registros = parse_rede_excel(caminho, dt.date.min, dt.date.max)
        except Exception as erro:  # arquivo corrompido, aberto em outro programa etc.
            QMessageBox.critical(self, "Não consegui ler o arquivo",
                                 f"Confira se é um .xlsx da Rede e se ele não está aberto no Excel.\n\n{erro}")
            return
        if not registros:
            QMessageBox.warning(self, "Nenhuma venda encontrada",
                                "Não há vendas aprovadas das máquinas 9315 ou 9310 neste arquivo. "
                                "A conferência atual foi mantida.")
            return

        arquivo = Path(caminho).name
        dialogo = DialogoPeriodo(registros, arquivo, self)
        if dialogo.exec() != QDialog.Accepted:
            return
        self.importar(dialogo.selecionados(), *dialogo.periodo(), arquivo)

    def importar(self, registros: list[dict], ini: dt.date, fim: dt.date, arquivo: str) -> None:
        self.meta.update(periodo_inicio=ini.isoformat(), periodo_fim=fim.isoformat(), origem_arquivo=arquivo)
        replace_notas_preserving_checks(
            self.conn, registros, get_checked_map(self.conn),
            self.meta["periodo_inicio"], self.meta["periodo_fim"], arquivo,
        )
        self.conferencia.busca.clear()
        for filtro in (self.conferencia.lojas, self.conferencia.situacao, self.conferencia.tipo):
            next(iter(filtro.botoes.values())).setChecked(True)
        self._atualizar()
        self.ir(self.resumo)
        self.aviso.mostrar(f"{plural(len(registros), 'nota carregada', 'notas carregadas')}")

    def baixar_planilha(self) -> None:
        linhas = self._linhas()
        if not linhas:
            return
        pasta = QStandardPaths.writableLocation(QStandardPaths.DownloadLocation) or str(Path.home())
        caminho, _ = QFileDialog.getSaveFileName(
            self, "Salvar planilha da conferência",
            str(Path(pasta) / nome_sugerido(self.meta)), "Planilha Excel (*.xlsx)",
        )
        if not caminho:
            return
        if not caminho.lower().endswith(".xlsx"):
            caminho += ".xlsx"
        try:
            exportar_conferencia(caminho, linhas, self.meta)
        except OSError as erro:
            QMessageBox.critical(self, "Não foi possível salvar a planilha",
                                 f"Se ela já estiver aberta no Excel, feche e tente de novo.\n\n{erro}")
            return
        pergunta = QMessageBox(self)
        pergunta.setWindowTitle("Planilha salva")
        pergunta.setText(f"Planilha salva em:\n{caminho}")
        abrir = pergunta.addButton("Abrir planilha", QMessageBox.AcceptRole)
        pergunta.addButton("Fechar", QMessageBox.RejectRole)
        pergunta.exec()
        if pergunta.clickedButton() is abrir:
            QDesktopServices.openUrl(QUrl.fromLocalFile(caminho))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "aviso"):
            self.aviso.reposicionar()
