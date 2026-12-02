"""Saved job searches for job alerts (JA-2).

Like the other CRUD files, these functions add and flush but never commit:
the router commits once.
"""

from sqlalchemy.orm import Session

from App.models.saved_search import SavedSearch

MAX_SAVED_SEARCHES = 5


class SavedSearchError(Exception):
    """A saved search that breaks one of the rules. `status_code` and the message go to the user."""

    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.message = message


NO_FILTER = SavedSearchError(422, "Choose at least one filter.")
TOO_MANY = SavedSearchError(409, "You can save up to 5 searches.")
DUPLICATE = SavedSearchError(409, "You already saved this search.")


def _same(a: str | None, b: str | None) -> bool:
    # equal after trimming, ignoring upper/lower case; None and blank are the same
    return (a or "").strip().lower() == (b or "").strip().lower()


def list_for_user(db: Session, user_id: int) -> list[SavedSearch]:
    """The user's saved searches, newest first."""
    return (
        db.query(SavedSearch)
        .filter(SavedSearch.user_id == user_id)
        .order_by(SavedSearch.created_at.desc(), SavedSearch.id.desc())
        .all()
    )


def create(db: Session, user_id: int, keyword: str | None, location: str | None,
           category: str | None) -> SavedSearch:
    """Saves a search. Raises SavedSearchError: no filter, already 5 saved, or a duplicate."""
    if not any((value or "").strip() for value in (keyword, location, category)):
        raise NO_FILTER

    existing = list_for_user(db, user_id)
    for search in existing:
        if _same(search.keyword, keyword) and _same(search.location, location) and _same(search.category, category):
            raise DUPLICATE
    if len(existing) >= MAX_SAVED_SEARCHES:
        raise TOO_MANY

    search = SavedSearch(user_id=user_id, keyword=keyword, location=location, category=category)
    db.add(search)
    db.flush()  # gives it an id and created_at, without saving for good
    db.refresh(search)
    return search


def delete(db: Session, user_id: int, search_id: int) -> bool:
    """Deletes one of the user's searches. False if it does not exist or belongs to someone else."""
    search = (
        db.query(SavedSearch)
        .filter(SavedSearch.id == search_id, SavedSearch.user_id == user_id)
        .first()
    )
    if search is None:
        return False
    db.delete(search)
    db.flush()
    return True