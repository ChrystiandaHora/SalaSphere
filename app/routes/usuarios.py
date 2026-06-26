"""Módulo contendo as rotas para autenticação, cadastro e gerenciamento de usuários."""

from flask import request, jsonify
from app.database import get_db_connection
from app.utils.helpers import hash_senha, gerar_token, get_now, get_user_by_token


def register_usuarios_routes(app):
    """Registra as rotas de usuários diretamente no objeto app do Flask.

    Args:
        app: O objeto Flask da aplicação.
    """

    @app.route("/usuarios/registrar", methods=["POST"])
    def registrar_usuario():
        """Cadastra um novo usuário no banco de dados.

        Valida as entradas (campos obrigatórios, formato de e-mail válido, tamanho
        mínimo de senha), gera o hash SHA-256 da senha e armazena o usuário com um perfil
        específico (o padrão é 'user'). Também retorna um token de autenticação simulado.

        Returns:
            tuple: Uma resposta JSON do Flask contendo os detalhes do usuário cadastrado,
                o token de autenticação, uma mensagem de status e o código HTTP (201, 400 ou 409).
        """
        data = request.get_json()
        if not data:
            return jsonify({"error": "Dados inválidos."}), 400

        nome = data.get("nome", "").strip()
        email = data.get("email", "").strip().lower()
        senha = data.get("senha", "")
        role = data.get("role", "user")

        if not nome or not email or not senha:
            return jsonify({"error": "Os campos nome, email e senha são obrigatórios."}), 400

        if "@" not in email or "." not in email:
            return jsonify({"error": "Formato de e-mail inválido."}), 400

        if len(senha) < 6:
            return jsonify({"error": "A senha deve ter pelo menos 6 caracteres."}), 400

        if role not in ["user", "admin"]:
            role = "user"

        if role == "admin":
            bearer = request.headers.get("Authorization", "")
            token = bearer.replace("Bearer ", "").strip()
            conn_check = get_db_connection()
            requester = get_user_by_token(token, conn_check)
            conn_check.close()
            if not requester or requester["role"] != "admin":
                role = "user"

        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT id FROM usuarios WHERE email = ?", (email,))
        if cursor.fetchone():
            conn.close()
            return jsonify({"error": "Este e-mail já está cadastrado."}), 409

        agora = get_now()
        cursor.execute(
            """
            INSERT INTO usuarios (nome, email, senha_hash, role, criado_em)
            VALUES (?, ?, ?, ?, ?)
        """,
            (nome, email, hash_senha(senha), role, agora),
        )

        usuario_id = cursor.lastrowid
        conn.commit()
        conn.close()

        token = gerar_token(email, usuario_id)
        return jsonify(
            {
                "id": usuario_id,
                "nome": nome,
                "email": email,
                "role": role,
                "token": token,
                "message": "Usuário cadastrado com sucesso!",
            }
        ), 201

    @app.route("/usuarios/login", methods=["POST"])
    def login_usuario():
        """Autentica um usuário e gera um token de acesso se for bem-sucedido.

        Verifica se o e-mail existe no banco de dados e se o hash da senha fornecida
        corresponde ao hash da senha armazenada.

        Returns:
            tuple: Uma resposta JSON do Flask contendo os detalhes do perfil do usuário,
                o token de autenticação gerado, uma mensagem de sucesso e o código HTTP (200, 400 ou 401).
        """
        data = request.get_json()
        if not data:
            return jsonify({"error": "Dados inválidos."}), 400

        email = data.get("email", "").strip().lower()
        senha = data.get("senha", "")

        if not email or not senha:
            return jsonify({"error": "E-mail e senha são obrigatórios."}), 400

        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM usuarios WHERE email = ?", (email,))
        usuario = cursor.fetchone()
        conn.close()

        if not usuario or usuario["senha_hash"] != hash_senha(senha):
            return jsonify({"error": "E-mail ou senha incorretos."}), 401

        token = gerar_token(email, usuario["id"])
        return jsonify(
            {
                "id": usuario["id"],
                "nome": usuario["nome"],
                "email": usuario["email"],
                "role": usuario["role"],
                "token": token,
                "message": "Login realizado com sucesso!",
            }
        ), 200

    @app.route("/usuarios", methods=["GET"])
    def listar_usuarios():
        """Lista todos os usuários cadastrados em ordem cronológica de criação.

        Returns:
            tuple: Uma resposta JSON do Flask contendo a lista de usuários serializados
                e o código de status HTTP (200).
        """
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id, nome, email, role, criado_em FROM usuarios ORDER BY criado_em ASC")
        rows = cursor.fetchall()
        conn.close()
        return jsonify([dict(r) for r in rows]), 200

    @app.route("/usuarios/<int:usuario_id>", methods=["GET"])
    def detalhar_usuario(usuario_id):
        """Recupera os detalhes de um usuário específico pelo seu ID.

        Args:
            usuario_id: O ID único do usuário.

        Returns:
            tuple: Uma resposta JSON do Flask contendo os dados do usuário e o
                código de status HTTP (200 ou 404).
        """
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id, nome, email, role, criado_em FROM usuarios WHERE id = ?", (usuario_id,))
        usuario = cursor.fetchone()
        conn.close()
        if not usuario:
            return jsonify({"error": "Usuário não encontrado."}), 404
        return jsonify(dict(usuario)), 200

    @app.route("/usuarios/<int:usuario_id>", methods=["PATCH"])
    def atualizar_usuario(usuario_id):
        """Atualiza os campos de um perfil de usuário existente pelo seu ID.

        Permite a modificação de nome, e-mail, senha e perfil (role). Garante que o
        novo e-mail seja válido e não esteja em uso por outro usuário.

        Args:
            usuario_id: O ID único do usuário a ser atualizado.

        Returns:
            tuple: Uma resposta JSON do Flask com os dados atualizados do usuário,
                uma mensagem de status e o código HTTP (200, 400, 404 ou 409).
        """
        data = request.get_json()
        if not data:
            return jsonify({"error": "Nenhum dado fornecido."}), 400

        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM usuarios WHERE id = ?", (usuario_id,))
        usuario = cursor.fetchone()
        if not usuario:
            conn.close()
            return jsonify({"error": "Usuário não encontrado."}), 404

        fields, params = [], []

        if "nome" in data and data["nome"].strip():
            fields.append("nome = ?")
            params.append(data["nome"].strip())

        if "email" in data:
            email_novo = data["email"].strip().lower()
            if "@" not in email_novo or "." not in email_novo:
                conn.close()
                return jsonify({"error": "Formato de e-mail inválido."}), 400
            cursor.execute("SELECT id FROM usuarios WHERE email = ? AND id != ?", (email_novo, usuario_id))
            if cursor.fetchone():
                conn.close()
                return jsonify({"error": "Este e-mail já está em uso."}), 409
            fields.append("email = ?")
            params.append(email_novo)

        if "senha" in data:
            if len(data["senha"]) < 6:
                conn.close()
                return jsonify({"error": "A senha deve ter pelo menos 6 caracteres."}), 400
            fields.append("senha_hash = ?")
            params.append(hash_senha(data["senha"]))

        if "role" in data and data["role"] in ["user", "admin"]:
            fields.append("role = ?")
            params.append(data["role"])

        if not fields:
            conn.close()
            return jsonify({"error": "Nenhum campo válido fornecido."}), 400

        params.append(usuario_id)
        cursor.execute(f"UPDATE usuarios SET {', '.join(fields)} WHERE id = ?", params)
        conn.commit()

        cursor.execute("SELECT id, nome, email, role, criado_em FROM usuarios WHERE id = ?", (usuario_id,))
        updated = cursor.fetchone()
        conn.close()

        return jsonify({**dict(updated), "message": "Usuário atualizado com sucesso!"}), 200

    @app.route("/usuarios/<int:usuario_id>", methods=["DELETE"])
    def deletar_usuario(usuario_id):
        """Remove um registro de usuário do banco de dados pelo seu ID.

        Args:
            usuario_id: O ID único do usuário a ser excluído.

        Returns:
            tuple: Uma resposta JSON do Flask contendo uma mensagem de remoção
                e o código de status HTTP (200 ou 404).
        """
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT id FROM usuarios WHERE id = ?", (usuario_id,))
        if not cursor.fetchone():
            conn.close()
            return jsonify({"error": "Usuário não encontrado."}), 404

        cursor.execute("DELETE FROM usuarios WHERE id = ?", (usuario_id,))
        conn.commit()
        conn.close()
        return jsonify({"message": "Usuário removido com sucesso!"}), 200

    @app.route("/usuarios/<int:usuario_id>/token", methods=["GET"])
    def visualizar_token(usuario_id):
        """Retorna o bearer token de autenticação de um usuário pelo seu ID.

        Útil para obter o token de um administrador e utilizá-lo no header
        Authorization ao criar outro usuário admin.

        Args:
            usuario_id: O ID único do usuário.

        Returns:
            tuple: Uma resposta JSON do Flask contendo o token e o valor
                formatado do header Authorization, com código HTTP (200 ou 404).
        """
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id, nome, email, role FROM usuarios WHERE id = ?", (usuario_id,))
        usuario = cursor.fetchone()
        conn.close()

        if not usuario:
            return jsonify({"error": "Usuário não encontrado."}), 404

        token = gerar_token(usuario["email"], usuario["id"])
        return jsonify(
            {
                "usuario_id": usuario["id"],
                "nome": usuario["nome"],
                "role": usuario["role"],
                "token": token,
                "authorization_header": f"Bearer {token}",
            }
        ), 200
