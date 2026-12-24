import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import ZoneForm from '../components/zones/ZoneForm.jsx'

describe('ZoneForm', () => {
  it('shows field errors on empty submit and tracks dirty state', async () => {
    const user = userEvent.setup()
    const onDirtyChange = vi.fn()
    render(<ZoneForm mode="create" onDirtyChange={onDirtyChange} />)

    await user.click(screen.getByRole('button', { name: 'Validate zone' }))
    expect(screen.getByText('Zone ID is required.')).toBeInTheDocument()
    expect(screen.getByText('Zone name is required.')).toBeInTheDocument()
    expect(screen.getByText('Zone type is required.')).toBeInTheDocument()

    await user.type(screen.getByLabelText(/Zone ID/i), 'ZONE_01')
    expect(onDirtyChange).toHaveBeenLastCalledWith(true)
  })

  it('populates existing values in edit mode and locks Zone ID', () => {
    render(
      <ZoneForm
        initialZone={{
          zone_id: 'CRANE_01',
          name: 'Crane Perimeter',
          zone_type: 'RESTRICTED',
          criticality: 'HIGH',
          site_name: 'Pune Site',
          is_active: true,
          polygon: [[0.1, 0.1], [0.9, 0.1], [0.5, 0.9]],
        }}
        mode="edit"
      />,
    )

    const idInput = screen.getByLabelText(/Zone ID/i)
    expect(idInput).toHaveValue('CRANE_01')
    expect(idInput).toBeDisabled()
    expect(screen.getByLabelText(/Zone Name/i)).toHaveValue('Crane Perimeter')
  })

  it('confirms before discarding dirty changes on cancel', async () => {
    const user = userEvent.setup()
    const onCancel = vi.fn()
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValueOnce(false)

    render(<ZoneForm mode="create" onCancel={onCancel} />)
    await user.type(screen.getByLabelText(/Zone Name/i), 'North Gate')
    await user.click(screen.getByRole('button', { name: 'Cancel' }))

    expect(confirmSpy).toHaveBeenCalledTimes(1)
    expect(onCancel).not.toHaveBeenCalled()
  })
})
