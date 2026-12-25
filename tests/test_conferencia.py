import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import openpyxl

import database
from core import estatisticas
from exportar import exportar_conferencia


def nota(n, data="2026-12-24", funcao="deb"):
    rec = {"loja": "Loja Sapiranga", "maquina_final": "9315", "data_venda": data, "hora_venda": "10:00:00",
           "valor": 10.0 + n, "modalidade": "débito" if funcao == "deb" else "crédito", "tipo_venda": "à vista", "parcelas": 1,
           "funcao": funcao, "bandeira": "Visa", "autorizador": f"A{n}", "nsu": str(n)}
    rec["tx_hash"] = database.make_tx_hash(rec)
    return rec


class Historico(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.antes = database.DATA_DIR, database.SQL_FILE
        database.DATA_DIR = Path(self.tmp.name)
        database.SQL_FILE = database.DATA_DIR / "conferencia_notas.sql"
        self.conn, _ = database.load_from_sql()

    def tearDown(self):
        database.DATA_DIR, database.SQL_FILE = self.antes
        self.conn.close()
        self.tmp.cleanup()

    def carregar(self, notas):
        database.replace_notas_preserving_checks(
            self.conn, notas, database.get_checked_map(self.conn), "", "", "x.xlsx")

    def marcada(self):
        return self.conn.execute("SELECT checked FROM notas").fetchone()[0]

    def test_check_sobrevive_a_outro_periodo_e_reabertura(self):
        a, b = nota(1), nota(2, "2026-12-23")
        self.carregar([a])
        database.set_checked(self.conn, a["tx_hash"], 1, {})
        self.carregar([b])
        self.conn, _ = database.load_from_sql()
        self.carregar([a])
        self.assertEqual(self.marcada(), 1)

    def test_desmarcar_remove_do_historico(self):
        a = nota(1)
        self.carregar([a])
        database.set_checked(self.conn, a["tx_hash"], 1, {})
        database.set_checked(self.conn, a["tx_hash"], 0, {})
        self.carregar([a])
        self.assertEqual(self.marcada(), 0)

    def test_aproveita_checks_da_versao_antiga(self):
        a = nota(1)
        self.carregar([a])
        self.conn.execute("UPDATE notas SET checked = 1")
        self.carregar([nota(2)])
        self.carregar([a])
        self.assertEqual(self.marcada(), 1)

    def test_totais_por_forma(self):
        s = estatisticas([{**nota(1), "checked": 1}, {**nota(2, funcao="1x"), "checked": 0},
                          {**nota(3, funcao="2x"), "checked": 0}])
        self.assertEqual((s["deb"][0], s["1x"][0], s["parc"][0], s["ok"], s["val"]), (1, 1, 1, 1, 36.0))

    def test_debito_com_acento_conta_como_debito(self):
        s = estatisticas([{**nota(1, funcao="1x"), "modalidade": "débito", "checked": 0}])
        self.assertEqual((s["deb"][0], s["1x"][0]), (1, 0))


class Planilha(unittest.TestCase):
    def test_abas_valores_e_autorizador_como_texto(self):
        notas = [{**nota(1), "checked": 1, "autorizador": "087392"},
                 {**nota(2, funcao="1x"), "checked": 0, "autorizador": "=1+1"}]
        with tempfile.TemporaryDirectory() as tmp:
            destino = Path(tmp) / "c.xlsx"
            exportar_conferencia(destino, notas, {"periodo_inicio": "2026-12-24", "periodo_fim": "2026-12-24"})
            wb = openpyxl.load_workbook(destino)
            self.assertEqual(wb.sheetnames, ["Resumo", "Sapiranga", "Palmeiras"])
            ws = wb["Sapiranga"]
            self.assertEqual((ws["A5"].value, ws["D5"].value, ws["G5"].value), ("Lançada", 11.0, "087392"))
            self.assertEqual((ws["G6"].value, ws["G6"].data_type), ("=1+1", "s"))
            wb.close()


class PastaDeDados(unittest.TestCase):
    def test_exe_grava_ao_lado_do_executavel(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = str(Path(tmp) / "app.exe")
            with mock.patch.object(sys, "frozen", True, create=True), mock.patch.object(sys, "executable", exe):
                self.assertEqual(database._pasta_de_dados(), Path(tmp).resolve() / "data")


if __name__ == "__main__":
    unittest.main()
