from datetime import timezone

import pytest

from src.domain.job import Job, ProfileId
from src.domain.exceptions import (
    JobError,
    InvalidStatusTransitionError,
)
from src.domain.value_objects.job_status import JobStatus


def make_job() -> Job:
    profile_id = ProfileId.new()
    return Job.create(profile_id, company="Acme Corp", title="Backend Engineer", original_text="vaga...")


class TestJobCreate:
    def test_create_returns_job_with_queued_status(self):
        job = make_job()

        assert job.status == JobStatus.QUEUED
        assert job.company == "Acme Corp"
        assert job.title == "Backend Engineer"
        assert job.original_text == "vaga..."
        assert job.error_reason is None

    def test_create_sets_created_at_equal_to_updated_at(self):
        job = make_job()

        assert job.created_at == job.updated_at
        assert job.created_at.tzinfo == timezone.utc

    def test_create_generates_unique_ids(self):
        job_a = make_job()
        job_b = make_job()

        assert job_a.id != job_b.id

    @pytest.mark.parametrize("company", ["", "   ", None])
    def test_create_raises_when_company_is_missing(self, company):
        profile_id = ProfileId.new()
        with pytest.raises(JobError):
            Job.create(profile_id, company=company, title="Backend Engineer", original_text="vaga...")

    @pytest.mark.parametrize("title", ["", "   ", None])
    def test_create_raises_when_title_is_missing(self, title):
        profile_id = ProfileId.new()
        with pytest.raises(JobError):
            Job.create(profile_id, company="Acme Corp", title=title, original_text="vaga...")

    @pytest.mark.parametrize("original_text", ["", "   ", None])
    def test_create_raises_when_original_text_is_missing(self, original_text):
        profile_id = ProfileId.new()
        with pytest.raises(JobError):
            Job.create(profile_id, company="Acme Corp", title="Backend Engineer", original_text=original_text)


class TestJobMarkAsIndexed:
    def test_mark_as_indexed_transitions_queue_to_indexed(self):
        job = make_job()

        job.mark_as_indexed()

        assert job.status == JobStatus.INDEXED

    def test_mark_as_indexed_clears_error_reason(self):
        job = make_job()

        job.error_reason = "falha anterior"

        job.mark_as_indexed()

        assert job.error_reason is None

    def test_mark_as_indexed_raises_when_not_queue(self):
        job = make_job()
        job.mark_as_error("Teste de transaction status")
        with pytest.raises(InvalidStatusTransitionError):
            job.mark_as_indexed()


class TestJobMarkAsError:
    def test_mark_as_error_transitions_to_error(self):
        job = make_job()

        job.mark_as_error("timeout ao indexar")

        assert job.status == JobStatus.ERROR
        assert job.error_reason == "timeout ao indexar"

    def test_mark_as_error_raises_when_not_Indexed(self):
        job = make_job()
        job.mark_as_indexed()

        with pytest.raises(InvalidStatusTransitionError):
            job.mark_as_error("timeout ao indexar")

    @pytest.mark.parametrize("reason", ["", "   ", None])
    def test_mark_as_error_raises_when_reason_is_missing(self, reason):
        job = make_job()

        with pytest.raises(JobError):
            job.mark_as_error(reason)


class TestJobIsReadyForAnalysis:
    def test_is_ready_for_analysis_false_when_queued(self):
        job = make_job()

        assert job.is_ready_for_analysis() is False

    def test_is_ready_for_analysis_false_when_queue(self):
        job = make_job()

        assert job.is_ready_for_analysis() is False

    def test_is_ready_for_analysis_true_when_indexed(self):
        job = make_job()
        job.mark_as_indexed()

        assert job.is_ready_for_analysis() is True

    def test_is_ready_for_analysis_false_when_error(self):
        job = make_job()
        job.mark_as_error("falha")

        assert job.is_ready_for_analysis() is False
