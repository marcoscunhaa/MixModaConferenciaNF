from __future__ import annotations

import hashlib
import os
import re
import sqlite3
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any

from core import FINAIS, USUARIOS

def _pasta_de_dados() -> Path:
    """Onde fica o .sql: ao lado do .exe quando empacotado, ou ao lado do código.

    No .exe, __file__ aponta para uma pasta temporária apagada ao fechar o app.
    """
    if not getattr(sys, "frozen", False):
        return Path(__file__).resolve().parent / "data"
    pasta = Path(sys.executable).resolve().parent / "data"
    try:
        pasta.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=pasta):
            pass
    except OSError:
        # Pasta protegida (ex.: Arquivos de Programas): usa a pasta do usuário.
        pasta = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "ConferenciaNotas"
    return pasta


DATA_DIR = _pasta_de_dados()
SQL_FILE = DATA_DIR / "conferencia_notas.sql"


def _history_file() -> Path:
    """Histórico de notas lançadas. Sobrevive à troca de relatório e de período."""
    return DATA_DIR / "notas_lancadas.sql"


def load_history() -> set[str]:
    path = _history_file()
    if not path.exists():
        return set()
    return set(re.findall(r"VALUES \('([0-9a-f]{64})'\)", path.read_text(encoding="utf-8")))


def save_history(hashes: set[str]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    linhas = [
        "-- Notas ja lancadas (todos os periodos)",
        "CREATE TABLE IF NOT EXISTS lancadas (tx_hash TEXT PRIMARY KEY);",
    ]
    linhas += [f"INSERT INTO lancadas (tx_hash) VALUES ('{h}');" for h in sorted(hashes)]
    tmp = _history_file().with_suffix(".sql.tmp")
    tmp.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    tmp.replace(_history_file())


CAMPOS_META = ("periodo_inicio", "periodo_fim", "origem_arquivo")


def _chave_meta(usuario: str, campo: str) -> str:
    # O Marcos usa as chaves sem prefixo, como nos .sql já gravados.
    return campo if usuario == "marcos" else f"{usuario}.{campo}"


def get_meta(conn: sqlite3.Connection, usuario: str) -> dict[str, str]:
    todas = {r["chave"]: r["valor"] for r in conn.execute("SELECT chave, valor FROM meta")}
    return {c: todas.get(_chave_meta(usuario, c), "") for c in CAMPOS_META}


def set_checked(conn: sqlite3.Connection, tx_hash: str, checked: int) -> None:
    conn.execute(
        "UPDATE notas SET checked = ?, updated_at = datetime('now', 'localtime') WHERE tx_hash = ?",
        (checked, tx_hash),
    )
    conn.commit()
    history = load_history()
    if checked:
        history.add(tx_hash)
    else:
        history.discard(tx_hash)
    save_history(history)
    save_sql_dump(conn)


def adicionar_pix_manual(conn: sqlite3.Connection, loja: str, data: str, hora: str, valor: float) -> str:
    """Pix digitado à mão. Fica na tabela de notas com tipo_venda = 'manual'."""
    tx_hash = hashlib.sha256(uuid.uuid4().bytes).hexdigest()
    conn.execute(
        """INSERT INTO notas (tx_hash, loja, maquina_final, data_venda, hora_venda, valor, modalidade,
               tipo_venda, parcelas, funcao, bandeira, autorizador, nsu, checked, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, 'pix', 'manual', 1, 'pix', 'Pix', '', '', 0, datetime('now', 'localtime'))""",
        (tx_hash, loja, FINAIS[loja], data, f"{hora}:00", float(valor)),
    )
    conn.commit()
    save_sql_dump(conn)
    return tx_hash


def apagar_pix_manual(conn: sqlite3.Connection, tx_hash: str) -> None:
    conn.execute("DELETE FROM notas WHERE tx_hash = ? AND tipo_venda = 'manual'", (tx_hash,))
    conn.commit()
    save_history(load_history() - {tx_hash})
    save_sql_dump(conn)


def make_tx_hash(record: dict[str, Any]) -> str:
    """Chave estável para reconhecer a mesma nota ao importar novos relatórios."""
    raw = "|".join([
        str(record.get("maquina_final", "")).strip(),
        str(record.get("data_venda", "")).strip(),
        str(record.get("hora_venda", "")).strip(),
        f"{float(record.get('valor', 0.0)):.2f}",
        str(record.get("funcao", "")).strip(),
        str(record.get("bandeira", "")).strip().upper(),
        str(record.get("autorizador", "")).strip().upper(),
        str(record.get("nsu", "")).strip(),
    ])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _sql_quote(val: Any) -> str:
    if val is None:
        return "NULL"
    if isinstance(val, (int, float)):
        return str(val)
    text = str(val).replace("'", "''")
    return f"'{text}'"


def _build_memory_db() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE meta (
            chave TEXT PRIMARY KEY,
            valor TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE notas (
            tx_hash TEXT PRIMARY KEY,
            loja TEXT NOT NULL,
            maquina_final TEXT NOT NULL,
            data_venda TEXT NOT NULL,
            hora_venda TEXT NOT NULL,
            valor REAL NOT NULL,
            modalidade TEXT NOT NULL,
            tipo_venda TEXT NOT NULL,
            parcelas INTEGER NOT NULL,
            funcao TEXT NOT NULL,
            bandeira TEXT NOT NULL,
            autorizador TEXT NOT NULL,
            nsu TEXT NOT NULL,
            checked INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL,
            situacao TEXT NOT NULL DEFAULT ''
        )
    """)
    conn.commit()
    return conn


def ensure_sql_exists() -> Path:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not SQL_FILE.exists():
        conn = _build_memory_db()
        save_sql_dump(conn)
        conn.close()
    return SQL_FILE


def export_sql_text(conn: sqlite3.Connection) -> str:
    lines = [
        "-- Conferencia de Notas - Dump SQL (auto-gerado e sobrescrito)",
        "BEGIN TRANSACTION;",
        "DROP TABLE IF EXISTS meta;",
        "DROP TABLE IF EXISTS notas;",
        """CREATE TABLE meta (
            chave TEXT PRIMARY KEY,
            valor TEXT NOT NULL
        );""",
        """CREATE TABLE notas (
            tx_hash TEXT PRIMARY KEY,
            loja TEXT NOT NULL,
            maquina_final TEXT NOT NULL,
            data_venda TEXT NOT NULL,
            hora_venda TEXT NOT NULL,
            valor REAL NOT NULL,
            modalidade TEXT NOT NULL,
            tipo_venda TEXT NOT NULL,
            parcelas INTEGER NOT NULL,
            funcao TEXT NOT NULL,
            bandeira TEXT NOT NULL,
            autorizador TEXT NOT NULL,
            nsu TEXT NOT NULL,
            checked INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL,
            situacao TEXT NOT NULL DEFAULT ''
        );""",
    ]

    for row in conn.execute("SELECT chave, valor FROM meta ORDER BY chave").fetchall():
        lines.append(
            f"INSERT INTO meta (chave, valor) VALUES ({_sql_quote(row['chave'])}, {_sql_quote(row['valor'])});"
        )

    cur = conn.execute("SELECT * FROM notas ORDER BY loja, data_venda DESC, hora_venda DESC")
    cols = [d[0] for d in cur.description]
    col_sql = ", ".join(cols)
    for row in cur.fetchall():
        vals_sql = ", ".join(_sql_quote(row[c]) for c in cols)
        lines.append(f"INSERT INTO notas ({col_sql}) VALUES ({vals_sql});")

    lines.append("COMMIT;")
    return "\n".join(lines) + "\n"


def save_sql_dump(conn: sqlite3.Connection) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    sql_text = export_sql_text(conn)
    tmp_path = SQL_FILE.with_suffix(".sql.tmp")
    tmp_path.write_text(sql_text, encoding="utf-8")
    tmp_path.replace(SQL_FILE)


def load_from_sql() -> tuple[sqlite3.Connection, dict[str, str]]:
    ensure_sql_exists()
    sql_text = SQL_FILE.read_text(encoding="utf-8")
    conn = _build_memory_db()

    # Coleta apenas comandos INSERT completos (multilinha ou linha única)
    statements: list[str] = []
    buf: list[str] = []
    capturing = False

    for line in sql_text.splitlines():
        s = line.strip()
        if not s or s.startswith("--"):
            continue
        if not capturing and s.upper().startswith("INSERT "):
            capturing = True
            buf = [line]
            if s.endswith(";"):
                statements.append("\n".join(buf))
                buf = []
                capturing = False
        elif capturing:
            buf.append(line)
            if s.endswith(";"):
                statements.append("\n".join(buf))
                buf = []
                capturing = False

    if statements:
        conn.executescript("\n".join(statements))
        conn.commit()

    meta: dict[str, str] = {}
    for row in conn.execute("SELECT chave, valor FROM meta"):
        meta[row["chave"]] = row["valor"]
    return conn, meta



def get_checked_map(conn: sqlite3.Connection) -> dict[str, int]:
    checked = {h: 1 for h in load_history()}
    # Inclui checks gravados pela versão anterior, que só existiam na tabela de notas.
    for row in conn.execute("SELECT tx_hash FROM notas WHERE checked = 1"):
        checked[row["tx_hash"]] = 1
    return checked


def conciliar_pendentes(
    conn: sqlite3.Connection, novos: list[dict[str, Any]], usuario: str, checked_map: dict[str, int]
) -> list[dict[str, Any]]:
    """Leva a marcação das pendentes já lançadas para a versão nova da mesma venda.

    A Rede pode preencher autorizador ou NSU só na aprovação, o que muda a chave da nota.
    Devolve as que foram lançadas e sumiram do relatório (podem ter sido recusadas).
    """
    _, lojas = USUARIOS[usuario]
    antigas = [dict(r) for r in conn.execute(
        f"SELECT * FROM notas WHERE situacao <> '' AND checked = 1 AND loja IN ({','.join('?' * len(lojas))})",
        lojas)]
    chave = lambda r: (r["maquina_final"], r["data_venda"], r["hora_venda"], round(float(r["valor"]), 2))
    hashes = {r["tx_hash"] for r in novos}
    usados = {a["tx_hash"] for a in antigas if a["tx_hash"] in hashes}
    sumidas = []
    for antiga in antigas:
        if antiga["tx_hash"] in hashes:
            continue
        par = next((r for r in novos if r["tx_hash"] not in usados and not checked_map.get(r["tx_hash"])
                    and chave(r) == chave(antiga)), None)
        if par:
            usados.add(par["tx_hash"])
            checked_map[par["tx_hash"]] = 1
            continue
        datas = [r["data_venda"] for r in novos if r["maquina_final"] == antiga["maquina_final"]]
        if datas and min(datas) <= antiga["data_venda"]:
            sumidas.append(antiga)
    return sumidas


def replace_notas_preserving_checks(
    conn: sqlite3.Connection,
    records: list[dict[str, Any]],
    checked_map: dict[str, int],
    usuario: str,
    periodo_inicio: str,
    periodo_fim: str,
    origem_arquivo: str,
) -> None:
    # Grava o histórico antes de apagar, para não perder checks de outros períodos.
    save_history({h for h, ok in checked_map.items() if ok})
    _, lojas = USUARIOS[usuario]
    # Pix digitados à mão não vêm do relatório, então não podem ser apagados por ele.
    conn.execute(
        f"DELETE FROM notas WHERE tipo_venda <> 'manual' AND loja IN ({','.join('?' * len(lojas))})", lojas
    )
    for campo, valor in zip(CAMPOS_META, (periodo_inicio, periodo_fim, origem_arquivo)):
        conn.execute("INSERT OR REPLACE INTO meta (chave, valor) VALUES (?, ?)",
                     (_chave_meta(usuario, campo), valor))
    for rec in records:
        tx_hash = rec["tx_hash"]
        checked = 1 if checked_map.get(tx_hash, 0) else 0
        conn.execute(
            """
            INSERT INTO notas (
                tx_hash, loja, maquina_final, data_venda, hora_venda, valor,
                modalidade, tipo_venda, parcelas, funcao, bandeira, autorizador,
                nsu, checked, updated_at, situacao
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now', 'localtime'), ?)
            """,
            (
                tx_hash,
                rec["loja"],
                rec["maquina_final"],
                rec["data_venda"],
                rec["hora_venda"],
                float(rec["valor"]),
                rec["modalidade"],
                rec["tipo_venda"],
                int(rec["parcelas"]),
                rec["funcao"],
                rec["bandeira"],
                rec["autorizador"],
                rec["nsu"],
                checked,
                rec.get("situacao", ""),
            ),
        )
    conn.commit()
    save_sql_dump(conn)
