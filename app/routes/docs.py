"""Módulo que serve as rotas de documentação da API utilizando Swagger UI."""

import os
import json
from flask import jsonify

# Caminho absoluto para o arquivo de especificação OpenAPI na raiz do projeto
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
OPENAPI_PATH = os.path.abspath(os.path.join(ROOT_DIR, "openapi.json"))


def register_docs_routes(app):
    """Registra as rotas de documentação diretamente no objeto app do Flask.

    Args:
        app: O objeto Flask da aplicação.
    """

    @app.route("/openapi.json", methods=["GET"])
    def get_openapi_json():
        """Carrega e retorna a definição JSON do OpenAPI/Swagger a partir do caminho raiz.

        Returns:
            tuple: Uma resposta JSON do Flask contendo o conteúdo do arquivo openapi.json
                e o código de status HTTP (200 ou 500).
        """
        try:
            with open(OPENAPI_PATH, "r", encoding="utf-8") as f:
                return jsonify(json.load(f)), 200
        except Exception as e:
            return jsonify({"error": f"Não foi possível carregar a documentação: {str(e)}"}), 500

    @app.route("/docs", methods=["GET"])
    def get_swagger_ui():
        """Serve a página HTML interativa do Swagger UI.

        Returns:
            tuple: A string com o template HTML bruto do Swagger UI e o código de
                status HTTP (200).
        """
        html = """
        <!DOCTYPE html>
        <html lang="pt-BR">
        <head>
          <meta charset="utf-8" />
          <title>SalaSphere API — Swagger UI</title>
          <link rel="stylesheet" href="https://unpkg.com/swagger-ui-dist@5.11.0/swagger-ui.css" />
        </head>
        <body>
          <div id="swagger-ui"></div>
          <script src="https://unpkg.com/swagger-ui-dist@5.11.0/swagger-ui-bundle.js"></script>
          <script>
            window.onload = () => {
              window.ui = SwaggerUIBundle({
                url: '/openapi.json',
                dom_id: '#swagger-ui',
                deepLinking: true,
                presets: [SwaggerUIBundle.presets.apis, SwaggerUIBundle.SwaggerUIStandalonePreset],
                layout: "BaseLayout"
              });
            };
          </script>
        </body>
        </html>
        """
        return html, 200
