from flask import Flask, request, jsonify
import json, psycopg, bcrypt
from flask_cors import CORS
from db import get_conn
from datetime import date, timedelta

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

STATUS_BOLSA = {'disponivel', 'reservada', 'utilizada', 'descartada'}
CAMPOS_CRIAR_BOLSA = {'tipo_sanguineo', 'volume_ml', 'local_armazenamento', 'data_coleta', 'data_validade', 'status'}
CAMPOS_EDITAVEIS_BOLSA = {'volume_ml', 'local_armazenamento', 'data_coleta', 'data_validade', 'status'}
TIPOS_SANGUINEOS = {'A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-'}
GENEROS = {'Masculino', 'Feminino', 'Outro'}

def validar_bolsa(dados, parcial=False):
    if not parcial:
        for campo in ['tipo_sanguineo', 'volume_ml', 'local_armazenamento']:
            if dados.get(campo) is None:
                return f"o campo '{campo}' é obrigatório"
            
    if 'tipo_sanguineo' in dados:
        tipo = dados['tipo_sanguineo']
        if not isinstance(tipo, str) or tipo not in TIPOS_SANGUINEOS:
            return "o campo 'tipo_sanguineo' é inválido (use A+, A-, B+, B-, AB+, AB-, O+ ou O-)"
        
    if 'volume_ml' in dados:
        vol = dados['volume_ml']
        if isinstance(vol, bool) or not isinstance(vol, int) or not 1 <= vol <= 1000:
            return "o campo 'volume_ml' deve ser um número inteiro entre 1 e 1000"
        
    if 'local_armazenamento' in dados:
        local = dados['local_armazenamento']
        if not isinstance(local, str) or not local.strip():
            return "o campo 'local_armazenamento' deve ser o nome do local"
        
    if 'status' in dados:
        if not isinstance(dados['status'], str) or dados['status'] not in STATUS_BOLSA:
            return "o campo 'status' deve ser disponivel, reservada, utilizada ou descartada"
        
    for campo in ('data_coleta', 'data_validade'):
        if campo in dados:
            try:
                date.fromisoformat(dados[campo])
            except (TypeError, ValueError):
                return f"o campo '{campo}' deve estar no formato AAAA-MM-DD"
            
    return None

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
def atualizar_bolsa(id):
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict) or not dados:
        return jsonify({"mensagem": "envie um JSON com ao menos um campo para atualizar"}), 400
    
    nao_editaveis = set(dados) - CAMPOS_EDITAVEIS_BOLSA
    if nao_editaveis:
        return jsonify({"mensagem": f"campos que não podem ser alterados: {', '.join(sorted(nao_editaveis))}"}), 400
    
    erro = validar_bolsa(dados, parcial=True)
    if erro:
        return jsonify({"mensagem": erro}), 400
    
    nova_coleta = date.fromisoformat(dados['data_coleta']) if 'data_coleta' in dados else None
    nova_validade = date.fromisoformat(dados['data_validade']) if 'data_validade' in dados else None

    with get_conn() as conn:
        atual = conn.execute(
            "SELECT data_coleta, data_validade FROM bolsa WHERE id = %s", (id,)
        ).fetchone()
        if atual is None:
            return jsonify({"mensagem": "bolsa não encontrada"}), 404
        
        novo_local_id = None
        if 'local_armazenamento' in dados:
            local = conn.execute(
                "SELECT id FROM local_armazenamento WHERE nome = %s",
                (dados['local_armazenamento'].strip(),)
            ).fetchone()
            if local is None:
                return jsonify({"mensagem": "local de armazenamento não encontrado"}), 400
            novo_local_id = local['id']

        coleta = nova_coleta or atual['data_coleta']
        validade = nova_validade or atual['data_validade']
        if validade <= coleta:
            return jsonify({"mensagem": "'data_validade' deve ser depois de 'data_coleta'"}), 400
        
        conn.execute("""
            UPDATE bolsa SET
                volume_ml     = COALESCE(%s, volume_ml),
                data_coleta   = COALESCE(%s, data_coleta),
                data_validade = COALESCE(%s, data_validade),
                status        = COALESCE(%s, status),
                local_id      = COALESCE(%s, local_id)
            WHERE id = %s
        """, (dados.get('volume_ml'), nova_coleta, nova_validade,
              dados.get('status'), novo_local_id, id))
        
        bolsa = conn.execute(SELECT_BOLSA + " WHERE b.id = %s", (id,)).fetchone()

    return jsonify(bolsa), 200

@app.post('/login')
def login():
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict):
        return jsonify({"mensagem": "envie um JSON válido no corpo da requisição"}), 400

    for campo in ('email', 'senha'):
        valor = dados.get(campo)
        if not isinstance(valor, str) or not valor.strip():
            return jsonify({"mensagem": f"o campo '{campo}' é obrigatório e deve ser texto"}), 400

    with get_conn() as conn:
        usuario = conn.execute("""
            SELECT u.id,
                   u.nome,
                   u.email,
                   u.perfil,
                   u.senha_hash,
                   d.tipo_sanguineo
            FROM usuario u
            LEFT JOIN doador d ON d.usuario_id = u.id
            WHERE lower(u.email) = lower(%s)
        """, (dados['email'].strip(),)).fetchone()

    senha_ok = False
    if usuario is not None:
        try:
            senha_ok = bcrypt.checkpw(dados['senha'].encode(), usuario['senha_hash'].encode())
        except ValueError:
            senha_ok = False

    if not senha_ok:
        return jsonify({"mensagem": "email ou senha incorretos"}), 401

    return jsonify({
        "mensagem": "login realizado com sucesso!",
        "id": usuario['id'],
        "nome": usuario['nome'],
        "perfil": usuario['perfil'],
        "tipo_sanguineo": usuario['tipo_sanguineo']
    }), 200

@app.post('/bolsas')
def criar_bolsa():
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict):
        return jsonify({"mensagem": "envie um JSON válido no corpo da requisição"}), 400
    
    desconhecidos = set(dados) - CAMPOS_CRIAR_BOLSA
    if desconhecidos:
        return jsonify({"mensagem": f"campos não reconhecidos: {', '.join(sorted(desconhecidos))}"}), 400
    
    erro = validar_bolsa(dados)
    if erro:
        return jsonify({"mensagem": erro}), 400
    
    coleta = date.fromisoformat(dados['data_coleta']) if 'data_coleta' in dados else date.today()
    validade = date.fromisoformat(dados['data_validade']) if 'data_validade' in dados else coleta + timedelta(days=35)
    if validade <= coleta:
        return jsonify({"mensagem": "'data_validade' deve ser depois de 'data_coleta'"}), 400
    
    with get_conn() as conn:
        local = conn.execute(
            "SELECT id FROM local_armazenamento WHERE nome = %s",
            (dados['local_armazenamento'].strip(),)
        ).fetchone()
        if local is None:
            return jsonify({"mensagem": "local de armazenamento não encontrado"}), 400
        
        nova = conn.execute("""
            INSERT INTO bolsa (local_id, tipo_sanguineo, volume_ml, data_coleta, data_validade, status)
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING id
        """, (local['id'], dados['tipo_sanguineo'], dados['volume_ml'],
              coleta, validade, dados.get('status', 'disponivel'))).fetchone()
        
        bolsa = conn.execute(SELECT_BOLSA + " WHERE b.id = %s", (nova['id'],)).fetchone()

    return jsonify(bolsa), 201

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