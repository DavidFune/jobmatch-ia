-- Executado automaticamente na primeira inicialização do container PostgreSQL.
-- Em produção (RDS), este script é executado manualmente uma única vez.

-- ── Extensões ─────────────────────────────────────────────────────────────────

CREATE EXTENSION IF NOT EXISTS vector;      -- PGVector: tipo vector + busca por similaridade
CREATE EXTENSION IF NOT EXISTS "uuid-ossp"; -- Geração de UUID (backup ao gen_random_uuid)

-- ── Catalog Context ───────────────────────────────────────────────────────────

-- Dados relacionais dos jobs — sem embeddings, sem chunks
CREATE TABLE IF NOT EXISTS jobs (
    id            UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    company       VARCHAR(255) NOT NULL,
    title         VARCHAR(255) NOT NULL,
    original_text TEXT         NOT NULL,
    status        VARCHAR(50)  NOT NULL DEFAULT 'queued'
                  CHECK (status IN ('queued', 'indexed', 'error')),
    error_reason  TEXT,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

-- ── Indexing Context — chunks de jobs ───────────────────────────────────────

-- Chunks vetorizados dos jobs — gerados pelo worker-jobs
CREATE TABLE IF NOT EXISTS job_chunks (
    id        UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
    job_id    UUID         NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    chunk_type VARCHAR(50) NOT NULL
               CHECK (chunk_type IN ('requirement', 'differential', 'responsibility')),
    content   TEXT         NOT NULL,
    embedding vector(1024),           -- OpenAI text-embedding-3-small (prod)
                                      -- bge-m3:567m gera 1024 dims — ajustar se necessário
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

-- ── Profile Context ───────────────────────────────────────────────────────────

-- Dados relacionais do profile — sem embeddings, sem chunks
CREATE TABLE IF NOT EXISTS profiles (
    id            UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    current_text  TEXT        NOT NULL,
    status        VARCHAR(50) NOT NULL DEFAULT 'queued'
                  CHECK (status IN ('queued', 'indexed', 'updating', 'error')),
    total_chunks  INTEGER,
    error_reason  TEXT,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

-- ── Indexing Context — chunks de profile ──────────────────────────────────────

-- Chunks vetorizados do profile — gerados pelo worker-profile
CREATE TABLE IF NOT EXISTS profile_chunks (
    id             UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    profile_id     UUID        NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    category       VARCHAR(50) NOT NULL
                   CHECK (category IN ('experience', 'skill', 'achievement', 'education')),
    content        TEXT        NOT NULL,
    embedding      vector(1024),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

-- ── Matching Context ──────────────────────────────────────────────────────────

-- Resultados das análises de compatibilidade — Aggregate Root independente
-- job_id é referência por valor (sem FK com CASCADE) porque
-- Analyses têm ciclo de vida independente de Jobs.
-- Se a Job for removida, as Analyses permanecem até exclusão explícita.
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
-- ── Chat session by profile ──────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS chat_sessions (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id  VARCHAR(255) UNIQUE NOT NULL,
    profile_id  UUID,
    job_ids     JSONB NOT NULL DEFAULT '[]',
    last_analysis JSONB,
    messages    JSONB NOT NULL DEFAULT '[]',
    created_at  TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at  TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- ── Índices relacionais ───────────────────────────────────────────────────────

CREATE INDEX IF NOT EXISTS idx_jobs_status        ON jobs(status);
CREATE INDEX IF NOT EXISTS idx_jobs_created_at    ON jobs(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_job_chunks_job_id  ON job_chunks(job_id);
CREATE INDEX IF NOT EXISTS idx_job_chunks_type    ON job_chunks(chunk_type);
CREATE INDEX IF NOT EXISTS idx_profile_chunks_pid ON profile_chunks(profile_id);
CREATE INDEX IF NOT EXISTS idx_profile_chunks_cat ON profile_chunks(category);
CREATE INDEX IF NOT EXISTS idx_analyses_job_id    ON analyses(job_id);
CREATE INDEX IF NOT EXISTS idx_analyses_profile_id ON analyses(profile_id);
CREATE INDEX IF NOT EXISTS idx_analyses_score     ON analyses(score DESC);
CREATE INDEX IF NOT EXISTS idx_chat_sessions_session_id ON chat_sessions(session_id);

-- ── Índices vetoriais (IVFFlat) ───────────────────────────────────────────────
-- IVFFlat requer dados para calcular as listas (lists).
-- Criados aqui com lists=1 para ambiente vazio.
-- Em produção, recriar com lists = sqrt(total_rows) após carga inicial de dados.

CREATE INDEX IF NOT EXISTS idx_job_chunks_embedding
    ON job_chunks USING ivfflat (embedding vector_cosine_ops)
    WITH (lists = 1);

CREATE INDEX IF NOT EXISTS idx_profile_chunks_embedding
    ON profile_chunks USING ivfflat (embedding vector_cosine_ops)
    WITH (lists = 1);

-- ── Trigger updated_at automático ────────────────────────────────────────────

CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_jobs_updated_at
    BEFORE UPDATE ON jobs
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();

CREATE TRIGGER trg_profiles_updated_at
    BEFORE UPDATE ON profiles
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();

-- ── Verificação final ─────────────────────────────────────────────────────────

DO $$
BEGIN
    RAISE NOTICE 'JobMatch AI — schema inicializado com sucesso.';
    RAISE NOTICE 'Tabelas: jobs, job_chunks, profiles, profile_chunks, analyses';
    RAISE NOTICE 'Extensões: vector (PGVector), uuid-ossp';
END $$;