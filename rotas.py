from flask import Flask, request, jsonify
import json, psycopg
from flask_cors import CORS
from db import get_conn
from datetime import date

app = Flask(__name__)
CORS(app)

def carregar(arq):
    with open(arq , 'r') as f:
        return json.load(f)
    
def salvar(arq, dados):
    with open(arq, 'w') as f:
        json.dump(dados, f, indent=4)

SELECT_DOADOR = """
    SELECT id,
           nome,
           cpf,
           data_nascimento::text AS data_nascimento,
           date_part('year', age(data_nascimento))::int AS idade,
           peso_kg::float  AS peso,
           altura_m::float AS altura,
           genero,
           tipo_sanguineo,
           cidade,
           telefone
    FROM doador
"""

SELECT_BOLSA = """
    SELECT b.id,
           b.tipo_sanguineo,
           b.volume_ml,
           b.data_coleta::text    AS data_coleta,
           b.data_validade::text  AS data_validade,
           b.status,
           l.nome                 AS local_armazenamento,
           l.temperatura_c::float AS temperatura,
           b.doacao_id
    FROM bolsa b
    JOIN local_armazenamento l ON l.id = b.local_id
"""

@app.get('/doadores/cpf/<cpf>') 
def get_doadores_por_cpf(cpf):
    with get_conn() as conn:
        doador = conn.execute(SELECT_DOADOR + " WHERE cpf = %s", (cpf,)).fetchone()
    if doador is None:
        return jsonify({"mensagem": "doador não encontrado"}), 404
    return jsonify(doador), 200

@app.get('/doadores/id/<int:id>') 
def get_doadores_por_id(id):
    with get_conn() as conn:
        doador = conn.execute(SELECT_DOADOR + " WHERE id = %s", (id,)).fetchone()
    if doador is None:
        return jsonify({"mensagem": "doador não encontrado"}), 404
    return jsonify(doador), 200

@app.get("/bolsas/id/<int:id>")
def get_bolsas_por_id(id):
    with get_conn() as conn:
        bolsa = conn.execute(SELECT_BOLSA + " WHERE b.id = %s", (id,)).fetchone()
    if bolsa is None:
        return jsonify({"mensagem": "bolsa não encontrada"}), 404
    return jsonify(bolsa), 200

@app.put('/bolsas/<int:id>')
def atualizar(id):
    bolsas = carregar('bolsas_sangues.json')
    dados = request.json
    for bolsa in bolsas["bolsas_sangues"]:
        if bolsa.get('id') == id:
            bolsa.update(dados)
            salvar('bolsas_sangues.json', bolsas)
            return jsonify({"mensagem": "ok"}), 200
    return jsonify({"mensagem": "não encontrado"}), 404

@app.post('/login')
def login():
    dados=request.json
    email=dados.get('email')
    senha=dados.get('senha')

    campos_obrigatorios = ['email', 'senha']
    for campo in campos_obrigatorios: 
        if not dados.get(campo): 
            return jsonify({"mensagem": f"o campo '{campo}' é obrigatorio"}), 400
        
    campos_string = ['email', 'senha']
    for campo in campos_string:
        verificar=dados.get(campo)
        if not isinstance(verificar, str):
            return jsonify({"mensagem": f"o campo '{campo}' é do tipo string"}), 400

    with open('usuarios.json', 'r') as f:
        usuarios = json.load(f)

    usuario=next((u for u in usuarios["usuarios"] if u["email"]==email and u["senha"]==senha), None)

    if not usuario:
        return jsonify({"mensagem": "email ou senha incorretos"}), 401

    return jsonify({
        "mensagem": "login realizado com sucesso!",
        "nome": usuario["nome"],
        "tipo_sanguineo": usuario["tipo_sanguineo"]
    }), 200

@app.post('/bolsas')
def criar_bolsa():
    dados=request.json

    campos_obrigatorios = ['id', 'tipo_sanguineo', 'quantidade', 'volume_ml', 'volume_total_ml', 'local_armazenamento', 'status', 'temperatura']
    for campo in campos_obrigatorios:
        if dados.get(campo) is None:
            return jsonify({"mensagem": f"o campo '{campo}' é obrigatorio"}), 400
        
    campos_string = ['tipo_sanguineo', 'local_armazenamento', 'status']
    for campo in campos_string:
        verificar=dados.get(campo)
        if not isinstance(verificar, str):
            return jsonify({"mensagem": f"o campo '{campo}' é do tipo string"}), 400
        
    campos_inteiro = ['id', 'quantidade', 'volume_ml', 'volume_total_ml']
    for campo in campos_inteiro:
        verificar=dados.get(campo)
        if not isinstance(verificar, int):
            return jsonify({"mensagem": f"o campo '{campo}' é do tipo inteiro"}), 400

    if not dados.get('tipo_sanguineo'):
        return jsonify({"mensagem": "Campo tipo obrigatorio"}), 400

    with open('bolsas_sangues.json', 'r') as f:
        bolsas = json.load(f)

    bolsas["bolsas_sangues"].append(dados)

    with open('bolsas_sangues.json', 'w') as f:
        json.dump(bolsas, f, indent=4)

    resposta = {
        "mensagem": "Bolsa cadastrada com sucesso!"
    }

    return jsonify(resposta), 201

@app.get("/bolsas")
def buscar_bolsas():
    with get_conn() as conn:
        estoque = conn.execute("""
            SELECT tipo_sanguineo, quantidade, volume_total_ml
            FROM estoque_por_tipo
            ORDER BY tipo_sanguineo
        """).fetchall()
    return jsonify(estoque), 200

@app.get("/bolsas/<tipo>")
def bolsas_por_tipo(tipo):
    tipo = tipo.replace(' ', '+').upper()
    if tipo not in TIPOS_SANGUINEOS:
        return jsonify({"mensagem": "tipo sanguíneo inválido (use A+, A-, B+, B-, AB+, AB-, O+ ou O-)"}), 400

    with get_conn() as conn:
        bolsas = conn.execute(
            SELECT_BOLSA + " WHERE b.tipo_sanguineo = %s::tipo_sangue ORDER BY b.data_validade, b.id",
            (tipo,)
        ).fetchall()
    return jsonify(bolsas), 200

TIPOS_SANGUINEOS = {'A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-'}
GENEROS = {'Masculino', 'Feminino', 'Outro'}

def validar_doador(dados):
    if not isinstance(dados, dict):
        return "envie um JSON válido no corpo da requisição"

    campos_texto = ['nome', 'cpf', 'data_nascimento', 'genero', 'tipo_sanguineo', 'cidade', 'telefone']
    campos_numero = ['peso', 'altura']

    for campo in campos_texto + campos_numero:
        valor = dados.get(campo)
        if valor is None or (isinstance(valor, str) and not valor.strip()):
            return f"o campo '{campo}' é obrigatório"

    for campo in campos_texto:
        if not isinstance(dados[campo], str):
            return f"o campo '{campo}' deve ser texto"

    for campo in campos_numero:
        valor = dados[campo]
        if isinstance(valor, bool) or not isinstance(valor, (int, float)):
            return f"o campo '{campo}' deve ser um número"

    if not 20 <= dados['peso'] <= 300:
        return "o campo 'peso' deve estar entre 20 e 300 kg"
    if not 0.5 <= dados['altura'] <= 2.5:
        return "o campo 'altura' deve estar entre 0.5 e 2.5 m"

    if not (len(dados['cpf']) == 11 and dados['cpf'].isdigit()):
        return "o campo 'cpf' deve ter 11 dígitos, só números"

    if not (10 <= len(dados['telefone']) <= 11 and dados['telefone'].isdigit()):
        return "o campo 'telefone' deve ter 10 ou 11 dígitos, só números"

    if dados['genero'] not in GENEROS:
        return "o campo 'genero' deve ser Masculino, Feminino ou Outro"

    if dados['tipo_sanguineo'] not in TIPOS_SANGUINEOS:
        return "o campo 'tipo_sanguineo' é inválido (use A+, A-, B+, B-, AB+, AB-, O+ ou O-)"

    try:
        nascimento = date.fromisoformat(dados['data_nascimento'])
    except ValueError:
        return "o campo 'data_nascimento' deve estar no formato AAAA-MM-DD"
    if nascimento > date.today():
        return "o campo 'data_nascimento' não pode ser no futuro"

    return None


@app.post('/doadores')
def criar_doador():
    dados = request.get_json(silent=True)

    erro = validar_doador(dados)
    if erro:
        return jsonify({"mensagem": erro}), 400

    try:
        with get_conn() as conn:
            novo = conn.execute("""
                INSERT INTO doador
                    (nome, cpf, data_nascimento, peso_kg, altura_m,
                     genero, tipo_sanguineo, cidade, telefone)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
            """, (dados['nome'].strip(), dados['cpf'], dados['data_nascimento'],
                  dados['peso'], dados['altura'], dados['genero'],
                  dados['tipo_sanguineo'], dados['cidade'].strip(), dados['telefone'])
            ).fetchone()

            doador = conn.execute(SELECT_DOADOR + " WHERE id = %s", (novo['id'],)).fetchone()
    except psycopg.errors.UniqueViolation:
        return jsonify({"mensagem": "já existe um doador cadastrado com esse CPF"}), 409

    return jsonify(doador), 201

@app.get("/doadores")
def listar_doadores():
    with get_conn() as conn:
        doadores = conn.execute("""
            SELECT id,
                   nome,
                   tipo_sanguineo,
                   date_part('year', age(data_nascimento))::int AS idade,
                   peso_kg::float  AS peso,
                   altura_m::float AS altura,
                   genero,
                   cidade,
                   telefone
            FROM doador
            ORDER BY nome
        """).fetchall()
    return jsonify(doadores), 200

@app.get("/doadores/<tiposangue>")
def buscar_doador_tiposangue(tiposangue):
    tipo = tiposangue.replace(' ', '+').upper()

    if tipo not in TIPOS_SANGUINEOS:
        return jsonify({"mensagem": "tipo sanguíneo inválido (use A+, A-, B+, B-, AB+, AB-, O+ ou O-)"}), 400

    with get_conn() as conn:
        doadores = conn.execute("""
            SELECT id,
                   nome,
                   tipo_sanguineo,
                   date_part('year', age(data_nascimento))::int AS idade,
                   peso_kg::float  AS peso,
                   altura_m::float AS altura,
                   genero,
                   cidade,
                   telefone
            FROM doador
            WHERE tipo_sanguineo = %s::tipo_sangue
            ORDER BY nome
        """, (tipo,)).fetchall()

    return jsonify(doadores), 200

@app.delete('/doadores/id/<int:id>')
def deletar_doador(id):
    try:
        with get_conn() as conn:
            apagado = conn.execute(
                "DELETE FROM doador WHERE id = %s RETURNING id", (id,)
            ).fetchone()
    except (psycopg.errors.ForeignKeyViolation, psycopg.errors.RestrictViolation):
        return jsonify({"mensagem": "não é possível excluir: o doador possui doações registradas"}), 409
    if apagado is None:
        return jsonify({"mensagem": "doador não encontrado"}), 404
    return jsonify({"mensagem": "doador deletado com sucesso!"}), 200

app.run(debug=True)