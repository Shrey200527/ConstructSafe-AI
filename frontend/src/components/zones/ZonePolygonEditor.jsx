import { useId, useRef, useState } from 'react'
import Icon from '../layout/Icon.jsx'
import {
  formatCoord,
  hasDuplicateVertex,
  isValidNormalizedPair,
  MIN_VERTICES_TO_CLOSE,
  normalizeCoordinatePair,
  validatePolygonForClosure,
} from './polygonValidation.js'

const VIEWBOX_WIDTH = 1000
const VIEWBOX_HEIGHT = 600

const GRID_X_STEPS = [0.2, 0.4, 0.6, 0.8]
const GRID_Y_STEPS = [0.25, 0.5, 0.75]

function pointerToNormalized(svgElement, clientX, clientY) {
  if (!svgElement || !Number.isFinite(clientX) || !Number.isFinite(clientY)) {
    return null
  }

  let svgX
  let svgY

  const ctm = typeof svgElement.getScreenCTM === 'function' ? svgElement.getScreenCTM() : null
  if (ctm && typeof svgElement.createSVGPoint === 'function') {
    const point = svgElement.createSVGPoint()
    point.x = clientX
    point.y = clientY
    const transformed = point.matrixTransform(ctm.inverse())
    svgX = transformed.x
    svgY = transformed.y
  } else {
    const rect = svgElement.getBoundingClientRect()
    if (!rect.width || !rect.height) {
      return null
    }
    svgX = ((clientX - rect.left) / rect.width) * VIEWBOX_WIDTH
    svgY = ((clientY - rect.top) / rect.height) * VIEWBOX_HEIGHT
  }

  if (!Number.isFinite(svgX) || !Number.isFinite(svgY)) {
    return null
  }

  return normalizeCoordinatePair(svgX / VIEWBOX_WIDTH, svgY / VIEWBOX_HEIGHT)
}

function getVertexLabelProps(cx, cy) {
  const flipLeft = cx > VIEWBOX_WIDTH - 48
  const placeBelow = cy < 32
  return {
    x: flipLeft ? cx - 12 : cx + 11,
    y: placeBelow ? cy + 22 : cy - 10,
    textAnchor: flipLeft ? 'end' : 'start',
  }
}

/**
 * Reusable normalized [0, 1] polygon editor.
 *
 * `initialVertices` and `initialClosed` are read only on initial mount when
 * running uncontrolled. To reset an uncontrolled instance from a parent, pass
 * a new React `key` or switch to controlled `vertices` / `isClosed` props.
 */
function ZonePolygonEditor({
  vertices: controlledVertices,
  onChange,
  isClosed: controlledIsClosed,
  onClosedChange,
  initialVertices = [],
  initialClosed = false,
  disabled = false,
}) {
  const headingId = useId()
  const instructionsId = useId()
  const xInputId = useId()
  const yInputId = useId()
  const inputErrorId = useId()

  const svgRef = useRef(null)
  const [internalVertices, setInternalVertices] = useState(
    () => initialVertices.filter(isValidNormalizedPair),
  )
  const [internalClosed, setInternalClosed] = useState(() => {
    if (!initialClosed) {
      return false
    }
    const sanitized = initialVertices.filter(isValidNormalizedPair)
    return validatePolygonForClosure(sanitized).valid
  })
  const [manualX, setManualX] = useState('')
  const [manualY, setManualY] = useState('')
  const [validationError, setValidationError] = useState('')
  const [announcement, setAnnouncement] = useState('')

  const isVerticesControlled = Array.isArray(controlledVertices)
  const isClosedControlled = typeof controlledIsClosed === 'boolean'

  const vertices = isVerticesControlled ? controlledVertices : internalVertices
  const isClosed = isClosedControlled ? controlledIsClosed : internalClosed

  const controlledClosedInvalidError = isClosed
    ? validatePolygonForClosure(vertices).error
    : null
  const activeError = validationError || controlledClosedInvalidError || ''

  function commitVertices(nextVertices) {
    if (!isVerticesControlled) {
      setInternalVertices(nextVertices)
    }
    onChange?.(nextVertices)
  }

  function commitClosed(nextClosed) {
    if (!isClosedControlled) {
      setInternalClosed(nextClosed)
    }
    onClosedChange?.(nextClosed)
  }

  function reportError(message) {
    setValidationError(message)
    setAnnouncement(message)
  }

  function addVertex(pair) {
    if (disabled || isClosed) {
      return false
    }
    if (!isValidNormalizedPair(pair)) {
      reportError('Coordinates must be finite numbers between 0 and 1.')
      return false
    }
    if (hasDuplicateVertex(vertices, pair)) {
      reportError('This vertex duplicates an existing point. Choose a distinct coordinate.')
      return false
    }
    const nextVertices = [...vertices, pair]
    setValidationError('')
    commitVertices(nextVertices)
    setAnnouncement(
      `Added vertex ${nextVertices.length} at [${formatCoord(pair[0])}, ${formatCoord(pair[1])}].`,
    )
    return true
  }

  function handleSurfaceClick(event) {
    if (disabled || isClosed) {
      return
    }
    const pair = pointerToNormalized(svgRef.current, event.clientX, event.clientY)
    if (!pair) {
      reportError('Click inside the drawing surface to add a normalized vertex.')
      return
    }
    addVertex(pair)
  }

  function handleManualSubmit(event) {
    event.preventDefault()
    if (disabled || isClosed) {
      return
    }
    const trimmedX = manualX.trim()
    const trimmedY = manualY.trim()
    if (trimmedX === '' || trimmedY === '') {
      reportError('Enter both X and Y coordinates between 0 and 1.')
      return
    }
    const normalized = normalizeCoordinatePair(Number(trimmedX), Number(trimmedY))
    if (!normalized) {
      reportError('Coordinates must be finite numbers between 0 and 1.')
      return
    }
    if (addVertex(normalized)) {
      setManualX('')
      setManualY('')
    }
  }

  function handleUndo() {
    if (disabled || isClosed || vertices.length === 0) {
      return
    }
    const nextVertices = vertices.slice(0, -1)
    setValidationError('')
    commitVertices(nextVertices)
    setAnnouncement(`Removed last vertex. ${nextVertices.length} remaining.`)
  }

  function handleClear() {
    if (disabled || (vertices.length === 0 && !isClosed)) {
      return
    }
    setValidationError('')
    commitVertices([])
    commitClosed(false)
    setAnnouncement('Polygon cleared.')
  }

  function handleClose() {
    if (disabled || isClosed) {
      return
    }
    const result = validatePolygonForClosure(vertices)
    if (!result.valid) {
      reportError(result.error)
      return
    }
    setValidationError('')
    commitClosed(true)
    setAnnouncement(`Polygon closed with ${vertices.length} vertices.`)
  }

  function handleReopen() {
    if (disabled || !isClosed) {
      return
    }
    setValidationError('')
    commitClosed(false)
    setAnnouncement('Polygon reopened for editing.')
  }

  const validVertices = vertices.filter(isValidNormalizedPair)
  const svgPoints = validVertices
    .map(([x, y]) => `${(x * VIEWBOX_WIDTH).toFixed(1)},${(y * VIEWBOX_HEIGHT).toFixed(1)}`)
    .join(' ')
  const canClose = !disabled && !isClosed && vertices.length >= MIN_VERTICES_TO_CLOSE
  const canUndo = !disabled && !isClosed && vertices.length > 0
  const canClear = !disabled && (vertices.length > 0 || isClosed)

  return (
    <section
      aria-labelledby={headingId}
      className="panel zone-polygon-editor"
    >
      <div className="panel-heading">
        <div>
          <span className="section-kicker">NORMALIZED BOUNDARY</span>
          <h2 id={headingId}>Polygon editor</h2>
          <p className="panel-description" id={instructionsId}>
            Click the drawing surface or enter coordinates below to add normalized [x, y]
            vertices between 0 and 1. Add at least {MIN_VERTICES_TO_CLOSE} non-collinear,
            non-intersecting vertices to close the polygon.
          </p>
        </div>
        <span className={`demo-chip${isClosed ? '' : ' demo-chip-loading'}`}>
          {isClosed ? 'CLOSED' : 'EDITING'}
        </span>
      </div>

      <div className="zone-polygon-controls" role="toolbar" aria-label="Polygon editing controls">
        <button
          className="incident-filter-button"
          disabled={!canUndo}
          onClick={handleUndo}
          type="button"
        >
          Undo last vertex
        </button>
        <button
          className="incident-filter-button"
          disabled={!canClear}
          onClick={handleClear}
          type="button"
        >
          Clear polygon
        </button>
        {isClosed ? (
          <button
            className="incident-filter-button zone-polygon-primary-btn"
            disabled={disabled}
            onClick={handleReopen}
            type="button"
          >
            Reopen polygon
          </button>
        ) : (
          <button
            className="incident-filter-button zone-polygon-primary-btn"
            disabled={!canClose}
            onClick={handleClose}
            type="button"
          >
            Close polygon
          </button>
        )}
      </div>

      <div className="zone-polygon-layout">
        <div className="zone-polygon-stage">
          <svg
            aria-describedby={instructionsId}
            aria-label={isClosed
              ? `Closed polygon with ${vertices.length} vertices`
              : `Polygon drawing surface with ${vertices.length} vertices. Click to add a vertex.`}
            className={`zone-polygon-svg${isClosed || disabled ? ' is-locked' : ''}`}
            onClick={handleSurfaceClick}
            preserveAspectRatio="xMidYMid meet"
            ref={svgRef}
            role="img"
            viewBox={`0 0 ${VIEWBOX_WIDTH} ${VIEWBOX_HEIGHT}`}
          >
            <rect
              className="zone-polygon-bg"
              height={VIEWBOX_HEIGHT}
              width={VIEWBOX_WIDTH}
              x="0"
              y="0"
            />
            {GRID_X_STEPS.map((step) => (
              <line
                className="zone-polygon-grid"
                key={`x-${step}`}
                x1={step * VIEWBOX_WIDTH}
                x2={step * VIEWBOX_WIDTH}
                y1="0"
                y2={VIEWBOX_HEIGHT}
              />
            ))}
            {GRID_Y_STEPS.map((step) => (
              <line
                className="zone-polygon-grid"
                key={`y-${step}`}
                x1="0"
                x2={VIEWBOX_WIDTH}
                y1={step * VIEWBOX_HEIGHT}
                y2={step * VIEWBOX_HEIGHT}
              />
            ))}

            {validVertices.length >= MIN_VERTICES_TO_CLOSE && (
              <polygon
                className={`zone-polygon-fill${isClosed ? ' is-closed' : ''}`}
                points={svgPoints}
              />
            )}

            {!isClosed && validVertices.length >= 2 && (
              <polyline className="zone-polygon-edge" points={svgPoints} />
            )}

            {isClosed && validVertices.length >= MIN_VERTICES_TO_CLOSE && (
              <polygon className="zone-polygon-edge is-closed" points={svgPoints} />
            )}

            {validVertices.map(([x, y], index) => {
              const cx = x * VIEWBOX_WIDTH
              const cy = y * VIEWBOX_HEIGHT
              const labelProps = getVertexLabelProps(cx, cy)
              return (
                <g key={`${index}-${x}-${y}`}>
                  <circle className="zone-polygon-vertex" cx={cx} cy={cy} r="7" />
                  <text className="zone-polygon-vertex-label" {...labelProps}>
                    {index + 1}
                  </text>
                </g>
              )
            })}
          </svg>

          <p className="zone-polygon-caption">
            {isClosed
              ? 'Polygon is closed. Reopen it to add or undo vertices.'
              : 'Origin [0, 0] is top-left · [1, 1] is bottom-right.'}
          </p>
        </div>

        <div className="zone-polygon-sidebar">
          <div className="zone-polygon-manual-form">
            <h3>Add vertex by coordinate</h3>
            <div className="zone-polygon-input-row">
              <label className="incident-filter-field" htmlFor={xInputId}>
                <span>X (0–1)</span>
                <input
                  aria-describedby={activeError ? inputErrorId : undefined}
                  aria-invalid={activeError ? true : undefined}
                  disabled={disabled || isClosed}
                  id={xInputId}
                  max="1"
                  min="0"
                  onChange={(event) => {
                    setManualX(event.target.value)
                    if (validationError) {
                      setValidationError('')
                    }
                  }}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter') {
                      event.preventDefault()
                      handleManualSubmit(event)
                    }
                  }}
                  placeholder="0.25"
                  step="any"
                  type="number"
                  value={manualX}
                />
              </label>
              <label className="incident-filter-field" htmlFor={yInputId}>
                <span>Y (0–1)</span>
                <input
                  aria-describedby={activeError ? inputErrorId : undefined}
                  aria-invalid={activeError ? true : undefined}
                  disabled={disabled || isClosed}
                  id={yInputId}
                  max="1"
                  min="0"
                  onChange={(event) => {
                    setManualY(event.target.value)
                    if (validationError) {
                      setValidationError('')
                    }
                  }}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter') {
                      event.preventDefault()
                      handleManualSubmit(event)
                    }
                  }}
                  placeholder="0.50"
                  step="any"
                  type="number"
                  value={manualY}
                />
              </label>
            </div>
            <button
              className="incident-filter-button"
              disabled={disabled || isClosed}
              onClick={handleManualSubmit}
              type="button"
            >
              Add vertex
            </button>
          </div>

          {activeError && (
            <p className="video-validation-error" id={inputErrorId} role="alert">
              <Icon name="warning" size={16} />
              <span>{activeError}</span>
            </p>
          )}

          <div className="zone-polygon-coords">
            <div className="zone-polygon-coords-heading">
              <h3>Normalized coordinates</h3>
              <span>{vertices.length} {vertices.length === 1 ? 'vertex' : 'vertices'}</span>
            </div>
            {vertices.length === 0 ? (
              <p className="zone-polygon-coords-empty">No vertices added yet.</p>
            ) : (
              <ol className="zone-polygon-coords-list">
                {vertices.map(([x, y], index) => (
                  <li key={`${index}-${x}-${y}`}>
                    <span>{index + 1}</span>
                    <code>
                      [{Number.isFinite(x) ? formatCoord(x) : 'invalid'},{' '}
                      {Number.isFinite(y) ? formatCoord(y) : 'invalid'}]
                    </code>
                  </li>
                ))}
              </ol>
            )}
          </div>
        </div>
      </div>

      <p className="zone-polygon-status" role="status" aria-live="polite">
        {announcement || (
          isClosed
            ? `Polygon closed with ${vertices.length} vertices.`
            : `${vertices.length} ${vertices.length === 1 ? 'vertex' : 'vertices'} placed.`
        )}
      </p>
    </section>
  )
}

export default ZonePolygonEditor
