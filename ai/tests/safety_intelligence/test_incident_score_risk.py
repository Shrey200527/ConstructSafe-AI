from safety_intelligence.incident_builder import IncidentBuilder
from safety_intelligence.risk_assessment import RecurringRiskEngine
from safety_intelligence.safety_score import SafetyScoreEngine
from safety_intelligence.schemas import TemporallyConfirmedEvent
from safety_intelligence.severity_engine import SeverityEngine


def event(event_type="NO_VEST", zone_id="ZONE_A", severity_context=None, start=1.0):
    factors = {"zone_criticality": severity_context} if severity_context else {}
    return TemporallyConfirmedEvent(
        occurrence_key=f"VID|{event_type}|17|start={start}",
        grouping_key=f"VID|{event_type}|17",
        video_id="VID", event_type=event_type, track_id=17,
        zone_id=zone_id, start_timestamp_sec=start,
        confirmed_timestamp_sec=start + 1.0, duration_sec=1.0,
        observation_count=3, confidence=0.9, evidence_frame_index=30,
        factors=factors,
    )


def test_severity_uses_zone_criticality_to_escalate():
    sev, _reason = SeverityEngine().classify(event("RESTRICTED_ZONE_INTRUSION", severity_context="CRITICAL"))
    assert sev == "CRITICAL"


def test_incident_builder_creates_open_incident_payload():
    incident = IncidentBuilder().build(event())
    payload = incident.to_dict()
    assert payload["incident_id"].startswith("INC-")
    assert payload["event_type"] == "NO_VEST"
    assert payload["status"] == "OPEN"


def test_score_withheld_without_verified_coverage():
    result = SafetyScoreEngine().calculate([], coverage_verified=False)
    assert result.score is None
    assert result.status == "INSUFFICIENT_COVERAGE"


def test_score_uses_confirmed_incidents_and_is_bounded():
    incident = IncidentBuilder().build(event()).to_dict()
    result = SafetyScoreEngine().calculate([incident], coverage_verified=True)
    assert result.score is not None
    assert 0 <= result.score <= 100
    assert result.incident_count == 1
    assert result.component_penalties["ppe_penalty"] > 0


def test_risk_assessment_reports_zone_contributors():
    builder = IncidentBuilder()
    incidents = [
        builder.build(event("NO_VEST", start=1.0)).to_dict(),
        builder.build(event("NO_VEST", start=5.0)).to_dict(),
        builder.build(event("RESTRICTED_ZONE_INTRUSION", start=8.0)).to_dict(),
    ]
    results = RecurringRiskEngine().assess(incidents, coverage_verified=True)
    zone = next(item for item in results if item.zone_id == "ZONE_A")
    assert zone.incident_count == 3
    assert zone.risk_level in {"LOW", "MEDIUM", "HIGH"}
    assert any("Repeated event types" in item for item in zone.contributors)


def test_risk_without_coverage_is_not_labelled_low():
    results = RecurringRiskEngine().assess([], coverage_verified=False)
    assert results[0].risk_level == "INSUFFICIENT_DATA"

def test_unverified_score_preserves_known_confirmed_incident_count():
    incident = IncidentBuilder().build(event()).to_dict()

    result = SafetyScoreEngine().calculate(
        [incident],
        coverage_verified=False,
    )

    assert result.score is None
    assert result.status == "INSUFFICIENT_COVERAGE"
    assert result.incident_count == 1


def test_unverified_risk_preserves_known_confirmed_incident_count():
    incident = IncidentBuilder().build(event()).to_dict()

    results = RecurringRiskEngine().assess(
        [incident],
        coverage_verified=False,
    )

    assert len(results) == 1
    assert results[0].risk_level == "INSUFFICIENT_DATA"
    assert results[0].risk_score is None
    assert results[0].incident_count == 1