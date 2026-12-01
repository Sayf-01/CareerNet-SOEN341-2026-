import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, apiFetch } from './client'
import { deleteSavedSearch, getSavedSearches, saveSearch } from './savedSearches'

vi.mock('./client', async (importOriginal) => ({
  ...(await importOriginal<typeof import('./client')>()),
  apiFetch: vi.fn(),
}))
const mockApiFetch = vi.mocked(apiFetch)

const SAVED = { id: 4, keyword: 'python', location: 'Montreal', category: null, created_at: '2026-11-30T22:00:00Z' }

beforeEach(() => {
  mockApiFetch.mockReset()
})

describe('getSavedSearches', () => {
  it('asks for the saved searches', async () => {
    mockApiFetch.mockResolvedValue({ items: [SAVED] })
    await expect(getSavedSearches()).resolves.toEqual({ items: [SAVED] })
    expect(mockApiFetch).toHaveBeenCalledWith('/saved-searches')
  })
})

describe('saveSearch', () => {
  it('posts the filled filters, trimmed', async () => {
    mockApiFetch.mockResolvedValue(SAVED)
    await expect(saveSearch({ keyword: ' python ', location: 'Montreal', category: 'Data and AI' })).resolves.toEqual(SAVED)
    expect(mockApiFetch).toHaveBeenCalledWith('/saved-searches', {
      method: 'POST',
      body: JSON.stringify({ keyword: 'python', location: 'Montreal', category: 'Data and AI' }),
    })
  })

  it('leaves out blank filters and the "All" value', async () => {
    mockApiFetch.mockResolvedValue(SAVED)
    await saveSearch({ keyword: '   ', location: 'Montreal', category: '' })
    expect(mockApiFetch).toHaveBeenCalledWith('/saved-searches', {
      method: 'POST',
      body: JSON.stringify({ location: 'Montreal' }),
    })
  })

  it('passes the backend error on', async () => {
    mockApiFetch.mockRejectedValue(new ApiError('You already saved this search.', 409))
    await expect(saveSearch({ keyword: 'python' })).rejects.toMatchObject({ status: 409, message: 'You already saved this search.' })
  })
})

describe('deleteSavedSearch', () => {
  it('sends a DELETE for that search and returns nothing', async () => {
    mockApiFetch.mockResolvedValue(undefined)
    await expect(deleteSavedSearch(4)).resolves.toBeUndefined()
    expect(mockApiFetch).toHaveBeenCalledWith('/saved-searches/4', { method: 'DELETE' })
  })
})
