from __future__ import annotations

import sys
import unicodedata
from pathlib import Path

from PySide6.QtCore import QDate, Qt, QTimer
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from database import (
    ensure_sql_exists,
    get_checked_map,
    load_from_sql,
    replace_notas_preserving_checks,
    save_sql_dump,
)
from parser import parse_rede_excel


def fmt_brl(value: float) -> str:
    s = f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def _norm(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", (text or "").strip().lower())
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def _normalize_autorizador(value: str) -> str:
    text = str(value or "").strip()
    if text.endswith(".0") and text[:-2].isdigit():
        text = text[:-2]
    if len(text) == 7 and text.startswith("0"):
        return text[1:]
    return text


def _is_debit_record(rec: dict) -> bool:
    fn = _norm(str(rec.get("funcao", "")))
    mod = _norm(str(rec.get("modalidade", "")))
    return fn in ("deb", "debito") or "deb" in mod


class KpiCard(QFrame):
    """Card executivo alto com 3 linhas dedicadas: Débito, À vista (1x) e Parcelado."""

    def __init__(self, title: str, badge: str, accent: str, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("kpiCard")
        self.setMinimumHeight(192)
        self.setStyleSheet(
            f"""
            QFrame#kpiCard {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 #111B31, stop:1 #0A101D);
                border: 1px solid #1E293B;
                border-top: 3px solid {accent};
                border-radius: 14px;
            }}
            """
        )
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(6)

        top = QHBoxLayout()
        lbl_title = QLabel(title.upper())
        lbl_title.setStyleSheet(
            "color: #94A3B8; font-size: 11px; font-weight: 800; letter-spacing: 0.8px;"
        )
        lbl_badge = QLabel(badge)
        lbl_badge.setStyleSheet(
            f"color: {accent}; background-color: rgba(15, 23, 42, 0.9); "
            f"border: 1px solid {accent}; border-radius: 6px; padding: 2px 7px; "
            f"font-size: 10px; font-weight: 700;"
        )
        top.addWidget(lbl_title)
        top.addStretch()
        top.addWidget(lbl_badge)
        lay.addLayout(top)

        self.lbl_value = QLabel("R$ 0,00")
        self.lbl_value.setStyleSheet("color: #F8FAFC; font-size: 24px; font-weight: 800;")
        lay.addWidget(self.lbl_value)

        self.lbl_main = QLabel("0 notas · 0/0 OK")
        self.lbl_main.setStyleSheet(f"color: {accent}; font-size: 12px; font-weight: 700;")
        lay.addWidget(self.lbl_main)

        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setStyleSheet("background-color: #1E293B; max-height: 1px; margin: 2px 0;")
        lay.addWidget(line)

        self.row_deb = self._make_line("#34D399", "Débito")
        self.row_1x = self._make_line("#C084FC", "À vista (1x)")
        self.row_parc = self._make_line("#FBBF24", "Parcelado")

        lay.addLayout(self.row_deb["layout"])
        lay.addLayout(self.row_1x["layout"])
        lay.addLayout(self.row_parc["layout"])

    @staticmethod
    def _make_line(dot_color: str, label: str) -> dict:
        row = QHBoxLayout()
        row.setSpacing(6)

        lbl_name = QLabel(f"● {label}")
        lbl_name.setStyleSheet(f"color: {dot_color}; font-size: 12px; font-weight: 700;")

        lbl_detail = QLabel("0 notas - R$ 0,00")
        lbl_detail.setStyleSheet("color: #E2E8F0; font-size: 12px; font-weight: 600;")
        lbl_detail.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        row.addWidget(lbl_name)
        row.addStretch()
        row.addWidget(lbl_detail)
        return {"layout": row, "detail": lbl_detail}

    def set_data(
        self,
        value_str: str,
        main_str: str,
        deb_str: str,
        c1x_str: str,
        parc_str: str,
    ) -> None:
        self.lbl_value.setText(value_str)
        self.lbl_main.setText(main_str)
        self.row_deb["detail"].setText(deb_str)
        self.row_1x["detail"].setText(c1x_str)
        self.row_parc["detail"].setText(parc_str)


class StoreTable(QTableWidget):
    """Tabela reordenada: OK | Valor | Função | Bandeira | Autorizador | Hora."""

    def __init__(self, on_check_changed, on_copy_toast, parent=None) -> None:
        super().__init__(0, 6, parent)
        self.on_check_changed = on_check_changed
        self.on_copy_toast = on_copy_toast
        self._all_rows: list[dict] = []
        self._filter_text = ""
        self._filter_status = "all"

        self.setHorizontalHeaderLabels(["OK", "Valor", "Função", "Bandeira", "Autorizador", "Hora"])
        self.verticalHeader().setVisible(False)
        self.setAlternatingRowColors(True)
        self.setSelectionBehavior(QTableWidget.SelectItems)
        self.setSelectionMode(QTableWidget.SingleSelection)
        self.setEditTriggers(QTableWidget.NoEditTriggers)
        self.setShowGrid(False)

        header = self.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Fixed)
        self.setColumnWidth(0, 64)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.Fixed)
        self.setColumnWidth(2, 82)
        header.setSectionResizeMode(3, QHeaderView.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.Fixed)
        self.setColumnWidth(5, 70)

        self.cellClicked.connect(self._handle_cell_clicked)

    def set_rows(self, rows: list[dict]) -> None:
        self._all_rows = rows
        self.apply_filters(self._filter_text, self._filter_status)

    def apply_filters(self, text: str, status: str) -> None:
        self._filter_text = text.strip().lower()
        self._filter_status = status

        filtered: list[dict] = []
        for rec in self._all_rows:
            is_ok = bool(rec["checked"])
            is_deb = _is_debit_record(rec)
            fn_norm = _norm(str(rec.get("funcao", "")))

            if status == "pending" and is_ok:
                continue
            if status == "done" and not is_ok:
                continue
            if status == "deb" and not is_deb:
                continue
            if status == "1x" and (is_deb or fn_norm != "1x"):
                continue
            if status == "parc" and (is_deb or fn_norm == "1x"):
                continue

            if self._filter_text:
                auth_norm = _normalize_autorizador(str(rec.get("autorizador", "")))
                hay = " ".join([
                    f"{float(rec['valor']):.2f}",
                    fmt_brl(float(rec["valor"])),
                    "deb debito débito" if is_deb else str(rec.get("funcao", "")),
                    str(rec.get("bandeira", "")),
                    str(rec.get("autorizador", "")),
                    auth_norm,
                ]).lower()
                if self._filter_text not in hay:
                    continue
            filtered.append(rec)

        self._populate(filtered)

    def _populate(self, rows: list[dict]) -> None:
        self.clearContents()
        self.setRowCount(len(rows))

        for r, rec in enumerate(rows):
            tx_hash = rec["tx_hash"]
            is_ok = bool(rec["checked"])
            is_deb = _is_debit_record(rec)
            row_bg = QColor("#0C2B24") if is_ok else None

            holder = QWidget()
            holder.setStyleSheet(
                f"background-color: {'#0C2B24' if is_ok else 'transparent'};"
            )
            h_lay = QHBoxLayout(holder)
            h_lay.setContentsMargins(0, 0, 0, 0)
            h_lay.setAlignment(Qt.AlignCenter)

            chk = QCheckBox()
            chk.setChecked(is_ok)
            chk.setCursor(Qt.PointingHandCursor)
            chk.setToolTip("Marcar nota fiscal como lançada")
            chk.setStyleSheet(
                """
                QCheckBox::indicator {
                    width: 20px;
                    height: 20px;
                    border-radius: 5px;
                    border: 2px solid #475569;
                    background-color: #0F172A;
                }
                QCheckBox::indicator:hover {
                    border-color: #10B981;
                }
                QCheckBox::indicator:checked {
                    border: 2px solid #10B981;
                    background-color: #10B981;
                }
                """
            )
            chk.stateChanged.connect(
                lambda state, h=tx_hash: self._on_checkbox_toggled(h, state)
            )
            h_lay.addWidget(chk)
            self.setCellWidget(r, 0, holder)

            valor_str = fmt_brl(float(rec["valor"]))
            it_val = QTableWidgetItem(valor_str)
            it_val.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            it_val.setForeground(QColor("#38BDF8"))
            f_val = QFont()
            f_val.setBold(True)
            it_val.setFont(f_val)
            it_val.setToolTip("Clique para copiar o valor")

            fn_norm = _norm(str(rec.get("funcao", "")))
            funcao_label = "DEB" if is_deb else str(rec.get("funcao", "")).strip()
            it_fn = QTableWidgetItem(funcao_label)
            it_fn.setTextAlignment(Qt.AlignCenter)
            if is_deb:
                it_fn.setForeground(QColor("#34D399"))
            elif fn_norm == "1x":
                it_fn.setForeground(QColor("#C084FC"))
            else:
                it_fn.setForeground(QColor("#FBBF24"))

            it_bd = QTableWidgetItem(str(rec["bandeira"]))
            it_bd.setForeground(QColor("#E2E8F0"))

            auth_str = _normalize_autorizador(str(rec["autorizador"]))
            it_au = QTableWidgetItem(auth_str)
            it_au.setTextAlignment(Qt.AlignCenter)
            it_au.setForeground(QColor("#FBBF24"))
            f_au = QFont()
            f_au.setBold(True)
            it_au.setFont(f_au)
            it_au.setToolTip("Clique para copiar o autorizador")

            hora_str = str(rec["hora_venda"])[:5]
            it_hr = QTableWidgetItem(hora_str)
            it_hr.setTextAlignment(Qt.AlignCenter)
            it_hr.setForeground(QColor("#94A3B8"))

            for c, it in enumerate([it_val, it_fn, it_bd, it_au, it_hr], start=1):
                if row_bg:
                    it.setBackground(row_bg)
                self.setItem(r, c, it)

            self.setRowHeight(r, 36)

    def _on_checkbox_toggled(self, tx_hash: str, state: int) -> None:
        checked = 1 if state == Qt.Checked.value or state == Qt.Checked else 0
        for rec in self._all_rows:
            if rec["tx_hash"] == tx_hash:
                rec["checked"] = checked
                break
        self.on_check_changed(tx_hash, checked)

    def _handle_cell_clicked(self, row: int, col: int) -> None:
        if col in (1, 4):
            item = self.item(row, col)
            if item:
                text = item.text().strip()
                QApplication.clipboard().setText(text)
                label = "Valor" if col == 1 else "Autorizador"
                self.on_copy_toast(f"Copiado ({label}): {text}")


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Mix Moda · Conferência de Notas (Rede)")
        self.resize(1480, 920)

        self.sql_path = ensure_sql_exists()
        self.conn, self.meta = load_from_sql()
        self.current_file: str = self.meta.get("origem_arquivo", "")

        self._apply_styles()
        self._build_ui()
        self._refresh_views()

    def _apply_styles(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow, QWidget {
                background-color: #060A13;
                color: #E2E8F0;
                font-family: 'Segoe UI', Inter, Arial, sans-serif;
                font-size: 13px;
            }
            QFrame#panel {
                background-color: #0D1424;
                border: 1px solid #1E293B;
                border-radius: 14px;
            }
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #2563EB, stop:1 #06B6D4);
                color: #FFFFFF;
                border: none;
                border-radius: 8px;
                padding: 9px 16px;
                font-weight: 700;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #3B82F6, stop:1 #22D3EE);
            }
            QPushButton#ghost {
                background-color: #131E33;
                color: #E2E8F0;
                border: 1px solid #334155;
            }
            QPushButton#ghost:hover {
                background-color: #1E293B;
                border-color: #38BDF8;
            }
            QDateEdit, QLineEdit, QComboBox {
                background-color: #060A13;
                border: 1px solid #283548;
                border-radius: 8px;
                padding: 7px 10px;
                color: #F8FAFC;
            }
            QDateEdit:focus, QLineEdit:focus, QComboBox:focus {
                border-color: #06B6D4;
            }
            QTableWidget {
                background-color: #09101D;
                alternate-background-color: #0E172A;
                border: 1px solid #1E293B;
                border-radius: 10px;
            }
            QTableWidget::item:selected {
                background-color: #1D4ED8;
                color: #FFFFFF;
            }
            QHeaderView::section {
                background-color: #131E33;
                color: #93C5FD;
                padding: 9px 8px;
                border: none;
                border-bottom: 1px solid #283548;
                font-weight: 700;
                font-size: 12px;
            }
            QProgressBar {
                background-color: #060A13;
                border: 1px solid #1E293B;
                border-radius: 6px;
                text-align: center;
                color: #F8FAFC;
                font-weight: 700;
                height: 18px;
            }
            QProgressBar::chunk {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #10B981, stop:1 #06B6D4);
                border-radius: 5px;
            }
            """
        )

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(14)

        top = QFrame()
        top.setObjectName("panel")
        t_lay = QVBoxLayout(top)
        t_lay.setContentsMargins(18, 14, 18, 14)
        t_lay.setSpacing(12)

        title_row = QHBoxLayout()
        lbl_brand = QLabel("CONFERÊNCIA DE NOTAS · REDE")
        lbl_brand.setStyleSheet("font-size: 18px; font-weight: 800; color: #F8FAFC;")
        self.lbl_meta = QLabel("Sem relatório carregado")
        self.lbl_meta.setStyleSheet("color: #94A3B8; font-size: 12px;")
        self.lbl_toast = QLabel(f"● SQL ativo: {self.sql_path.name}")
        self.lbl_toast.setStyleSheet("color: #10B981; font-weight: 700;")

        title_row.addWidget(lbl_brand)
        title_row.addSpacing(12)
        title_row.addWidget(self.lbl_meta)
        title_row.addStretch()
        title_row.addWidget(self.lbl_toast)
        t_lay.addLayout(title_row)

        ctrl_row = QHBoxLayout()
        ctrl_row.setSpacing(10)

        self.btn_load = QPushButton("＋ Carregar Relatório (.xlsx)")
        self.btn_load.clicked.connect(self.on_load_report)

        self.btn_last = QPushButton("↺ Abrir Última Conferência")
        self.btn_last.setObjectName("ghost")
        self.btn_last.clicked.connect(self.on_open_last)

        self.date_start = QDateEdit()
        self.date_start.setCalendarPopup(True)
        self.date_start.setDisplayFormat("dd/MM/yyyy")
        self.date_start.setDate(QDate(2026, 12, 24))

        self.date_end = QDateEdit()
        self.date_end.setCalendarPopup(True)
        self.date_end.setDisplayFormat("dd/MM/yyyy")
        self.date_end.setDate(QDate(2026, 12, 24))

        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("Buscar valor, bandeira, deb ou autorizador...")
        self.txt_search.setMinimumWidth(240)
        self.txt_search.textChanged.connect(self._apply_table_filters)

        self.cmb_status = QComboBox()
        self.cmb_status.addItem("Todas as notas", "all")
        self.cmb_status.addItem("Débito (DEB)", "deb")
        self.cmb_status.addItem("Crédito à vista (1x)", "1x")
        self.cmb_status.addItem("Parcelado", "parc")
        self.cmb_status.addItem("Pendentes", "pending")
        self.cmb_status.addItem("Lançadas (OK)", "done")
        self.cmb_status.currentIndexChanged.connect(self._apply_table_filters)

        ctrl_row.addWidget(self.btn_load)
        ctrl_row.addWidget(self.btn_last)
        ctrl_row.addSpacing(6)
        ctrl_row.addWidget(QLabel("De:"))
        ctrl_row.addWidget(self.date_start)
        ctrl_row.addWidget(QLabel("Até:"))
        ctrl_row.addWidget(self.date_end)
        ctrl_row.addSpacing(6)
        ctrl_row.addWidget(self.txt_search)
        ctrl_row.addWidget(self.cmb_status)
        ctrl_row.addStretch()
        t_lay.addLayout(ctrl_row)
        layout.addWidget(top)

        kpi_grid = QGridLayout()
        kpi_grid.setSpacing(12)
        self.kpi_total = KpiCard("Total Ambas as Lojas", "CONSOLIDADO", "#06B6D4")
        self.kpi_sap = KpiCard("Loja Sapiranga", "FINAL 9315", "#3B82F6")
        self.kpi_pal = KpiCard("Loja Palmeiras", "FINAL 9310", "#A855F7")
        self.kpi_funcs = KpiCard("Cartões por Função", "RESUMO GERAL", "#10B981")

        kpi_grid.addWidget(self.kpi_total, 0, 0)
        kpi_grid.addWidget(self.kpi_sap, 0, 1)
        kpi_grid.addWidget(self.kpi_pal, 0, 2)
        kpi_grid.addWidget(self.kpi_funcs, 0, 3)
        layout.addLayout(kpi_grid)

        splitter = QSplitter(Qt.Horizontal)
        self.card_sap, self.tbl_sap, self.lbl_sap_sub, self.bar_sap = self._make_store_panel(
            "Loja Sapiranga", "Máquina final 9315", "#3B82F6"
        )
        self.card_pal, self.tbl_pal, self.lbl_pal_sub, self.bar_pal = self._make_store_panel(
            "Loja Palmeiras", "Máquina final 9310", "#A855F7"
        )
        splitter.addWidget(self.card_sap)
        splitter.addWidget(self.card_pal)
        splitter.setSizes([720, 720])
        layout.addWidget(splitter, stretch=1)

        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(
            lambda: self.lbl_toast.setText(f"● SQL ativo: {self.sql_path.name}")
        )

    def _make_store_panel(self, title: str, subtitle: str, accent: str):
        panel = QFrame()
        panel.setObjectName("panel")
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(10)

        hdr = QHBoxLayout()
        left = QVBoxLayout()
        lbl_t = QLabel(title)
        lbl_t.setStyleSheet("font-size: 15px; font-weight: 800; color: #F8FAFC;")
        lbl_s = QLabel(subtitle)
        lbl_s.setStyleSheet(f"font-size: 11px; font-weight: 700; color: {accent};")
        left.addWidget(lbl_t)
        left.addWidget(lbl_s)

        lbl_sub = QLabel("0 notas · R$ 0,00")
        lbl_sub.setStyleSheet("font-size: 13px; font-weight: 700; color: #E2E8F0;")

        hdr.addLayout(left)
        hdr.addStretch()
        hdr.addWidget(lbl_sub)
        lay.addLayout(hdr)

        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setValue(0)
        bar.setFormat("Lançadas: 0% (0/0)")
        lay.addWidget(bar)

        tbl = StoreTable(self._on_check_changed, self._show_toast)
        lay.addWidget(tbl)
        return panel, tbl, lbl_sub, bar

    def _show_toast(self, msg: str) -> None:
        self.lbl_toast.setText(f"✦ {msg}")
        self._toast_timer.start(2600)

    def _apply_table_filters(self) -> None:
        text = self.txt_search.text()
        status = self.cmb_status.currentData()
        self.tbl_sap.apply_filters(text, status)
        self.tbl_pal.apply_filters(text, status)

    def _on_check_changed(self, tx_hash: str, checked: int) -> None:
        self.conn.execute(
            "UPDATE notas SET checked = ?, updated_at = datetime('now', 'localtime') WHERE tx_hash = ?",
            (checked, tx_hash),
        )
        self.conn.commit()
        save_sql_dump(
            self.conn,
            periodo_inicio=self.meta.get("periodo_inicio", ""),
            periodo_fim=self.meta.get("periodo_fim", ""),
            origem_arquivo=self.current_file,
        )
        self._refresh_kpis()
        self._show_toast("Salvo no .sql")

    def on_open_last(self) -> None:
        self.conn, self.meta = load_from_sql()
        self.current_file = self.meta.get("origem_arquivo", "")
        if self.meta.get("periodo_inicio"):
            d_ini = QDate.fromString(self.meta["periodo_inicio"], "yyyy-MM-dd")
            if d_ini.isValid():
                self.date_start.setDate(d_ini)
        if self.meta.get("periodo_fim"):
            d_fim = QDate.fromString(self.meta["periodo_fim"], "yyyy-MM-dd")
            if d_fim.isValid():
                self.date_end.setDate(d_fim)
        self._refresh_views()
        self._show_toast("Última conferência restaurada")

    def on_load_report(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Selecionar Relatório da Rede",
            "",
            "Planilhas Excel (*.xlsx)",
        )
        if not path:
            return

        d_ini = self.date_start.date().toPython()
        d_fim = self.date_end.date().toPython()
        if d_ini > d_fim:
            QMessageBox.warning(self, "Data inválida", "A data inicial não pode ser maior que a final.")
            return

        checked_map = get_checked_map(self.conn)
        records = parse_rede_excel(path, d_ini, d_fim)

        self.current_file = Path(path).name
        self.meta["periodo_inicio"] = d_ini.strftime("%Y-%m-%d")
        self.meta["periodo_fim"] = d_fim.strftime("%Y-%m-%d")
        self.meta["origem_arquivo"] = self.current_file

        replace_notas_preserving_checks(
            self.conn,
            records=records,
            checked_map=checked_map,
            periodo_inicio=self.meta["periodo_inicio"],
            periodo_fim=self.meta["periodo_fim"],
            origem_arquivo=self.current_file,
        )
        self._refresh_views()
        self._show_toast(f"{len(records)} notas importadas e salvas")

    def _fetch_store_rows(self, loja: str) -> list[dict]:
        cur = self.conn.execute(
            "SELECT * FROM notas WHERE loja = ? ORDER BY checked ASC, data_venda DESC, hora_venda DESC",
            (loja,),
        )
        return [dict(r) for r in cur.fetchall()]

    def _refresh_views(self) -> None:
        p_ini = self.meta.get("periodo_inicio", "")
        p_fim = self.meta.get("periodo_fim", "")
        arq = self.current_file or "nenhum"
        periodo_txt = f"{p_ini} a {p_fim}" if p_ini and p_fim else "período não definido"
        self.lbl_meta.setText(f"Arquivo: {arq}  ·  Período: {periodo_txt}")

        sap_rows = self._fetch_store_rows("Loja Sapiranga")
        pal_rows = self._fetch_store_rows("Loja Palmeiras")

        self.tbl_sap.set_rows(sap_rows)
        self.tbl_pal.set_rows(pal_rows)
        self._refresh_kpis()

    @staticmethod
    def _stats(rows: list[dict]) -> dict:
        deb = [r for r in rows if _is_debit_record(r)]
        c1x = [r for r in rows if not _is_debit_record(r) and _norm(str(r.get("funcao", ""))) == "1x"]
        parc = [
            r for r in rows
            if not _is_debit_record(r) and _norm(str(r.get("funcao", ""))) != "1x"
        ]
        total_val = sum(float(r["valor"]) for r in rows)
        total_ok = sum(1 for r in rows if r["checked"])
        return {
            "qtd": len(rows),
            "val": total_val,
            "ok": total_ok,
            "pct": (total_ok / len(rows) * 100.0) if rows else 0.0,
            "deb_q": len(deb),
            "deb_v": sum(float(r["valor"]) for r in deb),
            "c1x_q": len(c1x),
            "c1x_v": sum(float(r["valor"]) for r in c1x),
            "parc_q": len(parc),
            "parc_v": sum(float(r["valor"]) for r in parc),
        }

    def _refresh_kpis(self) -> None:
        rows = [dict(r) for r in self.conn.execute("SELECT * FROM notas")]
        sap_rows = [r for r in rows if r["loja"] == "Loja Sapiranga"]
        pal_rows = [r for r in rows if r["loja"] == "Loja Palmeiras"]

        st_all = self._stats(rows)
        st_sap = self._stats(sap_rows)
        st_pal = self._stats(pal_rows)

        self.kpi_total.set_data(
            fmt_brl(st_all["val"]),
            f"{st_all['qtd']} notas · {st_all['ok']}/{st_all['qtd']} OK ({st_all['pct']:.1f}%)",
            f"{st_all['deb_q']} notas - {fmt_brl(st_all['deb_v'])}",
            f"{st_all['c1x_q']} notas - {fmt_brl(st_all['c1x_v'])}",
            f"{st_all['parc_q']} notas - {fmt_brl(st_all['parc_v'])}",
        )
        self.kpi_sap.set_data(
            fmt_brl(st_sap["val"]),
            f"{st_sap['qtd']} notas · {st_sap['ok']}/{st_sap['qtd']} OK ({st_sap['pct']:.0f}%)",
            f"{st_sap['deb_q']} notas - {fmt_brl(st_sap['deb_v'])}",
            f"{st_sap['c1x_q']} notas - {fmt_brl(st_sap['c1x_v'])}",
            f"{st_sap['parc_q']} notas - {fmt_brl(st_sap['parc_v'])}",
        )
        self.kpi_pal.set_data(
            fmt_brl(st_pal["val"]),
            f"{st_pal['qtd']} notas · {st_pal['ok']}/{st_pal['qtd']} OK ({st_pal['pct']:.0f}%)",
            f"{st_pal['deb_q']} notas - {fmt_brl(st_pal['deb_v'])}",
            f"{st_pal['c1x_q']} notas - {fmt_brl(st_pal['c1x_v'])}",
            f"{st_pal['parc_q']} notas - {fmt_brl(st_pal['parc_v'])}",
        )
        self.kpi_funcs.set_data(
            f"{st_all['qtd']} notas",
            f"Pendentes: {st_all['qtd'] - st_all['ok']} · Lançadas: {st_all['ok']}",
            f"Sap: {st_sap['deb_q']} - Pal: {st_pal['deb_q']}",
            f"Sap: {st_sap['c1x_q']} - Pal: {st_pal['c1x_q']}",
            f"Sap: {st_sap['parc_q']} - Pal: {st_sap['parc_q']}",
        )

        self.lbl_sap_sub.setText(f"{st_sap['qtd']} notas · {fmt_brl(st_sap['val'])}")
        self.bar_sap.setValue(int(round(st_sap["pct"])))
        self.bar_sap.setFormat(f"Lançadas: {st_sap['pct']:.0f}% ({st_sap['ok']}/{st_sap['qtd']})")

        self.lbl_pal_sub.setText(f"{st_pal['qtd']} notas · {fmt_brl(st_pal['val'])}")
        self.bar_pal.setValue(int(round(st_pal["pct"])))
        self.bar_pal.setFormat(f"Lançadas: {st_pal['pct']:.0f}% ({st_pal['ok']}/{st_pal['qtd']})")


def main() -> None:
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
