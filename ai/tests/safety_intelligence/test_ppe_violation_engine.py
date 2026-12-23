
import pytest

from safety_intelligence.ppe_violation_engine import PPEViolationEngine


@pytest.fixture
def engine():
    return PPEViolationEngine()


def make_observation(
    track_id=12,
    helmet_status="UNKNOWN",
    vest_status="UNKNOWN",
    helmet_evidence=None,
    vest_evidence=None,
):
    return {
        "track_id": track_id,
        "ppe_status": {
            "helmet": helmet_status,
            "vest": vest_status,
        },
        "ppe_evidence": {
            "helmet": helmet_evidence,
            "vest": vest_evidence,
        },
    }


def test_validated_missing_helmet_generates_candidate(engine):
    observation = make_observation(
        helmet_status="ABSENT",
        helmet_evidence={
            "validated_absence": True,
            "confidence": 0.91,
            "class": "no_helmet",
        },
    )

    result = engine.build_candidates(
        video_id="VID_001",
        timestamp_sec=2.0,
        frame_index=60,
        observations=[observation],
    )

    assert len(result) == 1
    assert result[0].event_type == "NO_HELMET"
    assert result[0].track_id == 12
    assert result[0].confidence == 0.91
    assert result[0].evidence_frame_index == 60


def test_validated_missing_vest_generates_candidate(engine):
    observation = make_observation(
        vest_status="ABSENT",
        vest_evidence={
            "validated_absence": True,
            "confidence": 0.88,
        },
    )

    result = engine.build_candidates(
        video_id="VID_001",
        timestamp_sec=3.0,
        frame_index=90,
        observations=[observation],
    )

    assert len(result) == 1
    assert result[0].event_type == "NO_VEST"


def test_unknown_status_does_not_generate_candidate(engine):
    observation = make_observation(helmet_status="UNKNOWN")

    result = engine.build_candidates(
        video_id="VID_001",
        timestamp_sec=1.0,
        frame_index=30,
        observations=[observation],
    )

    assert result == []


def test_present_status_does_not_generate_candidate(engine):
    observation = make_observation(helmet_status="PRESENT")

    result = engine.build_candidates(
        video_id="VID_001",
        timestamp_sec=1.0,
        frame_index=30,
        observations=[observation],
    )

    assert result == []


def test_absent_without_validation_does_not_generate_candidate(engine):
    observation = make_observation(
        helmet_status="ABSENT",
        helmet_evidence={"confidence": 0.95},
    )

    result = engine.build_candidates(
        video_id="VID_001",
        timestamp_sec=1.0,
        frame_index=30,
        observations=[observation],
    )

    assert result == []


def test_untracked_person_does_not_generate_candidate(engine):
    observation = make_observation(
        track_id=None,
        helmet_status="ABSENT",
        helmet_evidence={
            "validated_absence": True,
            "confidence": 0.9,
        },
    )

    result = engine.build_candidates(
        video_id="VID_001",
        timestamp_sec=1.0,
        frame_index=30,
        observations=[observation],
    )

    assert result == []


def test_event_key_is_stable_across_frames(engine):
    observation = make_observation(
        track_id=12,
        helmet_status="ABSENT",
        helmet_evidence={
            "validated_absence": True,
            "confidence": 0.9,
        },
    )

    first = engine.build_candidates(
        video_id="VID_001",
        timestamp_sec=1.0,
        frame_index=30,
        observations=[observation],
    )

    second = engine.build_candidates(
        video_id="VID_001",
        timestamp_sec=2.0,
        frame_index=60,
        observations=[observation],
    )

    assert first[0].event_key == second[0].event_key


@pytest.mark.parametrize("confidence", [-0.1, 1.1, float("nan"), "high", True])
def test_invalid_absence_confidence_is_ignored(engine, confidence):
    observation = make_observation(
        helmet_status="ABSENT",
        helmet_evidence={
            "validated_absence": True,
            "confidence": confidence,
        },
    )

    result = engine.build_candidates(
        video_id="VID_001",
        timestamp_sec=1.0,
        frame_index=30,
        observations=[observation],
    )

    assert result == []


def test_invalid_video_id_is_rejected(engine):
    with pytest.raises(ValueError):
        engine.build_candidates(
            video_id="",
            timestamp_sec=1.0,
            frame_index=30,
            observations=[],
        )


def test_invalid_timestamp_is_rejected(engine):
    with pytest.raises(ValueError):
        engine.build_candidates(
            video_id="VID_001",
            timestamp_sec=-1.0,
            frame_index=30,
            observations=[],
        )


def test_both_ppe_violations_can_be_generated(engine):
    observation = make_observation(
        helmet_status="ABSENT",
        vest_status="ABSENT",
        helmet_evidence={
            "validated_absence": True,
            "confidence": 0.9,
        },
        vest_evidence={
            "validated_absence": True,
            "confidence": 0.85,
        },
    )

    result = engine.build_candidates(
        video_id="VID_001",
        timestamp_sec=2.0,
        frame_index=60,
        observations=[observation],
    )

    assert {event.event_type for event in result} == {
        "NO_HELMET",
        "NO_VEST",
    }
