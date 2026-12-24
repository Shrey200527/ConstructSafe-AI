"""Load and validate site-specific safety zones from JSON."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .schemas import Zone


SUPPORTED_ZONE_TYPES = {"RESTRICTED", "MACHINERY_DANGER"}
SUPPORTED_CRITICALITIES = {"LOW", "MEDIUM", "HIGH", "CRITICAL"}


def zones_from_dict(config: dict[str, Any]) -> list[Zone]:
    """Convert a validated site-zone configuration dictionary into Zone objects."""
    if not isinstance(config, dict):
        raise ValueError("Zone configuration must be a JSON object")

    if config.get("schema_version") != "1.0":
        raise ValueError("Unsupported or missing zone configuration schema_version")

    site_id = config.get("site_id")
    if not isinstance(site_id, str) or not site_id.strip():
        raise ValueError("site_id must be a non-empty string")

    raw_zones = config.get("zones")
    if not isinstance(raw_zones, list) or not raw_zones:
        raise ValueError("zones must be a non-empty list")

    zones: list[Zone] = []
    seen_ids: set[str] = set()

    for index, item in enumerate(raw_zones):
        prefix = f"zones[{index}]"

        if not isinstance(item, dict):
            raise ValueError(f"{prefix} must be an object")

        zone_id = item.get("zone_id")
        name = item.get("name")
        zone_type = item.get("zone_type")
        criticality = item.get("criticality", "MEDIUM")
        polygon = item.get("polygon")

        if not isinstance(zone_id, str) or not zone_id.strip():
            raise ValueError(f"{prefix}.zone_id must be a non-empty string")

        if zone_id in seen_ids:
            raise ValueError(f"Duplicate zone_id: {zone_id}")
        seen_ids.add(zone_id)

        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"{prefix}.name must be a non-empty string")

        if not isinstance(zone_type, str):
            raise ValueError(f"{prefix}.zone_type must be a string")

        zone_type = zone_type.upper()
        if zone_type not in SUPPORTED_ZONE_TYPES:
            raise ValueError(
                f"{prefix}.zone_type must be one of "
                f"{sorted(SUPPORTED_ZONE_TYPES)}"
            )

        if not isinstance(criticality, str):
            raise ValueError(f"{prefix}.criticality must be a string")

        criticality = criticality.upper()
        if criticality not in SUPPORTED_CRITICALITIES:
            raise ValueError(
                f"{prefix}.criticality must be one of "
                f"{sorted(SUPPORTED_CRITICALITIES)}"
            )

        if not isinstance(polygon, list):
            raise ValueError(f"{prefix}.polygon must be a list of coordinate pairs")

        for point_index, point in enumerate(polygon):
            if not isinstance(point, list) or len(point) != 2:
                raise ValueError(
                    f"{prefix}.polygon[{point_index}] must contain exactly [x, y]"
                )
            if any(
                isinstance(value, bool) or not isinstance(value, (int, float))
                for value in point
            ):
                raise ValueError(
                    f"{prefix}.polygon[{point_index}] coordinates must be numbers"
                )

        try:
            zone = Zone(
                zone_id=zone_id,
                name=name,
                polygon=tuple(tuple(point) for point in polygon),
                zone_type=zone_type,
                criticality=criticality,
            )
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid {prefix}: {exc}") from exc

        zones.append(zone)

    return zones


def load_zones(path: str | Path) -> list[Zone]:
    """Read a JSON zone configuration file and return validated Zone objects."""
    config_path = Path(path)

    try:
        with config_path.open("r", encoding="utf-8") as file:
            config = json.load(file)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Invalid JSON in zone configuration '{config_path}': {exc}"
        ) from exc

    return zones_from_dict(config)
