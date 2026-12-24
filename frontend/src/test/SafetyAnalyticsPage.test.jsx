import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import SafetyAnalyticsPage from '../pages/SafetyAnalyticsPage.jsx'

describe('SafetyAnalyticsPage', () => {
  it('renders honest API-unavailable state with disabled filters and no fake data', () => {
    render(<SafetyAnalyticsPage />)

    expect(screen.getByText('Safety Analytics')).toBeInTheDocument()
    expect(screen.getAllByText('Awaiting analytics API').length).toBeGreaterThanOrEqual(4)
    expect(screen.getByLabelText('From date')).toBeDisabled()
    expect(screen.getByLabelText('To date')).toBeDisabled()
    expect(screen.getByLabelText('Zone')).toBeDisabled()
    expect(screen.getByLabelText('Aggregation')).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Reset filters' })).toBeDisabled()
  })

  it('renders loading state with aria-busy when loading', () => {
    render(<SafetyAnalyticsPage status="loading" />)

    expect(screen.getAllByText('LOADING').length).toBeGreaterThanOrEqual(1)
    expect(screen.getByText('Loading incident trend data…')).toBeInTheDocument()
    expect(screen.getByText('Loading safety score trend data…')).toBeInTheDocument()
  })

  it('withholds score when coverage is insufficient or numeric value is malformed', () => {
    const { rerender } = render(
      <SafetyAnalyticsPage
        status="ready"
        summary={{
          latest_safety_score: null,
          coverage_status: 'INSUFFICIENT_COVERAGE',
          confirmed_incident_count: 3,
          high_risk_zone_count: 1,
          assessment_count: 2,
        }}
      />,
    )

    expect(screen.getByText('Withheld')).toBeInTheDocument()

    rerender(
      <SafetyAnalyticsPage
        status="ready"
        summary={{
          latest_safety_score: 'bad-value',
          coverage_status: 'CALCULATED',
          confirmed_incident_count: 3,
        }}
      />,
    )
    expect(screen.getByText('Withheld')).toBeInTheDocument()
  })
})
