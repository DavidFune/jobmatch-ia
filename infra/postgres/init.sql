-- infra/postgres/init.sql
-- Executado automaticamente na primeira inicialização do container PostgreSQL.
-- Em produção (RDS), este script é executado manualmente uma única vez.
--
-- Auth: Keycloak gerencia usuários, senha e tokens.
-- profiles.user_id = sub do token Keycloak (UUID, sem FK — referência por valor)

-- ── Extensões ─────────────────────────────────────────────────────────────────

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ── Profile Context ───────────────────────────────────────────────────────────

-- user_id = sub do token Keycloak — sem FK, referência por valor
-- UNIQUE garante um perfil por usuário Keycloak
CREATE TABLE IF NOT EXISTS profiles (
    id            UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id       UUID        NOT NULL UNIQUE,
    current_text  TEXT        NOT NULL,
    status        VARCHAR(50) NOT NULL DEFAULT 'queued'
                  CHECK (status IN ('queued', 'indexed', 'error')),
    total_chunks  INTEGER,
    error_reason  TEXT,
    created_at    TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

-- ── Catalog Context ───────────────────────────────────────────────────────────

-- Jobs vinculadas ao profile via profile_id FK
-- ON DELETE CASCADE — se o profile for deletado, jobs são removidas
CREATE TABLE IF NOT EXISTS jobs (
    id            UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
    profile_id    UUID         NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    company       VARCHAR(255) NOT NULL,
    title         VARCHAR(255) NOT NULL,
    original_text TEXT         NOT NULL,
    status        VARCHAR(50)  NOT NULL DEFAULT 'queued'
                  CHECK (status IN ('queued', 'indexed', 'error')),
    error_reason  TEXT,
    created_at    TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

-- ── Agent Sessions ────────────────────────────────────────────────────────────

-- Uma sessão por profile — UNIQUE garante sessão única por usuário
-- Sessão deletada via DELETE /auth/session → usuário começa do zero
CREATE TABLE IF NOT EXISTS chat_sessions (
    id            UUID  PRIMARY KEY DEFAULT gen_random_uuid(),
    profile_id    UUID  NOT NULL UNIQUE REFERENCES profiles(id) ON DELETE CASCADE,
    job_ids       JSONB NOT NULL DEFAULT '[]'::jsonb,
    last_analysis JSONB,
    messages      JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at    TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

-- ── Indexing Context — chunks de jobs ─────────────────────────────────────────

CREATE TABLE IF NOT EXISTS job_chunks (
    id         UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
    job_id     UUID         NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    chunk_type VARCHAR(50)  NOT NULL
               CHECK (chunk_type IN ('requirement', 'differential', 'responsibility')),
    content    TEXT         NOT NULL,
    embedding  vector(1024),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

-- ── Indexing Context — chunks de profile ──────────────────────────────────────

CREATE TABLE IF NOT EXISTS profile_chunks (
    id         UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    profile_id UUID        NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    category   VARCHAR(50) NOT NULL
               CHECK (category IN ('experience', 'skill', 'achievement', 'education')),
    content    TEXT        NOT NULL,
    embedding  vector(1024),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

-- ── Matching Context ──────────────────────────────────────────────────────────

-- Referências por valor — analyses sobrevivem à deleção de jobs/profiles
CREATE TABLE IF NOT EXISTS analyses (
    id             UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
    job_id         UUID         NOT NULL,
    profile_id     UUID         NOT NULL,
    score          FLOAT        NOT NULL CHECK (score BETWEEN 0 AND 100),
    recommendation VARCHAR(50)  NOT NULL
                   CHECK (recommendation IN ('prioritize', 'apply', 'do_not_apply')),
    gaps           JSONB        NOT NULL DEFAULT '[]'::jsonb,
    details        JSONB        NOT NULL DEFAULT '{}'::jsonb,
    created_at     TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

-- ── Índices relacionais ───────────────────────────────────────────────────────

CREATE INDEX IF NOT EXISTS idx_profiles_user_id         ON profiles(user_id);
CREATE INDEX IF NOT EXISTS idx_profiles_status          ON profiles(status);
CREATE INDEX IF NOT EXISTS idx_jobs_profile_id          ON jobs(profile_id);
CREATE INDEX IF NOT EXISTS idx_jobs_status              ON jobs(status);
CREATE INDEX IF NOT EXISTS idx_jobs_created_at          ON jobs(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_job_chunks_job_id        ON job_chunks(job_id);
CREATE INDEX IF NOT EXISTS idx_job_chunks_type          ON job_chunks(chunk_type);
CREATE INDEX IF NOT EXISTS idx_profile_chunks_pid       ON profile_chunks(profile_id);
CREATE INDEX IF NOT EXISTS idx_profile_chunks_cat       ON profile_chunks(category);
CREATE INDEX IF NOT EXISTS idx_analyses_job_id          ON analyses(job_id);
CREATE INDEX IF NOT EXISTS idx_analyses_profile_id      ON analyses(profile_id);
CREATE INDEX IF NOT EXISTS idx_analyses_score           ON analyses(score DESC);
CREATE INDEX IF NOT EXISTS idx_chat_sessions_profile_id ON chat_sessions(profile_id);

-- ── Índices vetoriais (IVFFlat) ───────────────────────────────────────────────

CREATE INDEX IF NOT EXISTS idx_job_chunks_embedding
    ON job_chunks USING ivfflat (embedding vector_cosine_ops)
    WITH (lists = 1);

CREATE INDEX IF NOT EXISTS idx_profile_chunks_embedding
    ON profile_chunks USING ivfflat (embedding vector_cosine_ops)
    WITH (lists = 1);

-- ── Triggers updated_at ───────────────────────────────────────────────────────

CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_profiles_updated_at
    BEFORE UPDATE ON profiles
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();

CREATE TRIGGER trg_jobs_updated_at
    BEFORE UPDATE ON jobs
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();

CREATE TRIGGER trg_chat_sessions_updated_at
    BEFORE UPDATE ON chat_sessions
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();

-- ── Verificação final ─────────────────────────────────────────────────────────

DO $$
BEGIN
    RAISE NOTICE 'JobMatch AI — schema inicializado com sucesso.';
    RAISE NOTICE 'Auth: Keycloak (sem tabela users)';
    RAISE NOTICE 'Tabelas: profiles, jobs, chat_sessions, job_chunks, profile_chunks, analyses';
    RAISE NOTICE 'Extensões: vector (PGVector), uuid-ossp';
END $$;