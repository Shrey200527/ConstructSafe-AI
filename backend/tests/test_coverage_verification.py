"""Unit tests for independent evidence-based coverage verification."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ai.src.safety_intelligence.real_detection_workflow import evaluate_coverage
from ai.src.safety_intelligence.schemas import Zone


def _sample_zone() -> Zone:
    return Zone(
        zone_id="ZONE_A",
        name="Zone A",
        zone_type="RESTRICTED",
        polygon=((0.1, 0.1), (0.5, 0.1), (0.5, 0.5), (0.1, 0.5)),
        criticality="HIGH",
    )


def test_coverage_insufficient_when_unknown_ppe_no_zones_no_behavior() -> None:
    result = evaluate_coverage(
        frame_count=128,
        ppe_summary={
            "people_observed": 292,
            "helmet_present": 267,
            "helmet_unknown": 25,
            "vest_present": 162,
            "vest_unknown": 130,
        },
        active_zones=(),
        behavior_observations_supplied=False,
        tracking_available=True,
    )
    assert result["coverage_verified"] is False
    assert result["status"] == "INSUFFICIENT_COVERAGE"
    assert set(result["missing_dimensions"]) == {"ppe", "zone", "behavior"}
    assert result["dimensions"]["ppe"]["status"] == "INSUFFICIENT_COVERAGE"
    assert result["dimensions"]["zone"]["status"] == "INSUFFICIENT_COVERAGE"
    assert result["dimensions"]["behavior"]["status"] == "NOT_AVAILABLE"


def test_coverage_dimensions_remain_independent() -> None:
    result = evaluate_coverage(
        frame_count=10,
        ppe_summary={
            "people_observed": 5,
            "helmet_present": 5,
            "helmet_unknown": 0,
            "vest_present": 5,
            "vest_unknown": 0,
        },
        active_zones=(_sample_zone(),),
        behavior_observations_supplied=False,
        tracking_available=True,
    )
    assert result["dimensions"]["ppe"]["verified"] is True
    assert result["dimensions"]["zone"]["verified"] is True
    assert result["dimensions"]["behavior"]["verified"] is False
    assert result["coverage_verified"] is False
    assert result["missing_dimensions"] == ["behavior"]


def test_coverage_verified_only_when_all_dimensions_verified() -> None:
    result = evaluate_coverage(
        frame_count=10,
        ppe_summary={
            "people_observed": 5,
            "helmet_present": 5,
            "helmet_unknown": 0,
            "vest_present": 5,
            "vest_unknown": 0,
        },
        active_zones=(_sample_zone(),),
        behavior_observations_supplied=True,
        tracking_available=True,
    )
    assert result["coverage_verified"] is True
    assert result["status"] == "VERIFIED"
    assert result["missing_dimensions"] == []


def test_coverage_rejects_zero_frames_and_zero_people() -> None:
    result = evaluate_coverage(
        frame_count=0,
        ppe_summary={
            "people_observed": 0,
            "helmet_present": 0,
            "helmet_unknown": 0,
            "vest_present": 0,
            "vest_unknown": 0,
        },
        active_zones=(_sample_zone(),),
        behavior_observations_supplied=True,
        tracking_available=False,
    )
    assert result["coverage_verified"] is False
    assert result["dimensions"]["ppe"]["verified"] is False
    assert result["dimensions"]["zone"]["verified"] is False
    assert result["dimensions"]["behavior"]["verified"] is True
