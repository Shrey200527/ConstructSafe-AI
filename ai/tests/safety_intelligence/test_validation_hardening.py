"""Numeric/configuration validation tests for safety-intelligence components."""

import math
import pytest

from safety_intelligence.geometry import bbox_footpoint_normalized
from safety_intelligence.risk_assessment import RecurringRiskEngine, RiskConfig
from safety_intelligence.safety_score import SafetyScoreEngine, ScoringConfig
from safety_intelligence.schemas import CandidateEvent, Zone
from safety_intelligence.temporal_engine import TemporalEventEngine


def test_degenerate_bounding_box_is_rejected():
    with pytest.raises(ValueError, match="Invalid bounding box"):
        bbox_footpoint_normalized((10, 10, 10, 20), 100, 100)


def test_non_finite_bounding_box_is_rejected():
    with pytest.raises(ValueError, match="finite"):
        bbox_footpoint_normalized((10, 10, math.nan, 20), 100, 100)


def test_zone_rejects_non_finite_polygon_coordinate():
    with pytest.raises(ValueError, match="finite"):
        Zone("Z1", "Bad polygon", ((0.0, 0.0), (1.0, 0.0), (math.inf, 1.0)))


def test_zone_rejects_zero_area_polygon():
    with pytest.raises(ValueError, match="area"):
        Zone("Z1", "Zero area", ((0.1, 0.1), (0.5, 0.5), (0.9, 0.9)))


def test_candidate_rejects_non_finite_timestamp():
    with pytest.raises(ValueError, match="timestamp_sec"):
        CandidateEvent("K", "V", "E", math.nan)


def test_temporal_engine_rejects_out_of_order_frames_globally():
    engine = TemporalEventEngine()
    engine.process_frame(2.0, [])
    with pytest.raises(ValueError, match="non-decreasing"):
        engine.process_frame(1.0, [])


def test_temporal_engine_rejects_video_finalization_before_last_frame():
    engine = TemporalEventEngine()
    engine.process_frame(2.0, [])
    with pytest.raises(ValueError, match="cannot precede"):
        engine.finish(1.5)


def test_score_rejects_reversed_time_window():
    with pytest.raises(ValueError, match="cannot be after"):
        SafetyScoreEngine().calculate(
            [], coverage_verified=True, window_start_sec=10.0, window_end_sec=5.0
        )


def test_risk_rejects_reversed_time_window():
    with pytest.raises(ValueError, match="cannot be after"):
        RecurringRiskEngine().assess(
            [], coverage_verified=True, window_start_sec=10.0, window_end_sec=5.0
        )


def test_score_config_rejects_negative_penalties():
    with pytest.raises(ValueError, match="cannot be negative"):
        ScoringConfig(base_penalties={"NO_VEST": -1.0})


def test_risk_config_rejects_invalid_threshold_order():
    with pytest.raises(ValueError, match="ordered"):
        RiskConfig(low_max_weighted_count=5.0, medium_max_weighted_count=2.0)
