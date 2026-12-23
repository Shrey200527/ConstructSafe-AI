"""ConstructSafe AI safety-intelligence components.

This package consumes normalized detections/events from the AI perception layer.
It does not perform object detection, tracking, API routing, database persistence,
or frontend rendering.
"""

from .schemas import CandidateEvent, ConfirmedIncident, Zone
from .pipeline import SafetyIntelligencePipeline

__all__ = [
    "CandidateEvent",
    "ConfirmedIncident",
    "Zone",
    "SafetyIntelligencePipeline",
]
