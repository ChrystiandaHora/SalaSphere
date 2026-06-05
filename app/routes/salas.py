"""Módulo contendo as rotas de gerenciamento, reserva e listagem de salas de coworking."""

from flask import request, jsonify
from app.database import get_db_connection
from app.utils.helpers import sala_to_dict, reserva_to_dict, manutencao_to_dict, format_dt, get_now


def register_salas_routes(app):
    """Registra as rotas de salas diretamente no objeto app do Flask.

    Args:
        app: O objeto Flask da aplicação.
    """

    @app.route("/salas", methods=["POST"])
    def cadastrar_sala():
        """Cadastra uma nova sala de coworking no banco de dados.

        Valida os campos obrigatórios (nome, tipo, capacidade e preco_hora) e o formato do
        tipo da sala. O status inicial é definido como 'disponivel'.

        Returns:
            tuple: Uma resposta JSON do Flask contendo os detalhes da sala cadastrada e
                o código de status HTTP (201 ou 400).
        """
        data = request.get_json()
        if not data:
            return jsonify({"error": "Dados inválidos."}), 400

        nome = data.get("nome")
        tipo = data.get("tipo")
        capacidade = data.get("capacidade")
        preco_hora = data.get("preco_hora")
        status = data.get("status", "disponivel")

        if not all([nome, tipo, capacidade is not None, preco_hora is not None]):
            return jsonify({"error": "Os campos nome, tipo, capacidade e preco_hora são obrigatórios."}), 400

        if tipo not in ["reuniao", "privativa", "desk"]:
            return jsonify({"error": "Tipo inválido. Deve ser 'reuniao', 'privativa' ou 'desk'."}), 400

        if status not in ["disponivel"]:
            msg = (
                "Status inválido. Apenas 'disponivel' é permitido ao criar uma sala. "
                "Manutenções são gerenciadas pela agenda."
            )
            return jsonify({"error": msg}), 400

        try:
            capacidade = int(capacidade)
            preco_hora = float(preco_hora)
        except ValueError:
            return jsonify({"error": "Capacidade e preço devem ser numéricos."}), 400

        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO salas (nome, tipo, capacidade, preco_hora, status)
            VALUES (?, ?, ?, ?, ?)
        """,
            (nome, tipo, capacidade, preco_hora, status),
        )
        sala_id = cursor.lastrowid
        conn.commit()
        conn.close()

        return jsonify(
            sala_to_dict(
                {
                    "id": sala_id,
                    "nome": nome,
                    "tipo": tipo,
                    "capacidade": capacidade,
                    "preco_hora": preco_hora,
                    "status": status,
                }
            )
        ), 201

    @app.route("/salas", methods=["GET"])
    def listar_salas():
        """Lista todas as salas de coworking do sistema.

        Injeta as reservas e manutenções associadas a cada sala, calculando o status
        da sala dinamicamente em tempo real (ex: define status como 'manutencao' se
        a sala estiver em período de manutenção conforme o fuso horário informado).

        Returns:
            tuple: Uma resposta JSON do Flask contendo a lista de salas e o código de
                status HTTP (200).
        """
        tz = request.headers.get("X-Timezone", "America/Sao_Paulo")
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM salas")
        salas_rows = cursor.fetchall()
        cursor.execute("SELECT * FROM reservas ORDER BY inicio ASC")
        reservas_rows = cursor.fetchall()
        cursor.execute("SELECT * FROM manutencoes ORDER BY inicio ASC")
        manutencoes_rows = cursor.fetchall()
        conn.close()

        reservas_by_sala = {}
        for r in reservas_rows:
            sid = r["sala_id"]
            reservas_by_sala.setdefault(sid, []).append(reserva_to_dict(r))

        manutencoes_by_sala = {}
        for m in manutencoes_rows:
            sid = m["sala_id"]
            manutencoes_by_sala.setdefault(sid, []).append(manutencao_to_dict(m))

        tz = request.headers.get("X-Timezone", "America/Sao_Paulo")
        now = get_now(tz)
        salas_list = []
        for s in salas_rows:
            sid = s["id"]
            room_manutencoes = manutencoes_by_sala.get(sid, [])
            room_reservas = reservas_by_sala.get(sid, [])

            status = s["status"]
            for m in room_manutencoes:
                if m["inicio"] <= now <= m["fim"]:
                    status = "manutencao"
                    break

            sala_dict = dict(s)
            sala_dict["status"] = status
            salas_list.append(sala_to_dict(sala_dict, room_reservas, room_manutencoes))

        return jsonify(salas_list), 200

    @app.route("/salas/<int:sala_id>", methods=["GET"])
    def detalhar_sala(sala_id):
        """Recupera os detalhes completos de uma sala específica.

        Retorna os detalhes da sala junto com suas reservas, manutenções e o status
        ativo calculado dinamicamente.

        Args:
            sala_id: O ID único da sala.

        Returns:
            tuple: Uma resposta JSON do Flask contendo o estado detalhado da sala e
                o código de status HTTP (200 ou 404).
        """
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM salas WHERE id = ?", (sala_id,))
        sala = cursor.fetchone()
        if not sala:
            conn.close()
            return jsonify({"error": "Sala não encontrada."}), 404
        cursor.execute("SELECT * FROM reservas WHERE sala_id = ? ORDER BY inicio ASC", (sala_id,))
        reservas = [reserva_to_dict(r) for r in cursor.fetchall()]
        cursor.execute("SELECT * FROM manutencoes WHERE sala_id = ? ORDER BY inicio ASC", (sala_id,))
        manutencoes = [manutencao_to_dict(m) for m in cursor.fetchall()]
        conn.close()

        tz = request.headers.get("X-Timezone", "America/Sao_Paulo")
        now = get_now(tz)
        status = sala["status"]
        for m in manutencoes:
            if m["inicio"] <= now <= m["fim"]:
                status = "manutencao"
                break

        sala_dict = dict(sala)
        sala_dict["status"] = status

        return jsonify(sala_to_dict(sala_dict, reservas, manutencoes)), 200

    @app.route("/salas/<int:sala_id>", methods=["PATCH"])
    def atualizar_sala(sala_id):
        """Atualiza os campos cadastrais de uma sala pelo seu ID.

        Permite atualizar nome, tipo, capacidade, preço da hora e status. Adiciona
        avisos (warnings) no retorno caso a capacidade seja reduzida e existam reservas
        futuras.

        Args:
            sala_id: O ID único da sala.

        Returns:
            tuple: Uma resposta JSON do Flask com os dados atualizados da sala,
                avisos se houver, e o código de status HTTP (200, 400 ou 404).
        """
        data = request.get_json()
        if not data:
            return jsonify({"error": "Nenhum dado fornecido."}), 400

        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM salas WHERE id = ?", (sala_id,))
        sala = cursor.fetchone()
        if not sala:
            conn.close()
            return jsonify({"error": "Sala não encontrada."}), 404

        fields, params, warnings = [], [], []

        if "nome" in data:
            fields.append("nome = ?")
            params.append(data["nome"])
        if "tipo" in data:
            if data["tipo"] not in ["reuniao", "privativa", "desk"]:
                conn.close()
                return jsonify({"error": "Tipo inválido."}), 400
            fields.append("tipo = ?")
            params.append(data["tipo"])
        if "capacidade" in data:
            try:
                cap = int(data["capacidade"])
                if cap <= 0:
                    raise ValueError()
                if cap < sala["capacidade"]:
                    tz = request.headers.get("X-Timezone", "America/Sao_Paulo")
                    now = get_now(tz)
                    cursor.execute("SELECT COUNT(*) FROM reservas WHERE sala_id = ? AND fim > ?", (sala_id, now))
                    if cursor.fetchone()[0] > 0:
                        warnings.append("A capacidade foi reduzida, mas existem reservas futuras ativas cadastradas.")
                fields.append("capacidade = ?")
                params.append(cap)
            except ValueError:
                conn.close()
                return jsonify({"error": "Capacidade deve ser um inteiro positivo."}), 400
        if "preco_hora" in data:
            try:
                preco = float(data["preco_hora"])
                if preco < 0:
                    raise ValueError()
                fields.append("preco_hora = ?")
                params.append(preco)
            except ValueError:
                conn.close()
                return jsonify({"error": "Preço deve ser positivo."}), 400
        if "status" in data:
            if data["status"] not in ["disponivel"]:
                conn.close()
                msg = "Status inválido. Apenas 'disponivel' é permitido. Manutenções são gerenciadas pela agenda."
                return jsonify({"error": msg}), 400
            fields.append("status = ?")
            params.append(data["status"])

        if not fields:
            conn.close()
            return jsonify({"error": "Nenhum campo válido fornecido."}), 400

        params.append(sala_id)
        cursor.execute(f"UPDATE salas SET {', '.join(fields)} WHERE id = ?", params)
        conn.commit()

        cursor.execute("SELECT * FROM salas WHERE id = ?", (sala_id,))
        updated = cursor.fetchone()
        cursor.execute("SELECT * FROM reservas WHERE sala_id = ? ORDER BY inicio ASC", (sala_id,))
        reservas = [reserva_to_dict(r) for r in cursor.fetchall()]
        conn.close()

        resp = {**sala_to_dict(updated, reservas), "message": "Sala atualizada com sucesso!"}
        if warnings:
            resp["warnings"] = warnings
        return jsonify(resp), 200

    @app.route("/salas/<int:sala_id>", methods=["DELETE"])
    def deletar_sala(sala_id):
        """Remove uma sala do sistema pelo seu ID.

        Impede a exclusão se a sala possuir reservas ou manutenções ativas ou futuras
        (com término posterior ao horário atual sincronizado).

        Args:
            sala_id: O ID único da sala a ser excluída.

        Returns:
            tuple: Uma resposta JSON do Flask e o código de status HTTP (200, 400 ou 404).
        """
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM salas WHERE id = ?", (sala_id,))
        if not cursor.fetchone():
            conn.close()
            return jsonify({"error": "Sala não encontrada."}), 404

        # Verificar se existem reservas futuras ou em andamento (fim > agora)
        tz = request.headers.get("X-Timezone", "America/Sao_Paulo")
        now = get_now(tz)
        cursor.execute("SELECT COUNT(*) as count FROM reservas WHERE sala_id = ? AND fim > ?", (sala_id, now))
        if cursor.fetchone()["count"] > 0:
            conn.close()
            msg = "Não é possível excluir a sala pois existem reservas futuras ou em andamento associadas a ela."
            return jsonify({"error": msg}), 400

        # Verificar se existem manutenções futuras ou em andamento (fim > agora)
        cursor.execute("SELECT COUNT(*) as count FROM manutencoes WHERE sala_id = ? AND fim > ?", (sala_id, now))
        if cursor.fetchone()["count"] > 0:
            conn.close()
            msg = "Não é possível excluir a sala pois existem manutenções futuras ou em andamento associadas a ela."
            return jsonify({"error": msg}), 400

        cursor.execute("DELETE FROM salas WHERE id = ?", (sala_id,))
        conn.commit()
        conn.close()
        return jsonify({"message": "Sala removida com sucesso!"}), 200

    # Rota acoplada de reservas por sala
    @app.route("/salas/<int:sala_id>/reservar", methods=["POST"])
    def criar_reserva(sala_id):
        """Agenda uma nova reserva para uma sala específica.

        Impede a reserva se o horário de início for no passado, se houver conflitos com
        reservas existentes no mesmo período ou se houver manutenção agendada.

        Args:
            sala_id: O ID único da sala a ser reservada.

        Returns:
            tuple: Uma resposta JSON do Flask contendo a reserva gerada e o código
                de status HTTP (201, 400 ou 404).
        """
        data = request.get_json()
        if not data:
            return jsonify({"error": "Dados inválidos."}), 400

        inicio_raw = data.get("inicio")
        fim_raw = data.get("fim")
        usuario_id = data.get("usuario_id")

        if not inicio_raw or not fim_raw:
            return jsonify({"error": "Início e fim são obrigatórios."}), 400

        inicio = format_dt(inicio_raw)
        fim = format_dt(fim_raw)

        if inicio >= fim:
            return jsonify({"error": "O início deve ser anterior ao fim."}), 400

        tz = request.headers.get("X-Timezone", "America/Sao_Paulo")
        now = get_now(tz)
        if inicio < now:
            return jsonify({"error": "O horário de início não pode ser no passado."}), 400

        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT status, preco_hora FROM salas WHERE id = ?", (sala_id,))
        sala = cursor.fetchone()
        if not sala:
            conn.close()
            return jsonify({"error": "Sala não encontrada."}), 404

        # Como o status de manutenção é dinâmico, verificamos se há manutenção
        # ativa/agendada para o período solicitado.
        cursor.execute(
            """
            SELECT id, inicio, fim FROM manutencoes
            WHERE sala_id = ? AND (? < fim AND ? > inicio)
            LIMIT 1
        """,
            (sala_id, inicio, fim),
        )
        manutencao_conflito = cursor.fetchone()
        if manutencao_conflito:
            conn.close()
            msg = (
                f"Conflito! A sala possui uma manutenção agendada de "
                f"{manutencao_conflito['inicio']} a {manutencao_conflito['fim']} e "
                f"não aceita novas reservas."
            )
            return jsonify({"error": msg}), 400

        cursor.execute(
            """
            SELECT id, inicio, fim FROM reservas
            WHERE sala_id = ? AND (? < fim AND ? > inicio)
            LIMIT 1
        """,
            (sala_id, inicio, fim),
        )
        conflito = cursor.fetchone()
        if conflito:
            conn.close()
            msg = f"Conflito de horário! Já existe uma reserva de {conflito['inicio']} a {conflito['fim']}."
            return jsonify({"error": msg}), 400

        cursor.execute(
            """
            INSERT INTO reservas (sala_id, usuario_id, inicio, fim, preco_hora_reservado)
            VALUES (?, ?, ?, ?, ?)
        """,
            (sala_id, usuario_id, inicio, fim, sala["preco_hora"]),
        )
        reserva_id = cursor.lastrowid
        conn.commit()
        conn.close()

        return jsonify(
            {
                "id": reserva_id,
                "sala_id": sala_id,
                "usuario_id": usuario_id,
                "inicio": inicio,
                "fim": fim,
                "preco_hora_reservado": sala["preco_hora"],
                "message": "Reserva criada com sucesso!",
            }
        ), 201

    @app.route("/salas/<int:sala_id>/manutencoes", methods=["POST"])
    def criar_manutencao(sala_id):
        """Agenda uma nova manutenção para uma sala específica.

        Impede o agendamento de janelas de manutenção no passado, ou que entrem em conflito
        de horário com reservas existentes ou com outras manutenções agendadas.

        Args:
            sala_id: O ID único da sala a entrar em manutenção.

        Returns:
            tuple: Uma resposta JSON do Flask contendo os detalhes da manutenção agendada
                e o código de status HTTP (201, 400 ou 404).
        """
        data = request.get_json()
        if not data:
            return jsonify({"error": "Dados inválidos."}), 400

        inicio_raw = data.get("inicio")
        fim_raw = data.get("fim")

        if not inicio_raw or not fim_raw:
            return jsonify({"error": "Início e fim são obrigatórios."}), 400

        inicio = format_dt(inicio_raw)
        fim = format_dt(fim_raw)

        if inicio >= fim:
            return jsonify({"error": "O início deve ser anterior ao fim."}), 400

        tz = request.headers.get("X-Timezone", "America/Sao_Paulo")
        now = get_now(tz)
        if inicio < now:
            return jsonify({"error": "O horário de início não pode ser no passado."}), 400

        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT id FROM salas WHERE id = ?", (sala_id,))
        sala = cursor.fetchone()
        if not sala:
            conn.close()
            return jsonify({"error": "Sala não encontrada."}), 404

        # 1. Verificar se conflita com reservas existentes
        cursor.execute(
            """
            SELECT id, inicio, fim FROM reservas
            WHERE sala_id = ? AND (? < fim AND ? > inicio)
            LIMIT 1
        """,
            (sala_id, inicio, fim),
        )
        reserva_conflito = cursor.fetchone()
        if reserva_conflito:
            conn.close()
            msg = f"Conflito! Já existe uma reserva ativa de {reserva_conflito['inicio']} a {reserva_conflito['fim']}."
            return jsonify({"error": msg}), 400

        # 2. Verificar se conflita com manutenções existentes
        cursor.execute(
            """
            SELECT id, inicio, fim FROM manutencoes
            WHERE sala_id = ? AND (? < fim AND ? > inicio)
            LIMIT 1
        """,
            (sala_id, inicio, fim),
        )
        manutencao_conflito = cursor.fetchone()
        if manutencao_conflito:
            conn.close()
            msg = (
                f"Conflito! A sala já possui manutenção agendada de "
                f"{manutencao_conflito['inicio']} a {manutencao_conflito['fim']}."
            )
            return jsonify({"error": msg}), 400

        cursor.execute(
            """
            INSERT INTO manutencoes (sala_id, inicio, fim)
            VALUES (?, ?, ?)
        """,
            (sala_id, inicio, fim),
        )
        manutencao_id = cursor.lastrowid
        conn.commit()
        conn.close()

        return jsonify(
            {
                "id": manutencao_id,
                "sala_id": sala_id,
                "inicio": inicio,
                "fim": fim,
                "message": "Manutenção agendada com sucesso!",
            }
        ), 201
