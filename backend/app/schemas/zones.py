"""Pydantic schemas and server-side polygon validation for Zone Configuration APIs."""

from __future__ import annotations

import math
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .common import UTCDatetime

ZoneCriticality = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]

MIN_VERTICES = 3
VERTEX_EPSILON = 1e-6
MIN_POLYGON_AREA = 1e-6
ORIENT_EPSILON = 1e-12


def _are_vertices_equal(a: list[float], b: list[float]) -> bool:
    return (
        abs(a[0] - b[0]) <= VERTEX_EPSILON
        and abs(a[1] - b[1]) <= VERTEX_EPSILON
    )


def _compute_polygon_area(polygon: list[list[float]]) -> float:
    total = 0.0
    count = len(polygon)
    for i in range(count):
        x1, y1 = polygon[i]
        x2, y2 = polygon[(i + 1) % count]
        total += x1 * y2 - x2 * y1
    return abs(total) / 2.0


def _cross(p: list[float], q: list[float], r: list[float]) -> float:
    return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])


def _orientation(p: list[float], q: list[float], r: list[float]) -> int:
    value = _cross(p, q, r)
    if abs(value) <= ORIENT_EPSILON:
        return 0
    return 1 if value > 0 else 2


def _on_segment(p: list[float], q: list[float], r: list[float]) -> bool:
    return (
        min(p[0], r[0]) - VERTEX_EPSILON <= q[0] <= max(p[0], r[0]) + VERTEX_EPSILON
        and min(p[1], r[1]) - VERTEX_EPSILON <= q[1] <= max(p[1], r[1]) + VERTEX_EPSILON
    )


def _segments_intersect(
    a1: list[float],
    a2: list[float],
    b1: list[float],
    b2: list[float],
) -> bool:
    o1 = _orientation(a1, a2, b1)
    o2 = _orientation(a1, a2, b2)
    o3 = _orientation(b1, b2, a1)
    o4 = _orientation(b1, b2, a2)

    if o1 != o2 and o3 != o4:
        return True
    if o1 == 0 and _on_segment(a1, b1, a2):
        return True
    if o2 == 0 and _on_segment(a1, b2, a2):
        return True
    if o3 == 0 and _on_segment(b1, a1, b2):
        return True
    if o4 == 0 and _on_segment(b1, a2, b2):
        return True
    return False


def validate_normalized_polygon(polygon: list[list[float]]) -> list[list[float]]:
    """Validate a normalized [0, 1] polygon matching frontend rules exactly."""
    if len(polygon) < MIN_VERTICES:
        raise ValueError(f"Polygon must contain at least {MIN_VERTICES} vertices.")

    cleaned: list[list[float]] = []
    for pair in polygon:
        if len(pair) != 2:
            raise ValueError("Each polygon vertex must contain exactly two coordinates [x, y].")
        x, y = float(pair[0]), float(pair[1])
        if not math.isfinite(x) or not math.isfinite(y):
            raise ValueError("Polygon coordinates must be finite numbers.")
        if x < 0.0 or x > 1.0 or y < 0.0 or y > 1.0:
            raise ValueError("Polygon coordinates must be normalized within [0, 1].")
        cleaned.append([x, y])

    count = len(cleaned)
    for i in range(count):
        for j in range(i + 1, count):
            if _are_vertices_equal(cleaned[i], cleaned[j]):
                raise ValueError("Polygon must not contain duplicate vertices.")

    if _compute_polygon_area(cleaned) <= MIN_POLYGON_AREA:
        raise ValueError("Polygon must have non-zero area (vertices cannot be collinear).")

    if count >= 4:
        for i in range(count):
            a1 = cleaned[i]
            a2 = cleaned[(i + 1) % count]
            for j in range(i + 1, count):
                if j == i + 1 or (i == 0 and j == count - 1):
                    continue
                b1 = cleaned[j]
                b2 = cleaned[(j + 1) % count]
                if _segments_intersect(a1, a2, b1, b2):
                    raise ValueError("Polygon edges must not intersect.")

    return cleaned


class ZoneCreateRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    zone_id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=150)
    zone_type: str = Field(min_length=1, max_length=64)
    criticality: ZoneCriticality
    polygon: list[list[float]]
    site_name: str | None = Field(default=None, max_length=150)
    is_active: bool = True

    @field_validator("zone_id", "name", "zone_type")
    @classmethod
    def _strip_required(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field cannot be blank.")
        return stripped

    @field_validator("site_name")
    @classmethod
    def _strip_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    @field_validator("polygon")
    @classmethod
    def _validate_polygon(cls, value: list[list[float]]) -> list[list[float]]:
        return validate_normalized_polygon(value)


class ZoneUpdateRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    name: str | None = Field(default=None, min_length=1, max_length=150)
    zone_type: str | None = Field(default=None, min_length=1, max_length=64)
    criticality: ZoneCriticality | None = None
    polygon: list[list[float]] | None = None
    site_name: str | None = Field(default=None, max_length=150)
    is_active: bool | None = None

    @field_validator("name", "zone_type")
    @classmethod
    def _strip_non_empty(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field cannot be blank.")
        return stripped

    @field_validator("site_name")
    @classmethod
    def _strip_site_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    @field_validator("polygon")
    @classmethod
    def _validate_polygon(cls, value: list[list[float]] | None) -> list[list[float]] | None:
        if value is None:
            return None
        return validate_normalized_polygon(value)

    @model_validator(mode="after")
    def _require_at_least_one_field(self) -> ZoneUpdateRequest:
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided for update.")
        return self


class ZoneResponse(BaseModel):
    id: UUID
    zone_id: str
    name: str
    zone_type: str
    criticality: ZoneCriticality
    polygon: list[list[float]]
    site_name: str | None = None
    is_active: bool
    created_at: UTCDatetime
    updated_at: UTCDatetime


class ZoneListResponse(BaseModel):
    items: list[ZoneResponse]
    total: int
    limit: int
    offset: int


class ZoneDeactivateResponse(BaseModel):
    id: UUID
    zone_id: str
    is_active: bool
    deactivated: bool
