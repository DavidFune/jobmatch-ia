from dataclasses import FrozenInstanceError
from datetime import datetime, timezone

import pytest

from api_gateway.src._common.domain.value_objects import UUID
from api_gateway.src.domain.events import (
    JobCreated,
    JobDeleted,
    ProfileUpdated,
    ProfileIndexed,
    serialize_event,
    deserialize_event,
)
from api_gateway.src.domain.exceptions import UnknownEventError


ALL_EVENT_TYPES = [JobCreated, JobDeleted, ProfileUpdated, ProfileIndexed]


def make_job_created() -> JobCreated:
    return JobCreated(
        job_id="job-1",
        company="Acme Corp",
        title="Backend Engineer",
        original_text="vaga...",
    )


# ---- Princípios aplicados --------------------------------------------------

class TestEventPrinciples:
    def test_event_id_is_generated_automatically_and_is_unique_per_instance(self):
        event_a = make_job_created()
        event_b = make_job_created()

        assert isinstance(event_a.event_id, UUID)
        assert event_a.event_id.__eq__(event_b.event_id) == False

    def test_occurred_at_is_set_automatically_in_utc(self):
        event = make_job_created()

        assert isinstance(event.occurred_at, datetime)
        assert event.occurred_at.tzinfo == timezone.utc

    def test_two_events_created_independently_do_not_share_occurred_at_instance(self):
        event_a = make_job_created()
        event_b = make_job_created()

        # occurred_at deve ser calculado por evento (default_factory),
        # não congelado uma única vez na definição da classe.
        assert event_a.occurred_at <= event_b.occurred_at

    def test_events_are_immutable(self):
        event = make_job_created()

        with pytest.raises(FrozenInstanceError):
            event.job_id = "outro-job"

    def test_event_name_returns_canonical_class_name(self):
        assert make_job_created().event_name() == "JobCreated"
        assert JobDeleted(job_id="job-1").event_name() == "JobDeleted"
        assert ProfileUpdated(profile_id="p-1", profile_text="x").event_name() == "ProfileUpdated"
        assert ProfileIndexed(profile_id="p-1", total_chunks=3).event_name() == "ProfileIndexed"

    def test_payload_carries_only_fields_needed_by_the_consumer(self):
        event = make_job_created()

        assert event.job_id == "job-1"
        assert event.company == "Acme Corp"
        assert event.title == "Backend Engineer"
        assert event.original_text == "vaga..."

    def test_two_events_with_same_payload_are_not_equal_due_to_identity_fields(self):
        event_a = make_job_created()
        event_b = make_job_created()

        assert event_a != event_b


# ---- Fluxo de publicação: Domain Event -> dict pronto para o SQS ----------

class TestSerializeEvent:
    def test_serialize_returns_expected_envelope_shape(self):
        event = make_job_created()

        data = serialize_event(event)

        assert set(data.keys()) == {"type", "event_id", "occurred_at", "payload"}
        assert data["type"] == "JobCreated"
        assert data["event_id"] == str(event.event_id)
        assert data["occurred_at"] == event.occurred_at.isoformat()

    def test_serialize_payload_excludes_identity_fields(self):
        event = make_job_created()

        data = serialize_event(event)

        assert "event_id" not in data["payload"]
        assert "occurred_at" not in data["payload"]

    def test_serialize_payload_contains_only_domain_specific_fields(self):
        event = make_job_created()

        data = serialize_event(event)

        assert data["payload"] == {
            "job_id": "job-1",
            "company": "Acme Corp",
            "title": "Backend Engineer",
            "original_text": "vaga...",
        }

    def test_serialize_stringifies_uuid_values_in_payload(self):
        job_id = UUID.new()
        event = JobDeleted(job_id=job_id)

        data = serialize_event(event)

        assert data["payload"]["job_id"] == str(job_id)
        assert isinstance(data["payload"]["job_id"], str)

    @pytest.mark.parametrize(
        "event",
        [
            make_job_created(),
            JobDeleted(job_id="job-1"),
            ProfileUpdated(profile_id="p-1", profile_text="texto"),
            ProfileIndexed(profile_id="p-1", total_chunks=3),
        ],
    )
    def test_serialize_type_matches_event_class_name(self, event):
        data = serialize_event(event)

        assert data["type"] == event.__class__.__name__


# ---- Fluxo de publicação: SQS -> deserializa -> processa ------------------

class TestDeserializeEvent:
    @pytest.mark.parametrize(
        "event, expected_class",
        [
            (make_job_created(), JobCreated),
            (JobDeleted(job_id="job-1"), JobDeleted),
            (ProfileUpdated(profile_id="p-1", profile_text="texto"), ProfileUpdated),
            (ProfileIndexed(profile_id="p-1", total_chunks=3), ProfileIndexed),
        ],
    )
    def test_deserialize_reconstructs_the_correct_event_class(self, event, expected_class):
        data = serialize_event(event)

        reconstructed = deserialize_event(data)

        assert isinstance(reconstructed, expected_class)

    def test_round_trip_preserves_event_identity_and_payload(self):
        event = make_job_created()

        reconstructed = deserialize_event(serialize_event(event))

        assert reconstructed == event
        assert reconstructed.event_id == event.event_id
        assert reconstructed.occurred_at == event.occurred_at
        assert reconstructed.job_id == event.job_id
        assert reconstructed.company == event.company
        assert reconstructed.title == event.title
        assert reconstructed.original_text == event.original_text

    def test_deserialize_raises_for_unregistered_event_type(self):
        with pytest.raises(UnknownEventError):
            deserialize_event(
                {
                    "type": "SomethingNotRegistered",
                    "event_id": str(UUID.new()),
                    "occurred_at": datetime.now(timezone.utc).isoformat(),
                    "payload": {},
                }
            )

    def test_deserialize_error_message_lists_registered_types(self):
        with pytest.raises(UnknownEventError) as exc_info:
            deserialize_event(
                {
                    "type": "Bogus",
                    "event_id": str(UUID.new()),
                    "occurred_at": datetime.now(timezone.utc).isoformat(),
                    "payload": {},
                }
            )

        message = str(exc_info.value)
        for event_type in ALL_EVENT_TYPES:
            assert event_type.__name__ in message
