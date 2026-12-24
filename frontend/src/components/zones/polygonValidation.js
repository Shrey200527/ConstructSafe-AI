export const MIN_VERTICES_TO_CLOSE = 3
export const COORDINATE_PRECISION = 4

// Tolerance for insignificant floating-point overshoot from SVG matrix transforms.
const BOUNDARY_EPSILON = 1e-6
// Tolerance for detecting duplicate normalized vertices.
const VERTEX_EPSILON = 1e-6
// Minimum absolute shoelace area required to accept a closed polygon.
const MIN_POLYGON_AREA = 1e-6
// Tolerance for 2D orientation / collinearity checks.
const ORIENT_EPSILON = 1e-12

export function formatCoord(value) {
  return value.toFixed(COORDINATE_PRECISION)
}

export function roundNormalized(value) {
  return Number(value.toFixed(COORDINATE_PRECISION))
}

export function normalizeCoordinatePair(rawX, rawY) {
  if (!Number.isFinite(rawX) || !Number.isFinite(rawY)) {
    return null
  }
  if (
    rawX < -BOUNDARY_EPSILON
    || rawX > 1 + BOUNDARY_EPSILON
    || rawY < -BOUNDARY_EPSILON
    || rawY > 1 + BOUNDARY_EPSILON
  ) {
    return null
  }
  const clampedX = Math.min(1, Math.max(0, rawX))
  const clampedY = Math.min(1, Math.max(0, rawY))
  return [roundNormalized(clampedX), roundNormalized(clampedY)]
}

export function isValidNormalizedPair(pair) {
  return (
    Array.isArray(pair)
    && pair.length === 2
    && Number.isFinite(pair[0])
    && Number.isFinite(pair[1])
    && pair[0] >= 0
    && pair[0] <= 1
    && pair[1] >= 0
    && pair[1] <= 1
  )
}

function areVerticesEqual(a, b) {
  return (
    Math.abs(a[0] - b[0]) <= VERTEX_EPSILON
    && Math.abs(a[1] - b[1]) <= VERTEX_EPSILON
  )
}

export function hasDuplicateVertex(vertices, candidate) {
  return vertices.some((existing) => areVerticesEqual(existing, candidate))
}

function hasAnyDuplicateVertices(vertices) {
  for (let i = 0; i < vertices.length; i += 1) {
    for (let j = i + 1; j < vertices.length; j += 1) {
      if (areVerticesEqual(vertices[i], vertices[j])) {
        return true
      }
    }
  }
  return false
}

export function computePolygonArea(vertices) {
  if (vertices.length < MIN_VERTICES_TO_CLOSE) {
    return 0
  }
  let sum = 0
  for (let i = 0; i < vertices.length; i += 1) {
    const [x1, y1] = vertices[i]
    const [x2, y2] = vertices[(i + 1) % vertices.length]
    sum += x1 * y2 - x2 * y1
  }
  return Math.abs(sum) / 2
}

function crossProduct(p, q, r) {
  return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
}

function orientation(p, q, r) {
  const value = crossProduct(p, q, r)
  if (Math.abs(value) <= ORIENT_EPSILON) {
    return 0
  }
  return value > 0 ? 1 : 2
}

function isPointOnSegment(p, q, r) {
  return (
    q[0] <= Math.max(p[0], r[0]) + VERTEX_EPSILON
    && q[0] >= Math.min(p[0], r[0]) - VERTEX_EPSILON
    && q[1] <= Math.max(p[1], r[1]) + VERTEX_EPSILON
    && q[1] >= Math.min(p[1], r[1]) - VERTEX_EPSILON
  )
}

function segmentsIntersect(a1, a2, b1, b2) {
  const o1 = orientation(a1, a2, b1)
  const o2 = orientation(a1, a2, b2)
  const o3 = orientation(b1, b2, a1)
  const o4 = orientation(b1, b2, a2)

  if (o1 !== o2 && o3 !== o4) {
    return true
  }
  if (o1 === 0 && isPointOnSegment(a1, b1, a2)) {
    return true
  }
  if (o2 === 0 && isPointOnSegment(a1, b2, a2)) {
    return true
  }
  if (o3 === 0 && isPointOnSegment(b1, a1, b2)) {
    return true
  }
  if (o4 === 0 && isPointOnSegment(b1, a2, b2)) {
    return true
  }
  return false
}

export function hasSelfIntersection(vertices) {
  const count = vertices.length
  if (count < 4) {
    return false
  }
  for (let i = 0; i < count; i += 1) {
    const a1 = vertices[i]
    const a2 = vertices[(i + 1) % count]
    for (let j = i + 1; j < count; j += 1) {
      if (j === i + 1 || (i === 0 && j === count - 1)) {
        continue
      }
      const b1 = vertices[j]
      const b2 = vertices[(j + 1) % count]
      if (segmentsIntersect(a1, a2, b1, b2)) {
        return true
      }
    }
  }
  return false
}

export function validatePolygonForClosure(vertices) {
  if (!Array.isArray(vertices) || vertices.length < MIN_VERTICES_TO_CLOSE) {
    return {
      valid: false,
      error: `Add at least ${MIN_VERTICES_TO_CLOSE} vertices before closing the polygon.`,
    }
  }
  if (!vertices.every(isValidNormalizedPair)) {
    return {
      valid: false,
      error: 'All polygon vertices must be finite coordinates between 0 and 1.',
    }
  }
  if (hasAnyDuplicateVertices(vertices)) {
    return {
      valid: false,
      error: 'Polygon contains duplicate vertices. Remove duplicates before closing.',
    }
  }
  if (computePolygonArea(vertices) <= MIN_POLYGON_AREA) {
    return {
      valid: false,
      error: 'Polygon has zero or negligible area. Place vertices that are not collinear.',
    }
  }
  if (hasSelfIntersection(vertices)) {
    return {
      valid: false,
      error: 'Polygon edges must not intersect. Adjust vertices before closing.',
    }
  }
  return { valid: true, error: null }
}
