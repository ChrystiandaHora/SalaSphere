"""Módulo contendo as rotas de gerenciamento e cancelamento de reservas."""

from flask import request, jsonify
from app.database import get_db_connection
from app.utils.helpers import format_dt, get_now, reserva_to_dict


def register_reservas_routes(app):
    """Registra as rotas de reservas diretamente no objeto app do Flask.

    Args:
        app: O objeto Flask da aplicação.
    """

    @app.route("/reservas", methods=["GET"])
    def listar_reservas():
        """Lista todas as reservas do sistema em ordem cronológica.

        Suporta filtros opcionais via query string: `?sala_id=<id>` e `?usuario_id=<id>`.

        Returns:
            tuple: Uma resposta JSON do Flask contendo a lista de reservas e o
                código de status HTTP (200).
        """
        sala_id = request.args.get("sala_id", type=int)
        usuario_id = request.args.get("usuario_id", type=int)

        conditions, params = [], []
        if sala_id:
            conditions.append("sala_id = ?")
            params.append(sala_id)
        if usuario_id:
            conditions.append("usuario_id = ?")
            params.append(usuario_id)

        query = "SELECT * FROM reservas"
        if conditions:
            query += " WHERE " + " AND ".join(conditions)
        query += " ORDER BY inicio ASC"

        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(query, params)
        rows = cursor.fetchall()
        conn.close()
        return jsonify([reserva_to_dict(r) for r in rows]), 200

    @app.route("/reservas", methods=["POST"])
    def criar_reserva():
        """Agenda uma nova reserva para uma sala.

        O sala_id deve ser informado no corpo da requisição. Impede a reserva se o
        horário de início for no passado, se houver conflitos com reservas existentes
        ou se houver manutenção agendada para o período.

        Returns:
            tuple: Uma resposta JSON do Flask contendo a reserva criada e o código
                de status HTTP (201, 400 ou 404).
        """
        data = request.get_json()
        if not data:
            return jsonify({"error": "Dados inválidos."}), 400

        sala_id = data.get("sala_id")
        inicio_raw = data.get("inicio")
        fim_raw = data.get("fim")
        usuario_id = data.get("usuario_id")

        if not sala_id or not inicio_raw or not fim_raw:
            return jsonify({"error": "Os campos sala_id, inicio e fim são obrigatórios."}), 400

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

        cursor.execute("SELECT preco_hora FROM salas WHERE id = ?", (sala_id,))
        sala = cursor.fetchone()
        if not sala:
            conn.close()
            return jsonify({"error": "Sala não encontrada."}), 404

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

    @app.route("/reservas/<int:reserva_id>", methods=["DELETE"])
    def cancelar_reserva(reserva_id):
        """Cancela uma reserva de sala.

        Garante que a reserva não esteja em andamento ou finalizada (em relação ao
        fuso horário enviado no cabeçalho da requisição) antes de excluí-la do banco.

        Args:
            reserva_id: O ID único da reserva a ser cancelada.

        Returns:
            tuple: Uma resposta JSON do Flask e o código de status HTTP (200, 400 ou 404).
        """
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id, inicio, fim FROM reservas WHERE id = ?", (reserva_id,))
        reserva = cursor.fetchone()
        if not reserva:
            conn.close()
            return jsonify({"error": "Reserva não encontrada."}), 404

        tz = request.headers.get("X-Timezone", "America/Sao_Paulo")
        now = get_now(tz)
        if reserva["fim"] < now:
            conn.close()
            return jsonify({"error": "Não é possível cancelar uma reserva já finalizada."}), 400
        if reserva["inicio"] <= now <= reserva["fim"]:
            conn.close()
            return jsonify({"error": "Não é possível cancelar uma reserva em andamento."}), 400

        cursor.execute("DELETE FROM reservas WHERE id = ?", (reserva_id,))
        conn.commit()
        conn.close()
        return jsonify({"message": "Reserva cancelada com sucesso!"}), 200

    @app.route("/reservas/<int:reserva_id>", methods=["PATCH"])
    def atualizar_reserva(reserva_id):
        """Atualiza os horários de início e/ou fim de uma reserva.

        Verifica se a reserva já não foi finalizada e impede que o novo horário de início
        seja movido para o passado. Valida conflitos de horário com manutenções agendadas
        ou outras reservas.

        Args:
            reserva_id: O ID único da reserva a ser atualizada.

        Returns:
            tuple: Uma resposta JSON do Flask contendo os dados atualizados da reserva
                e o código de status HTTP (200, 400 ou 404).
        """
        data = request.get_json()
        if not data:
            return jsonify({"error": "Nenhum dado fornecido."}), 400

        inicio_raw = data.get("inicio")
        fim_raw = data.get("fim")

        if not inicio_raw and not fim_raw:
            return jsonify({"error": "Forneça 'inicio' e/ou 'fim'."}), 400

        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM reservas WHERE id = ?", (reserva_id,))
        reserva = cursor.fetchone()
        if not reserva:
            conn.close()
            return jsonify({"error": "Reserva não encontrada."}), 404

        tz = request.headers.get("X-Timezone", "America/Sao_Paulo")
        now = get_now(tz)
        if reserva["fim"] < now:
            conn.close()
            return jsonify({"error": "Não é possível alterar uma reserva já finalizada."}), 400

        sala_id = reserva["sala_id"]
        new_inicio = format_dt(inicio_raw) if inicio_raw else reserva["inicio"]
        new_fim = format_dt(fim_raw) if fim_raw else reserva["fim"]

        if inicio_raw and new_inicio != reserva["inicio"]:
            if new_inicio < now:
                conn.close()
                return jsonify({"error": "O horário de início não pode ser no passado."}), 400

        if reserva["inicio"] <= now <= reserva["fim"]:
            if inicio_raw and new_inicio != reserva["inicio"]:
                conn.close()
                return jsonify({"error": "Não é possível alterar o início de uma reserva em andamento."}), 400

        if new_inicio >= new_fim:
            conn.close()
            return jsonify({"error": "O início deve ser anterior ao fim."}), 400

        # Verificar se conflita com manutenções agendadas (verificação dinâmica — fonte única de verdade)
        cursor.execute(
            """
            SELECT id, inicio, fim FROM manutencoes
            WHERE sala_id = ? AND (? < fim AND ? > inicio)
            LIMIT 1
        """,
            (sala_id, new_inicio, new_fim),
        )
        manutencao_conflito = cursor.fetchone()
        if manutencao_conflito:
            conn.close()
            msg = (
                f"Conflito! A sala possui uma manutenção agendada de "
                f"{manutencao_conflito['inicio']} a {manutencao_conflito['fim']}."
            )
            return jsonify({"error": msg}), 400

        cursor.execute(
            """
            SELECT id, inicio, fim FROM reservas
            WHERE sala_id = ? AND id != ? AND (? < fim AND ? > inicio)
            LIMIT 1
            """,
            (sala_id, reserva_id, new_inicio, new_fim),
        )
        conflito = cursor.fetchone()
        if conflito:
            conn.close()
            msg = f"Conflito! Existe outra reserva de {conflito['inicio']} a {conflito['fim']}."
            return jsonify({"error": msg}), 400

        cursor.execute("UPDATE reservas SET inicio = ?, fim = ? WHERE id = ?", (new_inicio, new_fim, reserva_id))
        conn.commit()
        conn.close()

        return jsonify(
            {
                "id": reserva_id,
                "sala_id": sala_id,
                "usuario_id": reserva["usuario_id"],
                "inicio": new_inicio,
                "fim": new_fim,
                "preco_hora_reservado": reserva["preco_hora_reservado"],
                "message": "Reserva atualizada com sucesso!",
            }
        ), 200
