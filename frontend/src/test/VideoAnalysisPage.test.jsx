import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import VideoAnalysisPage from '../pages/VideoAnalysisPage.jsx'

describe('VideoAnalysisPage user journeys', () => {
  it('shows backend unavailable banner and calls onRetryConnection', async () => {
    const user = userEvent.setup()
    const onRetryConnection = vi.fn()

    render(
      <VideoAnalysisPage
        backendReachable={false}
        healthChecking={false}
        onRetryConnection={onRetryConnection}
      />,
    )

    expect(screen.getByText('Backend unavailable')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Retry connection' }))
    expect(onRetryConnection).toHaveBeenCalledTimes(1)
  })

  it('transitions from upload to completed job polling with persisted summary', async () => {
    const user = userEvent.setup()
    vi.spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          video_id: 'vid-12345678',
          job_id: 'job-12345678',
          source_filename: 'site.mp4',
          status: 'QUEUED',
        }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          job_id: 'job-12345678',
          status: 'COMPLETED',
          stage: 'DONE',
          progress_pct: 100,
          frames_processed: 120,
          coverage_verified: true,
        }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          video_id: 'vid-12345678',
          summary: {
            confirmed_incident_count: 2,
            safety_score: { score: 88, status: 'CALCULATED' },
            risk_status: 'MEDIUM',
          },
        }),
      })

    const { container } = render(<VideoAnalysisPage backendReachable />)
    const input = container.querySelector('input[type="file"]')
    fireEvent.change(input, {
      target: { files: [new File(['abc'], 'site.mp4', { type: 'video/mp4' })] },
    })
    await user.click(screen.getByRole('button', { name: 'Upload video' }))

    expect(await screen.findByText('Persisted results')).toBeInTheDocument()
    expect(screen.getByText(/Confirmed incidents: 2/i)).toBeInTheDocument()
    expect(screen.getByText(/Safety score 88/i)).toBeInTheDocument()
  })

  it('stops polling on 404 and allows Retry status check without re-uploading', async () => {
    const user = userEvent.setup()
    const fetchSpy = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          video_id: 'vid-99999999',
          job_id: 'job-99999999',
          source_filename: 'clip.mp4',
          status: 'QUEUED',
        }),
      })
      .mockResolvedValueOnce({
        ok: false,
        status: 404,
        json: async () => ({ error: { code: 'JOB_NOT_FOUND', message: 'Not found.' } }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          job_id: 'job-99999999',
          status: 'FAILED',
          stage: 'DECODE',
          progress_pct: 10,
          frames_processed: 5,
          coverage_verified: false,
          error: { message: 'Corrupted video stream.' },
        }),
      })

    const { container } = render(<VideoAnalysisPage backendReachable />)
    const input = container.querySelector('input[type="file"]')
    fireEvent.change(input, {
      target: { files: [new File(['abc'], 'clip.mp4', { type: 'video/mp4' })] },
    })
    await user.click(screen.getByRole('button', { name: 'Upload video' }))

    expect(
      await screen.findByText('Processing job was not found on the backend.'),
    ).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Retry status check' }))
    expect(await screen.findByText('Corrupted video stream.')).toBeInTheDocument()
    expect(fetchSpy).toHaveBeenCalledTimes(3)
  })
})
