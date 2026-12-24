import { describe, expect, it, vi } from 'vitest'
import {
  DEFAULT_MAX_VIDEO_FILE_SIZE_BYTES,
  formatFileSize,
  listIncidents,
  uploadRecordedVideo,
  validateRecordedVideo,
} from '../services/videoAnalysisService.js'

describe('videoAnalysisService', () => {
  it('accepts supported video extensions and generic MIME fallback', () => {
    const mp4 = { name: 'site.mp4', type: 'video/mp4', size: 1024 }
    const mkv = { name: 'site.mkv', type: '', size: 2048 }
    const avi = { name: 'site.avi', type: 'application/octet-stream', size: 4096 }

    expect(validateRecordedVideo(mp4)).toEqual({ valid: true, error: null })
    expect(validateRecordedVideo(mkv)).toEqual({ valid: true, error: null })
    expect(validateRecordedVideo(avi)).toEqual({ valid: true, error: null })
  })

  it('rejects unsupported extensions, empty files, and oversized files', () => {
    expect(validateRecordedVideo({ name: 'doc.pdf', type: 'application/pdf', size: 100 }).valid).toBe(false)
    expect(validateRecordedVideo({ name: 'empty.mp4', type: 'video/mp4', size: 0 }).valid).toBe(false)
    expect(
      validateRecordedVideo({
        name: 'big.mp4',
        type: 'video/mp4',
        size: DEFAULT_MAX_VIDEO_FILE_SIZE_BYTES + 1,
      }).valid,
    ).toBe(false)
  })

  it('formats file sizes cleanly', () => {
    expect(formatFileSize(DEFAULT_MAX_VIDEO_FILE_SIZE_BYTES)).toBe('100 MB')
    expect(formatFileSize(512)).toBe('512 bytes')
  })

  it('sends trimmed site_name in FormData only when provided', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue({
      ok: true,
      json: async () => ({ video_id: 'v1', job_id: 'j1', status: 'QUEUED' }),
    })

    const file = new File(['abc'], 'clip.mp4', { type: 'video/mp4' })
    await uploadRecordedVideo(file, { siteName: '  Pune Site  ' })

    const firstCallBody = fetchMock.mock.calls[0][1].body
    expect(firstCallBody.get('file')).toBe(file)
    expect(firstCallBody.get('site_name')).toBe('Pune Site')

    await uploadRecordedVideo(file, { siteName: '   ' })
    const secondCallBody = fetchMock.mock.calls[1][1].body
    expect(secondCallBody.has('site_name')).toBe(false)
  })

  it('surfaces backend error envelopes and network failures', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce({
      ok: false,
      status: 422,
      json: async () => ({
        error: { code: 'VALIDATION_ERROR', message: 'Invalid query.', details: {} },
      }),
    })

    await expect(listIncidents({ limit: 20 })).rejects.toMatchObject({
      status: 422,
      code: 'VALIDATION_ERROR',
      message: 'Invalid query.',
    })

    vi.spyOn(globalThis, 'fetch').mockRejectedValueOnce(new Error('offline'))
    await expect(listIncidents({ limit: 20 })).rejects.toMatchObject({
      status: 0,
      code: 'NETWORK_ERROR',
    })
  })
})
