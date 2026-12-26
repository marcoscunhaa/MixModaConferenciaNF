from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from core import FINAIS, bandeiras, estatisticas, fmt_brl, plural, soma_cartoes, tipos_exibidos
from ui import theme
from ui.widgets import Anel, Barra, botao, cartao, texto


class CartaoLoja(QFrame):
    def __init__(self, loja: str, conferir, com_pix: bool) -> None:
        super().__init__()
        self.setObjectName("cartao")
        self.com_pix = com_pix
        cor = theme.COR_LOJA[loja]
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(10)
        topo = QHBoxLayout()
        topo.addWidget(texto(loja, "secao", f"color: {cor}; font-size: 18px;"))
        topo.addStretch()
        topo.addWidget(texto(f"Máquina final {FINAIS[loja]}", "suave"))
        lay.addLayout(topo)
        self.valor = texto("", "", "font-size: 30px; font-weight: 700;")
        self.notas = texto("", "suave")
        self.barra = Barra(cor, altura=10)
        lay.addWidget(self.valor)
        lay.addWidget(self.notas)
        lay.addWidget(self.barra)
        base = QHBoxLayout()
        self.falta = texto("", "", "font-weight: 600;")
        base.addWidget(self.falta)
        base.addStretch()
        base.addWidget(botao("Conferir notas", "", lambda: conferir(loja)))
        lay.addLayout(base)

    def atualizar(self, s: dict) -> None:
        self.valor.setText(fmt_brl(s["val"]))
        pix = s["pix"][0]
        partes = f"{plural(s['qtd'], 'nota', 'notas')}"
        if self.com_pix:
            partes = f"{s['qtd'] - pix} no cartão e {pix} Pix"
        self.notas.setText(f"{partes}, {s['ok']} já {'lançada' if s['ok'] == 1 else 'lançadas'}")
        self.barra.definir(s["pct"])
        if s["falta"]:
            self.falta.setStyleSheet(f"font-weight: 700; color: {theme.AMBAR};")
            self.falta.setText(f"Faltam {s['falta']} ({fmt_brl(s['falta_val'])})")
        else:
            self.falta.setStyleSheet(f"font-weight: 700; color: {theme.VERDE};")
            self.falta.setText("Tudo lançado" if s["qtd"] else "Sem vendas no período")


class CartaoBandeiras(QFrame):
    """Todos os cartões: cada bandeira por loja e a soma no final."""

    def __init__(self, lojas: tuple[str, str]) -> None:
        super().__init__()
        self.lojas = lojas
        self.setObjectName("cartao")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 22, 22, 22)
        lay.setSpacing(12)
        topo = QHBoxLayout()
        topo.addWidget(texto("Cartões por bandeira", "secao"))
        topo.addStretch()
        self.total = texto("", "", f"font-size: 20px; font-weight: 700; color: {theme.VIOLETA};")
        topo.addWidget(self.total)
        lay.addLayout(topo)
        self.grade = QGridLayout()
        self.grade.setSpacing(0)
        lay.addLayout(self.grade)

    def _celula(self, conteudo: str, estilo: str, linha: int, coluna: int) -> None:
        cel = texto(conteudo, "", estilo)
        if coluna:
            cel.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            cel.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.grade.addWidget(cel, linha, coluna)

    def atualizar(self, linhas: list[dict]) -> None:
        while self.grade.count():
            antigo = self.grade.takeAt(0).widget()
            antigo.hide()
            antigo.deleteLater()

        grupos = [[r for r in linhas if r["loja"] == loja] for loja in self.lojas] + [linhas]
        qtd, valor = soma_cartoes(linhas)
        self.total.setText(f"{plural(qtd, 'nota', 'notas')}, {fmt_brl(valor)}")

        cabecalho = f"padding: 10px 12px; color: {theme.SUAVE}; border-bottom: 3px solid {theme.LINHA};"
        self._celula("Bandeira", cabecalho, 0, 0)
        for c, nome in enumerate([*self.lojas, "Duas lojas"], start=1):
            cor = theme.COR_LOJA.get(nome, theme.TINTA)
            self._celula(nome, f"color: {cor}; font-weight: 700; padding: 10px 12px;"
                               f" border-bottom: 3px solid {cor};", 0, c)

        nomes = bandeiras(linhas)
        for l, bandeira in enumerate([*nomes, None], start=1):
            estilo = (f"padding: 12px; border-bottom: 1px solid {theme.LINHA};" if bandeira
                      else "padding: 12px; background: #F0EDFC; font-weight: 700;")
            self._celula(bandeira or "Total em cartões", estilo, l, 0)
            for c, grupo in enumerate(grupos, start=1):
                n, v = soma_cartoes(grupo, bandeira)
                self._celula(f"{plural(n, 'nota', 'notas')}    {fmt_brl(v)}", estilo, l, c)

        self.grade.setColumnStretch(0, 2)
        for c in range(1, 4):
            self.grade.setColumnStretch(c, 3)


class PaginaResumo(QScrollArea):
    def __init__(self, lojas_usuario: tuple[str, str], conferir, baixar, com_pix: bool = False) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        self.lojas = lojas_usuario
        self.com_pix = com_pix
        self.tipos = tipos_exibidos(com_pix)
        miolo = QWidget()
        miolo.setObjectName("pagina")
        self.setWidget(miolo)
        lay = QVBoxLayout(miolo)
        lay.setContentsMargins(28, 24, 28, 28)
        lay.setSpacing(18)

        cabecalho = QHBoxLayout()
        titulos = QVBoxLayout()
        titulos.addWidget(texto("Resumo da conferência", "titulo"))
        self.sub = texto("", "suave")
        self.sub.setWordWrap(True)
        titulos.addWidget(self.sub)
        cabecalho.addLayout(titulos, 1)
        cabecalho.addWidget(botao("Baixar planilha", "principal", baixar), 0, Qt.AlignVCenter)
        lay.addLayout(cabecalho)

        destaque = QFrame()
        destaque.setObjectName("destaque")
        destaque.setStyleSheet(
            "QFrame#destaque { border-radius: 20px; background: qlineargradient(x1:0, y1:0, x2:1, y2:1,"
            f" stop:0 {theme.TINTA}, stop:0.55 #4A22B8, stop:1 #B0188C); }}"
            "QFrame#destaque QLabel { color: white; }"
        )
        d = QHBoxLayout(destaque)
        d.setContentsMargins(30, 24, 30, 24)
        d.setSpacing(34)
        esq = QVBoxLayout()
        esq.addStretch()
        esq.addWidget(texto("Total das duas lojas", "", "font-size: 15px;"))
        self.total = texto("", "", "font-size: 46px; font-weight: 700;")
        self.total_qtd = texto("", "", "font-size: 15px;")
        esq.addWidget(self.total)
        esq.addWidget(self.total_qtd)
        esq.addStretch()
        d.addLayout(esq)
        d.addStretch()
        meio = QVBoxLayout()
        meio.addStretch()
        self.lancado = texto("", "", "font-size: 15px; font-weight: 600;")
        self.pendente = texto("", "", "font-size: 15px; font-weight: 600;")
        meio.addWidget(self.lancado)
        meio.addWidget(self.pendente)
        meio.addStretch()
        d.addLayout(meio)
        self.anel = Anel()
        d.addWidget(self.anel)
        lay.addWidget(destaque)

        linha_lojas = QHBoxLayout()
        linha_lojas.setSpacing(18)
        self.cartoes = {loja: CartaoLoja(loja, conferir, com_pix) for loja in self.lojas}
        for c in self.cartoes.values():
            linha_lojas.addWidget(c, 1)
        lay.addLayout(linha_lojas)

        quadro, q = cartao(22)
        q.addWidget(texto("Quantas notas e quanto em cada forma de pagamento", "secao"))
        grade = QGridLayout()
        grade.setHorizontalSpacing(0)
        grade.setVerticalSpacing(0)
        self.celulas: dict[tuple[int, int], object] = {}
        colunas = [*self.lojas, "Duas lojas"]
        linhas = ["Forma de pagamento", *[nome for _, nome in self.tipos], "Total"]
        for c, nome in enumerate(colunas):
            cor = theme.COR_LOJA.get(nome, theme.TINTA)
            cab = texto(nome, "", f"color: {cor}; font-weight: 700; padding: 10px 12px;"
                                  f" border-bottom: 3px solid {cor};")
            cab.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            grade.addWidget(cab, 0, c + 1)
        for l, nome in enumerate(linhas):
            total = l == len(linhas) - 1
            base = "padding: 12px; border-bottom: 1px solid #E4E0F2;"
            if total:
                base = "padding: 12px; background: #F0EDFC; font-weight: 700;"
            if l == 0:
                base = f"padding: 10px 12px; color: {theme.SUAVE}; border-bottom: 3px solid #E4E0F2;"
            grade.addWidget(texto(nome, "", base), l, 0)
            if l == 0:
                continue
            for c in range(len(colunas)):
                cel = texto("", "", base)
                cel.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
                cel.setTextInteractionFlags(Qt.TextSelectableByMouse)
                grade.addWidget(cel, l, c + 1)
                self.celulas[(l, c)] = cel
        grade.setColumnStretch(0, 2)
        for c in range(1, 4):
            grade.setColumnStretch(c, 3)
        q.addLayout(grade)
        lay.addWidget(quadro)
        self.cartoes_bandeira = CartaoBandeiras(self.lojas)
        lay.addWidget(self.cartoes_bandeira)
        lay.addStretch()

    def atualizar(self, linhas: list[dict], periodo: str, arquivo: str) -> None:
        self.sub.setText(f"{periodo}. Arquivo: {arquivo or 'nenhum'}")
        por_loja = [estatisticas([r for r in linhas if r["loja"] == loja]) for loja in self.lojas]
        geral = estatisticas(linhas)
        self.total.setText(fmt_brl(geral["val"]))
        pix_qtd, pix_val = geral["pix"]
        self.total_qtd.setText(
            f"{geral['qtd'] - pix_qtd} no cartão e {pix_qtd} Pix ({fmt_brl(pix_val)} em Pix)"
            if self.com_pix else plural(geral["qtd"], "nota", "notas"))
        self.lancado.setText(f"Lançadas: {geral['ok']} ({fmt_brl(geral['ok_val'])})")
        self.pendente.setText(f"Faltam: {geral['falta']} ({fmt_brl(geral['falta_val'])})")
        self.anel.definir(geral["pct"])
        self.cartoes_bandeira.atualizar(linhas)
        for loja, s in zip(self.lojas, por_loja):
            self.cartoes[loja].atualizar(s)
        for c, s in enumerate([*por_loja, geral]):
            valores = [s[chave] for chave, _ in self.tipos] + [(s["qtd"], s["val"])]
            for l, (qtd, val) in enumerate(valores, start=1):
                self.celulas[(l, c)].setText(f"{plural(qtd, 'nota', 'notas')}    {fmt_brl(val)}")
