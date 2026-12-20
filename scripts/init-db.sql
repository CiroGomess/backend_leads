-- =============================================================================
--  Schema inicial do banco PostgreSQL: web_screpar
--  Preparado para uso multi-cliente (cada cliente acessa e executa suas buscas)
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- Clientes / contas que acessam o sistema
CREATE TABLE IF NOT EXISTS clientes (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    nome            VARCHAR(160) NOT NULL,
    email           VARCHAR(200) NOT NULL UNIQUE,
    senha_hash      TEXT NOT NULL,
    plano           VARCHAR(40) NOT NULL DEFAULT 'starter',
    ativo           BOOLEAN NOT NULL DEFAULT TRUE,
    limite_leads_mes INTEGER NOT NULL DEFAULT 1000,
    criado_em       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    atualizado_em   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Histórico de buscas (jobs) vinculadas a cada cliente
CREATE TABLE IF NOT EXISTS jobs (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cliente_id      UUID REFERENCES clientes(id) ON DELETE CASCADE,
    nome            VARCHAR(200) NOT NULL,
    status          VARCHAR(24) NOT NULL DEFAULT 'pending',
    parametros_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    progresso_json  JSONB NOT NULL DEFAULT '{}'::jsonb,
    total_lugares   INTEGER NOT NULL DEFAULT 0,
    erro            TEXT,
    criado_em       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    atualizado_em   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_jobs_cliente_criado ON jobs (cliente_id, criado_em DESC);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs (status);

-- Leads coletados por job e cliente
CREATE TABLE IF NOT EXISTS leads (
    id              BIGSERIAL PRIMARY KEY,
    job_id          UUID NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    cliente_id      UUID REFERENCES clientes(id) ON DELETE CASCADE,
    place_id        VARCHAR(120),
    titulo          VARCHAR(240) NOT NULL,
    categoria       VARCHAR(160),
    telefone        VARCHAR(60),
    emails          TEXT,
    website         TEXT,
    endereco        TEXT,
    nota            NUMERIC(3,2),
    total_avaliacoes INTEGER,
    instagram       TEXT,
    facebook        TEXT,
    linkedin        TEXT,
    tiktok          TEXT,
    youtube         TEXT,
    x_twitter       TEXT,
    dados_brutos    JSONB,
    coletado_em     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_leads_job ON leads (job_id);
CREATE INDEX IF NOT EXISTS idx_leads_cliente ON leads (cliente_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_leads_job_place ON leads (job_id, place_id) WHERE place_id IS NOT NULL;
