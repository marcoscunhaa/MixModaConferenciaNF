from __future__ import annotations

import datetime as dt
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup, QDialog, QFileDialog, QHBoxLayout, QMainWindow, QMessageBox,
    QStackedWidget, QVBoxLayout, QWidget,
)

from core import (
    FINAIS, USUARIOS, USUARIOS_COM_PIX, fmt_brl, fmt_data, fmt_periodo, plural, tipo_de,
)
from database import (
    adicionar_pix_manual, apagar_pix_manual, ensure_sql_exists, get_checked_map, get_meta, load_from_sql,
    conciliar_pendentes, replace_notas_preserving_checks, set_checked,
)
from exportar import exportar_conferencia, nome_sugerido
from parser import parse_rede_excel
from ui.boas_vindas import PaginaBoasVindas
from ui.conferencia import PaginaConferencia
from ui.dialogo_periodo import DialogoPeriodo
from ui.dialogo_pix import DialogoPix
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
        self.conn, _ = load_from_sql()
        self.usuario = ""
        self.lojas: tuple[str, str] = ()
        self.meta: dict[str, str] = {}

        raiz = QWidget()
        self.setCentralWidget(raiz)
        lay = QHBoxLayout(raiz)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.menu = self._menu()
        lay.addWidget(self.menu)

        self.paginas = QStackedWidget()
        self.boas_vindas = PaginaBoasVindas(self.entrar)
        self.inicio = PaginaInicio(self.carregar, self.abrir_ultima, self.lancar_pix)
        self.paginas.addWidget(self.boas_vindas)
        self.paginas.addWidget(self.inicio)
        self.resumo = self.conferencia = None
        lay.addWidget(self.paginas, 1)

        self.aviso = Aviso(raiz)

        QShortcut(QKeySequence.Open, self, activated=self.carregar)
        QShortcut(QKeySequence.Save, self, activated=self.baixar_planilha)
        QShortcut(QKeySequence.Find, self, activated=self._focar_busca)
        QShortcut(QKeySequence("Ctrl+P"), self, activated=self.lancar_pix)

        self.trocar_usuario()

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
        lay.addSpacing(16)
        self.quem = texto("", "", "font-size: 15px; font-weight: 700;")
        lay.addWidget(self.quem)
        lay.addWidget(botao("Trocar usuário", "nav", self.trocar_usuario))
        lay.addSpacing(10)

        self.grupo_nav = QButtonGroup(self)
        self.navs = []
        for i, rotulo in enumerate(("Início", "Resumo", "Conferir notas")):
            b = botao(rotulo, "nav", lambda i=i: self.ir((self.inicio, self.resumo, self.conferencia)[i]))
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

    # ---------- usuário ----------
    def trocar_usuario(self) -> None:
        self.usuario = ""
        self.menu.hide()
        self.aviso.hide()
        self.paginas.setCurrentWidget(self.boas_vindas)

    def entrar(self, usuario: str) -> None:
        nome, lojas = USUARIOS[usuario]
        self.usuario, self.lojas = usuario, lojas
        self.meta = get_meta(self.conn, usuario)

        # Resumo e conferência são montados com as lojas de quem entrou.
        for pagina in (self.resumo, self.conferencia):
            if pagina is not None:
                self.paginas.removeWidget(pagina)
                pagina.deleteLater()
        com_pix = usuario in USUARIOS_COM_PIX
        self.resumo = PaginaResumo(lojas, self.conferir_loja, self.baixar_planilha, com_pix)
        self.conferencia = PaginaConferencia(lojas, com_pix)
        self.paginas.addWidget(self.resumo)
        self.paginas.addWidget(self.conferencia)
        for painel in self.conferencia.paineis:
            painel.tabela.alternar.connect(self.marcar)
            painel.tabela.copiou.connect(self.aviso.mostrar)
            painel.tabela.apagar.connect(self.apagar_pix)
        self.conferencia.pedir_pix.connect(self.lancar_pix)

        self.quem.setText(nome)
        self.inicio.apresentar(nome, lojas, com_pix)
        self.menu.show()
        self._atualizar()
        self.ir(self.inicio)

    # ---------- navegação ----------
    def ir(self, pagina: QWidget) -> None:
        self.paginas.setCurrentWidget(pagina)
        self.navs[(self.inicio, self.resumo, self.conferencia).index(pagina)].setChecked(True)

    def conferir_loja(self, loja: str) -> None:
        self.conferencia.lojas.escolher(loja)
        self.ir(self.conferencia)

    def abrir_ultima(self) -> None:
        self.conn, _ = load_from_sql()
        self.meta = get_meta(self.conn, self.usuario)
        self._atualizar()
        self.ir(self.conferencia)

    # ---------- Pix digitado ----------
    def lancar_pix(self) -> None:
        if self.usuario not in USUARIOS_COM_PIX:
            return
        self.ir(self.conferencia)
        filtro = self.conferencia.lojas.valor()
        periodo = (self.meta.get("periodo_inicio", ""), self.meta.get("periodo_fim", ""))
        DialogoPix(self.lojas, periodo, self.adicionar_pix,
                   None if filtro == "todas" else filtro, self).exec()

    def adicionar_pix(self, loja: str, data: str, hora: str, valor: float) -> bool:
        repetido = any(
            r["loja"] == loja and tipo_de(r) == "pix" and r["data_venda"] == data
            and r["hora_venda"][:5] == hora and abs(r["valor"] - valor) < 0.005
            for r in self._linhas()
        )
        if repetido and not self._confirmar(
            "Pix repetido?",
            f"Já existe um Pix de {fmt_brl(valor)} às {hora} nesta loja.\nÉ outro Pix?",
            "Sim, salvar", "Não",
        ):
            return False
        try:
            tx_hash = adicionar_pix_manual(self.conn, loja, data, hora, valor)
        except OSError as erro:
            self._erro_ao_salvar(erro)
            return False
        # Limpa os filtros para o Pix aparecer, já selecionado, no lugar dele pelo horário.
        conf = self.conferencia
        conf.busca.clear()
        conf.situacao.escolher("todas")
        conf.tipo.escolher("todos")
        if conf.lojas.valor() not in ("todas", loja):
            conf.lojas.escolher("todas")
        self._atualizar()
        next(p for p in conf.paineis if p.loja == loja).tabela.mostrar_nota(tx_hash)
        self.aviso.mostrar(f"Pix de {fmt_brl(valor)} salvo em {loja}")
        return True

    def apagar_pix(self, tx_hash: str) -> None:
        rec = next((r for r in self._linhas() if r["tx_hash"] == tx_hash), None)
        if rec is None or not self._confirmar(
            "Apagar Pix",
            f"Apagar o Pix de {fmt_brl(rec['valor'])} das {rec['hora_venda'][:5]} ({rec['loja']})?",
            "Apagar", "Manter",
        ):
            return
        try:
            apagar_pix_manual(self.conn, tx_hash)
        except OSError as erro:
            self._erro_ao_salvar(erro)
        self._atualizar()
        self.aviso.mostrar("Pix apagado")

    def _confirmar(self, titulo: str, mensagem: str, sim: str, nao: str) -> bool:
        caixa = QMessageBox(self)
        caixa.setWindowTitle(titulo)
        caixa.setText(mensagem)
        aceitar = caixa.addButton(sim, QMessageBox.AcceptRole)
        recusar = caixa.addButton(nao, QMessageBox.RejectRole)
        caixa.setDefaultButton(recusar)
        caixa.exec()
        return caixa.clickedButton() is aceitar

    def _erro_ao_salvar(self, erro: OSError) -> None:
        QMessageBox.critical(self, "Não foi possível salvar",
                             f"O arquivo .sql não pôde ser gravado.\nFeche programas que o estejam usando.\n\n{erro}")

    def _focar_busca(self) -> None:
        if self.usuario and self._linhas():
            self.ir(self.conferencia)
            self.conferencia.busca.setFocus()
            self.conferencia.busca.selectAll()

    # ---------- dados ----------
    def _linhas(self) -> list[dict]:
        ini, fim = self.meta.get("periodo_inicio", ""), self.meta.get("periodo_fim", "")
        cur = self.conn.execute(
            "SELECT * FROM notas WHERE loja IN (?, ?) "
            "AND (tipo_venda <> 'manual' OR ? = '' OR data_venda BETWEEN ? AND ?) "
            "ORDER BY checked ASC, data_venda DESC, hora_venda DESC",
            (*self.lojas, ini, ini, fim),
        )
        return [dict(r) for r in cur.fetchall()]

    def _atualizar(self) -> None:
        linhas = self._linhas()
        ini, fim = self.meta.get("periodo_inicio", ""), self.meta.get("periodo_fim", "")
        periodo = fmt_periodo(ini, fim)
        self.inicio.atualizar(linhas, self.meta)
        periodo += self._aviso_pix_de_outros_dias(ini, fim)
        self.resumo.atualizar(linhas, periodo, self.meta.get("origem_arquivo", ""))
        com_data = ini != fim or len({r["data_venda"] for r in linhas}) > 1
        self.conferencia.atualizar(linhas, periodo, com_data)
        # Quem lança Pix à mão pode começar sem nenhum relatório.
        for nav in self.navs[1:]:
            nav.setEnabled(bool(linhas) or self.usuario in USUARIOS_COM_PIX)
        self.btn_baixar.setEnabled(bool(linhas))

    def _aviso_pix_de_outros_dias(self, ini: str, fim: str) -> str:
        """Pix digitado em outro dia continua salvo; avisa para ninguém achar que sumiu."""
        if not ini:
            return ""
        fora = self.conn.execute(
            "SELECT data_venda FROM notas WHERE tipo_venda = 'manual' AND loja IN (?, ?) "
            "AND data_venda NOT BETWEEN ? AND ? ORDER BY data_venda", (*self.lojas, ini, fim),
        ).fetchall()
        if not fora:
            return ""
        dias = ", ".join(dict.fromkeys(fmt_data(r["data_venda"])[:5] for r in fora))
        return f"   |   {len(fora)} Pix guardados de outros dias ({dias})"

    def marcar(self, tx_hash: str, checked: int) -> None:
        try:
            set_checked(self.conn, tx_hash, checked)
        except OSError as erro:
            QMessageBox.critical(self, "Não foi possível salvar",
                                 f"O arquivo .sql não pôde ser gravado.\nFeche programas que o estejam usando.\n\n{erro}")
        self._atualizar()
        self.aviso.mostrar("Nota marcada como lançada" if checked else "Marcação removida")

    def carregar(self) -> None:
        if not self.usuario:
            return
        caminho, _ = QFileDialog.getOpenFileName(self, "Relatório da Rede", "", "Planilhas Excel (*.xlsx)")
        if not caminho:
            return
        try:
            ignorados: list[str] = []
            registros = parse_rede_excel(caminho, dt.date.min, dt.date.max, ignorados)
        except Exception as erro:  # arquivo corrompido, aberto em outro programa etc.
            QMessageBox.critical(self, "Não consegui ler o arquivo",
                                 f"Confira se é um .xlsx da Rede e se ele não está aberto no Excel.\n\n{erro}")
            return
        com_pix = self.usuario in USUARIOS_COM_PIX
        registros = [r for r in registros
                     if r["loja"] in self.lojas and (com_pix or tipo_de(r) != "pix")]
        if com_pix and ignorados:
            motivos = ", ".join(sorted(set(ignorados)))
            QMessageBox.warning(
                self, "Há Pix fora da conferência",
                f"{len(ignorados)} Pix deste arquivo não entraram ({motivos}). "
                "Confira esses direto no extrato.",
            )
        if not registros:
            finais = " ou ".join(FINAIS[loja] for loja in self.lojas)
            QMessageBox.warning(
                self, "Nenhuma venda das suas lojas",
                f"Não há vendas das máquinas {finais} neste arquivo. "
                "Confira se este é o seu relatório. A conferência atual foi mantida.",
            )
            return

        arquivo = Path(caminho).name
        dialogo = DialogoPeriodo(registros, self.lojas, arquivo, self)
        if dialogo.exec() != QDialog.Accepted:
            return
        self.importar(dialogo.selecionados(), *dialogo.periodo(), arquivo, registros)

    def importar(self, registros: list[dict], ini: dt.date, fim: dt.date, arquivo: str,
                 do_arquivo: list[dict] | None = None) -> None:
        self.meta.update(periodo_inicio=ini.isoformat(), periodo_fim=fim.isoformat(), origem_arquivo=arquivo)
        marcadas = get_checked_map(self.conn)
        sumidas = conciliar_pendentes(self.conn, do_arquivo or registros, self.usuario, marcadas)
        replace_notas_preserving_checks(
            self.conn, registros, marcadas, self.usuario,
            self.meta["periodo_inicio"], self.meta["periodo_fim"], arquivo,
        )
        self.conferencia.busca.clear()
        for filtro in (self.conferencia.lojas, self.conferencia.situacao, self.conferencia.tipo):
            next(iter(filtro.botoes.values())).setChecked(True)
        self._atualizar()
        self.ir(self.resumo)
        pendentes = sum(1 for r in registros if r.get("situacao"))
        extra = f", {plural(pendentes, 'pendente', 'pendentes')}" if pendentes else ""
        self.aviso.mostrar(f"{plural(len(registros), 'nota carregada', 'notas carregadas')}{extra}")
        if sumidas:
            linhas = "\n".join(
                f"{r['loja']}, {fmt_data(r['data_venda'])} às {r['hora_venda'][:5]}, {fmt_brl(r['valor'])}"
                for r in sumidas)
            QMessageBox.warning(
                self, "Nota lançada sem aprovação",
                "Estas vendas estavam pendentes quando você lançou a nota e agora não estão no relatório:"
                f"\n\n{linhas}\n\nConfira na maquininha. Se a venda foi recusada, cancele a nota.",
            )

    def baixar_planilha(self) -> None:
        if not self.usuario:
            return
        linhas = self._linhas()
        if not linhas:
            return
        pasta = QStandardPaths.writableLocation(QStandardPaths.DownloadLocation) or str(Path.home())
        caminho, _ = QFileDialog.getSaveFileName(
            self, "Salvar planilha da conferência",
            str(Path(pasta) / nome_sugerido(self.meta, USUARIOS[self.usuario][0])), "Planilha Excel (*.xlsx)",
        )
        if not caminho:
            return
        if not caminho.lower().endswith(".xlsx"):
            caminho += ".xlsx"
        try:
            exportar_conferencia(caminho, linhas, self.meta, lojas=self.lojas,
                                 com_pix=self.usuario in USUARIOS_COM_PIX)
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
