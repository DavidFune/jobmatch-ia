-- Executado automaticamente na primeira inicialização do container PostgreSQL.
-- Em produção (RDS), este script é executado manualmente uma única vez.

-- ── Extensões ─────────────────────────────────────────────────────────────────

CREATE EXTENSION IF NOT EXISTS vector;      -- PGVector: tipo vector + busca por similaridade
CREATE EXTENSION IF NOT EXISTS "uuid-ossp"; -- Geração de UUID (backup ao gen_random_uuid)

-- ── Auth Context ──────────────────────────────────────────────────────────────

-- Criada antes das outras tabelas pois profiles, jobs e chat_sessions
-- referenciam users via user_id.
CREATE TABLE IF NOT EXISTS users (
    id              UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
    email           VARCHAR(255) UNIQUE NOT NULL,
    email_verified  BOOLEAN      NOT NULL DEFAULT FALSE,
    password_hash   VARCHAR(255) NOT NULL,
    profile_id      UUID REFERENCES profiles(id) ON DELETE SET NULL,
    session_id      UUID REFERENCES chat_sessions(id) ON DELETE SET NULL,
    created_at      TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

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
    user_id       UUID        REFERENCES users(id) ON DELETE CASCADE,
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

-- ── User session by profile ──────────────────────────────────────────────────────

CREATE TABLE users (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email           VARCHAR(255) UNIQUE NOT NULL,
    email_verified  BOOLEAN NOT NULL DEFAULT FALSE,
    password_hash   VARCHAR(255) NOT NULL,
    profile_id      UUID REFERENCES profiles(id) ON DELETE SET NULL,
    session_id      UUID REFERENCES chat_sessions(id) ON DELETE SET NULL,
    created_at      TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at      TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);
-- ── Agent Sessions ────────────────────────────────────────────────────────────

-- Uma sessão por usuário — vinculada via users.session_id (FK abaixo).
-- messages:      histórico completo da conversa (role + content)
-- job_ids:       vagas cadastradas nesta sessão
-- last_analysis: última análise — permite follow-up no chat

CREATE TABLE IF NOT EXISTS chat_sessions (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id       UUID  REFERENCES users(id) ON DELETE CASCADE,
    profile_id  UUID,
    job_ids     JSONB NOT NULL DEFAULT '[]',
    last_analysis JSONB,
    messages    JSONB NOT NULL DEFAULT '[]',
    created_at  TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at  TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- ── FKs circulares — adicionadas após criação das tabelas ────────────────────

-- users.profile_id → profiles (criada após profiles existir)
ALTER TABLE users ADD COLUMN IF NOT EXISTS
    profile_id UUID REFERENCES profiles(id) ON DELETE SET NULL;

-- users.session_id → chat_sessions (criada após chat_sessions existir)
ALTER TABLE users ADD COLUMN IF NOT EXISTS
    session_id UUID REFERENCES chat_sessions(id) ON DELETE SET NULL;

-- ── Índices relacionais ───────────────────────────────────────────────────────

CREATE INDEX IF NOT EXISTS idx_users_email           ON users(email);
CREATE INDEX IF NOT EXISTS idx_jobs_user_id          ON jobs(user_id);
CREATE INDEX IF NOT EXISTS idx_jobs_status           ON jobs(status);
CREATE INDEX IF NOT EXISTS idx_jobs_created_at       ON jobs(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_job_chunks_job_id     ON job_chunks(job_id);
CREATE INDEX IF NOT EXISTS idx_job_chunks_type       ON job_chunks(chunk_type);
CREATE INDEX IF NOT EXISTS idx_profiles_user_id      ON profiles(user_id);
CREATE INDEX IF NOT EXISTS idx_profiles_status       ON profiles(status);
CREATE INDEX IF NOT EXISTS idx_profile_chunks_pid    ON profile_chunks(profile_id);
CREATE INDEX IF NOT EXISTS idx_profile_chunks_cat    ON profile_chunks(category);
CREATE INDEX IF NOT EXISTS idx_analyses_job_id       ON analyses(job_id);
CREATE INDEX IF NOT EXISTS idx_analyses_profile_id   ON analyses(profile_id);
CREATE INDEX IF NOT EXISTS idx_analyses_score        ON analyses(score DESC);
CREATE INDEX IF NOT EXISTS idx_chat_sessions_user_id ON chat_sessions(user_id);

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