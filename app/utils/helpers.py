"""Módulo com funções utilitárias auxiliares para manipulação de dados, fuso horário e tokens."""

import datetime
import hashlib
from functools import wraps
from zoneinfo import ZoneInfo
from flask import request, jsonify


def format_dt(dt_str):
    """Formata uma string de data e hora ISO substituindo o 'T' por um espaço em branco.

    Args:
        dt_str: A string de data e hora no formato ISO 8601 (ex: "2026-06-04T18:00").

    Returns:
        str: A string formatada (ex: "2026-06-04 18:00").
    """
    return dt_str.replace("T", " ") if dt_str else dt_str


def get_now():
    """Retorna a data e hora atual formatada em uma string para o fuso horário America/Sao_Paulo.

    Returns:
        str: A data e hora atual formatada ("%Y-%m-%d %H:%M").
    """
    tz = ZoneInfo("America/Sao_Paulo")
    return datetime.datetime.now(tz).strftime("%Y-%m-%d %H:%M")


def hash_senha(senha):
    """Gera o hash SHA-256 de uma senha para armazenamento seguro.

    Args:
        senha: A senha em texto puro.

    Returns:
        str: O hash SHA-256 em formato hexadecimal.
    """
    return hashlib.sha256(senha.encode("utf-8")).hexdigest()


def gerar_token(email, user_id):
    """Gera um token de autenticação simulado baseado em email, id de usuário e chave secreta.

    Args:
        email: O e-mail do usuário.
        user_id: O identificador único do usuário.

    Returns:
        str: O hash SHA-256 do token gerado.
    """
    raw = f"{email}:{user_id}:salasphere-secret-2026"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def reserva_to_dict(r):
    """Converte uma linha de reserva do banco de dados (sqlite3.Row) em um dicionário serializado.

    Args:
        r: Um objeto sqlite3.Row contendo as colunas da reserva.

    Returns:
        dict: O dicionário serializado com os dados da reserva.
    """
    return {
        "id": r["id"],
        "sala_id": r["sala_id"],
        "usuario_id": r["usuario_id"],
        "inicio": r["inicio"],
        "fim": r["fim"],
        "preco_hora_reservado": r["preco_hora_reservado"],
    }


def manutencao_to_dict(m):
    """Converte uma linha de manutenção do banco de dados (sqlite3.Row) em um dicionário serializado.

    Args:
        m: Um objeto sqlite3.Row contendo as colunas da manutenção.

    Returns:
        dict: O dicionário serializado com os dados da manutenção.
    """
    return {"id": m["id"], "sala_id": m["sala_id"], "inicio": m["inicio"], "fim": m["fim"]}


def get_user_by_token(token, conn):
    """Busca um usuário pelo token de autenticação.

    Args:
        token: O token de autenticação SHA-256.
        conn: Conexão ativa com o banco de dados.

    Returns:
        sqlite3.Row: O usuário encontrado, ou None se o token for inválido.
    """
    if not token:
        return None
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM usuarios")
    for u in cursor.fetchall():
        if gerar_token(u["email"], u["id"]) == token:
            return u
    return None


def admin_required(f):
    """Decorador que exige autenticação de administrador para rotas do Flask.

    Args:
        f: A função de rota a ser decorada.

    Returns:
        function: A função decorada que realiza a verificação de token e papel.
    """

    @wraps(f)
    def decorated(*args, **kwargs):
        bearer = request.headers.get("Authorization", "")
        token = bearer.replace("Bearer ", "").strip()

        from app.database import get_db_connection

        conn = get_db_connection()
        user = get_user_by_token(token, conn)
        conn.close()

        if not user or user["role"] != "admin":
            return jsonify({"error": "Acesso negado. Apenas administradores podem executar esta ação."}), 403

        return f(*args, **kwargs)

    return decorated


def sala_to_dict(s, reservas=None, manutencoes=None):
    """Serializa os dados de uma sala junto com suas reservas e manutenções associadas.

    Args:
        s: Um objeto sqlite3.Row contendo as colunas da sala.
        reservas: Lista opcional de dicionários de reservas da sala.
        manutencoes: Lista opcional de dicionários de manutenções da sala.

    Returns:
        dict: O dicionário completo representando a sala e sua agenda.
    """
    return {
        "id": s["id"],
        "nome": s["nome"],
        "tipo": s["tipo"],
        "capacidade": s["capacidade"],
        "preco_hora": s["preco_hora"],
        "status": s["status"],
        "reservas": reservas or [],
        "manutencoes": manutencoes or [],
    }
