import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { ApiError } from '../api/client'
import { deleteSavedSearch, getSavedSearches, saveSearch } from '../api/savedSearches'
import type { SavedSearch } from '../types/savedSearch'
import SavedSearches from './SavedSearches'

vi.mock('../api/savedSearches')
const mockGet = vi.mocked(getSavedSearches)
const mockSave = vi.mocked(saveSearch)
const mockDelete = vi.mocked(deleteSavedSearch)

function saved(id: number, fields: Partial<SavedSearch> = {}): SavedSearch {
  return { id, keyword: null, location: null, category: null, created_at: '2026-11-30T22:00:00Z', ...fields }
}

const PYTHON_MTL = saved(1, { keyword: 'python', location: 'Montreal' })
const DESIGN = saved(2, { category: 'Design' })
const FILTERS = { keyword: 'react', location: 'Toronto', category: '' }

function renderPanel(props: Partial<Parameters<typeof SavedSearches>[0]> = {}) {
  const onApply = vi.fn()
  render(<SavedSearches filters={FILTERS} canSave={true} onApply={onApply} {...props} />)
  return { onApply }
}

beforeEach(() => {
  mockGet.mockReset()
  mockSave.mockReset()
  mockDelete.mockReset()
})
afterEach(() => {
  cleanup()
})

describe('SavedSearches', () => {
  it('shows a loading message, then the saved searches in words', async () => {
    mockGet.mockResolvedValue({ items: [PYTHON_MTL, DESIGN] })
    renderPanel()

    expect(screen.getByText('Loading saved searches...')).toBeInTheDocument()
    expect(await screen.findByRole('button', { name: 'Use saved search: keyword: python, Montreal' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Use saved search: Design' })).toHaveTextContent('Design')
  })

  it('says when there are no saved searches yet', async () => {
    mockGet.mockResolvedValue({ items: [] })
    renderPanel()
    expect(await screen.findByText(/No saved searches yet/)).toBeInTheDocument()
  })

  it('shows the error when the list cannot load', async () => {
    mockGet.mockRejectedValue(new Error('Server is down'))
    renderPanel()
    expect(await screen.findByText('Server is down')).toBeInTheDocument()
  })

  it('shows a default message for an error that is not an Error', async () => {
    mockGet.mockRejectedValue('weird')
    renderPanel()
    expect(await screen.findByText('Unable to load your saved searches.')).toBeInTheDocument()
  })

  it('shows nothing for a recruiter (403)', async () => {
    mockGet.mockRejectedValue(new ApiError('Only job seekers can save searches.', 403))
    renderPanel()
    await vi.waitFor(() => expect(screen.queryByText('Your saved searches')).not.toBeInTheDocument())
    expect(screen.queryByText('Only job seekers can save searches.')).not.toBeInTheDocument()
  })

  it('hides the Save button when no filter is applied', async () => {
    mockGet.mockResolvedValue({ items: [] })
    renderPanel({ canSave: false })
    await screen.findByText(/No saved searches yet/)
    expect(screen.queryByRole('button', { name: 'Save this search' })).not.toBeInTheDocument()
  })

  it('saves the applied filters, says so and adds the search at the top', async () => {
    mockGet.mockResolvedValue({ items: [DESIGN] })
    const created = saved(3, { keyword: 'react', location: 'Toronto' })
    mockSave.mockResolvedValue(created)
    renderPanel()
    await screen.findByRole('button', { name: 'Use saved search: Design' })

    await userEvent.click(screen.getByRole('button', { name: 'Save this search' }))

    expect(mockSave).toHaveBeenCalledWith(FILTERS)
    expect(await screen.findByText('Search saved.')).toBeInTheDocument()
    const names = screen.getAllByRole('button', { name: /^Use saved search/ }).map((b) => b.textContent)
    expect(names).toEqual(['keyword: react, Toronto', 'Design'])
  })

  it('shows the backend message when saving fails (409)', async () => {
    mockGet.mockResolvedValue({ items: [] })
    mockSave.mockRejectedValue(new ApiError('You already saved this search.', 409))
    renderPanel()
    await screen.findByText(/No saved searches yet/)

    await userEvent.click(screen.getByRole('button', { name: 'Save this search' }))

    expect(await screen.findByText('You already saved this search.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Save this search' })).toBeEnabled()
  })

  it('shows a default message when saving fails with a non-Error', async () => {
    mockGet.mockResolvedValue({ items: [] })
    mockSave.mockRejectedValue('weird')
    renderPanel()
    await screen.findByText(/No saved searches yet/)
    await userEvent.click(screen.getByRole('button', { name: 'Save this search' }))
    expect(await screen.findByText('Unable to save this search.')).toBeInTheDocument()
  })

  it('removes a search and updates the list', async () => {
    mockGet.mockResolvedValue({ items: [PYTHON_MTL, DESIGN] })
    mockDelete.mockResolvedValue(undefined)
    renderPanel()

    await userEvent.click(await screen.findByRole('button', { name: 'Remove saved search: Design' }))

    expect(mockDelete).toHaveBeenCalledWith(2)
    await vi.waitFor(() => expect(screen.queryByRole('button', { name: 'Use saved search: Design' })).not.toBeInTheDocument())
    expect(screen.getByRole('button', { name: 'Use saved search: keyword: python, Montreal' })).toBeInTheDocument()
  })

  it('keeps the search and shows the error when removing fails', async () => {
    mockGet.mockResolvedValue({ items: [DESIGN] })
    mockDelete.mockRejectedValue(new ApiError('Saved search not found.', 404))
    renderPanel()

    await userEvent.click(await screen.findByRole('button', { name: 'Remove saved search: Design' }))

    expect(await screen.findByText('Saved search not found.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Use saved search: Design' })).toBeInTheDocument()
  })

  it('shows a default message when removing fails with a non-Error', async () => {
    mockGet.mockResolvedValue({ items: [DESIGN] })
    mockDelete.mockRejectedValue('weird')
    renderPanel()
    await userEvent.click(await screen.findByRole('button', { name: 'Remove saved search: Design' }))
    expect(await screen.findByText('Unable to remove this search.')).toBeInTheDocument()
  })

  it('applies a saved search when its name is clicked', async () => {
    mockGet.mockResolvedValue({ items: [PYTHON_MTL] })
    const { onApply } = renderPanel()

    await userEvent.click(await screen.findByRole('button', { name: 'Use saved search: keyword: python, Montreal' }))

    expect(onApply).toHaveBeenCalledWith(PYTHON_MTL)
  })

  it('does not update after it is closed', async () => {
    let resolveList: (value: { items: SavedSearch[] }) => void = () => {}
    mockGet.mockReturnValue(new Promise((resolve) => { resolveList = resolve }))
    renderPanel()
    cleanup()
    resolveList({ items: [DESIGN] })
    await Promise.resolve()
    expect(screen.queryByText('Design')).not.toBeInTheDocument()
  })

  it('ignores a load error after it is closed', async () => {
    let rejectList: (reason: unknown) => void = () => {}
    mockGet.mockReturnValue(new Promise((_resolve, reject) => { rejectList = reject }))
    renderPanel()
    cleanup()
    rejectList(new Error('late'))
    await Promise.resolve()
    expect(screen.queryByText('late')).not.toBeInTheDocument()
  })
})
