"""Pacote principal da aplicação Flask. Inicializa o aplicativo e registra as rotas."""

from flask import Flask
from flask_cors import CORS
from app.database import init_db


def create_app():
    """Cria e configura a instância do aplicativo Flask.

    Inicializa o banco de dados e registra as rotas diretamente.

    Returns:
        Flask: O objeto do aplicativo Flask configurado.
    """
    app = Flask(__name__)
    CORS(app)

    # Inicializa o banco de dados (tabelas e seeds)
    with app.app_context():
        init_db()

    # Importa as funções de registro de rotas modulares
    from app.routes.usuarios import register_usuarios_routes
    from app.routes.salas import register_salas_routes
    from app.routes.reservas import register_reservas_routes
    from app.routes.manutencoes import register_manutencoes_routes
    from app.routes.docs import register_docs_routes

    # Registra as rotas diretamente no objeto app
    register_usuarios_routes(app)
    register_salas_routes(app)
    register_reservas_routes(app)
    register_manutencoes_routes(app)
    register_docs_routes(app)

    return app
