from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from core import estatisticas, fmt_brl, fmt_periodo, plural
from ui.widgets import Barra, botao, cartao, logo, texto
from ui import theme


class PaginaInicio(QWidget):
    def __init__(self, carregar, abrir_ultima) -> None:
        super().__init__()
        self.setObjectName("pagina")
        fora = QVBoxLayout(self)
        fora.setContentsMargins(40, 40, 40, 40)
        fora.addStretch(1)
        fora.addWidget(logo(88), 0, Qt.AlignHCenter)
        fora.addSpacing(10)
        titulo = texto("Conferência de notas", "titulo", "font-size: 32px;")
        sub = texto("Vendas da Rede contra as notas fiscais das duas lojas.", "suave", "font-size: 15px;")
        for w in (titulo, sub):
            w.setAlignment(Qt.AlignCenter)
            fora.addWidget(w)
        fora.addSpacing(28)

        linha = QHBoxLayout()
        linha.setSpacing(18)
        linha.addStretch()

        novo, lay = cartao(26)
        novo.setFixedWidth(360)
        lay.addWidget(texto("Novo relatório", "secao"))
        dica = texto("Escolha a planilha .xlsx da Rede e depois os dias que quer conferir. "
                     "O que já foi marcado continua marcado.", "suave")
        dica.setWordWrap(True)
        lay.addWidget(dica)
        lay.addStretch()
        lay.addWidget(botao("Carregar relatório", "principal", carregar))
        linha.addWidget(novo)

        ultima, lay = cartao(26)
        ultima.setFixedWidth(360)
        lay.addWidget(texto("Última conferência", "secao"))
        self.detalhe = texto("", "suave")
        self.detalhe.setWordWrap(True)
        lay.addWidget(self.detalhe)
        self.barra = Barra(theme.VERDE)
        lay.addWidget(self.barra)
        lay.addStretch()
        self.btn_ultima = botao("Abrir última conferência", "", abrir_ultima)
        lay.addWidget(self.btn_ultima)
        linha.addWidget(ultima)

        linha.addStretch()
        fora.addLayout(linha)
        fora.addStretch(2)

    def atualizar(self, linhas: list[dict], meta: dict[str, str]) -> None:
        tem = bool(linhas)
        self.btn_ultima.setEnabled(tem)
        self.barra.setVisible(tem)
        if not tem:
            self.detalhe.setText("Nenhuma conferência salva ainda. Comece carregando um relatório.")
            return
        s = estatisticas(linhas)
        self.barra.definir(s["pct"])
        self.detalhe.setText(
            f"{fmt_periodo(meta.get('periodo_inicio', ''), meta.get('periodo_fim', ''))}\n"
            f"{plural(s['qtd'], 'nota', 'notas')}, {fmt_brl(s['val'])}\n"
            f"{s['ok']} de {s['qtd']} lançadas"
        )
