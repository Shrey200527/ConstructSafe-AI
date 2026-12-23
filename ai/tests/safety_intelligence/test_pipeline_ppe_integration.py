
from safety_intelligence.pipeline import SafetyIntelligencePipeline
from safety_intelligence.temporal_engine import EventThreshold, TemporalConfig


def make_observation(track_id=101, status="ABSENT"):
    return {
        "track_id": track_id,
        "ppe_status": {
            "helmet": status,
            "vest": "UNKNOWN",
        },
        "ppe_evidence": {
            "helmet": {
                "validated_absence": True,
                "confidence": 0.92,
            } if status == "ABSENT" else None,
            "vest": None,
        },
    }


def make_pipeline():
    return SafetyIntelligencePipeline(
        temporal_config=TemporalConfig(
            default_threshold=EventThreshold(
                min_duration_sec=1.0,
                min_observations=3,
                min_confidence=0.5,
            ),
            max_gap_sec=0.75,
            cooldown_sec=2.0,
        )
    )


def process(pipeline, timestamp, frame, observations):
    return pipeline.process_frame(
        video_id="VID_PPE_TEST",
        timestamp_sec=timestamp,
        frame_index=frame,
        frame_width=480,
        frame_height=854,
        person_detections=[],
        zones=[],
        ppe_observations=observations,
    )


def test_pipeline_confirms_sustained_helmet_violation():
    pipeline = make_pipeline()
    incidents = []

    for frame, timestamp in enumerate((0.0, 0.5, 1.0)):
        incidents.extend(
            process(
                pipeline,
                timestamp,
                frame,
                [make_observation()],
            )
        )

    assert len(incidents) == 1
    assert incidents[0]["event_type"] == "NO_HELMET"
    assert incidents[0]["track_id"] == 101
    assert incidents[0]["severity"] == "MEDIUM"
    assert incidents[0]["factors"]["observation_count"] == 3


def test_unknown_ppe_never_creates_incident():
    pipeline = make_pipeline()
    incidents = []

    for frame, timestamp in enumerate((0.0, 0.5, 1.0, 1.5)):
        incidents.extend(
            process(
                pipeline,
                timestamp,
                frame,
                [make_observation(status="UNKNOWN")],
            )
        )

    assert incidents == []


def test_two_workers_create_independent_incidents():
    pipeline = make_pipeline()
    incidents = []

    for frame, timestamp in enumerate((0.0, 0.5, 1.0)):
        incidents.extend(
            process(
                pipeline,
                timestamp,
                frame,
                [
                    make_observation(track_id=101),
                    make_observation(track_id=202),
                ],
            )
        )

    assert len(incidents) == 2
    assert {item["track_id"] for item in incidents} == {101, 202}


def test_incomplete_violation_is_not_confirmed():
    pipeline = make_pipeline()
    incidents = []

    for frame, timestamp in enumerate((0.0, 0.5)):
        incidents.extend(
            process(
                pipeline,
                timestamp,
                frame,
                [make_observation()],
            )
        )

    assert incidents == []


def test_helmet_and_vest_are_independent_incidents():
    pipeline = make_pipeline()
    incidents = []

    for frame, timestamp in enumerate((0.0, 0.5, 1.0)):
        observation = make_observation()
        observation["ppe_status"]["vest"] = "ABSENT"
        observation["ppe_evidence"]["vest"] = {
            "validated_absence": True,
            "confidence": 0.87,
        }

        incidents.extend(
            process(pipeline, timestamp, frame, [observation])
        )

    assert len(incidents) == 2
    assert {item["event_type"] for item in incidents} == {
        "NO_HELMET",
        "NO_VEST",
    }


def test_pipeline_reset_clears_video_state():
    pipeline = make_pipeline()

    process(pipeline, 0.0, 0, [make_observation()])
    pipeline.reset()

    incidents = pipeline.process_frame(
        video_id="VID_NEXT",
        timestamp_sec=0.0,
        frame_index=0,
        frame_width=480,
        frame_height=854,
        person_detections=[],
        zones=[],
        ppe_observations=[make_observation()],
    )

    assert incidents == []
