import { apiFetch } from "./client";
import type { SavedSearch, SavedSearchList } from "../types/savedSearch";

// The filters to save. A blank value (or ALL_FILTER_VALUE, which is "") means no filter.
export interface SavedSearchFilters {
  keyword?: string;
  location?: string;
  category?: string;
}

const FILTER_KEYS = ["keyword", "location", "category"] as const;

// List the logged-in job seeker's saved searches, newest first.
export async function getSavedSearches(): Promise<SavedSearchList> {
  return apiFetch<SavedSearchList>("/saved-searches");
}

// Save a search. Only filled filters are sent, trimmed.
export async function saveSearch(filters: SavedSearchFilters): Promise<SavedSearch> {
  const body: Partial<Record<(typeof FILTER_KEYS)[number], string>> = {};

  for (const key of FILTER_KEYS) {
    const value = filters[key]?.trim();
    if (value) body[key] = value;
  }

  return apiFetch<SavedSearch>("/saved-searches", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

// Remove one saved search. The backend answers 204 with no body.
export async function deleteSavedSearch(id: number): Promise<void> {
  await apiFetch<void>(`/saved-searches/${id}`, { method: "DELETE" });
}
