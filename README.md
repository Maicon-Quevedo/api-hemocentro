# 🩸 API Simples – Hemocentro

API REST desenvolvida em **Python (Flask)** com banco **PostgreSQL** para gerenciar dados básicos de um hemocentro: **doadores**, **bolsas de sangue**, **estoque por tipo sanguíneo** e **login de usuários**.

Projeto criado para aprendizado durante as aulas na PUCPR, com foco em construir rotas HTTP, validar dados de entrada e persistir informações em um banco relacional.

## ✨ Funcionalidades

- Cadastro, listagem, busca e remoção de **doadores** (busca por id, CPF e tipo sanguíneo)
- Cadastro, listagem, busca e atualização de **bolsas de sangue** (cada cadastro é uma bolsa, com data de coleta e validade)
- **Resumo de estoque** por tipo sanguíneo, calculado a partir das bolsas disponíveis e dentro da validade
- **Login** com senha protegida por hash (bcrypt)
- Validação de campos obrigatórios, tipos e formatos, com respostas de erro padronizadas
- Regras de integridade no banco (CPF único, tipos sanguíneos válidos, doador com histórico não pode ser excluído)
- **CORS** habilitado para consumo por um front-end

## 🛠️ Tecnologias

- Python 3
- Flask e Flask-CORS
- PostgreSQL 14+
- psycopg 3 (driver do PostgreSQL)
- python-dotenv (configuração por variáveis de ambiente)
- bcrypt (hash de senhas)

## ▶️ Como rodar

### 1. Clone o repositório

```bash
git clone https://github.com/Maicon-Quevedo/api-simples-hemocentro.git
cd api-simples-hemocentro
```

### 2. Crie o banco de dados

Com o PostgreSQL instalado (e o pgAdmin, se preferir a interface gráfica):

1. Crie um banco chamado `hemocentro`.
2. Abra o **Query Tool** desse banco e execute, nesta ordem:
   - `db/schema.sql` — cria as tabelas, a view de estoque e as regras
   - `db/seed.sql` — insere dados **fictícios** de teste

> ⚠️ O `schema.sql` apaga e recria as tabelas. Use apenas em desenvolvimento.

Se preferir pelo terminal:

```bash
psql -U postgres -d hemocentro -f db/schema.sql
psql -U postgres -d hemocentro -f db/seed.sql
```

### 3. Configure o acesso ao banco

Copie o arquivo de exemplo e coloque a sua senha do PostgreSQL:

```bash
cp .env.example .env        # Windows: copy .env.example .env
```

Conteúdo do `.env`:

```
DATABASE_URL=postgresql://postgres:SUA_SENHA@localhost:5432/hemocentro
```

O arquivo `.env` está no `.gitignore` e **nunca deve ser enviado ao GitHub**.

### 4. Instale as dependências e inicie a API

```bash
# (Opcional) ambiente virtual
python -m venv venv
source venv/bin/activate      # Linux/Mac
venv\Scripts\activate         # Windows

pip install -r requirements.txt
python rotas.py
```

A API sobe em `http://127.0.0.1:5000`.

### Contas de teste

O `seed.sql` cria três usuários, todos com a senha `dev12345`:

| E-mail | Perfil |
|---|---|
| `admin@exemplo.com` | admin |
| `operador@exemplo.com` | operador |
| `carlos@exemplo.com` | doador |

## 📡 Endpoints

### Doadores

| Método | Rota | Descrição |
|---|---|---|
| GET | `/doadores` | Lista todos os doadores |
| GET | `/doadores/<tipo_sanguineo>` | Lista doadores de um tipo sanguíneo (ex.: `/doadores/O+`). Lista vazia se não houver nenhum |
| GET | `/doadores/id/<id>` | Busca um doador pelo id |
| GET | `/doadores/cpf/<cpf>` | Busca um doador pelo CPF |
| POST | `/doadores` | Cadastra um novo doador (o `id` é gerado pelo banco) |
| DELETE | `/doadores/id/<id>` | Remove um doador. Retorna `409` se ele já tiver doações registradas |

### Bolsas de sangue

| Método | Rota | Descrição |
|---|---|---|
| GET | `/bolsas` | **Resumo do estoque** por tipo sanguíneo (quantidade e volume total de bolsas disponíveis e dentro da validade) |
| GET | `/bolsas/<tipo>` | Lista **todas** as bolsas de um tipo sanguíneo (ex.: `/bolsas/AB-`), ordenadas por validade |
| GET | `/bolsas/id/<id>` | Busca uma bolsa pelo id |
| POST | `/bolsas` | Cadastra **uma** bolsa |
| PUT | `/bolsas/<id>` | Atualiza volume, local, datas ou status de uma bolsa |

Status possíveis de uma bolsa: `disponivel`, `reservada`, `utilizada`, `descartada`.

### Autenticação

| Método | Rota | Descrição |
|---|---|---|
| POST | `/login` | Confere e-mail e senha e devolve os dados do usuário |

### Códigos de resposta

| Código | Quando |
|---|---|
| `200` / `201` | Sucesso / recurso criado |
| `400` | Dados inválidos ou campo ausente (a mensagem diz qual) |
| `401` | E-mail ou senha incorretos |
| `404` | Registro não encontrado |
| `409` | Conflito (CPF já cadastrado, doador com doações) |

## 📥 Exemplos de uso

**Cadastrar um doador**

```bash
curl -X POST http://127.0.0.1:5000/doadores \
  -H "Content-Type: application/json" \
  -d '{
    "nome": "Fulano de Tal",
    "cpf": "11122233344",
    "data_nascimento": "2000-05-20",
    "peso": 72.5,
    "altura": 1.75,
    "genero": "Masculino",
    "tipo_sanguineo": "O+",
    "cidade": "Toledo",
    "telefone": "45900000000"
  }'
```

Resposta (`201`) — o doador criado, já com `id` e `idade` calculada:

```json
{
  "id": 7,
  "nome": "Fulano de Tal",
  "cpf": "11122233344",
  "data_nascimento": "2000-05-20",
  "idade": 26,
  "peso": 72.5,
  "altura": 1.75,
  "genero": "Masculino",
  "tipo_sanguineo": "O+",
  "cidade": "Toledo",
  "telefone": "45900000000"
}
```

**Cadastrar uma bolsa de sangue**

Só `tipo_sanguineo`, `volume_ml` e `local_armazenamento` são obrigatórios. Sem datas, a coleta é hoje e a validade é de 35 dias.

```bash
curl -X POST http://127.0.0.1:5000/bolsas \
  -H "Content-Type: application/json" \
  -d '{
    "tipo_sanguineo": "A+",
    "volume_ml": 450,
    "local_armazenamento": "Bom Jesus"
  }'
```

**Consultar o estoque**

```bash
curl http://127.0.0.1:5000/bolsas
```

```json
[
  { "tipo_sanguineo": "A+", "quantidade": 9, "volume_total_ml": 4050 },
  { "tipo_sanguineo": "AB-", "quantidade": 0, "volume_total_ml": 0 }
]
```

**Fazer login**

```bash
curl -X POST http://127.0.0.1:5000/login \
  -H "Content-Type: application/json" \
  -d '{ "email": "admin@exemplo.com", "senha": "dev12345" }'
```

## 🗄️ Banco de dados

| Tabela / view | Papel |
|---|---|
| `usuario` | Contas de login (senha guardada como hash) |
| `doador` | Dados da pessoa que doa sangue; pode estar ligado a um usuário |
| `doacao` | Histórico de doações de cada doador |
| `bolsa` | Uma unidade de sangue, com tipo, volume, coleta, validade e status |
| `local_armazenamento` | Onde as bolsas ficam guardadas (com a temperatura do local) |
| `estoque_por_tipo` (view) | Quantidade e volume por tipo sanguíneo, calculados a partir das bolsas |

## 🗂️ Estrutura do projeto

```
api-simples-hemocentro/
├── rotas.py          # Aplicação Flask e todas as rotas
├── db.py             # Conexão com o PostgreSQL
├── db/
│   ├── schema.sql    # Criação das tabelas, view e regras
│   └── seed.sql      # Dados fictícios de teste
├── .env.example      # Modelo do arquivo de configuração
├── requirements.txt
└── README.md
```

## ⚠️ Limitações conhecidas

- As rotas **ainda não exigem autenticação**: o login confere as credenciais, mas não gera token.
- Não existe rota para atualizar um doador (`PUT`) nem para registrar doações. A tabela `doacao` já existe no banco.
- O servidor roda com `debug=True`, adequado só para desenvolvimento.

## 🔭 Próximos passos

- Atualização de doadores e registro de doações (com a regra de intervalo mínimo entre doações)
- Autenticação com token (JWT) e proteção das rotas por perfil
- Documentação interativa (Swagger/OpenAPI)
- Front-end consumindo a API

## 👤 Autor

**Maicon Quevedo** · [GitHub](https://github.com/Maicon-Quevedo)