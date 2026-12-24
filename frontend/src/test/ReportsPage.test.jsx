import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import ReportsPage from '../pages/ReportsPage.jsx'

describe('ReportsPage', () => {
  it('renders unavailable state with disabled generation controls and empty history', () => {
    render(<ReportsPage />)

    expect(screen.getByRole('heading', { name: 'Reports' })).toBeInTheDocument()
    expect(screen.getByText('Awaiting reports API')).toBeInTheDocument()
    expect(screen.getByLabelText('Report type')).toBeDisabled()
    expect(screen.getByLabelText('From date')).toBeDisabled()
    expect(screen.getByLabelText('To date')).toBeDisabled()
    expect(screen.getByRole('button', { name: /Generate Report/i })).toBeDisabled()
    expect(
      screen.getByText(/no historical reports exist yet and no mock entries are shown/i),
    ).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Download' })).not.toBeInTheDocument()
  })

  it('enables download only for completed reports with safe URLs', () => {
    render(
      <ReportsPage
        apiConnected
        reports={[
          {
            id: 'r-ok',
            title: 'Valid Report',
            report_type: 'SAFETY_SUMMARY',
            status: 'COMPLETED',
            download_url: 'https://example.com/safe.pdf',
          },
          {
            id: 'r-bad',
            title: 'Unsafe Report',
            report_type: 'SAFETY_SUMMARY',
            status: 'COMPLETED',
            download_url: 'javascript:alert(1)',
          },
        ]}
        status="ready"
      />,
    )

    const links = screen.getAllByRole('link', { name: 'Download' })
    expect(links).toHaveLength(1)
    expect(links[0]).toHaveAttribute('href', 'https://example.com/safe.pdf')
    expect(links[0]).toHaveAttribute('rel', 'noopener noreferrer')
  })
})
