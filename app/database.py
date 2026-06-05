"""Módulo de configuração do banco de dados SQLite, migração automática de tabelas e seeds."""

import sqlite3
import os
import datetime
from app.utils.helpers import hash_senha

# O arquivo coworking.db deve residir na raiz do back-end (sala-api/)
DB_PATH = os.path.abspath(os.path.join(os.path.dirname(os.path.dirname(__file__)), "coworking.db"))


def get_db_connection():
    """Estabelece e retorna uma conexão com o banco de dados SQLite.

    Configura a conexão para mapear automaticamente as linhas como objetos Row
    (acessíveis como dicionários) e ativa o suporte a chaves estrangeiras no SQLite.

    Returns:
        sqlite3.Connection: Um objeto de conexão ativo com o banco de dados.
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Inicializa o esquema do banco de dados e insere os dados de teste iniciais.

    Cria as tabelas de salas, reservas, usuários e manutenções caso elas não
    existam. Realiza migrações automáticas para esquemas antigos (adicionando
    colunas se necessário) e semeia os dados padrões de salas, reservas,
    manutenções e usuários administradores.
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    # ── 1. Tabela salas ────────────────────────────────────────────────────────
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS salas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        tipo TEXT NOT NULL,
        capacidade INTEGER NOT NULL,
        preco_hora REAL NOT NULL,
        status TEXT NOT NULL DEFAULT 'disponivel'
    )
    """)

    # ── 2. Tabela reservas ─────────────────────────────────────────────────────
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS reservas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sala_id INTEGER NOT NULL,
        usuario_id INTEGER,
        inicio DATETIME NOT NULL,
        fim DATETIME NOT NULL,
        preco_hora_reservado REAL DEFAULT 0.0,
        FOREIGN KEY (sala_id) REFERENCES salas (id) ON DELETE CASCADE,
        FOREIGN KEY (usuario_id) REFERENCES usuarios (id) ON DELETE SET NULL
    )
    """)

    # ── 3. Tabela usuarios (nova) ──────────────────────────────────────────────
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS usuarios (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        email TEXT NOT NULL UNIQUE,
        senha_hash TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'user',
        criado_em TEXT NOT NULL
    )
    """)

    # ── 4. Tabela manutencoes ──────────────────────────────────────────────────
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS manutencoes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sala_id INTEGER NOT NULL,
        inicio DATETIME NOT NULL,
        fim DATETIME NOT NULL,
        FOREIGN KEY (sala_id) REFERENCES salas (id) ON DELETE CASCADE
    )
    """)

    # ── Auto-migração: preco_hora_reservado ────────────────────────────────────
    cursor.execute("PRAGMA table_info(reservas)")
    cols = [row["name"] for row in cursor.fetchall()]
    if "preco_hora_reservado" not in cols:
        print("Migração: adicionando coluna 'preco_hora_reservado'...")
        cursor.execute("ALTER TABLE reservas ADD COLUMN preco_hora_reservado REAL DEFAULT 0.0")
        cursor.execute("""
            UPDATE reservas
            SET preco_hora_reservado = (
                SELECT preco_hora FROM salas WHERE salas.id = reservas.sala_id
            )
        """)

    # ── Auto-migração: usuario_id em reservas ─────────────────────────────────
    if "usuario_id" not in cols:
        print("Migração: adicionando coluna 'usuario_id' em reservas...")
        cursor.execute("ALTER TABLE reservas ADD COLUMN usuario_id INTEGER")

    # ── Seed de dados iniciais ─────────────────────────────────────────────────
    cursor.execute("SELECT COUNT(*) FROM salas")
    if cursor.fetchone()[0] == 0:
        initial_salas = [
            ("Sala de Reunião Alpha", "reuniao", 10, 50.0, "disponivel"),
            ("Auditório Master", "reuniao", 50, 150.0, "disponivel"),
            ("Hot Desk Estação 01", "desk", 1, 15.0, "disponivel"),
            ("Estúdio Privado Executive", "privativa", 4, 45.0, "disponivel"),
            ("Cabine Foco Silencioso", "privativa", 1, 25.0, "disponivel"),
        ]
        cursor.executemany(
            """
            INSERT INTO salas (nome, tipo, capacidade, preco_hora, status)
            VALUES (?, ?, ?, ?, ?)
        """,
            initial_salas,
        )

        cursor.execute("SELECT id, nome, preco_hora FROM salas")
        salas_dict = {row["nome"]: {"id": row["id"], "preco": row["preco_hora"]} for row in cursor.fetchall()}

        today = datetime.datetime.now()
        b1_start = today.replace(hour=14, minute=0, second=0, microsecond=0).strftime("%Y-%m-%d %H:%M")
        b1_end = today.replace(hour=16, minute=0, second=0, microsecond=0).strftime("%Y-%m-%d %H:%M")
        b2_start = today.replace(hour=15, minute=30, second=0, microsecond=0).strftime("%Y-%m-%d %H:%M")
        b2_end = today.replace(hour=18, minute=0, second=0, microsecond=0).strftime("%Y-%m-%d %H:%M")
        # Reserva futura para enriquecer agenda da semana
        b3_start = (
            (today + datetime.timedelta(days=1))
            .replace(hour=9, minute=0, second=0, microsecond=0)
            .strftime("%Y-%m-%d %H:%M")
        )
        b3_end = (
            (today + datetime.timedelta(days=1))
            .replace(hour=11, minute=0, second=0, microsecond=0)
            .strftime("%Y-%m-%d %H:%M")
        )
        b4_start = (
            (today + datetime.timedelta(days=2))
            .replace(hour=13, minute=0, second=0, microsecond=0)
            .strftime("%Y-%m-%d %H:%M")
        )
        b4_end = (
            (today + datetime.timedelta(days=2))
            .replace(hour=15, minute=0, second=0, microsecond=0)
            .strftime("%Y-%m-%d %H:%M")
        )

        cursor.execute(
            """
            INSERT INTO reservas (sala_id, inicio, fim, preco_hora_reservado)
            VALUES (?, ?, ?, ?)
        """,
            (
                salas_dict["Sala de Reunião Alpha"]["id"],
                b1_start,
                b1_end,
                salas_dict["Sala de Reunião Alpha"]["preco"],
            ),
        )

        cursor.execute(
            """
            INSERT INTO reservas (sala_id, inicio, fim, preco_hora_reservado)
            VALUES (?, ?, ?, ?)
        """,
            (
                salas_dict["Estúdio Privado Executive"]["id"],
                b2_start,
                b2_end,
                salas_dict["Estúdio Privado Executive"]["preco"],
            ),
        )

        cursor.execute(
            """
            INSERT INTO reservas (sala_id, inicio, fim, preco_hora_reservado)
            VALUES (?, ?, ?, ?)
        """,
            (
                salas_dict["Sala de Reunião Alpha"]["id"],
                b3_start,
                b3_end,
                salas_dict["Sala de Reunião Alpha"]["preco"],
            ),
        )

        cursor.execute(
            """
            INSERT INTO reservas (sala_id, inicio, fim, preco_hora_reservado)
            VALUES (?, ?, ?, ?)
        """,
            (
                salas_dict["Auditório Master"]["id"],
                b4_start,
                b4_end,
                salas_dict["Auditório Master"]["preco"],
            ),
        )

        # Seeds de manutenções dinâmicas
        # 1. Cabine Foco Silencioso: Em manutenção hoje das 08:00 às 20:00 (Filtro 'manutencao' ativo no dashboard)
        m1_start = today.replace(hour=8, minute=0, second=0, microsecond=0).strftime("%Y-%m-%d %H:%M")
        m1_end = today.replace(hour=20, minute=0, second=0, microsecond=0).strftime("%Y-%m-%d %H:%M")
        cursor.execute(
            """
            INSERT INTO manutencoes (sala_id, inicio, fim)
            VALUES (?, ?, ?)
        """,
            (
                salas_dict["Cabine Foco Silencioso"]["id"],
                m1_start,
                m1_end,
            ),
        )

        # 2. Hot Desk Estação 01: Manutenção futura para amanhã das 14:00 às 16:00
        amanha = today + datetime.timedelta(days=1)
        m2_start = amanha.replace(hour=14, minute=0, second=0, microsecond=0).strftime("%Y-%m-%d %H:%M")
        m2_end = amanha.replace(hour=16, minute=0, second=0, microsecond=0).strftime("%Y-%m-%d %H:%M")
        cursor.execute(
            """
            INSERT INTO manutencoes (sala_id, inicio, fim)
            VALUES (?, ?, ?)
        """,
            (
                salas_dict["Hot Desk Estação 01"]["id"],
                m2_start,
                m2_end,
            ),
        )

    # ── Seed de usuário admin padrão ───────────────────────────────────────────
    cursor.execute("SELECT COUNT(*) FROM usuarios")
    if cursor.fetchone()[0] == 0:
        agora = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        cursor.execute(
            """
            INSERT INTO usuarios (nome, email, senha_hash, role, criado_em)
            VALUES (?, ?, ?, ?, ?)
        """,
            (
                "Administrador",
                "admin@salasphere.com",
                hash_senha("admin123"),
                "admin",
                agora,
            ),
        )
        cursor.execute(
            """
            INSERT INTO usuarios (nome, email, senha_hash, role, criado_em)
            VALUES (?, ?, ?, ?, ?)
        """,
            (
                "Roberto Silva",
                "roberto@spacecorporate.com",
                hash_senha("senha123"),
                "user",
                agora,
            ),
        )

    conn.commit()
    conn.close()
    print("Banco de dados inicializado com sucesso!")
