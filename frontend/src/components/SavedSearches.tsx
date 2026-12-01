import { useEffect, useState } from "react";

import { ApiError } from "../api/client";
import {
  deleteSavedSearch,
  getSavedSearches,
  saveSearch,
  type SavedSearchFilters,
} from "../api/savedSearches";
import type { SavedSearch } from "../types/savedSearch";
import Alert from "./Alert";

interface SavedSearchesProps {
  filters: SavedSearchFilters; // the filters of the current results
  canSave: boolean; // false when no filter is applied
  onApply: (search: SavedSearch) => void; // fill the search form with a saved search
}

const smallButton = {
  padding: "4px 10px",
  borderRadius: "6px",
  border: "1px solid #d0d7de",
  backgroundColor: "#f6f8fa",
  cursor: "pointer",
};

function errorText(err: unknown, fallback: string) {
  return err instanceof Error ? err.message : fallback;
}

// "keyword: python, Montreal, Data and AI"
function describeSearch(search: SavedSearch) {
  const parts: string[] = [];
  if (search.keyword) parts.push(`keyword: ${search.keyword}`);
  if (search.location) parts.push(search.location);
  if (search.category) parts.push(search.category);
  return parts.join(", ");
}

// Job alerts (JA-4): save the current search and manage saved searches.
function SavedSearches({ filters, canSave, onApply }: SavedSearchesProps) {
  const [items, setItems] = useState<SavedSearch[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  // recruiters get a 403: they don't use saved searches, so the panel hides
  const [isHidden, setIsHidden] = useState(false);
  const [message, setMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const [isSaving, setIsSaving] = useState(false);

  useEffect(() => {
    let cancelled = false;

    getSavedSearches()
      .then((result) => {
        if (!cancelled) setItems(result.items);
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 403) setIsHidden(true);
        else setLoadError(errorText(err, "Unable to load your saved searches."));
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, []);

  async function handleSave() {
    setIsSaving(true);
    setMessage(null);
    try {
      const saved = await saveSearch(filters);
      setItems((current) => [saved, ...current]); // newest first, like the backend
      setMessage({ type: "success", text: "Search saved." });
    } catch (err) {
      setMessage({ type: "error", text: errorText(err, "Unable to save this search.") });
    } finally {
      setIsSaving(false);
    }
  }

  async function handleRemove(id: number) {
    setMessage(null);
    try {
      await deleteSavedSearch(id);
      setItems((current) => current.filter((item) => item.id !== id));
    } catch (err) {
      setMessage({ type: "error", text: errorText(err, "Unable to remove this search.") });
    }
  }

  if (isHidden) return null;

  function renderList() {
    if (isLoading) return <p>Loading saved searches...</p>;
    if (loadError) return <Alert type="error" message={loadError} />;
    if (items.length === 0) {
      return (
        <p style={{ color: "#57606a" }}>
          No saved searches yet. Search with a filter, then click "Save this search" to get job alerts.
        </p>
      );
    }
    return (
      <ul style={{ listStyle: "none", padding: 0, margin: 0 }}>
        {items.map((search) => {
          const label = describeSearch(search);
          return (
            <li
              key={search.id}
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                gap: "12px",
                padding: "8px 0",
                borderBottom: "1px solid #eaeef2",
              }}
            >
              <button
                type="button"
                onClick={() => onApply(search)}
                aria-label={`Use saved search: ${label}`}
                style={{ background: "none", border: "none", padding: 0, color: "#0969da", cursor: "pointer", textAlign: "left" }}
              >
                {label}
              </button>
              <button
                type="button"
                onClick={() => void handleRemove(search.id)}
                aria-label={`Remove saved search: ${label}`}
                style={smallButton}
              >
                Remove
              </button>
            </li>
          );
        })}
      </ul>
    );
  }

  return (
    <section
      aria-labelledby="saved-searches-heading"
      style={{ border: "1px solid #d0d7de", borderRadius: "8px", padding: "16px 20px", marginBottom: "28px" }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "12px" }}>
        <h2 id="saved-searches-heading" style={{ margin: 0, fontSize: "18px" }}>
          Your saved searches
        </h2>
        {canSave && (
          <button
            type="button"
            onClick={() => void handleSave()}
            disabled={isSaving}
            style={{ ...smallButton, fontWeight: 600, cursor: isSaving ? "not-allowed" : "pointer" }}
          >
            Save this search
          </button>
        )}
      </div>
      <p style={{ color: "#57606a", fontSize: "14px", margin: "6px 0 12px" }}>
        You get a notification when a new job matches one of your saved searches.
      </p>
      {message && <Alert type={message.type} message={message.text} />}
      {renderList()}
    </section>
  );
}

export default SavedSearches;
