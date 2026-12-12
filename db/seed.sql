-- =====================================================================
-- seed.sql  |  Dados FICTÍCIOS de teste. Rode DEPOIS do schema.sql.
-- Nada aqui é dado de pessoa real: CPFs, e-mails e telefones são inventados,
-- então é seguro subir este arquivo para o GitHub.
-- =====================================================================

BEGIN;

-- pgcrypto dá a função crypt(), que gera o hash de senha
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- ---------- usuários (senha de TESTE de todos: dev12345) ----------
INSERT INTO usuario (nome, email, senha_hash, perfil) VALUES
    ('Admin Teste',    'admin@exemplo.com',    crypt('dev12345', gen_salt('bf')), 'admin'),
    ('Operador Teste', 'operador@exemplo.com', crypt('dev12345', gen_salt('bf')), 'operador'),
    ('Carlos Doador',  'carlos@exemplo.com',   crypt('dev12345', gen_salt('bf')), 'doador');

-- ---------- locais de armazenamento ----------
INSERT INTO local_armazenamento (nome, temperatura_c) VALUES
    ('Hospital Geral Unimed', 2.0),
    ('Bom Jesus',             3.0);

-- ---------- doadores ----------
INSERT INTO doador (usuario_id, nome, cpf, data_nascimento, peso_kg, altura_m, genero, tipo_sanguineo, cidade, telefone) VALUES
    ((SELECT id FROM usuario WHERE email = 'carlos@exemplo.com'),
                  'Carlos Silva',   '00000000001', '2000-03-15',  65.00, 1.78, 'Masculino', 'O+',  'Toledo',     '45900000001'),
    (NULL,        'Mariana Costa',  '00000000002', '1998-07-22',  58.50, 1.65, 'Feminino',  'A+',  'Toledo',     '45900000002'),
    (NULL,        'Rafael Lima',    '00000000003', '2005-11-02',  81.90, 1.80, 'Masculino', 'AB-', 'Terra Roxa', '44900000003'),
    (NULL,        'Bruno Alves',    '00000000004', '2002-01-30', 130.99, 1.85, 'Masculino', 'A-',  'Toledo',     '44900000004'),
    (NULL,        'Juliana Rocha',  '00000000005', '2006-05-28',  59.01, 1.70, 'Feminino',  'O+',  'Marechal Cândido Rondon', '45900000005'),
    (NULL,        'Diego Martins',  '00000000006', '1990-05-27',  88.20, 1.98, 'Masculino', 'O-',  'Toledo',     '45900000006');

-- ---------- estoque inicial (equivalente ao antigo bolsas_sangues.json) ----------
-- Cada linha do VALUES diz "quantas bolsas desse tipo, em que local".
-- generate_series cria uma linha por bolsa. Com 0 (AB-), não cria nenhuma.
-- As datas são relativas a hoje, então o estoque nunca "vence" sozinho.
INSERT INTO bolsa (local_id, tipo_sanguineo, volume_ml, data_coleta, data_validade, status)
SELECT
    l.id,
    e.tipo::tipo_sangue,
    450,
    current_date - (g % 10),
    current_date - (g % 10) + 35,
    'disponivel'
FROM (VALUES
        ('A+',  9, 'Hospital Geral Unimed'),
        ('A-',  1, 'Bom Jesus'),
        ('B+',  5, 'Hospital Geral Unimed'),
        ('B-',  1, 'Bom Jesus'),
        ('AB+', 3, 'Hospital Geral Unimed'),
        ('AB-', 0, 'Bom Jesus'),
        ('O+', 10, 'Hospital Geral Unimed'),
        ('O-',  2, 'Bom Jesus')
     ) AS e(tipo, qtd, local_nome)
JOIN local_armazenamento l ON l.nome = e.local_nome
CROSS JOIN LATERAL generate_series(1, e.qtd) AS g;

-- ---------- doações (histórico) ----------
-- "dias" = quantos dias atrás foi a doação. Serve pra testar a regra do
-- intervalo mínimo: Carlos doou há 20 dias (ainda NÃO pode doar de novo).
INSERT INTO doacao (doador_id, data_doacao, volume_ml)
SELECT d.id, current_date - v.dias, 450
FROM (VALUES
        ('00000000001',  20),
        ('00000000001', 200),
        ('00000000002', 100),
        ('00000000004', 150)
     ) AS v(cpf, dias)
JOIN doador d ON d.cpf = v.cpf;

-- ---------- bolsas geradas por essas doações ----------
-- Bolsa com mais de 35 dias já passou da validade -> 'descartada'.
INSERT INTO bolsa (doacao_id, local_id, tipo_sanguineo, volume_ml, data_coleta, data_validade, status)
SELECT
    dc.id,
    (SELECT id FROM local_armazenamento WHERE nome = 'Hospital Geral Unimed'),
    d.tipo_sanguineo,
    dc.volume_ml,
    dc.data_doacao,
    dc.data_doacao + 35,
    CASE WHEN dc.data_doacao + 35 >= current_date THEN 'disponivel' ELSE 'descartada' END
FROM doacao dc
JOIN doador d ON d.id = dc.doador_id;

COMMIT;

-- =====================================================================
-- Consultas para conferir se deu certo (rode uma por vez):
--
--   SELECT * FROM estoque_por_tipo;
--
--   -- Última doação de cada doador e se já pode doar de novo
--   SELECT d.nome, d.genero, MAX(dc.data_doacao) AS ultima_doacao,
--          MAX(dc.data_doacao)
--            + CASE WHEN d.genero = 'Feminino' THEN 90 ELSE 60 END AS pode_doar_em
--   FROM doador d
--   LEFT JOIN doacao dc ON dc.doador_id = d.id
--   GROUP BY d.id;
-- =====================================================================