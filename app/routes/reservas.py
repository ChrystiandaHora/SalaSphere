"""Módulo contendo as rotas de gerenciamento e cancelamento de reservas."""

from flask import request, jsonify
from app.database import get_db_connection
from app.utils.helpers import format_dt, get_now


def register_reservas_routes(app):
    """Registra as rotas de reservas diretamente no objeto app do Flask.

    Args:
        app: O objeto Flask da aplicação.
    """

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
                "inicio": new_inicio,
                "fim": new_fim,
                "message": "Reserva atualizada com sucesso!",
            }
        ), 200
