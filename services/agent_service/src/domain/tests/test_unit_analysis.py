"""
tests/domain/test_analysis.py

Testes unitários para Analysis, Gap, Recommendation e AnalysisId.

Cenários cobertos:

Recommendation:
- from_score() retorna PRIORITIZE para score >= 80
- from_score() retorna APPLY para score entre 74 e 79
- from_score() retorna DO_NOT_APPLY para score < 74
- Valores de fronteira: 80, 79, 74, 73

Gap:
- Criação válida com severity high/medium/low
- Severity inválido lança AnalysisError

Analysis:
- Criação válida com dados corretos
- Recommendation derivada do score automaticamente
- score fora do intervalo (0-100) lança InvalidScoreError
- score nos limites: 0, 100
- is_recommended() correto por recommendation
- should_prioritize() correto por recommendation
- gaps vazia é permitida
- created_at preenchido automaticamente

AnalysisId / JobId / ProfileId:
- new() gera UUID válido
- from_string() válido e inválido
- Tipos diferentes não são iguais mesmo com mesmo UUID
"""

from __future__ import annotations

import uuid

import pytest

from src.domain.analysis import Analysis, AnalysisId, Gap, JobId, ProfileId
from src.domain.exceptions import AnalysisError, InvalidScoreError, InvalidUUIDError
from src.domain.value_objects import Recommendation, UUID


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def job_id() -> JobId:
    return JobId.new()


@pytest.fixture
def profile_id() -> ProfileId:
    return ProfileId.new()


def make_analysis(
    score: float = 85.0,
    gaps: list[Gap] | None = None,
    details: dict | None = None,
    job_id: JobId | None = None,
    profile_id: ProfileId | None = None,
) -> Analysis:
    return Analysis.create(
        job_id=job_id or JobId.new(),
        profile_id=profile_id or ProfileId.new(),
        score=score,
        gaps=gaps or [],
        details=details or {},
    )


# ── Recommendation — from_score ───────────────────────────────────────────────

def test_recommendation_prioritize_at_80():
    assert Recommendation.from_score(80.0) == Recommendation.PRIORITIZE


def test_recommendation_prioritize_above_80():
    assert Recommendation.from_score(95.0) == Recommendation.PRIORITIZE


def test_recommendation_prioritize_at_100():
    assert Recommendation.from_score(100.0) == Recommendation.PRIORITIZE


def test_recommendation_apply_at_79():
    assert Recommendation.from_score(79.0) == Recommendation.APPLY


def test_recommendation_apply_at_74():
    assert Recommendation.from_score(74.0) == Recommendation.APPLY


def test_recommendation_do_not_apply_at_73():
    assert Recommendation.from_score(73.0) == Recommendation.DO_NOT_APPLY


def test_recommendation_do_not_apply_at_0():
    assert Recommendation.from_score(0.0) == Recommendation.DO_NOT_APPLY


def test_recommendation_boundary_exactly_80():
    """Score exatamente 80 deve ser PRIORITIZE, não APPLY."""
    assert Recommendation.from_score(80.0) == Recommendation.PRIORITIZE


def test_recommendation_boundary_exactly_74():
    """Score exatamente 74 deve ser APPLY, não DO_NOT_APPLY."""
    assert Recommendation.from_score(74.0) == Recommendation.APPLY


def test_recommendation_boundary_just_below_74():
    """Score 73.9 deve ser DO_NOT_APPLY."""
    assert Recommendation.from_score(73.9) == Recommendation.DO_NOT_APPLY


# ── Gap ───────────────────────────────────────────────────────────────────────

def test_gap_create_with_high_severity():
    gap = Gap(skill="Kubernetes", description="Sem experiência com orquestração", severity="high")
    assert gap.severity == "high"


def test_gap_create_with_medium_severity():
    gap = Gap(skill="Terraform", description="Conhecimento básico esperado", severity="medium")
    assert gap.severity == "medium"


def test_gap_create_with_low_severity():
    gap = Gap(skill="GraphQL", description="Nice to have", severity="low")
    assert gap.severity == "low"


def test_gap_raises_on_invalid_severity():
    with pytest.raises(AnalysisError):
        Gap(skill="Python", description="Qualquer", severity="critical")


def test_gap_raises_on_empty_severity():
    with pytest.raises(AnalysisError):
        Gap(skill="Python", description="Qualquer", severity="")


# ── Analysis — criação ────────────────────────────────────────────────────────

def test_analysis_create_returns_valid_analysis(job_id, profile_id):
    """Analysis criada com dados válidos deve ter atributos corretos."""
    analysis = Analysis.create(
        job_id=job_id,
        profile_id=profile_id,
        score=85.0,
        gaps=[],
        details={"summary": "Ótima compatibilidade"},
    )

    assert analysis.job_id     == job_id
    assert analysis.profile_id == profile_id
    assert analysis.score      == 85.0
    assert analysis.gaps       == []
    assert analysis.details    == {"summary": "Ótima compatibilidade"}
    assert analysis.created_at is not None


def test_analysis_create_generates_unique_ids():
    """Duas Analysis criadas devem ter IDs distintos."""
    a1 = make_analysis()
    a2 = make_analysis()

    assert a1.id != a2.id


def test_analysis_recommendation_derived_from_score():
    """recommendation deve ser derivada do score — nunca definida diretamente."""
    analysis = make_analysis(score=85.0)
    assert analysis.recommendation == Recommendation.PRIORITIZE


def test_analysis_recommendation_apply():
    analysis = make_analysis(score=76.0)
    assert analysis.recommendation == Recommendation.APPLY


def test_analysis_recommendation_do_not_apply():
    analysis = make_analysis(score=60.0)
    assert analysis.recommendation == Recommendation.DO_NOT_APPLY


# ── Analysis — validação de score ─────────────────────────────────────────────

def test_analysis_raises_on_score_above_100():
    with pytest.raises(InvalidScoreError):
        make_analysis(score=101.0)


def test_analysis_raises_on_negative_score():
    with pytest.raises(InvalidScoreError):
        make_analysis(score=-1.0)


def test_analysis_accepts_score_at_zero():
    """Score 0 é válido — compatibilidade mínima."""
    analysis = make_analysis(score=0.0)
    assert analysis.score == 0.0
    assert analysis.recommendation == Recommendation.DO_NOT_APPLY


def test_analysis_accepts_score_at_100():
    """Score 100 é válido — compatibilidade máxima."""
    analysis = make_analysis(score=100.0)
    assert analysis.score == 100.0
    assert analysis.recommendation == Recommendation.PRIORITIZE


# ── Analysis — predicados ─────────────────────────────────────────────────────

def test_is_recommended_true_for_prioritize():
    assert make_analysis(score=85.0).is_recommended() is True


def test_is_recommended_true_for_apply():
    assert make_analysis(score=76.0).is_recommended() is True


def test_is_recommended_false_for_do_not_apply():
    assert make_analysis(score=60.0).is_recommended() is False


def test_should_prioritize_true_at_80():
    assert make_analysis(score=80.0).should_prioritize() is True


def test_should_prioritize_false_at_79():
    assert make_analysis(score=79.0).should_prioritize() is False


def test_should_prioritize_false_for_do_not_apply():
    assert make_analysis(score=60.0).should_prioritize() is False


# ── Analysis — gaps ───────────────────────────────────────────────────────────

def test_analysis_accepts_empty_gaps():
    """Gaps vazia é permitida — perfil pode ser totalmente compatível."""
    analysis = make_analysis(score=95.0, gaps=[])
    assert analysis.gaps == []


def test_analysis_stores_gaps_correctly():
    gaps = [
        Gap(skill="Kubernetes", description="Sem experiência", severity="high"),
        Gap(skill="Terraform",  description="Conhecimento básico", severity="medium"),
    ]
    analysis = make_analysis(score=75.0, gaps=gaps)

    assert len(analysis.gaps) == 2
    assert analysis.gaps[0].skill == "Kubernetes"
    assert analysis.gaps[1].skill == "Terraform"


# ── AnalysisId / JobId / ProfileId ───────────────────────────────────────────

def test_analysis_id_new_generates_uuid():
    analysis_id = AnalysisId.new()
    assert isinstance(analysis_id.value, uuid.UUID)


def test_job_id_from_string_valid():
    raw    = str(uuid.uuid4())
    job_id = JobId.from_string(raw)
    assert str(job_id) == raw


def test_profile_id_from_string_invalid():
    with pytest.raises(InvalidUUIDError):
        ProfileId.from_string("nao-e-uuid")


def test_different_id_types_not_equal_same_uuid():
    """
    JobId e ProfileId com mesmo UUID não devem ser iguais.
    Garante que o type check do __eq__ está funcionando.
    """
    raw        = str(uuid.uuid4())
    job_id     = JobId.from_string(raw)
    profile_id = ProfileId.from_string(raw)

    assert job_id != profile_id