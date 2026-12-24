import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import ReportHistoryTable from '../components/reports/ReportHistoryTable.jsx'

function makeReport(overrides = {}) {
  return {
    id: 'rep-1',
    title: 'Weekly Summary',
    report_type: 'SAFETY_SUMMARY',
    scope_label: 'All sites',
    created_at: '2026-12-20T10:00:00Z',
    status: 'COMPLETED',
    download_url: 'https://example.com/report.pdf',
    ...overrides,
  }
}

describe('ReportHistoryTable download URL security', () => {
  it('renders HTTPS and HTTP completed links with safe rel attributes', () => {
    render(
      <ReportHistoryTable
        reports={[
          makeReport({ id: 'r-https', download_url: 'https://cdn.example.com/a.pdf' }),
          makeReport({ id: 'r-http', download_url: 'http://127.0.0.1:8000/reports/b.pdf' }),
        ]}
        status="ready"
      />,
    )

    const links = screen.getAllByRole('link', { name: 'Download' })
    expect(links).toHaveLength(2)
    expect(links[0]).toHaveAttribute('href', 'https://cdn.example.com/a.pdf')
    expect(links[0]).toHaveAttribute('rel', 'noopener noreferrer')
    expect(links[1]).toHaveAttribute('href', 'http://127.0.0.1:8000/reports/b.pdf')
    expect(links[1]).toHaveAttribute('rel', 'noopener noreferrer')
  })

  it('allows safe same-origin relative URLs without external rel', () => {
    render(
      <ReportHistoryTable
        reports={[makeReport({ download_url: '/api/v1/reports/rep-1/download' })]}
        status="ready"
      />,
    )

    const link = screen.getByRole('link', { name: 'Download' })
    expect(link).toHaveAttribute('href', '/api/v1/reports/rep-1/download')
    expect(link).not.toHaveAttribute('rel')
  })

  it('rejects protocol-relative, javascript, data, and malformed URLs', () => {
    render(
      <ReportHistoryTable
        reports={[
          makeReport({ id: 'r1', download_url: '//evil.example/file.pdf' }),
          makeReport({ id: 'r2', download_url: 'javascript:alert(1)' }),
          makeReport({ id: 'r3', download_url: 'data:text/html,<script>alert(1)</script>' }),
          makeReport({ id: 'r4', download_url: 'not a valid url' }),
        ]}
        status="ready"
      />,
    )

    expect(screen.queryByRole('link', { name: 'Download' })).not.toBeInTheDocument()
    expect(screen.getAllByText('Unavailable')).toHaveLength(4)
  })

  it('hides download link for incomplete reports even with a valid URL', () => {
    render(
      <ReportHistoryTable
        reports={[
          makeReport({ id: 'r-q', status: 'QUEUED' }),
          makeReport({ id: 'r-f', status: 'FAILED' }),
        ]}
        status="ready"
      />,
    )

    expect(screen.queryByRole('link', { name: 'Download' })).not.toBeInTheDocument()
    expect(screen.getAllByText('Unavailable')).toHaveLength(2)
  })
})
