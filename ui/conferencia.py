from __future__ import annotations

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QDateEdit, QHBoxLayout, QLineEdit, QStackedLayout, QVBoxLayout, QWidget,
)

from core import CURTO, FINAIS, estatisticas, fmt_brl, ler_hora, ler_valor, plural, tipo_de
from parser import _normalize_autorizador
from ui import theme
from ui.tabela import TabelaNotas
from ui.widgets import Barra, botao, cartao, texto


class Filtros(QWidget):
    """Grupo de botões em que só um fica marcado."""

    mudou = Signal()

    def __init__(self, opcoes: list[tuple[str, str]]) -> None:
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.grupo = QButtonGroup(self)
        self.botoes = {}
        for chave, rotulo in opcoes:
            b = botao(rotulo, "filtro")
            b.setCheckable(True)
            b.setProperty("chave", chave)
            self.grupo.addButton(b)
            self.botoes[chave] = b
            lay.addWidget(b)
        self.botoes[opcoes[0][0]].setChecked(True)
        self.grupo.buttonClicked.connect(lambda _: self.mudou.emit())

    def valor(self) -> str:
        return self.grupo.checkedButton().property("chave")

    def escolher(self, chave: str) -> None:
        self.botoes[chave].setChecked(True)
        self.mudou.emit()


class FormPix(QWidget):
    """Digitar um Pix: valor, horário e Enter."""

    pronto = Signal(float, str)

    def __init__(self, cor: str) -> None:
        super().__init__()
        fora = QVBoxLayout(self)
        fora.setContentsMargins(0, 2, 0, 2)
        fora.setSpacing(4)
        linha = QHBoxLayout()
        linha.setSpacing(8)
        campo = "font-size: 17px; min-height: 26px;"
        self.valor = QLineEdit()
        self.valor.setPlaceholderText("Valor 35,50")
        self.hora = QLineEdit()
        self.hora.setPlaceholderText("Hora 14:30")
        self.hora.setMaxLength(5)
        self.hora.setFixedWidth(120)
        for w in (self.valor, self.hora):
            w.setStyleSheet(campo)
        self.botao = botao("Adicionar Pix", "", self.enviar)
        self.botao.setStyleSheet(
            f"QPushButton {{ background: {cor}; border-color: {cor}; color: white; font-size: 14px;"
            " min-height: 26px; } QPushButton:focus { border: 2px solid #1D1240; }"
        )
        linha.addWidget(self.valor, 1)
        linha.addWidget(self.hora)
        linha.addWidget(self.botao)
        fora.addLayout(linha)
        self.erro = texto("", "", "color: #B3261E; font-weight: 600;")
        self.erro.setWordWrap(True)
        self.erro.hide()
        fora.addWidget(self.erro)
        self.valor.returnPressed.connect(self.hora.setFocus)
        self.hora.returnPressed.connect(self.enviar)
        for w in (self.valor, self.hora):
            w.textEdited.connect(lambda _: self.erro.hide())

    def _avisar(self, mensagem: str, campo: QLineEdit) -> None:
        self.erro.setText(mensagem)
        self.erro.show()
        campo.setFocus()
        campo.selectAll()

    def enviar(self) -> None:
        valor = ler_valor(self.valor.text())
        if valor is None:
            self._avisar("Digite o valor do Pix, por exemplo 35,50.", self.valor)
            return
        hora = ler_hora(self.hora.text())
        if hora is None:
            self._avisar("Digite a hora e os minutos, por exemplo 14:30.", self.hora)
            return
        self.erro.hide()
        self.pronto.emit(valor, hora)

    def limpar(self) -> None:
        self.valor.clear()
        self.hora.clear()
        self.valor.setFocus()


class PainelLoja(QWidget):
    def __init__(self, loja: str) -> None:
        super().__init__()
        self.loja = loja
        cor = theme.COR_LOJA[loja]
        fora = QVBoxLayout(self)
        fora.setContentsMargins(0, 0, 0, 0)
        quadro, lay = cartao(14, 8)
        fora.addWidget(quadro)

        topo = QHBoxLayout()
        nome = QVBoxLayout()
        nome.setSpacing(0)
        nome.addWidget(texto(loja, "secao", f"color: {cor}; font-size: 18px;"))
        nome.addWidget(texto(f"Máquina final {FINAIS[loja]}", "suave"))
        topo.addLayout(nome)
        topo.addStretch()
        soma = QVBoxLayout()
        soma.setSpacing(0)
        self.valor = texto("", "", "font-size: 20px; font-weight: 700;")
        self.status = texto("", "suave")
        for w in (self.valor, self.status):
            w.setAlignment(Qt.AlignRight)
            soma.addWidget(w)
        topo.addLayout(soma)
        lay.addLayout(topo)

        self.barra = Barra(cor)
        lay.addWidget(self.barra)
        self.form = FormPix(cor)
        self.form.hide()
        lay.addWidget(self.form)

        self.pilha = QStackedLayout()
        self.tabela = TabelaNotas()
        self.vazio = texto("", "suave")
        self.vazio.setAlignment(Qt.AlignCenter)
        self.vazio.setWordWrap(True)
        self.pilha.addWidget(self.tabela)
        self.pilha.addWidget(self.vazio)
        lay.addLayout(self.pilha, 1)

    def atualizar(self, todas: list[dict], visiveis: list[dict], com_data: bool, pix: bool) -> None:
        s = estatisticas(todas)
        self.valor.setText(fmt_brl(s["val"]))
        quantos = plural(s["qtd"], "Pix", "Pix") if pix else plural(s["qtd"], "nota", "notas")
        self.status.setText(f"{quantos}, {s['ok']} {('lançado' if s['ok'] == 1 else 'lançados') if pix else ('lançada' if s['ok'] == 1 else 'lançadas')}")
        self.tabela.modelo.pix = pix
        self.form.setVisible(pix)
        self.barra.definir(s["pct"])

        # Mantém rolagem e célula atual ao redesenhar depois de um check.
        rolagem = self.tabela.verticalScrollBar().value()
        atual = self.tabela.currentIndex()
        linha, coluna = atual.row(), atual.column()
        self.tabela.modelo.definir(visiveis, com_data)
        self.tabela.ajustar_colunas()
        if linha >= 0 and visiveis:
            self.tabela.setCurrentIndex(self.tabela.modelo.index(min(linha, len(visiveis) - 1), coluna))
        self.tabela.verticalScrollBar().setValue(rolagem)

        if not visiveis:
            self.vazio.setText(("Nenhum Pix ainda.\nDigite o valor e o horário acima e clique em Adicionar Pix." if pix else "Sem vendas desta loja no período.") if not todas
                               else "Nenhuma nota com esses filtros.\nLimpe a busca ou escolha Todas.")
        self.pilha.setCurrentWidget(self.tabela if visiveis else self.vazio)


class PaginaConferencia(QWidget):
    def __init__(self, lojas: tuple[str, str], com_pix: bool = False) -> None:
        super().__init__()
        self.setObjectName("pagina")
        self.linhas: list[dict] = []
        self.com_data = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        topo = QHBoxLayout()
        titulos = QVBoxLayout()
        titulos.addWidget(texto("Conferir notas", "titulo"))
        self.sub = texto("", "suave")
        self.sub.setWordWrap(True)
        titulos.addWidget(self.sub)
        topo.addLayout(titulos, 1)
        self.lojas = Filtros([("todas", "Duas lojas"), *[(loja, CURTO[loja]) for loja in lojas]])
        topo.addWidget(self.lojas, 0, Qt.AlignBottom)
        lay.addLayout(topo)

        # Cartão e Pix são conferidos em listas separadas.
        self.vista = Filtros([("cartao", "Cartões"), ("pix", "Pix")])
        self.vista.setVisible(com_pix)
        linha_vista = QHBoxLayout()
        linha_vista.addWidget(self.vista)
        linha_vista.addStretch()
        self.rotulo_dia = texto("Dia do Pix", "", "font-weight: 700;")
        self.dia = QDateEdit()
        self.dia.setCalendarPopup(True)
        self.dia.setDisplayFormat("dd/MM/yyyy")
        self.dia.setMinimumWidth(150)
        self._periodo: tuple[str, str] | None = None
        linha_vista.addWidget(self.rotulo_dia)
        linha_vista.addWidget(self.dia)
        lay.addLayout(linha_vista)

        self.busca = QLineEdit()
        self.busca.setPlaceholderText("Buscar por valor, autorizador ou bandeira (Ctrl+F)")
        self.busca.setClearButtonEnabled(True)
        lay.addWidget(self.busca)

        barra = QHBoxLayout()
        self.situacao = Filtros([("todas", "Todas"), ("falta", "Faltam lançar"), ("ok", "Lançadas")])
        self.tipo = Filtros([("todos", "Todas as formas"), ("deb", "Débito"), ("1x", "1x"), ("parc", "Parcelado")])
        barra.addWidget(self.situacao)
        barra.addStretch()
        barra.addWidget(self.tipo)
        lay.addLayout(barra)

        paineis = QHBoxLayout()
        paineis.setSpacing(14)
        self.paineis = [PainelLoja(loja) for loja in lojas]
        for p in self.paineis:
            paineis.addWidget(p, 1)
        lay.addLayout(paineis, 1)

        self.dica = texto("Clique no círculo para marcar a nota. Clique no valor ou no autorizador para copiar. "
                            "No teclado: setas movem, espaço marca, Enter copia.", "suave")
        lay.addWidget(self.dica)

        self.busca.textChanged.connect(self.filtrar)
        for f in (self.vista, self.lojas, self.situacao, self.tipo):
            f.mudou.connect(self.filtrar)

    def limitar_dia(self, ini: str, fim: str) -> None:
        """O Pix entra num dia do período aberto. Sem relatório, vale qualquer dia até hoje."""
        if (ini, fim) == self._periodo:
            return
        self._periodo = (ini, fim)
        hoje = QDate.currentDate()
        de, ate = (QDate.fromString(d, "yyyy-MM-dd") for d in (ini, fim))
        if de.isValid() and ate.isValid():
            self.dia.setDateRange(de, ate)
            self.dia.setDate(ate)
            self.dia.setToolTip("Para lançar Pix de outro dia, carregue o relatório desse dia.")
        else:
            self.dia.setDateRange(QDate(2020, 1, 1), hoje)
            self.dia.setDate(hoje)

    def data_do_pix(self) -> str:
        return self.dia.date().toString("yyyy-MM-dd")

    def atualizar(self, linhas: list[dict], periodo: str, com_data: bool) -> None:
        self.linhas, self.com_data = linhas, com_data
        self.sub.setText(periodo)
        self.filtrar()

    def _passa(self, rec: dict) -> bool:
        situacao, tipo = self.situacao.valor(), self.tipo.valor()
        if situacao != "todas" and bool(rec["checked"]) != (situacao == "ok"):
            return False
        if tipo != "todos" and self.vista.valor() != "pix" and tipo_de(rec) != tipo:
            return False
        busca = self.busca.text().strip().lower()
        if not busca:
            return True
        valor = float(rec["valor"])
        alvo = " ".join([
            fmt_brl(valor), f"{valor:.2f}", f"{valor:.2f}".replace(".", ","),
            str(rec["hora_venda"])[:5], str(rec["autorizador"]), _normalize_autorizador(rec["autorizador"]), str(rec["bandeira"]),
        ]).lower()
        return busca in alvo

    def filtrar(self) -> None:
        escolha = self.lojas.valor()
        pix = self.vista.valor() == "pix"
        self.tipo.setVisible(not pix)
        self.rotulo_dia.setVisible(pix)
        self.dia.setVisible(pix)
        campos = "no valor" if pix else "no valor ou no autorizador"
        self.dica.setText(f"Clique no círculo para marcar a nota. Clique {campos} para copiar. "
                          "No teclado: setas movem, espaço marca, Enter copia.")
        self.busca.setPlaceholderText("Buscar Pix por valor ou horário (Ctrl+F)" if pix
                                      else "Buscar por valor, autorizador ou bandeira (Ctrl+F)")
        total_pix = sum(1 for r in self.linhas if tipo_de(r) == "pix")
        self.vista.botoes["pix"].setText(f"Pix ({total_pix})")
        self.vista.botoes["cartao"].setText(f"Cartões ({len(self.linhas) - total_pix})")
        for p in self.paineis:
            p.setVisible(escolha in ("todas", p.loja))
            todas = [r for r in self.linhas if r["loja"] == p.loja and (tipo_de(r) == "pix") == pix]
            p.atualizar(todas, [r for r in todas if self._passa(r)], self.com_data, pix)
