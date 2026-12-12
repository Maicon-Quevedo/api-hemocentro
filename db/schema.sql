-- =====================================================================
-- schema.sql  |  Hemocentro  |  PostgreSQL 14+
-- Cria TODAS as tabelas. Pode rodar de novo quando quiser recomeçar:
-- =====================================================================

BEGIN;

-- ---------- limpeza (só pra poder rodar o script várias vezes) ----------
DROP VIEW  IF EXISTS estoque_por_tipo;
DROP TABLE IF EXISTS bolsa, doacao, doador, usuario, local_armazenamento CASCADE;
DROP TYPE  IF EXISTS tipo_sangue;

-- ---------- tipo sanguíneo ----------
-- ENUM = lista fechada de valores. O banco recusa qualquer coisa fora dela
-- (ex.: 'C+' ou 'o+' minúsculo), então a validação já nasce no banco.
CREATE TYPE tipo_sangue AS ENUM ('A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-');

-- ---------- usuario: quem faz LOGIN no sistema ----------
-- Guardamos o HASH da senha, nunca a senha em si.
CREATE TABLE usuario (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nome        TEXT        NOT NULL,
    email       TEXT        NOT NULL,
    senha_hash  TEXT        NOT NULL,
    perfil      TEXT        NOT NULL DEFAULT 'doador'
                CHECK (perfil IN ('admin', 'operador', 'doador')),
    criado_em   TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- e-mail único sem diferenciar maiúscula de minúscula
CREATE UNIQUE INDEX ux_usuario_email ON usuario (lower(email));

-- ---------- doador: a pessoa que doa sangue ----------
-- Em vez de "idade" guardamos data_nascimento (idade muda, nascimento não).
-- A API calcula a idade na hora de responder.
-- usuario_id é opcional: um doador pode ter (ou não) uma conta de login.
CREATE TABLE doador (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    usuario_id       BIGINT UNIQUE REFERENCES usuario (id) ON DELETE SET NULL,
    nome             TEXT         NOT NULL,
    cpf              TEXT         NOT NULL UNIQUE CHECK (cpf ~ '^[0-9]{11}$'),
    data_nascimento  DATE         NOT NULL CHECK (data_nascimento > DATE '1900-01-01'),
    peso_kg          NUMERIC(5,2) NOT NULL CHECK (peso_kg > 0),
    altura_m         NUMERIC(3,2) NOT NULL CHECK (altura_m > 0 AND altura_m < 3),
    genero           TEXT         NOT NULL CHECK (genero IN ('Masculino', 'Feminino', 'Outro')),
    tipo_sanguineo   tipo_sangue  NOT NULL,
    cidade           TEXT         NOT NULL,
    telefone         TEXT         NOT NULL CHECK (telefone ~ '^[0-9]{10,11}$'),
    criado_em        TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX ix_doador_tipo ON doador (tipo_sanguineo);

-- ---------- local_armazenamento: onde as bolsas ficam guardadas ----------
-- A temperatura é do LOCAL (da geladeira), não de cada bolsa.
CREATE TABLE local_armazenamento (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nome          TEXT         NOT NULL UNIQUE,
    temperatura_c NUMERIC(4,1) NOT NULL CHECK (temperatura_c BETWEEN 1 AND 10)
);

-- ---------- doacao: o ATO de doar (histórico do doador) ----------
-- É daqui que vem a regra do intervalo mínimo entre doações
-- (60 dias para homens, 90 para mulheres): basta olhar a última data_doacao.
CREATE TABLE doacao (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    doador_id    BIGINT      NOT NULL REFERENCES doador (id) ON DELETE RESTRICT,
    data_doacao  DATE        NOT NULL DEFAULT current_date,
    volume_ml    INTEGER     NOT NULL CHECK (volume_ml > 0),
    criado_em    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_doacao_doador_data ON doacao (doador_id, data_doacao DESC);

-- ---------- bolsa: UMA unidade de sangue ----------
-- Antes, uma "bolsa" era um total ("9 bolsas de A+"). Agora cada linha é
-- UMA bolsa de verdade; a quantidade vira um COUNT (veja a view abaixo).
-- doacao_id é opcional: bolsa de estoque antigo/transferida não tem doação.
CREATE TABLE bolsa (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    doacao_id      BIGINT UNIQUE REFERENCES doacao (id) ON DELETE SET NULL,
    local_id       BIGINT      NOT NULL REFERENCES local_armazenamento (id),
    tipo_sanguineo tipo_sangue NOT NULL,
    volume_ml      INTEGER     NOT NULL CHECK (volume_ml > 0),
    data_coleta    DATE        NOT NULL,
    data_validade  DATE        NOT NULL,
    status         TEXT        NOT NULL DEFAULT 'disponivel'
                   CHECK (status IN ('disponivel', 'reservada', 'utilizada', 'descartada')),
    criado_em      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (data_validade > data_coleta)
);
CREATE INDEX ix_bolsa_tipo_status ON bolsa (tipo_sanguineo, status);
CREATE INDEX ix_bolsa_local       ON bolsa (local_id);

-- ---------- view: estoque por tipo sanguíneo ----------
-- Substitui os campos "quantidade" e "volume_total_ml" que eram digitados
-- à mão. Agora são calculados, então nunca ficam desatualizados.
-- Conta só bolsas disponíveis e dentro da validade. Tipos sem bolsa
-- aparecem com 0 (por isso o LEFT JOIN).
CREATE VIEW estoque_por_tipo AS
SELECT
    t.tipo                          AS tipo_sanguineo,
    COUNT(b.id)                     AS quantidade,
    COALESCE(SUM(b.volume_ml), 0)   AS volume_total_ml
FROM unnest(enum_range(NULL::tipo_sangue)) AS t(tipo)
LEFT JOIN bolsa b
       ON b.tipo_sanguineo = t.tipo
      AND b.status = 'disponivel'
      AND b.data_validade >= current_date
GROUP BY t.tipo
ORDER BY t.tipo;

COMMIT;