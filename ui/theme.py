"""Paleta e folha de estilo. Todas as cores do app saem daqui."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QColor, QFont, QIcon, QPalette
from PySide6.QtWidgets import QApplication

TINTA = "#1D1240"      # texto e menu lateral
FUNDO = "#F4F2FB"
BRANCO = "#FFFFFF"
LINHA = "#E4E0F2"
SUAVE = "#6B6490"
VIOLETA = "#6C3BF4"    # ação principal
AZUL = "#2456F5"       # Sapiranga
MAGENTA = "#D91A7F"    # Palmeiras
VERDE = "#00875F"      # lançada
AMBAR = "#B86E00"      # falta lançar

SETA = (Path(__file__).parent / "seta.svg").as_posix()
LOGO = (Path(__file__).parent / "logo.ico").as_posix()

COR_LOJA = {
    "Loja Sapiranga": AZUL,
    "Loja Palmeiras": MAGENTA,
    "Mix Cosméticos": "#8E24AA",
    "Loja Sítio São João": "#00708F",
    "Loja Pedras": "#B0430A",
    "Fonte da Economia": "#3346B8",
}
COR_TIPO = {
    "deb": ("#00706B", "#D5F5F1"),
    "1x": ("#5B2BD6", "#ECE4FF"),
    "parc": ("#9A4D00", "#FFEBD1"),
    "pix": ("#A0105C", "#FCE1EF"),
}

QSS = f"""
QMainWindow, QDialog, QWidget#pagina {{ background: {FUNDO}; }}
QWidget {{ color: {TINTA}; font-size: 13px; }}
QLabel {{ background: transparent; }}
QLabel#titulo {{ font-size: 24px; font-weight: 700; }}
QLabel#secao {{ font-size: 16px; font-weight: 700; }}
QLabel#suave {{ color: {SUAVE}; }}

QFrame#cartao {{ background: {BRANCO}; border: 1px solid {LINHA}; border-radius: 16px; }}

QWidget#menu {{ background: {TINTA}; }}
QWidget#menu QPushButton:disabled {{ background: transparent; border-color: #43347A; color: #6F63A0; }}
QWidget#menu QLabel {{ color: #FFFFFF; }}
QWidget#menu QLabel#menuSuave {{ color: #B9AEE4; font-size: 12px; }}
QPushButton#nav {{
    background: transparent; color: #D9D2F5; border: none; border-radius: 10px;
    padding: 12px 14px; text-align: left; font-size: 14px; font-weight: 600;
}}
QPushButton#nav:hover {{ background: #2F2160; color: #FFFFFF; }}
QPushButton#nav:checked {{ background: #FFFFFF; color: {TINTA}; }}
QPushButton#nav:disabled {{ color: #6F63A0; }}

QPushButton {{
    background: {BRANCO}; border: 1px solid #CFC8EA; border-radius: 10px;
    padding: 9px 16px; font-weight: 600;
}}
QPushButton:hover {{ border-color: {VIOLETA}; color: {VIOLETA}; }}
QPushButton:focus {{ border: 2px solid {VIOLETA}; }}
QPushButton#principal {{ background: {VIOLETA}; border-color: {VIOLETA}; color: #FFFFFF; }}
QPushButton#principal:hover {{ background: #5A2BE0; color: #FFFFFF; }}
QPushButton#principal:disabled {{ background: #C9C0EE; border-color: #C9C0EE; }}
QPushButton#filtro {{ border-radius: 16px; padding: 6px 14px; min-height: 18px; }}
QPushButton#filtro:checked {{ background: {TINTA}; border-color: {TINTA}; color: #FFFFFF; }}

QLineEdit, QDateEdit {{
    background: {BRANCO}; border: 1px solid #CFC8EA; border-radius: 10px;
    padding: 8px 12px; selection-background-color: {VIOLETA};
}}
QDateEdit::drop-down {{ border: none; width: 28px; }}
QDateEdit::down-arrow {{ image: url("{SETA}"); width: 12px; height: 8px; }}
QLineEdit:focus, QDateEdit:focus {{ border: 2px solid {VIOLETA}; }}

QTableView {{ background: {BRANCO}; border: none; outline: 0; }}
QHeaderView::section {{
    background: {BRANCO}; color: {SUAVE}; border: none; border-bottom: 2px solid {LINHA};
    padding: 8px 2px; font-size: 12px; font-weight: 700;
}}
QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #CFC8EA; border-radius: 4px; min-height: 36px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QToolTip {{ background: {TINTA}; color: #FFFFFF; border: none; padding: 6px 8px; }}
"""


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    font = QFont()
    font.setFamilies(["Segoe UI Variable Text", "Segoe UI", "Inter", "Helvetica Neue", "DejaVu Sans"])
    font.setPixelSize(13)
    app.setFont(font)
    pal = app.palette()
    for role, cor in (
        (QPalette.Window, FUNDO), (QPalette.Base, BRANCO), (QPalette.Text, TINTA),
        (QPalette.WindowText, TINTA), (QPalette.Button, BRANCO), (QPalette.ButtonText, TINTA),
        (QPalette.Highlight, VIOLETA), (QPalette.HighlightedText, BRANCO),
    ):
        pal.setColor(role, QColor(cor))
    app.setPalette(pal)
    app.setWindowIcon(QIcon(LOGO))
    app.setStyleSheet(QSS)
