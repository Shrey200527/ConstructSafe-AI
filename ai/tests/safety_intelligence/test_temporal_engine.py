from safety_intelligence.schemas import CandidateEvent
from safety_intelligence.temporal_engine import (
    EventThreshold, TemporalConfig, TemporalEventEngine,
)


def candidate(t, key="VID_1|NO_VEST|17", frame=0):
    return CandidateEvent(
        event_key=key, video_id="VID_1", event_type="NO_VEST",
        timestamp_sec=t, track_id=17, confidence=0.9,
        evidence_frame_index=frame,
    )


def make_engine():
    return TemporalEventEngine(TemporalConfig(
        default_threshold=EventThreshold(min_duration_sec=1.0, min_observations=3),
        max_gap_sec=0.75,
        cooldown_sec=2.0,
    ))


def test_single_frame_candidate_does_not_confirm():
    engine = make_engine()
    assert engine.process_frame(0.0, [candidate(0.0)]) == []


def test_persistent_candidate_confirms_once():
    engine = make_engine()
    assert engine.process_frame(0.0, [candidate(0.0, frame=0)]) == []
    assert engine.process_frame(0.5, [candidate(0.5, frame=15)]) == []
    confirmed = engine.process_frame(1.0, [candidate(1.0, frame=30)])
    assert len(confirmed) == 1
    assert confirmed[0].duration_sec == 1.0
    assert confirmed[0].observation_count == 3
    assert engine.process_frame(1.5, [candidate(1.5, frame=45)]) == []


def test_duplicate_same_key_in_one_frame_counts_once():
    engine = make_engine()
    duplicate = [candidate(0.0), candidate(0.0)]
    assert engine.process_frame(0.0, duplicate) == []
    assert engine.process_frame(0.5, [candidate(0.5)]) == []
    assert len(engine.process_frame(1.0, [candidate(1.0)])) == 1


def test_gap_ends_event_and_cooldown_suppresses_retrigger():
    engine = make_engine()
    engine.process_frame(0.0, [candidate(0.0)])
    engine.process_frame(0.5, [candidate(0.5)])
    assert len(engine.process_frame(1.0, [candidate(1.0)])) == 1
    # Absence at 2.0 expires the state (last seen 1.0; max gap 0.75).
    engine.process_frame(2.0, [])
    # New candidate inside cooldown is suppressed.
    assert engine.process_frame(2.5, [candidate(2.5)]) == []
    # Cooldown ended at t=3.0; this begins a fresh candidate sequence.
    assert engine.process_frame(3.0, [candidate(3.0)]) == []
    assert engine.process_frame(3.5, [candidate(3.5)]) == []
    assert len(engine.process_frame(4.0, [candidate(4.0)])) == 1


def test_non_monotonic_candidate_timestamp_is_rejected():
    engine = make_engine()
    engine.process_frame(1.0, [candidate(1.0)])
    try:
        engine.process_frame(0.5, [candidate(0.5)])
    except ValueError:
        pass
    else:
        raise AssertionError("Expected timestamp ordering validation")
