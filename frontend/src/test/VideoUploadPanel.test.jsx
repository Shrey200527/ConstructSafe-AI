import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import VideoUploadPanel from '../components/video-analysis/VideoUploadPanel.jsx'

function createDeferred() {
  let resolve
  let reject
  const promise = new Promise((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

describe('VideoUploadPanel', () => {
  it('validates file extension, MIME type, empty files, and shows valid selection', async () => {
    const { container } = render(<VideoUploadPanel />)
    const input = container.querySelector('input[type="file"]')

    fireEvent.change(input, {
      target: { files: [new File(['x'], 'notes.txt', { type: 'text/plain' })] },
    })
    expect(screen.getByRole('alert')).toBeInTheDocument()

    fireEvent.change(input, {
      target: { files: [new File([], 'empty.mp4', { type: 'video/mp4' })] },
    })
    expect(screen.getByRole('alert')).toHaveTextContent(/empty/i)

    const validFile = new File(['video-bytes'], 'site.mp4', { type: 'video/mp4' })
    fireEvent.change(input, { target: { files: [validFile] } })
    expect(screen.getByText('site.mp4')).toBeInTheDocument()
  })

  it('uploads with trimmed optional site name and resets on failure retry', async () => {
    const user = userEvent.setup()
    const onUploadAccepted = vi.fn()
    const fetchSpy = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce({
        ok: false,
        status: 500,
        json: async () => ({ error: { code: 'SERVER_ERROR', message: 'Upload failed on server.' } }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          video_id: 'vid-12345678',
          job_id: 'job-12345678',
          source_filename: 'clip.mp4',
          status: 'QUEUED',
        }),
      })

    const { container } = render(<VideoUploadPanel onUploadAccepted={onUploadAccepted} />)
    const input = container.querySelector('input[type="file"]')
    await user.upload(input, new File(['abc'], 'clip.mp4', { type: 'video/mp4' }))
    await user.type(screen.getByLabelText(/Site name/i), '  Block A  ')

    await user.click(screen.getByRole('button', { name: 'Upload video' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Upload failed on server.')

    await user.click(screen.getByRole('button', { name: 'Upload video' }))
    expect(await screen.findByText(/Upload accepted/i)).toBeInTheDocument()
    expect(onUploadAccepted).toHaveBeenCalledTimes(1)
    expect(fetchSpy.mock.calls[1][1].body.get('site_name')).toBe('Block A')
  })

  it('ignores stale upload response after user selects a replacement file', async () => {
    const user = userEvent.setup()
    const deferred = createDeferred()
    const onUploadAccepted = vi.fn()

    vi.spyOn(globalThis, 'fetch').mockReturnValueOnce(deferred.promise)

    const { container } = render(<VideoUploadPanel onUploadAccepted={onUploadAccepted} />)
    const input = container.querySelector('input[type="file"]')

    await user.upload(input, new File(['111'], 'first.mp4', { type: 'video/mp4' }))
    await user.click(screen.getByRole('button', { name: 'Upload video' }))
    expect(screen.getByRole('button', { name: 'Uploading…' })).toBeDisabled()

    await user.upload(input, new File(['222'], 'second.mp4', { type: 'video/mp4' }))
    deferred.resolve({
      ok: true,
      json: async () => ({ video_id: 'stale', job_id: 'stale', status: 'QUEUED' }),
    })

    expect(screen.getByText('second.mp4')).toBeInTheDocument()
    expect(onUploadAccepted).not.toHaveBeenCalled()
  })

  it('updates displayed status from QUEUED to live polled activeJobStatus', async () => {
    const user = userEvent.setup()
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        video_id: 'vid-12345678',
        job_id: 'job-12345678',
        source_filename: 'site.mp4',
        status: 'QUEUED',
      }),
    })

    const { container, rerender } = render(<VideoUploadPanel activeJobStatus={null} />)
    const input = container.querySelector('input[type="file"]')
    await user.upload(input, new File(['abc'], 'site.mp4', { type: 'video/mp4' }))
    await user.click(screen.getByRole('button', { name: 'Upload video' }))

    expect(await screen.findByText(/job job-12345678 is QUEUED\./i)).toBeInTheDocument()

    rerender(<VideoUploadPanel activeJobStatus="RUNNING" />)
    expect(screen.getByText(/job job-12345678 is RUNNING\./i)).toBeInTheDocument()

    rerender(<VideoUploadPanel activeJobStatus="COMPLETED" />)
    expect(screen.getByText(/job job-12345678 is COMPLETED\./i)).toBeInTheDocument()
    expect(screen.getByText(/job job-1234… · COMPLETED/i)).toBeInTheDocument()
  })
})
