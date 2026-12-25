from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen
from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QVBoxLayout, QWidget

from ui import theme


def texto(conteudo: str = "", nome: str = "", estilo: str = "") -> QLabel:
    label = QLabel(conteudo)
    if nome:
        label.setObjectName(nome)
    if estilo:
        label.setStyleSheet(estilo)
    return label


def botao(rotulo: str, nome: str = "", acao=None) -> QPushButton:
    b = QPushButton(rotulo)
    if nome:
        b.setObjectName(nome)
    b.setCursor(Qt.PointingHandCursor)
    if acao:
        b.clicked.connect(lambda _=False: acao())
    return b


def logo(tamanho: int) -> QLabel:
    label = QLabel()
    label.setPixmap(QIcon(theme.LOGO).pixmap(QSize(tamanho, tamanho), label.devicePixelRatioF()))
    label.setFixedSize(tamanho, tamanho)
    return label


def cartao(margem: int = 20, espaco: int = 10) -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName("cartao")
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(margem, margem, margem, margem)
    lay.setSpacing(espaco)
    return frame, lay


class Barra(QWidget):
    """Barra de progresso fina, na cor da loja."""

    def __init__(self, cor: str, trilho: str = "#E9E6F6", altura: int = 8) -> None:
        super().__init__()
        self.cor, self.trilho, self.pct = QColor(cor), QColor(trilho), 0.0
        self.setFixedHeight(altura)

    def definir(self, pct: float) -> None:
        self.pct = pct
        self.update()

    def paintEvent(self, _) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        r = self.height() / 2
        p.setBrush(self.trilho)
        p.drawRoundedRect(self.rect(), r, r)
        if self.pct > 0:
            p.setBrush(self.cor)
            largura = max(self.height(), self.width() * self.pct / 100)
            p.drawRoundedRect(QRectF(0, 0, largura, self.height()), r, r)


class Anel(QWidget):
    """Anel com o percentual de notas lançadas."""

    def __init__(self) -> None:
        super().__init__()
        self.pct = 0.0
        self.setFixedSize(132, 132)

    def definir(self, pct: float) -> None:
        self.pct = pct
        self.update()

    def paintEvent(self, _) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        area = QRectF(9, 9, self.width() - 18, self.height() - 18)
        p.setPen(QPen(QColor(255, 255, 255, 45), 13))
        p.drawEllipse(area)
        if self.pct > 0:
            p.setPen(QPen(QColor("#3CF2B0"), 13, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(area, 90 * 16, -int(self.pct / 100 * 360 * 16))
        fonte = QFont(self.font())
        fonte.setPixelSize(27)
        fonte.setBold(True)
        p.setFont(fonte)
        p.setPen(QColor("#FFFFFF"))
        # Só mostra 100% quando todas estiverem lançadas.
        p.drawText(self.rect(), Qt.AlignCenter, f"{int(self.pct)}%")


class Aviso(QLabel):
    """Mensagem breve no rodapé da janela."""

    def __init__(self, pai: QWidget) -> None:
        super().__init__(pai)
        self.setStyleSheet(
            "background: #1D1240; color: white; border-radius: 19px; padding: 0 20px; font-weight: 600;"
        )
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        self.hide()

    def mostrar(self, msg: str) -> None:
        self.setText(msg)
        self.adjustSize()
        self.resize(self.width(), 38)
        self.reposicionar()
        self.show()
        self.raise_()
        self._timer.start(2400)

    def reposicionar(self) -> None:
        pai = self.parentWidget()
        self.move((pai.width() - self.width()) // 2, pai.height() - 58)
