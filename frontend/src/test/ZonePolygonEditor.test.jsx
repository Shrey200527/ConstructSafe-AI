import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import ZonePolygonEditor from '../components/zones/ZonePolygonEditor.jsx'

async function addManualVertex(user, x, y) {
  const xInput = screen.getByLabelText(/X \(0–1\)/i)
  const yInput = screen.getByLabelText(/Y \(0–1\)/i)
  await user.clear(xInput)
  await user.type(xInput, String(x))
  await user.clear(yInput)
  await user.type(yInput, String(y))
  await user.click(screen.getByRole('button', { name: 'Add vertex' }))
}

describe('ZonePolygonEditor', () => {
  it('supports adding, undoing, closing, reopening, and clearing vertices', async () => {
    const user = userEvent.setup()
    render(<ZonePolygonEditor />)

    await addManualVertex(user, 0.1, 0.1)
    await addManualVertex(user, 0.9, 0.1)
    await addManualVertex(user, 0.5, 0.9)

    await user.click(screen.getByRole('button', { name: 'Close polygon' }))
    expect(screen.getByText('CLOSED')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Reopen polygon' }))
    expect(screen.getByText('EDITING')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Undo last vertex' }))
    expect(screen.getByText('2 vertices')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Clear polygon' }))
    expect(screen.getByText('No vertices added yet.')).toBeInTheDocument()
  })

  it('rejects duplicate vertices and out-of-bounds coordinates', async () => {
    const user = userEvent.setup()
    render(<ZonePolygonEditor />)

    await addManualVertex(user, 0.25, 0.25)
    await addManualVertex(user, 0.25, 0.25)
    expect(screen.getByRole('alert')).toHaveTextContent(/duplicate/i)

    await addManualVertex(user, 1.5, 0.2)
    expect(screen.getByRole('alert')).toHaveTextContent(/between 0 and 1/i)
  })
})
