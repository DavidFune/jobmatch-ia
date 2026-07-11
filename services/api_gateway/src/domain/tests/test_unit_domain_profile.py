from datetime import timezone

import pytest

from api_gateway.src.domain.profile import Profile
from api_gateway.src.domain.exceptions import (
    ProfileError,
    InvalidProfileStatusTransitionError,
)
from api_gateway.src.domain.value_objects.profile_status import ProfileStatus


def make_profile(text: str = "experiência em backend") -> Profile:
    return Profile.create(text)


class TestProfileCreate:
    def test_create_returns_profile_with_pending_status(self):
        profile = make_profile()

        assert profile.status == ProfileStatus.PENDING
        assert profile.current_text == "experiência em backend"
        assert profile.total_chunks is None
        assert profile.error_reason is None

    def test_create_strips_surrounding_whitespace_from_text(self):
        profile = Profile.create("  texto com espaços  ")

        assert profile.current_text == "texto com espaços"

    def test_create_sets_created_at_equal_to_updated_at(self):
        profile = make_profile()

        assert profile.created_at == profile.updated_at
        assert profile.created_at.tzinfo == timezone.utc

    def test_create_generates_unique_ids(self):
        profile_a = make_profile()
        profile_b = make_profile()

        assert profile_a.id != profile_b.id

    @pytest.mark.parametrize("text", ["", "   ", None])
    def test_create_raises_when_text_is_missing(self, text):
        with pytest.raises(ProfileError):
            Profile.create(text)


class TestProfileUpdate:
    def test_update_from_indexed_replaces_text_and_transitions_to_updating(self):
        profile = make_profile()
        profile.mark_as_indexed(total_chunks=4)

        profile.update("novo texto de perfil")

        assert profile.status == ProfileStatus.UPDATING
        assert profile.current_text == "novo texto de perfil"

    def test_update_strips_surrounding_whitespace(self):
        profile = make_profile()
        profile.mark_as_indexed(total_chunks=4)

        profile.update("  outro texto  ")

        assert profile.current_text == "outro texto"

    def test_update_discards_previous_total_chunks_and_error_reason(self):
        profile = make_profile()
        profile.mark_as_indexed(total_chunks=4)

        profile.update("novo texto")

        assert profile.total_chunks is None
        assert profile.error_reason is None

    def test_update_bumps_updated_at(self):
        profile = make_profile()
        profile.mark_as_indexed(total_chunks=4)
        indexed_at = profile.updated_at

        profile.update("novo texto")

        assert profile.updated_at >= indexed_at

    def test_update_raises_when_text_is_missing(self):
        profile = make_profile()
        profile.mark_as_indexed(total_chunks=4)

        with pytest.raises(ProfileError):
            profile.update("   ")

    def test_update_raises_when_status_is_pending(self):
        profile = make_profile()

        with pytest.raises(InvalidProfileStatusTransitionError):
            profile.update("novo texto")

    def test_update_raises_when_status_is_error(self):
        profile = make_profile()
        profile.mark_as_error("falha na indexação")

        with pytest.raises(InvalidProfileStatusTransitionError):
            profile.update("novo texto")


class TestProfileMarkAsIndexed:
    def test_mark_as_indexed_from_pending_sets_status_and_total_chunks(self):
        profile = make_profile()

        profile.mark_as_indexed(total_chunks=7)

        assert profile.status == ProfileStatus.INDEXED
        assert profile.total_chunks == 7

    def test_mark_as_indexed_from_updating_sets_status_and_total_chunks(self):
        profile = make_profile()
        profile.mark_as_indexed(total_chunks=1)
        profile.update("novo texto")

        profile.mark_as_indexed(total_chunks=9)

        assert profile.status == ProfileStatus.INDEXED
        assert profile.total_chunks == 9

    def test_mark_as_indexed_clears_error_reason(self):
        profile = make_profile()
        profile.error_reason = "erro anterior"

        profile.mark_as_indexed(total_chunks=1)

        assert profile.error_reason is None

    @pytest.mark.parametrize("total_chunks", [0, -1])
    def test_mark_as_indexed_raises_when_total_chunks_is_not_positive(self, total_chunks):
        profile = make_profile()

        with pytest.raises(ProfileError):
            profile.mark_as_indexed(total_chunks=total_chunks)

    def test_mark_as_indexed_raises_when_status_is_error(self):
        profile = make_profile()
        profile.mark_as_error("falha")

        with pytest.raises(InvalidProfileStatusTransitionError):
            profile.mark_as_indexed(total_chunks=1)


class TestProfileMarkAsError:
    def test_mark_as_error_from_pending_sets_status_and_reason(self):
        profile = make_profile()

        profile.mark_as_error("timeout ao gerar embeddings")

        assert profile.status == ProfileStatus.ERROR
        assert profile.error_reason == "timeout ao gerar embeddings"

    def test_mark_as_error_from_updating_sets_status_and_reason(self):
        profile = make_profile()
        profile.mark_as_indexed(total_chunks=1)
        profile.update("novo texto")

        profile.mark_as_error("falha ao reindexar")

        assert profile.status == ProfileStatus.ERROR
        assert profile.error_reason == "falha ao reindexar"

    def test_mark_as_error_strips_reason(self):
        profile = make_profile()

        profile.mark_as_error("  falha  ")

        assert profile.error_reason == "falha"

    def test_mark_as_error_raises_when_status_is_indexed(self):
        profile = make_profile()
        profile.mark_as_indexed(total_chunks=1)

        with pytest.raises(InvalidProfileStatusTransitionError):
            profile.mark_as_error("falha")

    @pytest.mark.parametrize("reason", ["", "   ", None])
    def test_mark_as_error_raises_when_reason_is_missing(self, reason):
        profile = make_profile()

        with pytest.raises(ProfileError):
            profile.mark_as_error(reason)


class TestProfileErrorRecovery:
    def test_error_can_transition_back_to_pending_via_mark_as_error_retry_path(self):
        profile = make_profile()
        profile.mark_as_error("falha")

        assert profile.status.can_transition_to(ProfileStatus.PENDING) is True


class TestProfileIsReadyForAnalysis:
    def test_is_ready_for_analysis_false_when_pending(self):
        profile = make_profile()

        assert profile.is_ready_for_analysis() is False

    def test_is_ready_for_analysis_true_when_indexed(self):
        profile = make_profile()
        profile.mark_as_indexed(total_chunks=1)

        assert profile.is_ready_for_analysis() is True

    def test_is_ready_for_analysis_false_when_updating(self):
        profile = make_profile()
        profile.mark_as_indexed(total_chunks=1)
        profile.update("novo texto")

        assert profile.is_ready_for_analysis() is False

    def test_is_ready_for_analysis_false_when_error(self):
        profile = make_profile()
        profile.mark_as_error("falha")

        assert profile.is_ready_for_analysis() is False
