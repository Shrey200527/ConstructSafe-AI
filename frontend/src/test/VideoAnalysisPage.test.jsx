import { useState } from 'react'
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
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = String(input)
      if (url.endsWith('/api/v1/videos') && init?.method === 'POST') {
        return {
          ok: true,
          json: async () => ({
            video_id: 'vid-12345678',
            job_id: 'job-12345678',
            source_filename: 'site.mp4',
            status: 'QUEUED',
          }),
        }
      }
      if (url.includes('/api/v1/jobs/')) {
        return {
          ok: true,
          json: async () => ({
            job_id: 'job-12345678',
            status: 'COMPLETED',
            stage: 'DONE',
            progress_pct: 100,
            frames_processed: 120,
            coverage_verified: true,
          }),
        }
      }
      if (url.includes('/api/v1/videos/vid-12345678')) {
        return {
          ok: true,
          json: async () => ({
            video_id: 'vid-12345678',
            source_filename: 'site.mp4',
            summary: {
              confirmed_incident_count: 2,
              safety_score: { score: 88, status: 'CALCULATED' },
              risk_status: 'MEDIUM',
            },
          }),
        }
      }
      return { ok: true, json: async () => ({ items: [], total: 0 }) }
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
    let jobAttempts = 0
    const fetchSpy = vi
      .spyOn(globalThis, 'fetch')
      .mockImplementation(async (input, init) => {
        const url = String(input)
        if (url.endsWith('/api/v1/videos') && init?.method === 'POST') {
          return {
            ok: true,
            json: async () => ({
              video_id: 'vid-99999999',
              job_id: 'job-99999999',
              source_filename: 'clip.mp4',
              status: 'QUEUED',
            }),
          }
        }
        if (url.includes('/api/v1/jobs/')) {
          jobAttempts += 1
          if (jobAttempts === 1) {
            return {
              ok: false,
              status: 404,
              json: async () => ({ error: { code: 'JOB_NOT_FOUND', message: 'Not found.' } }),
            }
          }
          return {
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
          }
        }
        return { ok: true, json: async () => ({ items: [], total: 0 }) }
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
    expect(jobAttempts).toBe(2)
    expect(fetchSpy.mock.calls.filter(([u, o]) => String(u).endsWith('/api/v1/videos') && o?.method === 'POST')).toHaveLength(1)
  })

  it('resolves delayed video details and empty incidents after COMPLETED without hanging', async () => {
    const user = userEvent.setup()
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input)
      if (url.endsWith('/api/v1/videos')) {
        return {
          ok: true,
          json: async () => ({
            video_id: 'vid-real-001',
            job_id: 'eefee1dc-6aee-4781-8b30-2bf49d494ab3',
            source_filename: 'testing_video_1.mp4',
            status: 'QUEUED',
          }),
        }
      }
      if (url.includes('/api/v1/jobs/')) {
        return {
          ok: true,
          json: async () => ({
            job_id: 'eefee1dc-6aee-4781-8b30-2bf49d494ab3',
            status: 'COMPLETED',
            stage: 'DONE',
            progress_pct: 100,
            frames_processed: 128,
            coverage_verified: false,
            analysis_metadata: {
              tracking_available: true,
              behavior_analysis_status: 'NOT_AVAILABLE',
              ppe_observation_summary: {
                people_observed: 292,
                helmet_present: 267,
                helmet_unknown: 25,
                vest_present: 162,
                vest_unknown: 130,
              },
            },
          }),
        }
      }
      if (url.includes('/api/v1/videos/vid-real-001')) {
        await new Promise((resolve) => setTimeout(resolve, 30))
        return {
          ok: true,
          json: async () => ({
            video_id: 'vid-real-001',
            source_filename: 'testing_video_1.mp4',
            summary: null,
          }),
        }
      }
      if (url.includes('/api/v1/incidents')) {
        await new Promise((resolve) => setTimeout(resolve, 30))
        return {
          ok: true,
          json: async () => ({ items: [], total: 0 }),
        }
      }
      return { ok: true, json: async () => ({}) }
    })

    const { container } = render(<VideoAnalysisPage backendReachable />)
    const input = container.querySelector('input[type="file"]')
    fireEvent.change(input, {
      target: { files: [new File(['abc'], 'testing_video_1.mp4', { type: 'video/mp4' })] },
    })
    await user.click(screen.getByRole('button', { name: 'Upload video' }))

    expect(
      await screen.findByText('No confirmed incident records were returned for this video.'),
    ).toBeInTheDocument()
    expect(screen.queryByText('Loading incident records…')).not.toBeInTheDocument()
    const videoDt = screen.getByText('Video', { selector: 'dt' })
    expect(videoDt.nextElementSibling).toHaveTextContent('testing_video_1.mp4')
    const confirmedDt = screen.getByText('Confirmed incidents', { selector: 'dt' })
    expect(confirmedDt.nextElementSibling).toHaveTextContent('0')
    expect(screen.getByText('INSUFFICIENT_COVERAGE')).toBeInTheDocument()
  })

  it('shows clear error state when incident fetch fails after completion', async () => {
    const user = userEvent.setup()
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input)
      if (url.endsWith('/api/v1/videos')) {
        return {
          ok: true,
          json: async () => ({
            video_id: 'vid-err-001',
            job_id: 'job-err-001',
            source_filename: 'error_case.mp4',
            status: 'QUEUED',
          }),
        }
      }
      if (url.includes('/api/v1/jobs/')) {
        return {
          ok: true,
          json: async () => ({
            job_id: 'job-err-001',
            status: 'COMPLETED',
            stage: 'DONE',
            progress_pct: 100,
            frames_processed: 64,
            coverage_verified: false,
            analysis_metadata: { tracking_available: false },
          }),
        }
      }
      if (url.includes('/api/v1/videos/vid-err-001')) {
        return {
          ok: false,
          status: 500,
          json: async () => ({ error: { code: 'INTERNAL_ERROR', message: 'DB error.' } }),
        }
      }
      if (url.includes('/api/v1/incidents')) {
        return {
          ok: false,
          status: 500,
          json: async () => ({ error: { code: 'INTERNAL_ERROR', message: 'Incidents unavailable.' } }),
        }
      }
      return { ok: true, json: async () => ({}) }
    })

    const { container } = render(<VideoAnalysisPage backendReachable />)
    const input = container.querySelector('input[type="file"]')
    fireEvent.change(input, {
      target: { files: [new File(['abc'], 'error_case.mp4', { type: 'video/mp4' })] },
    })
    await user.click(screen.getByRole('button', { name: 'Upload video' }))

    expect(
      await screen.findByText(/Unable to load incident records for this video/i),
    ).toBeInTheDocument()
    expect(screen.getByText('Unable to load persisted video details.')).toBeInTheDocument()
    expect(screen.queryByText('Loading incident records…')).not.toBeInTheDocument()
    const videoDt = screen.getByText('Video', { selector: 'dt' })
    expect(videoDt.nextElementSibling).toHaveTextContent('error_case.mp4')
  })

  it('fetches video details and incidents exactly once even when parent passes inline onJobCompleted', async () => {
    const user = userEvent.setup()
    let detailsCalls = 0
    let incidentsCalls = 0
    const onCompletedSpy = vi.fn()

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = String(input)
      if (url.endsWith('/api/v1/videos') && init?.method === 'POST') {
        return {
          ok: true,
          json: async () => ({
            video_id: '765a9854-3ebf-4f42-b45d-d6f0a43958ec',
            job_id: '95589aff-401b-4982-8b0d-8767f1396349',
            source_filename: 'testing_video_1.mp4',
            status: 'QUEUED',
          }),
        }
      }
      if (url.includes('/api/v1/jobs/')) {
        return {
          ok: true,
          json: async () => ({
            job_id: '95589aff-401b-4982-8b0d-8767f1396349',
            status: 'COMPLETED',
            stage: 'COMPLETED',
            progress_pct: 100,
            frames_processed: 128,
            coverage_verified: false,
            analysis_metadata: {
              tracking_available: true,
              behavior_analysis_status: 'NOT_AVAILABLE',
              coverage_details: {
                dimensions: {
                  ppe: { status: 'INSUFFICIENT_COVERAGE' },
                  zone: { status: 'INSUFFICIENT_COVERAGE' },
                  behavior: { status: 'NOT_AVAILABLE' },
                },
              },
            },
          }),
        }
      }
      if (url.includes('/api/v1/videos/765a9854-3ebf-4f42-b45d-d6f0a43958ec')) {
        detailsCalls += 1
        return {
          ok: true,
          json: async () => ({
            video_id: '765a9854-3ebf-4f42-b45d-d6f0a43958ec',
            source_filename: 'testing_video_1.mp4',
            summary: {
              confirmed_incident_count: 0,
              safety_score: { score: null, status: 'INSUFFICIENT_COVERAGE' },
              risk_status: 'INSUFFICIENT_DATA',
            },
          }),
        }
      }
      if (url.includes('/api/v1/incidents')) {
        incidentsCalls += 1
        return { ok: true, json: async () => ({ items: [], total: 0 }) }
      }
      return { ok: true, json: async () => ({ items: [], total: 0 }) }
    })

    function Wrapper() {
      const [, setTick] = useState(0)
      return (
        <VideoAnalysisPage
          backendReachable
          onJobCompleted={() => {
            onCompletedSpy()
            setTick((t) => t + 1)
          }}
        />
      )
    }

    const { container } = render(<Wrapper />)
    const input = container.querySelector('input[type="file"]')
    fireEvent.change(input, {
      target: { files: [new File(['abc'], 'testing_video_1.mp4', { type: 'video/mp4' })] },
    })
    await user.click(screen.getByRole('button', { name: 'Upload video' }))

    expect(
      await screen.findByText('No confirmed incident records were returned for this video.'),
    ).toBeInTheDocument()
    expect(onCompletedSpy).toHaveBeenCalledTimes(1)
    expect(detailsCalls).toBe(1)
    expect(incidentsCalls).toBe(1)
  })
})
