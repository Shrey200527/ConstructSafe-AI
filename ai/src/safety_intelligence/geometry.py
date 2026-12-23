"""Validated, dependency-light geometry utilities."""

from __future__ import annotations

import math
from collections.abc import Sequence

Point = tuple[float, float]
Polygon = Sequence[Point]


def bbox_footpoint_normalized(
    bbox_xyxy: Sequence[float], frame_width: int, frame_height: int
) -> Point:
    """Return the bottom-centre reference point normalized to [0, 1]."""
    if len(bbox_xyxy) != 4:
        raise ValueError("bbox_xyxy must contain x1, y1, x2, y2")
    if frame_width <= 0 or frame_height <= 0:
        raise ValueError("frame dimensions must be positive")
    x1, y1, x2, y2 = map(float, bbox_xyxy)
    if not all(map(math.isfinite, (x1, y1, x2, y2))):
        raise ValueError("Bounding-box coordinates must be finite")
    if x2 <= x1 or y2 <= y1:
        raise ValueError("Invalid bounding box: x2/y2 must be greater than x1/y1")
    px = (x1 + x2) / 2.0
    py = y2
    return (
        min(1.0, max(0.0, px / frame_width)),
        min(1.0, max(0.0, py / frame_height)),
    )


def _point_on_segment(point: Point, start: Point, end: Point, eps: float) -> bool:
    px, py = point
    x1, y1 = start
    x2, y2 = end
    cross = (px - x1) * (y2 - y1) - (py - y1) * (x2 - x1)
    if abs(cross) > eps:
        return False
    dot = (px - x1) * (px - x2) + (py - y1) * (py - y2)
    return dot <= eps


def point_polygon_relation(point: Point, polygon: Polygon, eps: float = 1e-9) -> str:
    """Return INSIDE, OUTSIDE or BOUNDARY using ray casting."""
    if len(polygon) < 3:
        raise ValueError("polygon must contain at least three points")
    if not math.isfinite(eps) or eps <= 0:
        raise ValueError("eps must be a positive finite number")
    if len(point) != 2 or not all(math.isfinite(float(v)) for v in point):
        raise ValueError("point coordinates must be finite")
    normalized_polygon: list[Point] = []
    for vertex in polygon:
        if len(vertex) != 2:
            raise ValueError("polygon vertices must contain x and y")
        x, y = map(float, vertex)
        if not (math.isfinite(x) and math.isfinite(y)):
            raise ValueError("polygon coordinates must be finite")
        normalized_polygon.append((x, y))

    for idx, start in enumerate(normalized_polygon):
        end = normalized_polygon[(idx + 1) % len(normalized_polygon)]
        if _point_on_segment(point, start, end, eps):
            return "BOUNDARY"

    x, y = point
    inside = False
    j = len(normalized_polygon) - 1
    for i in range(len(normalized_polygon)):
        xi, yi = normalized_polygon[i]
        xj, yj = normalized_polygon[j]
        intersects = ((yi > y) != (yj > y)) and (
            x < (xj - xi) * (y - yi) / (yj - yi) + xi
        )
        if intersects:
            inside = not inside
        j = i
    return "INSIDE" if inside else "OUTSIDE"
