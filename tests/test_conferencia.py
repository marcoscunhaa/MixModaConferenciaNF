import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import openpyxl

import database
from core import FINAIS, USUARIOS, USUARIOS_COM_PIX, bandeiras, soma_cartoes, estatisticas, ler_hora, ler_valor, saudacao
from exportar import exportar_conferencia
from parser import parse_rede_excel


def nota(n, data="2026-12-24", funcao="deb"):
    rec = {"loja": "Loja Sapiranga", "maquina_final": "9315", "data_venda": data, "hora_venda": "10:00:00",
           "valor": 10.0 + n, "modalidade": "débito" if funcao == "deb" else "crédito", "tipo_venda": "à vista", "parcelas": 1,
           "funcao": funcao, "bandeira": "Visa", "autorizador": f"A{n}", "nsu": str(n)}
    rec["tx_hash"] = database.make_tx_hash(rec)
    return rec


class Pendentes(unittest.TestCase):
    def ler(self, *status):
        wb = openpyxl.Workbook()
        ws = wb.active
        cab = ["data da venda", "hora da venda", "status da venda", "valor da venda original",
               "modalidade", "código da maquininha"]
        ws.append(["x"])
        ws.append(cab)
        for i, s in enumerate(status):
            ws.append(["24/12/2026", "10:00:00", s, 10 + i, "débito", "00009315"])
        with tempfile.TemporaryDirectory() as tmp:
            arq = Path(tmp) / "r.xlsx"
            wb.save(arq)
            dia = dt.date(2026, 12, 24)
            return parse_rede_excel(arq, dia, dia)

    def test_pendente_entra_e_recusada_fica_de_fora(self):
        notas = self.ler("aprovada", "em processamento", "pendente", "negada", "cancelada", "não aprovada")
        self.assertEqual([n["situacao"] for n in notas], ["", "em processamento", "pendente"])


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
            self.conn, notas, database.get_checked_map(self.conn), "marcos", "", "", "x.xlsx")

    def marcada(self):
        return self.conn.execute("SELECT checked FROM notas").fetchone()[0]

    def test_check_sobrevive_a_outro_periodo_e_reabertura(self):
        a, b = nota(1), nota(2, "2026-12-23")
        self.carregar([a])
        database.set_checked(self.conn, a["tx_hash"], 1)
        self.carregar([b])
        self.conn, _ = database.load_from_sql()
        self.carregar([a])
        self.assertEqual(self.marcada(), 1)

    def test_cada_usuario_guarda_o_proprio_ultimo_relatorio(self):
        a = nota(1)
        e = {**nota(2), "loja": "Mix Cosméticos", "maquina_final": "9277"}
        e["tx_hash"] = database.make_tx_hash(e)
        salvar = database.replace_notas_preserving_checks
        salvar(self.conn, [a], {}, "marcos", "2026-12-24", "2026-12-24", "marcos.xlsx")
        salvar(self.conn, [e], {}, "eliane", "2026-12-23", "2026-12-23", "eliane.xlsx")
        self.conn, _ = database.load_from_sql()
        lojas = {r["loja"] for r in self.conn.execute("SELECT loja FROM notas")}
        self.assertEqual(lojas, {"Loja Sapiranga", "Mix Cosméticos"})
        self.assertEqual(database.get_meta(self.conn, "marcos")["origem_arquivo"], "marcos.xlsx")
        self.assertEqual(database.get_meta(self.conn, "eliane")["origem_arquivo"], "eliane.xlsx")

    def test_pix_digitado_sobrevive_a_novo_relatorio_e_reabertura(self):
        h = database.adicionar_pix_manual(self.conn, "Mix Cosméticos", "2026-12-24", "14:30", 35.5)
        database.set_checked(self.conn, h, 1)
        database.replace_notas_preserving_checks(
            self.conn, [], database.get_checked_map(self.conn), "eliane", "2026-12-23", "2026-12-23", "e.xlsx")
        self.conn, _ = database.load_from_sql()
        linha = self.conn.execute("SELECT valor, hora_venda, checked FROM notas").fetchone()
        self.assertEqual(tuple(linha), (35.5, "14:30:00", 1))
        database.apagar_pix_manual(self.conn, h)
        self.conn, _ = database.load_from_sql()
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM notas").fetchone()[0], 0)
        self.assertNotIn(h, database.load_history())

    def test_pendente_lancada_continua_marcada_depois_de_aprovada(self):
        pendente = {**nota(1), "autorizador": "", "situacao": "em processamento"}
        pendente["tx_hash"] = database.make_tx_hash(pendente)
        self.carregar([pendente])
        database.set_checked(self.conn, pendente["tx_hash"], 1)
        self.conn, _ = database.load_from_sql()
        aprovada = nota(1)
        marcadas = database.get_checked_map(self.conn)
        self.assertEqual(database.conciliar_pendentes(self.conn, [aprovada], "marcos", marcadas), [])
        database.replace_notas_preserving_checks(self.conn, [aprovada], marcadas, "marcos", "", "", "x")
        self.assertEqual(self.marcada(), 1)

    def test_avisa_quando_pendente_lancada_some_do_relatorio(self):
        pendente = {**nota(1), "situacao": "pendente"}
        self.carregar([pendente])
        database.set_checked(self.conn, pendente["tx_hash"], 1)
        sumidas = database.conciliar_pendentes(self.conn, [nota(2)], "marcos", {})
        self.assertEqual([r["valor"] for r in sumidas], [11.0])

    def test_desmarcar_remove_do_historico(self):
        a = nota(1)
        self.carregar([a])
        database.set_checked(self.conn, a["tx_hash"], 1)
        database.set_checked(self.conn, a["tx_hash"], 0)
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


class Usuarios(unittest.TestCase):
    def test_saudacao_pelo_horario(self):
        casos = {4: "Boa noite", 5: "Bom dia", 11: "Bom dia", 12: "Boa tarde", 17: "Boa tarde", 18: "Boa noite"}
        for hora, esperado in casos.items():
            self.assertEqual(saudacao(hora), esperado, hora)

    def test_maquinas_da_eliane(self):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["Extrato"])
        ws.append(["data da venda", "status da venda", "valor da venda atualizado",
                   "modalidade", "código da maquininha"])
        ws.append([dt.date(2026, 12, 24), "aprovada", 10, "débito", "SD389277"])
        ws.append([dt.date(2026, 12, 24), "aprovada", 20, "débito", "SD389304"])
        with tempfile.TemporaryDirectory() as tmp:
            wb.save(Path(tmp) / "r.xlsx")
            regs = parse_rede_excel(Path(tmp) / "r.xlsx", dt.date.min, dt.date.max)
        self.assertEqual(tuple(r["loja"] for r in regs), USUARIOS["eliane"][1])


class Pix(unittest.TestCase):
    def ler(self, *linhas):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["Extrato"])
        ws.append(["data da venda", "hora da venda", "status da venda", "valor da venda atualizado",
                   "modalidade", "meio de pagamento", "código da maquininha", "ID Transação"])
        for linha in linhas:
            ws.append([dt.date(2026, 12, 24), "10:00:00", *linha])
        ignorados = []
        with tempfile.TemporaryDirectory() as tmp:
            wb.save(Path(tmp) / "r.xlsx")
            return parse_rede_excel(Path(tmp) / "r.xlsx", dt.date.min, dt.date.max, ignorados), ignorados

    def test_dois_pix_iguais_nao_se_confundem_e_contam_separado(self):
        regs, ignorados = self.ler(("aprovada", 10, "pix", "maquininha", "SD389277", "A1"),
                                   ("paga", 10, "pix", "maquininha", "SD389277", "A2"),
                                   ("aprovada", 5, "débito", "maquininha", "SD389277", "-"))
        self.assertEqual(len({r["tx_hash"] for r in regs}), 3)
        s = estatisticas([{**r, "checked": 0} for r in regs])
        self.assertEqual((s["pix"], s["deb"], s["1x"][0], ignorados), ((2, 20.0), (1, 5.0), 0, []))

    def test_pix_que_nao_entra_e_avisado(self):
        regs, ignorados = self.ler(("aprovada", 10, "pix", "pix", "-", "B1"),
                                   ("cancelada", 10, "pix", "maquininha", "SD389277", "B2"))
        self.assertEqual((regs, len(ignorados)), ([], 2))

    def test_leitura_do_que_ela_digita(self):
        for texto, esperado in {"35": 35.0, "35,5": 35.5, "R$ 35,50": 35.5, "35.50": 35.5,
                                "1.234,56": 1234.56, "1.234": 1234.0, "": None, "0": None,
                                "abc": None, "1,234": None, "-5": None}.items():
            self.assertEqual(ler_valor(texto), esperado, texto)
        for texto, esperado in {"14:30": "14:30", "14h30": "14:30", "1430": "14:30", "905": "09:05",
                                "25:00": None, "14:70": None, "14": None, "": None}.items():
            self.assertEqual(ler_hora(texto), esperado, texto)


class FernandaEVitoria(unittest.TestCase):
    def test_lojas_maquinas_e_pix(self):
        nome, lojas = USUARIOS["fernanda_vitoria"]
        self.assertEqual((nome, lojas), ("Fernanda e Vitória", ("Loja Pedras", "Fonte da Economia")))
        self.assertEqual([FINAIS[l] for l in lojas], ["7394", "7703"])
        self.assertIn("fernanda_vitoria", USUARIOS_COM_PIX)


class Bandeiras(unittest.TestCase):
    def test_soma_dos_cartoes_nao_inclui_pix(self):
        rows = [{**nota(1), "bandeira": "Visa"}, {**nota(2), "bandeira": "Mastercard"},
                {**nota(3), "bandeira": "Mastercard"},
                {**nota(4), "bandeira": "Pix", "modalidade": "pix", "funcao": "pix"}]
        self.assertEqual(bandeiras(rows), ["Mastercard", "Visa"])
        self.assertEqual(soma_cartoes(rows, "Mastercard"), (2, 25.0))
        self.assertEqual(soma_cartoes(rows), (3, 36.0))


class Ordem(unittest.TestCase):
    def test_pix_entra_entre_os_cartoes_pelo_horario(self):
        conn = database._build_memory_db()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(database, "DATA_DIR", Path(tmp)), \
                mock.patch.object(database, "SQL_FILE", Path(tmp) / "c.sql"):
            cartoes = []
            for n, hora in enumerate(("11:00:12", "11:17:40")):
                rec = {**nota(n), "loja": "Mix Cosméticos", "hora_venda": hora}
                cartoes.append({**rec, "tx_hash": database.make_tx_hash(rec)})
            database.replace_notas_preserving_checks(conn, cartoes, {}, "eliane", "", "", "x.xlsx")
            database.adicionar_pix_manual(conn, "Mix Cosméticos", "2026-12-24", "11:10", 5)
            horas = [r[0][:5] for r in conn.execute(
                "SELECT hora_venda FROM notas ORDER BY checked, data_venda DESC, hora_venda DESC")]
        conn.close()
        self.assertEqual(horas, ["11:17", "11:10", "11:00"])


class PastaDeDados(unittest.TestCase):
    def test_exe_grava_ao_lado_do_executavel(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = str(Path(tmp) / "app.exe")
            with mock.patch.object(sys, "frozen", True, create=True), mock.patch.object(sys, "executable", exe):
                self.assertEqual(database._pasta_de_dados(), Path(tmp).resolve() / "data")


if __name__ == "__main__":
    unittest.main()
