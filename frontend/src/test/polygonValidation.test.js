import { describe, expect, it } from 'vitest'
import {
  computePolygonArea,
  hasDuplicateVertex,
  hasSelfIntersection,
  normalizeCoordinatePair,
  validatePolygonForClosure,
} from '../components/zones/polygonValidation.js'

describe('polygonValidation', () => {
  it('accepts valid convex and concave polygons', () => {
    expect(validatePolygonForClosure([[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]).valid).toBe(true)
    expect(
      validatePolygonForClosure([[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.5, 0.4], [0.1, 0.9]]).valid,
    ).toBe(true)
  })

  it('rejects duplicate, collinear, zero-area, and self-intersecting polygons', () => {
    expect(hasDuplicateVertex([[0.2, 0.2]], [0.2, 0.2])).toBe(true)
    expect(validatePolygonForClosure([[0.2, 0.2], [0.2, 0.2], [0.2, 0.2]]).valid).toBe(false)
    expect(validatePolygonForClosure([[0.1, 0.5], [0.5, 0.5], [0.9, 0.5]]).valid).toBe(false)
    expect(computePolygonArea([[0.1, 0.1], [0.2, 0.2], [0.3, 0.3]])).toBe(0)

    const bowtie = [[0.1, 0.1], [0.9, 0.9], [0.9, 0.1], [0.1, 0.9]]
    expect(hasSelfIntersection(bowtie)).toBe(true)
    expect(validatePolygonForClosure(bowtie).valid).toBe(false)
  })

  it('normalizes tiny boundary overshoot and rejects out-of-range coordinates', () => {
    expect(normalizeCoordinatePair(-1e-16, 1 + 1e-16)).toEqual([0, 1])
    expect(normalizeCoordinatePair(0, 1)).toEqual([0, 1])
    expect(normalizeCoordinatePair(-0.01, 0.5)).toBeNull()
    expect(normalizeCoordinatePair(0.5, 1.01)).toBeNull()
    expect(normalizeCoordinatePair(Number.NaN, 0.5)).toBeNull()
  })
})
