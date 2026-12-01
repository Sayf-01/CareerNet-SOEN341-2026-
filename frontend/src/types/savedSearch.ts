// A job search a job seeker saved for job alerts (JA-4).
// null means "no filter" for that field.
export interface SavedSearch {
  id: number;
  keyword: string | null;
  location: string | null;
  category: string | null;
  created_at: string;
}

// What GET /saved-searches sends back (newest first).
export interface SavedSearchList {
  items: SavedSearch[];
}
