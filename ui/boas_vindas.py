"""Primeira tela: cumprimenta e pergunta quem vai conferir."""
from __future__ import annotations

import datetime as dt

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from core import USUARIOS, saudacao
from ui import theme
from ui.widgets import logo, texto


class PaginaBoasVindas(QWidget):
    def __init__(self, entrar) -> None:
        super().__init__()
        self.setObjectName("pagina")
        self.setFocusPolicy(Qt.StrongFocus)
        fora = QVBoxLayout(self)
        fora.setContentsMargins(40, 40, 40, 40)
        fora.addStretch(2)
        fora.addWidget(logo(96), 0, Qt.AlignHCenter)
        fora.addSpacing(22)
        self.pergunta = texto("", "titulo", "font-size: 32px;")
        self.pergunta.setAlignment(Qt.AlignCenter)
        self.pergunta.setWordWrap(True)
        fora.addWidget(self.pergunta)
        fora.addSpacing(28)

        linha = QHBoxLayout()
        linha.setSpacing(18)
        linha.addStretch()
        for chave in ("eliane", "marcos", "fernanda_vitoria"):
            nome, lojas = USUARIOS[chave]
            cor = theme.COR_LOJA[lojas[0]]
            escolha = QPushButton(f"{nome}\n{lojas[0]}\n{lojas[1]}")
            escolha.setCursor(Qt.PointingHandCursor)
            escolha.setFixedSize(270, 130)
            escolha.setStyleSheet(
                f"QPushButton {{ font-size: 17px; font-weight: 700; border-radius: 18px;"
                f" background: white; color: {cor}; border: 2px solid {theme.LINHA}; }}"
                f"QPushButton:hover, QPushButton:focus {{ background: {cor}; border-color: {cor}; color: white; }}"
            )
            escolha.clicked.connect(lambda _=False, c=chave: entrar(c))
            linha.addWidget(escolha)
        linha.addStretch()
        fora.addLayout(linha)
        fora.addStretch(3)
        self._cumprimentar()

    def _cumprimentar(self) -> None:
        # Usa o relógio local do computador.
        self.pergunta.setText(f"{saudacao(dt.datetime.now().hour)}, falo com a Eliane, o Marcos ou a Fernanda e Vitória?")

    def showEvent(self, event) -> None:
        self._cumprimentar()
        super().showEvent(event)
        self.setFocus()  # nenhuma opção aparece pré-selecionada; Tab escolhe pelo teclado
