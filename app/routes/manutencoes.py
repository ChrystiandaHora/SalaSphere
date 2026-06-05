"""Módulo contendo as rotas de gerenciamento de manutenções das salas de coworking."""

from flask import jsonify
from app.database import get_db_connection


def register_manutencoes_routes(app):
    """Registra as rotas de manutenção diretamente no objeto app do Flask.

    Args:
        app: O objeto Flask da aplicação.
    """

    @app.route("/manutencoes/<int:manutencao_id>", methods=["DELETE"])
    def deletar_manutencao(manutencao_id):
        """Exclui um registro de manutenção do banco de dados pelo seu ID.

        Args:
            manutencao_id: O ID único da manutenção a ser excluída.

        Returns:
            tuple: Uma resposta JSON do Flask e o código de status HTTP (200 ou 404).
        """
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM manutencoes WHERE id = ?", (manutencao_id,))
        manutencao = cursor.fetchone()
        if not manutencao:
            conn.close()
            return jsonify({"error": "Manutenção não encontrada."}), 404

        cursor.execute("DELETE FROM manutencoes WHERE id = ?", (manutencao_id,))
        conn.commit()
        conn.close()
        return jsonify({"message": "Manutenção removida com sucesso!"}), 200
