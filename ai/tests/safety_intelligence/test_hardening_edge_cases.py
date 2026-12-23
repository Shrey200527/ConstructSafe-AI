"""Additional robustness tests for Member 2's Safety Intelligence components.

These tests use synthetic inputs only. They validate rule-engine behaviour,
not detector accuracy or real construction-site safety performance.
"""

import pytest

from safety_intelligence.pipeline import SafetyIntelligencePipeline
from safety_intelligence.proximity_engine import ProximityEngine
from safety_intelligence.safety_score import SafetyScoreEngine
from safety_intelligence.risk_assessment import RecurringRiskEngine
from safety_intelligence.schemas import CandidateEvent, Zone
from safety_intelligence.temporal_engine import (
    EventThreshold,
    TemporalConfig,
    TemporalEventEngine,
)
from safety_intelligence.zone_engine import ZoneEngine


POLYGON = ((0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8))


def make_candidate(timestamp, *, track_id=17, event_type="NO_VEST", confidence=0.9):
    return CandidateEvent(
        event_key=f"VID_1|{event_type}|{track_id}",
        video_id="VID_1",
        event_type=event_type,
        timestamp_sec=timestamp,
        track_id=track_id,
        confidence=confidence,
        evidence_frame_index=int(timestamp * 30),
    )


def make_temporal_engine(*, max_gap=0.75, cooldown=2.0, threshold=None, overrides=None):
    return TemporalEventEngine(
        TemporalConfig(
            default_threshold=threshold or EventThreshold(
                min_duration_sec=1.0, min_observations=3, min_confidence=0.5
            ),
            thresholds_by_event=overrides or {},
            max_gap_sec=max_gap,
            cooldown_sec=cooldown,
        )
    )


def make_incident(incident_id, *, video_id="VID_1", zone_id="ZONE_A", event_type="NO_VEST", t=5.0, severity="MEDIUM", status="CONFIRMED"):
    return {
        "incident_id": incident_id,
        "video_id": video_id,
        "zone_id": zone_id,
        "event_type": event_type,
        "confirmed_timestamp_sec": t,
        "duration_sec": 1.0,
        "severity": severity,
        "confirmation_status": status,
    }


# ---------------------------------------------------------------------------
# Temporal confirmation and debounce
# ---------------------------------------------------------------------------


def test_short_detection_gap_within_tolerance_keeps_occurrence_active():
    engine = make_temporal_engine(max_gap=0.75)
    assert engine.process_frame(0.0, [make_candidate(0.0)]) == []
    assert engine.process_frame(0.5, [make_candidate(0.5)]) == []
    # A 0.6-second observation gap is within the configured 0.75-second limit.
    confirmed = engine.process_frame(1.1, [make_candidate(1.1)])
    assert len(confirmed) == 1
    assert confirmed[0].start_timestamp_sec == 0.0
    assert confirmed[0].duration_sec == pytest.approx(1.1)


def test_gap_exactly_at_maximum_tolerance_does_not_expire_occurrence():
    engine = make_temporal_engine(max_gap=0.75)
    engine.process_frame(0.0, [make_candidate(0.0)])
    engine.process_frame(0.5, [make_candidate(0.5)])
    confirmed = engine.process_frame(1.25, [make_candidate(1.25)])
    assert len(confirmed) == 1
    assert confirmed[0].observation_count == 3


def test_low_confidence_persistent_candidates_do_not_confirm():
    engine = make_temporal_engine(
        threshold=EventThreshold(
            min_duration_sec=1.0, min_observations=3, min_confidence=0.5
        )
    )
    engine.process_frame(0.0, [make_candidate(0.0, confidence=0.3)])
    engine.process_frame(0.5, [make_candidate(0.5, confidence=0.4)])
    confirmed = engine.process_frame(1.0, [make_candidate(1.0, confidence=0.45)])
    assert confirmed == []


def test_event_specific_threshold_overrides_default_threshold():
    engine = make_temporal_engine(
        threshold=EventThreshold(1.0, 3, 0.5),
        overrides={"NO_VEST": EventThreshold(0.5, 2, 0.8)},
    )
    engine.process_frame(0.0, [make_candidate(0.0, confidence=0.85)])
    confirmed = engine.process_frame(0.5, [make_candidate(0.5, confidence=0.85)])
    assert len(confirmed) == 1


def test_two_workers_are_confirmed_independently():
    engine = make_temporal_engine()
    for timestamp in (0.0, 0.5):
        engine.process_frame(
            timestamp,
            [
                make_candidate(timestamp, track_id=17),
                make_candidate(timestamp, track_id=22),
            ],
        )
    confirmed = engine.process_frame(
        1.0,
        [make_candidate(1.0, track_id=17), make_candidate(1.0, track_id=22)],
    )
    assert {item.track_id for item in confirmed} == {17, 22}
    assert len(confirmed) == 2


def test_repeated_process_call_at_same_timestamp_does_not_inflate_observation_count():
    engine = make_temporal_engine()
    engine.process_frame(0.0, [make_candidate(0.0)])
    engine.process_frame(0.0, [make_candidate(0.0)])
    engine.process_frame(0.5, [make_candidate(0.5)])
    confirmed = engine.process_frame(1.0, [make_candidate(1.0)])
    assert len(confirmed) == 1
    assert confirmed[0].observation_count == 3


def test_candidate_timestamp_must_match_frame_timestamp():
    engine = make_temporal_engine()
    with pytest.raises(ValueError, match="Candidate timestamp"):
        engine.process_frame(0.5, [make_candidate(0.0)])


def test_reset_clears_temporal_state_between_videos():
    engine = make_temporal_engine()
    engine.process_frame(0.0, [make_candidate(0.0)])
    engine.process_frame(0.5, [make_candidate(0.5)])
    engine.reset()
    assert engine.process_frame(0.0, [make_candidate(0.0)]) == []
    assert engine.process_frame(0.5, [make_candidate(0.5)]) == []
    assert len(engine.process_frame(1.0, [make_candidate(1.0)])) == 1


# ---------------------------------------------------------------------------
# Geometry, restricted zones and proximity rules
# ---------------------------------------------------------------------------


def test_invalid_reversed_bounding_box_is_rejected_by_zone_engine():
    zone = Zone("ZONE_A", "Restricted", POLYGON)
    with pytest.raises(ValueError, match="Invalid bounding box"):
        ZoneEngine().evaluate_person(
            video_id="VID_1", timestamp_sec=1.0, frame_index=30,
            bbox_xyxy=(600, 500, 400, 200), frame_width=1000, frame_height=1000,
            track_id=17, zones=[zone],
        )


def test_non_positive_frame_dimensions_are_rejected():
    zone = Zone("ZONE_A", "Restricted", POLYGON)
    with pytest.raises(ValueError, match="frame dimensions"):
        ZoneEngine().evaluate_person(
            video_id="VID_1", timestamp_sec=1.0, frame_index=30,
            bbox_xyxy=(400, 200, 600, 600), frame_width=0, frame_height=1000,
            track_id=17, zones=[zone],
        )


def test_non_restricted_zone_does_not_generate_intrusion_candidate():
    observation_zone = Zone("ZONE_OBS", "Observation", POLYGON, "OBSERVATION", "LOW")
    candidates, relations = ZoneEngine().evaluate_person(
        video_id="VID_1", timestamp_sec=1.0, frame_index=30,
        bbox_xyxy=(400, 200, 600, 600), frame_width=1000, frame_height=1000,
        track_id=17, zones=[observation_zone],
    )
    assert relations["ZONE_OBS"] == "INSIDE"
    assert candidates == []


def test_overlapping_restricted_zones_produce_zone_specific_candidates():
    zones = [
        Zone("ZONE_A", "Restricted A", POLYGON),
        Zone("ZONE_B", "Restricted B", POLYGON),
    ]
    candidates, _ = ZoneEngine().evaluate_person(
        video_id="VID_1", timestamp_sec=1.0, frame_index=30,
        bbox_xyxy=(400, 200, 600, 600), frame_width=1000, frame_height=1000,
        track_id=17, zones=zones,
    )
    assert {item.zone_id for item in candidates} == {"ZONE_A", "ZONE_B"}


def test_proximity_engine_ignores_non_machinery_zones():
    ordinary = Zone("ZONE_A", "Restricted", POLYGON, "RESTRICTED", "HIGH")
    candidates = ProximityEngine().evaluate_worker(
        video_id="VID_1", timestamp_sec=1.0, frame_index=30,
        track_id=17, bbox_xyxy=(400, 200, 600, 600),
        frame_width=1000, frame_height=1000, danger_zones=[ordinary],
    )
    assert candidates == []


def test_proximity_boundary_contact_does_not_generate_candidate():
    danger = Zone("MACHINE_CRANE_01", "Crane danger", POLYGON, "MACHINERY_DANGER", "HIGH")
    # Footpoint x=0.2, exactly on the polygon's left boundary.
    candidates = ProximityEngine().evaluate_worker(
        video_id="VID_1", timestamp_sec=1.0, frame_index=30,
        track_id=17, bbox_xyxy=(100, 100, 300, 500),
        frame_width=1000, frame_height=1000, danger_zones=[danger],
    )
    assert candidates == []


# ---------------------------------------------------------------------------
# Score and recurring-risk safeguards
# ---------------------------------------------------------------------------


def test_score_deduplicates_repeated_incident_id():
    incident = make_incident("INC-1")
    result = SafetyScoreEngine().calculate(
        [incident, dict(incident)], coverage_verified=True
    )
    assert result.incident_count == 1


def test_score_ignores_non_confirmed_events():
    candidate = make_incident("CAND-1", status="CANDIDATE")
    result = SafetyScoreEngine().calculate([candidate], coverage_verified=True)
    assert result.incident_count == 0
    assert result.score == 100.0


def test_score_respects_video_scope_and_time_window():
    incidents = [
        make_incident("INC-1", video_id="VID_1", t=5.0),
        make_incident("INC-2", video_id="VID_1", t=15.0),
        make_incident("INC-3", video_id="VID_2", t=5.0),
    ]
    result = SafetyScoreEngine().calculate(
        incidents,
        assessment_scope="video",
        scope_id="VID_1",
        window_start_sec=0.0,
        window_end_sec=10.0,
        coverage_verified=True,
    )
    assert result.incident_count == 1


def test_score_never_falls_below_zero():
    event_types = (
        "NO_VEST",
        "RESTRICTED_ZONE_INTRUSION",
        "UNSAFE_PROXIMITY",
        "FALL_LIKE_EVENT",
    )
    incidents = [
        make_incident(f"INC-{event_type}-{index}", event_type=event_type, severity="CRITICAL")
        for event_type in event_types
        for index in range(100)
    ]
    result = SafetyScoreEngine().calculate(incidents, coverage_verified=True)
    assert result.score == 0.0
    assert 0.0 <= result.score <= 100.0


def test_risk_assessment_respects_time_window():
    incidents = [
        make_incident("INC-1", zone_id="ZONE_A", t=5.0),
        make_incident("INC-2", zone_id="ZONE_A", t=15.0),
        make_incident("INC-3", zone_id="ZONE_B", t=5.0),
    ]
    results = RecurringRiskEngine().assess(
        incidents, window_start_sec=0.0, window_end_sec=10.0,
        coverage_verified=True,
    )
    assert len(results) == 2
    assert {item.zone_id for item in results} == {"ZONE_A", "ZONE_B"}
    assert all(item.incident_count == 1 for item in results)


# ---------------------------------------------------------------------------
# Pipeline lifecycle
# ---------------------------------------------------------------------------


def test_pipeline_rejects_switching_video_without_reset():
    pipeline = SafetyIntelligencePipeline()
    pipeline.process_frame(
        video_id="VID_1", timestamp_sec=0.0, frame_index=0,
        frame_width=1000, frame_height=1000,
        person_detections=[], zones=[],
    )
    with pytest.raises(ValueError, match="each video"):
        pipeline.process_frame(
            video_id="VID_2", timestamp_sec=0.0, frame_index=0,
            frame_width=1000, frame_height=1000,
            person_detections=[], zones=[],
        )


def test_pipeline_reset_allows_processing_a_new_video():
    pipeline = SafetyIntelligencePipeline()
    pipeline.process_frame(
        video_id="VID_1", timestamp_sec=0.0, frame_index=0,
        frame_width=1000, frame_height=1000,
        person_detections=[], zones=[],
    )
    pipeline.reset()
    pipeline.process_frame(
        video_id="VID_2", timestamp_sec=0.0, frame_index=0,
        frame_width=1000, frame_height=1000,
        person_detections=[], zones=[],
    )
    result = pipeline.finalize(final_timestamp_sec=0.0, coverage_verified=False)
    assert result["video_id"] == "VID_2"
    assert result["safety_score"]["status"] == "INSUFFICIENT_COVERAGE"
