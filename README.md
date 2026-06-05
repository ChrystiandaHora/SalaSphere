# 🛠️ SalaSphere API — Sistema de Gestão de Coworking (Back-end)

Este é o back-end da aplicação **SalaSphere**, desenvolvido em **Python** utilizando **Flask** e **SQLite**. Ele funciona como uma API RESTful completa para gerenciar o cadastro de salas de coworking, agendamentos de reservas, janelas de manutenção e autenticação de usuários, possuindo controle de colisões de horários e suporte a fusos horários geográficos.

## Key Features

- **Autenticação Stateless**: Geração de tokens simulados para controle de acesso.
- **Gestão de Salas e Reservas**: Lógica de verificação matemática para evitar colisões de horários.
- **Janelas de Manutenção Dinâmicas**: Relação de manutenções de salas com cálculo de status em tempo real.
- **Sincronização de Fuso Horário**: Detecção do fuso horário geográfico do cliente via cabeçalho `X-Timezone`.
- **Validação de Data Retroativa**: Bloqueio de reservas e manutenções no passado.
- **Documentação Swagger / OpenAPI**: Documentação interativa em `/docs` e `/openapi.json`.

---

## Tech Stack

- **Linguagem**: Python 3.9+
- **Framework**: Flask 3.0+
- **Banco de Dados**: SQLite3
- **Controle de CORS**: Flask-CORS 4.0+
- **Ferramenta de Estilo e Qualidade**: Ruff (configurado sob a convenção Google Style)

---

## Prerequisites

- **Python 3.9** ou superior instalado na máquina.
- **pip** (gerenciador de pacotes do Python).

---

## Getting Started

### 1. Clonar e Acessar o Diretório
```bash
git clone https://github.com/user/repo.git
cd repo/sala-api
```

### 2. Configurar o Ambiente Virtual (venv)
```bash
# Criar o ambiente virtual
python3 -m venv venv

# Ativar o ambiente virtual:
# No macOS / Linux:
source venv/bin/activate

# No Windows (Prompt de Comando):
venv\Scripts\activate

# No Windows (PowerShell):
.\venv\Scripts\Activate.ps1
```

### 3. Instalar Dependências
```bash
pip install -r requirements.txt
```

### 4. Inicializar o Banco de Dados e Servidor
```bash
python app.py
```
O servidor de desenvolvimento iniciará em `http://127.0.0.1:5000`.

> [!NOTE]
> Na primeira execução, o banco `coworking.db` será criado automaticamente e preenchido com dados fictícios (*seeds*). O administrador padrão cadastrado é:
> * **E-mail:** `admin@salasphere.com`
> * **Senha:** `admin123`

---

## Architecture Overview

### Estrutura de Diretórios
```
sala-api/
├── app/
│   ├── __init__.py      # App factory e registro de blueprints
│   ├── database.py      # Conexão SQLite, migrations e seeds
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── docs.py      # Rota do Swagger UI e openapi.json
│   │   ├── manutencoes.py # Endpoints de deleção de manutenção
│   │   ├── reservas.py    # Endpoints de controle de reservas
│   │   ├── salas.py       # Endpoints de salas e criação de manutenções
│   │   └── usuarios.py    # Endpoints de autenticação e usuários
│   └── utils/
│       ├── __init__.py
│       └── helpers.py    # Formatações, fuso horário zoneinfo e tokens
├── app.py               # Arquivo de entrada para executar o Flask
├── requirements.txt     # Dependências principais do projeto
└── pyproject.toml       # Configuração de linter e estilo do Ruff
```

### Banco de Dados (SQLite)

O banco é composto por 4 tabelas com integridade referencial:

```mermaid
erDiagram
    usuarios ||--o{ reservas : "faz"
    salas ||--o{ reservas : "recebe"
    salas ||--o{ manutencoes : "possui"

    usuarios {
        int id PK
        string nome
        string email UNIQUE
        string senha_hash
        string role
        string criado_em
    }

    salas {
        int id PK
        string nome
        string tipo
        int capacidade
        float preco_hora
        string status
    }

    reservas {
        int id PK
        int sala_id FK
        int usuario_id FK
        datetime inicio
        datetime fim
        float preco_hora_reservado
    }

    manutencoes {
        int id PK
        int sala_id FK
        datetime inicio
        datetime fim
    }
```

* **reservas.preco_hora_reservado**: Registra o preço da hora no instante do agendamento para congelamento de custos históricos.
* **manutencoes**: Tabela dedicada para agendar períodos em que a sala está sob reparo. As rotas de listagem alteram o status da sala para `"manutencao"` em tempo real caso a hora atual do fuso do cliente intersecte este intervalo.

---

## Rotas da API

### 👤 Autenticação e Usuários
* `POST /usuarios/registrar` - Cadastro de usuários.
* `POST /usuarios/login` - Autenticação de usuários.
* `GET /usuarios` - Listagem geral de usuários.
* `GET /usuarios/<id>` - Detalhes do usuário.
* `PATCH /usuarios/<id>` - Edição de perfil e senhas.
* `DELETE /usuarios/<id>` - Remoção de conta.

### 🏢 Salas e Agenda
* `POST /salas` - Cadastro de salas (Apenas Admin).
* `GET /salas` - Listagem geral de salas com reservas e manutenções acopladas.
* `GET /salas/<id>` - Detalhamento da agenda de uma sala.
* `PATCH /salas/<id>` - Edição de dados estruturais da sala (Apenas Admin).
* `DELETE /salas/<id>` - Exclusão de sala em cascata (Apenas Admin).

### 📅 Reservas e Manutenções
* `POST /salas/<id_sala>/reservar` - Criação de reserva (valida conflitos e datas passadas).
* `PATCH /reservas/<id_reserva>` - Edição de horários da reserva.
* `DELETE /reservas/<id_reserva>` - Cancelamento de reserva.
* `POST /salas/<id_sala>/manutencoes` - Agendamento de manutenção de sala (Apenas Admin).
* `DELETE /manutencoes/<id_manutencao>` - Cancelamento de janela de manutenção (Apenas Admin).

### 📑 Documentação
* `GET /openapi.json` - Especificação OpenAPI JSON.
* `GET /docs` - Interface interativa do Swagger UI.

---

## Lógica de Proteção Contra Colisões

Antes de salvar qualquer registro no banco, a API roda consultas para verificar sobreposição de horários:

```sql
SELECT id FROM reservas 
WHERE sala_id = ? AND id != ? AND (? < fim AND ? > inicio) 
LIMIT 1;
```

Essa lógica é replicada tanto para reservas quanto para manutenções, garantindo que não ocorra agendamento concorrente no mesmo período de fuso horário.

---

## Validação Estática e Linter (Ruff)

O código segue as regras do PEP 8 e docstrings do Google Style em português (pt-BR). Para validar a integridade estática:

```bash
# Executar a verificação do Ruff
venv/bin/ruff check app/

# Corrigir automaticamente problemas de formatação corrigíveis
venv/bin/ruff check app/ --fix
```

As configurações estão presentes no arquivo [pyproject.toml](pyproject.toml).

---

## Testes Automatizados

O back-end possui testes de integração locais para validar regressões de colisões e fuso horário.
```bash
venv/bin/python -c "from app import create_app; client = create_app().test_client(); response = client.get('/salas'); print('Status Code:', response.status_code)"
```
